// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 tomolab
// 13 セグメント全体の OFDM 復調(モード 3、ガードインターバル 1/8)。
//
// レート変換はしない。有効シンボル長 1.008 ms は、実数 20 Msps で 20160、実数 12 Msps で 12096、複素 6 Msps で 6048
// サンプルとちょうど整数になるので、サンプルに周波数の補正を掛けたものをそのまま FFT する。
#pragma once
#include <cmath>
#include <complex>
#include <cstdio>
#include <deque>
#include <functional>
#include <vector>
#include <immintrin.h>
#include <fftw3.h>
#include "fec.hpp"
#include "input.hpp"
#include "tables.h"

using cf = std::complex<float>;
using cd = std::complex<double>;

constexpr int CARRIERS = 5616;             // 13 セグメント × 432 本(右端の 1 本は使わない)
constexpr int GRID = CARRIERS / 3;         // SP が 4 シンボルで埋める位置(3 本おき)の数
constexpr float PILOT_POWER = 16 / 9.f;    // SP の電力(データの平均は 1)
constexpr float H_ALPHA = 0.2f;            // チャネル推定の平滑化。新しい SP の重み
constexpr float NOISE_GAIN = 0.9f;         // 予測の誤差から雑音の電力を出す係数(1 − H_ALPHA/2)
constexpr float ERROR_FLOOR = 2e-3f;       // 信号に比例する誤差(−27dB)
constexpr float SOFT_SCALE = 3.f;          // 対数尤度比 → int8 の目盛り

// 復調した 1 シンボル、または設定の知らせ
struct Symbol {
    bool is_config = false, frame_start = false;
    LayerParams a, b;
    std::vector<int8_t> soft_a, soft_b;    // 軟判定の値
};

class Receiver {
public:
    long symbols = 0, frames = 0, reacquired = 0;
    double snr = 0;                        // 最後に測った SN 比 [dB]

    // rate: サンプルレート。実数なら 12e6 か 20e6、複素なら 6e6
    Receiver(bool real, double rate, double center_hz, bool want_a, std::function<void(Symbol &&)> sink)
        : real_(real), rate_(rate), center_(center_hz), want_a_(want_a), sink_(sink), n_((int)lround(rate * 1.008e-3)), g_(n_ / 8),
          s_(n_ + g_) {
        // 実数では、チャンネルの中心が fs/4 に来る。−fs/4 側の像を使うと、複素で受けたときと同じ向きになる
        mid_ = real ? -n_ / 4 : 0;
        shift_ = real ? -0.25 : 0;
        fft_ = fftwf_alloc_complex(n_);
        plan_ = fftwf_plan_dft_1d(n_, fft_, fft_, FFTW_FORWARD, FFTW_MEASURE);
        make_pilots();
        make_carrier_maps();
    }
    ~Receiver() {
        fftwf_destroy_plan(plan_);
        fftwf_free(fft_);
    }

    void run(Input &in) {
        while (true) {
            while (available() < (size_t)36 * s_)
                if (!in.more(buf_)) return;
            size_t window;
            int sp;
            if (!acquire(window, sp)) {                            // 信号なし: 先へ進んでやり直す
                discard(20 * (size_t)s_);
                continue;
            }
            if (!track(in, window, sp)) return;
            reacquired++;
            fprintf(stderr, "[同期] 外れたので取り直す\n");
        }
    }

private:
    // ---------- 表の準備 ----------
    // gr-isdbt の ofdm_synchronization_impl.cc の generate_prbs() をもとにした
    // (Copyright 2015-2021 Universidad de la Republica, Uruguay、GPL v3 以降)
    void make_pilots() {                                           // x^11 + x^9 + 1、初期値はすべて 1
        int reg = 2047;
        for (int k = 0; k < CARRIERS; k++) {
            pilot_[k] = 4 / 3.f * (1 - 2 * (reg & 1));
            reg = (reg >> 1) | ((((reg >> 2) ^ reg) & 1) << 10);
        }
    }
    // 軟判定の並び(階層の中の順番)→ キャリア番号。周波数デインターリーブを兼ねる
    void make_carrier_maps() {
        static const int order[13] = {11, 9, 7, 5, 3, 1, 0, 2, 4, 6, 8, 10, 12};      // 左から並ぶセグメントの番号
        int place[13];
        for (int i = 0; i < 13; i++) place[order[i]] = i;
        for (int p = 0; p < 4; p++) {                              // p: SP の位置(シンボル番号 mod 4)
            std::vector<char> is_data(CARRIERS, 1);
            for (int k = 3 * p; k < CARRIERS; k += 12) is_data[k] = 0;
            for (int k : TMCC_C) is_data[k] = 0;
            for (int k : AC_C) is_data[k] = 0;
            std::vector<int> data;
            for (int k = 0; k < CARRIERS; k++)
                if (is_data[k]) data.push_back(k);
            for (int c = 0; c < 384; c++) map_a_[p].push_back(data[place[0] * 384 + PERM[c]]);
            for (int c = 0; c < 384; c++)                          // セグメント間 → 回転 → 並べ替えの表
                for (int s = 1; s < 13; s++) map_b_[p].push_back(data[place[s] * 384 + PERM[(c + 384 - s) % 384]]);
        }
    }

    // ---------- サンプルの置き場 ----------
    size_t available() const { return real_ ? buf_.size() : buf_.size() / 2; }
    void discard(size_t samples) { buf_.erase(buf_.begin(), buf_.begin() + samples * (real_ ? 1 : 2)); }

    // buf の start 番目から N 点に e^{-j2π(phase + freq·i)} を掛けて FFT し、全キャリアを取り出す(位相の単位は周)
    void spectrum(size_t start, double phase, double freq, cf *out) {
        const cd step = std::polar(1.0, -2 * M_PI * freq), first = std::polar(1.0, -2 * M_PI * phase);
        const cd step8 = std::polar(1.0, -2 * M_PI * freq * 8);
        const __m256 sr = _mm256_set1_ps(step8.real()), si = _mm256_set1_ps(step8.imag());
        __m256 r{}, i{};
        for (int k = 0; k < n_; k += 8) {
            if (k % 1024 == 0) load_phasor(first * std::polar(1.0, -2 * M_PI * freq * k), step, r, i);     // 誤差をためない
            __m256 re, im;
            if (real_) {
                __m256 x = _mm256_loadu_ps(&buf_[start + k]);
                re = _mm256_mul_ps(x, r);
                im = _mm256_mul_ps(x, i);
            } else {
                __m256 a = _mm256_loadu_ps(&buf_[2 * (start + k)]), b = _mm256_loadu_ps(&buf_[2 * (start + k) + 8]);
                __m256 l = _mm256_permute2f128_ps(a, b, 0x20), h = _mm256_permute2f128_ps(a, b, 0x31);
                __m256 xr = _mm256_shuffle_ps(l, h, 0x88), xi = _mm256_shuffle_ps(l, h, 0xdd);
                re = _mm256_fmsub_ps(xr, r, _mm256_mul_ps(xi, i));
                im = _mm256_fmadd_ps(xr, i, _mm256_mul_ps(xi, r));
            }
            __m256 lo, hi;
            interleave(re, im, lo, hi);
            _mm256_storeu_ps((float *)(fft_ + k), lo);
            _mm256_storeu_ps((float *)(fft_ + k) + 8, hi);
            advance(r, i, sr, si);
        }
        fftwf_execute(plan_);
        float g = 1 / sqrtf(n_);
        for (int k = 0, b = bin(0); k < CARRIERS; k++) {
            out[k] = cf(fft_[b][0], fft_[b][1]) * g;
            if (++b == n_) b = 0;
        }
    }
    int bin(int k) const { return ((mid_ - CARRIERS / 2 + k) % n_ + n_) % n_; }

    static void load_phasor(cd first, cd step, __m256 &r, __m256 &i) {
        alignas(32) float a[8], b[8];
        for (int k = 0; k < 8; k++) {
            a[k] = first.real();
            b[k] = first.imag();
            first *= step;
        }
        r = _mm256_load_ps(a);
        i = _mm256_load_ps(b);
    }
    static void advance(__m256 &r, __m256 &i, __m256 sr, __m256 si) {
        __m256 t = _mm256_fmsub_ps(r, sr, _mm256_mul_ps(i, si));
        i = _mm256_fmadd_ps(r, si, _mm256_mul_ps(i, sr));
        r = t;
    }
    static void interleave(__m256 re, __m256 im, __m256 &lo, __m256 &hi) {
        __m256 l = _mm256_unpacklo_ps(re, im), h = _mm256_unpackhi_ps(re, im);
        lo = _mm256_permute2f128_ps(l, h, 0x20);
        hi = _mm256_permute2f128_ps(l, h, 0x31);
    }
    // y[k] *= e^{j(2π·slope·(k − 中央) − phase)}
    static void rotate_carriers(cf *y, double slope, double phase) {
        const cd step = std::polar(1.0, 2 * M_PI * slope), step8 = std::polar(1.0, 2 * M_PI * slope * 8);
        const __m256 sr = _mm256_set1_ps(step8.real()), si = _mm256_set1_ps(step8.imag());
        __m256 r, i;
        load_phasor(std::polar(1.0, -2 * M_PI * slope * (CARRIERS / 2) - phase), step, r, i);
        for (int k = 0; k < CARRIERS; k += 8) {
            __m256 w[2];
            interleave(r, i, w[0], w[1]);
            for (int j = 0; j < 2; j++) {
                float *p = (float *)&y[k] + 8 * j;
                __m256 v = _mm256_loadu_ps(p);
                __m256 cross = _mm256_mul_ps(_mm256_permute_ps(v, 0xb1), _mm256_movehdup_ps(w[j]));
                _mm256_storeu_ps(p, _mm256_fmaddsub_ps(v, _mm256_moveldup_ps(w[j]), cross));
            }
            advance(r, i, sr, si);
        }
    }

    // ---------- 捕捉 ----------
    // シンボルの位置(window: 最初の FFT 窓の先頭)、周波数ずれ、SP の位置 sp を求める
    bool acquire(size_t &window, int &sp) {
        const int NSYM = 24;
        std::vector<cf> z(NSYM * (size_t)s_ + s_ + n_);
        if (available() < z.size() + 10 * (size_t)s_) return false;
        if (real_) {
            // −fs/4 の像を 0 Hz へ移し、もう一方の像(±fs/2 付近へ行く)を短いフィルターで弱める。相関にだけ使う
            static const cf quarter[4] = {{1, 0}, {0, 1}, {-1, 0}, {0, -1}};
            std::vector<cf> t(z.size());
            for (size_t i = 0; i < z.size(); i++) t[i] = buf_[i] * quarter[i & 3];
            for (size_t i = 2; i + 2 < z.size(); i++)
                z[i] = (t[i - 2] + t[i + 2]) * .12f + (t[i - 1] + t[i + 1]) * .25f + t[i] * .26f;
        } else {
            for (size_t i = 0; i < z.size(); i++) z[i] = cf(buf_[2 * i], buf_[2 * i + 1]);
        }
        // ガードインターバルの相関を、NSYM シンボルぶん重ねる
        std::vector<cd> corr(s_);
        cd c = 0;
        for (int i = 0; i < g_; i++) c += cd(z[i] * std::conj(z[i + n_]));
        for (int i = 0; i < NSYM * s_; i++) {
            corr[i % s_] += c;
            c += cd(z[i + g_] * std::conj(z[i + g_ + n_]) - z[i] * std::conj(z[i + n_]));
        }
        int t0 = 0;
        for (int i = 0; i < s_; i++)
            if (std::abs(corr[i]) > std::abs(corr[t0])) t0 = i;
        double frac = -std::arg(corr[t0]) / (2 * M_PI);            // キャリア間隔を 1 とした値
        window = t0 + g_ - g_ / 4;                                 // 窓はガードの中へ 1/4 だけ前倒しする

        // 整数の周波数ずれと SP の位置を、既知のパイロットとの相関で探す
        std::vector<cf> y(CARRIERS), bins(8 * (size_t)n_);
        for (int s = 0; s < 8; s++) {
            size_t a = window + s * (size_t)s_;
            spectrum(a, (shift_ + frac / n_) * a, frac / n_, y.data());
            for (int b = 0; b < n_; b++) bins[s * (size_t)n_ + b] = cf(fft_[b][0], fft_[b][1]);
        }
        double best = 0, second = 0;
        int offset = 0;
        for (int d = -40; d <= 40; d++) {
            double score = 0;
            int pos = 0;
            for (int p = 0; p < 4; p++) {
                double sum = 0;
                for (int s = 0; s < 8; s++) {
                    cf prev = 0, acc = 0;
                    for (int k = 600 + 3 * ((p + s) % 4); k < 5000; k += 12) {      // 600 は 12 の倍数。端は使わない
                        cf v = bins[s * (size_t)n_ + bin(k + d)] * pilot_[k];
                        acc += v * std::conj(prev);
                        prev = v;
                    }
                    sum += std::abs(acc);
                }
                if (sum > score) score = sum, pos = p;
            }
            if (score > best) second = best, best = score, offset = d, sp = pos;
            else if (score > second) second = score;
        }
        if (best < 1.5 * second) return false;
        freq_ = (frac + offset) / n_;
        double hz = freq_ * rate_;
        // 局部発振とサンプルレートは同じ水晶から作られているので、周波数ずれから標本化のずれも分かる
        clock_error_ = -hz / center_;
        fprintf(stderr, "[同期] 周波数ずれ %+.0f Hz(水晶のずれ %+.2f ppm)、SP の位置 %d\n", hz, clock_error_ * 1e6, sp);
        return true;
    }

    // ---------- 追従と復調 ----------
    // 入力が終わったら false、同期が外れたら true
    bool track(Input &in, size_t window, int sp) {
        std::vector<cf> y(CARRIERS), grid(GRID), prev_tmcc(52);    // grid: 3 本おきのチャネル推定値
        std::vector<float> noise(GRID, 0);
        double pos = window, nco = (shift_ + freq_) * window, phase = 0;      // pos: 窓の先頭(端数あり)、nco: そこでの位相
        std::deque<int> bits;                                      // 直近 204 個の TMCC のビット
        int frame_pos = -1, missed = 0, weak = 0;
        long waited = 0;
        bool configured = false, sending = false;
        for (long n = 0;; n++, symbols++) {
            long a = lround(pos);
            while (available() < (size_t)(a + n_ + s_))
                if (!in.more(buf_)) return false;
            spectrum(a, nco + (shift_ + freq_) * (a - pos), freq_, y.data());
            rotate_carriers(y.data(), (pos - a) / n_, phase);      // 窓の位置の端数と、これまでの位相の揺れを戻す
            if (n < 4) {
                for (int g = sp; g < GRID; g += 4) grid[g] = y[3 * g] / pilot_[3 * g];
            } else {
                update_channel(y, grid, noise, sp, n, phase, pos, nco);
            }

            // TMCC: 52 本の差動復調の結果を足す。強さで割ってはいけない(帯域の端の、雑音だけのキャリアが支配してしまう)
            double v = 0;
            for (int i = 0; i < 52; i++) {
                cf t = y[TMCC_C[i]];
                v += (t * std::conj(prev_tmcc[i])).real();
                prev_tmcc[i] = t;
            }
            bits.push_back(v < 0);
            if (bits.size() > 204) bits.pop_front();
            waited++;
            if (frame_pos >= 0) frame_pos = (frame_pos + 1) % 204;
            const bool frame_start = frame_pos == 0;
            if (waited > 204 && (frame_pos < 0 || frame_pos == 203)) {
                int e = sync_errors(bits);
                if (frame_pos < 0) {
                    if (e == 0 && sp == 3 && configure(bits)) {    // フレームの最後のシンボルでは SP の位置が 3
                        configured = true;
                        frame_pos = 203;
                        frames++;
                    } else if (waited > 204 * 6) {
                        return true;
                    }
                } else if (e <= 2) {
                    missed = 0;
                    frames++;
                } else if (++missed >= 3) {
                    return true;
                }
            }
            if (configured && (sending || frame_start)) {
                sending = true;
                send(y, grid, noise, sp, frame_start);
            }
            if (n % 51 == 50) {                                    // 質が続けて悪ければ、同期が外れたとみなす
                double s = 0, e = 0;
                for (int g = 0; g < GRID; g++) s += std::norm(grid[g]), e += noise[g];
                snr = 10 * log10(s / (e * PILOT_POWER * NOISE_GAIN + 1e-30));
                weak = snr < 2 ? weak + 1 : 0;
                if (weak >= 3) return true;
            }

            sp = (sp + 1) % 4;
            double step = s_ * (1 + clock_error_);
            pos += step;
            nco += (shift_ + freq_) * step;
            if (pos > 8.0 * s_) {
                size_t c = (size_t)(pos - 2 * s_);
                discard(c);
                pos -= c;
            }
        }
    }

    // 新しい SP で、位相・タイミング・周波数の補正とチャネル推定を更新する
    void update_channel(std::vector<cf> &y, std::vector<cf> &grid, std::vector<float> &noise, int sp, long n,
                        double &phase, double &pos, double &nco) {
        const int count = GRID / 4;
        cf pilot[GRID / 4], diff[GRID / 4];
        for (int i = 0; i < count; i++) pilot[i] = y[3 * (sp + 4 * i)] / pilot_[3 * (sp + 4 * i)];

        // 隣り合う位置の平均の位相差(遅延の中心)
        cf u = 0;
        for (int g = 1; g < GRID; g++) u += grid[g] * std::conj(grid[g - 1]);
        u /= std::max(std::abs(u), 1e-20f);

        // 両隣の推定値から作った予測と比べて、全体の位相 common と、キャリア 1 本あたりの傾き slope を測る。
        // 同じ位置の古い値と比べると、4 組の SP の間で位相差がたまっても気づけない
        cd sum = 0;
        for (int i = 1; i < count - 1; i++) {
            int g = sp + 4 * i;
            cf predicted = (grid[g - 1] * u + grid[g + 1] * std::conj(u)) * .5f;
            diff[i] = pilot[i] * std::conj(predicted);
            sum += cd(diff[i]);
        }
        // 1 回に回す量には上限を付ける。SP は 4 シンボルで一巡するので、1 シンボルに 90° ずつ回る状態は 360° で元に戻り、
        // 正しい状態と見分けがつかない。電波が落ち込んだあとに、この誤った状態(約 220 Hz のずれ)へ入るのを防ぐ
        const double common = std::max(-0.6, std::min(0.6, std::arg(sum)));
        const cf back = std::polar(1.f, (float)-common);
        double num = 0, den = 0;
        for (int i = 1; i < count - 1; i++) {
            float k = sp + 4 * i - GRID / 2;
            cf d = diff[i] * back;
            num += d.imag() * k;
            den += std::abs(d) * k * k;
        }
        const double slope = num / std::max(den, 1e-20) / 3;

        for (cf &v : y) v *= back;
        for (cf &v : pilot) v *= back;
        phase += common;
        freq_ += 0.02 * common / (2 * M_PI * s_);                  // 続くずれは、少しずつ周波数の補正へ移す
        const double shift = 0.15 * slope * n_ / (2 * M_PI);       // 傾きは窓の位置のずれ
        pos -= shift;
        nco -= (shift_ + freq_) * shift;
        clock_error_ -= 0.005 * shift / s_;

        // 平滑化。始めの 160 シンボルは早く落ち着くように、重みを大きくする
        const float alpha = n < 40 ? .5f : H_ALPHA, beta = n < 160 ? .2f : .02f;
        for (int i = 0; i < count; i++) {
            int g = sp + 4 * i;
            cf e = pilot[i] - grid[g];
            noise[g] += beta * (std::norm(e) - noise[g]);
            grid[g] += alpha * e;
        }
    }

    // ---------- TMCC ----------
    static int field(const std::deque<int> &b, int first, int length) {
        int v = 0;
        for (int i = 0; i < length; i++) v = v << 1 | b[first + i];
        return v;
    }
    static int sync_errors(const std::deque<int> &b) {             // 同期語(反転したものも可)との違い
        int v = field(b, 1, 16) ^ 0x35ee;
        return std::min(__builtin_popcount(v), 16 - __builtin_popcount(v));
    }
    // 差集合巡回符号 (273,191) を短縮した (184,102) の検査。B20〜B203 が生成多項式で割り切れるか
    static bool parity_ok(const std::deque<int> &b) {
        static const int g[] = {82, 77, 76, 71, 67, 66, 56, 52, 48, 40, 36, 34, 24, 22, 18, 10, 4, 0};
        std::vector<int> r(b.begin() + 20, b.end());
        for (int i = 0; i + 82 < (int)r.size(); i++)
            if (r[i])
                for (int e : g) r[i + 82 - e] ^= 1;
        for (int v : r)
            if (v) return false;
        return true;
    }
    bool configure(const std::deque<int> &b) {
        if (!parity_ok(b)) return false;
        static const int bits[8] = {0, 2, 4, 6, 0, 0, 0, 0}, length[8] = {0, 1, 2, 4, 0, 0, 0, 0};
        auto layer = [&](int f) {
            LayerParams p;
            p.bits = bits[field(b, f, 3)];
            p.rate = field(b, f + 3, 3);
            p.interleave = length[field(b, f + 6, 3)];
            p.segments = field(b, f + 9, 4);
            return p;
        };
        Symbol s;
        s.is_config = true;
        s.a = a_ = layer(28);
        s.b = b_ = layer(41);
        static const char *rate[8] = {"1/2", "2/3", "3/4", "5/6", "7/8", "?", "?", "?"};
        fprintf(stderr, "[TMCC] A: %d セグメント %d ビット %s I=%d / B: %d セグメント %d ビット %s I=%d\n", a_.segments, a_.bits,
                rate[a_.rate], a_.interleave, b_.segments, b_.bits, rate[b_.rate], b_.interleave);
        // 対応しているのは、部分受信 1 セグメント + 12 セグメントの構成だけ
        if (!b[27] || a_.segments != 1 || b_.segments != 12 || !a_.bits || !b_.bits || a_.rate > 4 || b_.rate > 4)
            throw std::runtime_error("この放送の設定には対応していません");
        sink_(std::move(s));
        return true;
    }

    // ---------- 軟判定 ----------
    void send(const std::vector<cf> &y, const std::vector<cf> &grid, const std::vector<float> &noise, int sp, bool start) {
        interpolate(grid);
        if (symbols % 8 == 0 || weight_.empty()) update_weights(grid, noise);
        Symbol s;
        s.frame_start = start;
        if (want_a_) {
            s.soft_a.resize(384 * a_.bits);
            soft_decision(y, map_a_[sp], a_.bits, s.soft_a.data());
        }
        s.soft_b.resize(12 * 384 * b_.bits);
        soft_decision(y, map_b_[sp], b_.bits, s.soft_b.data());
        sink_(std::move(s));
    }
    // 3 本おきの推定値から全キャリアへ(4 点の 3 次補間)
    void interpolate(const std::vector<cf> &h) {
        channel_.resize(CARRIERS);
        const float c0 = -5 / 81.f, c1 = 60 / 81.f, c2 = 30 / 81.f, c3 = -4 / 81.f;
        for (int g = 0; g < GRID; g++) {
            cf b = h[g], a = g ? h[g - 1] : 2.f * h[0] - h[1];
            cf c = g + 1 < GRID ? h[g + 1] : 2.f * b - a, d = g + 2 < GRID ? h[g + 2] : 2.f * c - b;
            channel_[3 * g] = b;
            channel_[3 * g + 1] = a * c0 + b * c1 + c * c2 + d * c3;
            channel_[3 * g + 2] = a * c3 + b * c2 + c * c1 + d * c0;
        }
    }
    // キャリアごとの 1/雑音。雑音は周波数方向に 21 点(63 キャリア)で平均する
    void update_weights(const std::vector<cf> &h, const std::vector<float> &noise) {
        weight_.resize(CARRIERS);
        auto at = [&](int g) { return noise[std::min(std::max(g, 0), GRID - 1)]; };
        double sum = 0;
        for (int g = -10; g <= 10; g++) sum += at(g);
        for (int g = 0; g < GRID; g++) {
            float n = sum / 21 * PILOT_POWER * NOISE_GAIN + ERROR_FLOOR * std::norm(h[g]) + 1e-20f;
            for (int j = 0; j < 3; j++) weight_[3 * g + j] = 1 / n;
            sum += at(g + 11) - at(g - 10);
        }
    }
    static int8_t clip(float v) { return (int8_t)std::max(-60.f, std::min(60.f, v)); }
    void soft_decision(const std::vector<cf> &y, const std::vector<int> &map, int bits, int8_t *o) const {
        const float norm = bits == 2 ? 2 : bits == 4 ? 10 : 42, root = sqrtf(norm), scale = SOFT_SCALE * 4 / norm;
        for (int k : map) {
            const float w = weight_[k] * scale, g = std::norm(channel_[k]) * w;     // g: 信号点の間隔の半分にあたる値
            const cf z = y[k] * std::conj(channel_[k]) * (w * root);
            const float x = z.real(), q = z.imag();
            o[0] = clip(x);
            o[1] = clip(q);
            if (bits >= 4) {
                const float ax = fabsf(x) - (bits == 6 ? 4 : 2) * g, aq = fabsf(q) - (bits == 6 ? 4 : 2) * g;
                o[2] = clip(ax);
                o[3] = clip(aq);
                if (bits == 6) {
                    o[4] = clip(fabsf(ax) - 2 * g);
                    o[5] = clip(fabsf(aq) - 2 * g);
                }
            }
            o += bits;
        }
    }

    bool real_;
    double rate_, center_;
    bool want_a_;
    std::function<void(Symbol &&)> sink_;
    const int n_, g_, s_;                      // 有効シンボル長、ガード長、シンボル長 [サンプル]
    int mid_;                                  // チャンネルの中央の FFT のビン
    double shift_;                             // 同じ位置を周波数で表したもの [周/サンプル]。窓を動かしたときの位相に効く
    fftwf_complex *fft_;
    fftwf_plan plan_;
    float pilot_[CARRIERS];
    std::vector<int> map_a_[4], map_b_[4];
    std::vector<float> buf_;
    double freq_ = 0, clock_error_ = 0;        // 周波数の補正 [周/サンプル]、標本化のずれ(比)
    LayerParams a_, b_;
    std::vector<cf> channel_;
    std::vector<float> weight_;
};
