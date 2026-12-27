// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 tomolab
// サンプルの入力。ファイル(複素 float32 の 6 Msps、実数 int16 の 12 または 20 Msps)と Airspy。
// どちらも、呼ばれるたびに float の列の後ろへ足す(実数は 1 個、複素は 2 個で 1 サンプル)。
#pragma once
#include <algorithm>
#include <atomic>
#include <cstdint>
#include <cstdio>
#include <stdexcept>
#include <string>
#include <vector>
#include "queue.hpp"
#ifdef WITH_AIRSPY
#include <libairspy/airspy.h>
#endif

extern std::atomic<bool> g_stop;       // Ctrl-C で true になる

struct Input {
    virtual bool more(std::vector<float> &buf) = 0;     // 終わりなら false
    virtual ~Input() {}
};

class FileInput : public Input {
public:
    // per_second: 1 秒ぶんの値の数(複素は 1 サンプルで 2 個)
    FileInput(const std::string &path, bool real, double per_second, double seconds)
        : f_(fopen(path.c_str(), "rb")), real_(real) {
        if (!f_) throw std::runtime_error(path + " を開けません");
        left_ = seconds > 0 ? (long)(seconds * per_second) : 1L << 60;
    }
    ~FileInput() override { fclose(f_); }
    bool more(std::vector<float> &buf) override {
        size_t n = std::min(left_, 65536L), o = buf.size(), got;
        if (g_stop || n == 0) return false;
        buf.resize(o + n);
        if (real_) {
            tmp_.resize(n);
            got = fread(tmp_.data(), 2, n, f_);
            for (size_t i = 0; i < got; i++) buf[o + i] = tmp_[i] / 2048.f;
        } else {
            got = fread(&buf[o], 4, n, f_);
        }
        buf.resize(o + got);
        left_ -= got;
        return got > 0;
    }

private:
    FILE *f_;
    bool real_;
    long left_;
    std::vector<int16_t> tmp_;
};

#ifdef WITH_AIRSPY
// Airspy から変換前の実数サンプルを受け取る。ライブラリの IQ 変換(フィルター)は使わない。
// シリアル番号で開く。「最初に見つかった 1 台」は開かない。
class AirspyInput : public Input {
public:
    static constexpr double WAIT = 0.5, TIMEOUT = 5;    // データを待つ区切りと、あきらめるまでの時間 [秒]

    // rate: 実数でのサンプルレート。12e6、または Airspy Mini の一覧に出ない設定の 20e6(帯域が広い)
    AirspyInput(uint64_t serial, double freq, double rate, int lna, int mix, int vga, double seconds) {
        check(airspy_open_sn(&dev_, serial), "open");
        check(airspy_set_sample_type(dev_, AIRSPY_SAMPLE_INT16_REAL), "sample_type");
        // 一覧にあるレートは複素での値で、一覧にないレートは実数での値で指定する決まりになっている
        check(airspy_set_samplerate(dev_, rate == 12e6 ? 6000000 : (uint32_t)rate), "samplerate");
        airspy_set_packing(dev_, 1);                                       // USB の転送量を減らす
        check(airspy_set_freq(dev_, (uint32_t)(freq + 0.5)), "freq");
        check(airspy_set_lna_agc(dev_, 0), "lna_agc");
        check(airspy_set_mixer_agc(dev_, 0), "mixer_agc");
        check(airspy_set_lna_gain(dev_, lna), "lna");
        check(airspy_set_mixer_gain(dev_, mix), "mix");
        check(airspy_set_vga_gain(dev_, vga), "vga");
        skip_ = (size_t)(rate / 2);                                                 // 始めの 0.5 秒は安定しないので捨てる
        left_ = seconds > 0 ? (long)(seconds * rate) : 1L << 60;
        check(airspy_start_rx(dev_, callback, this), "start_rx");
    }
    ~AirspyInput() override {
        airspy_stop_rx(dev_);
        airspy_close(dev_);
        fprintf(stderr, "airspy: 取りこぼし %llu、受け取り側で捨てた %llu サンプル\n",
                (unsigned long long)dropped_, (unsigned long long)discarded_);
    }
    bool more(std::vector<float> &buf) override {
        std::vector<int16_t> t;
        // 受信機が抜けると、何の知らせもなくデータが来なくなる。短く区切って待ち、Ctrl-C と途絶を確かめる
        for (double waited = 0;; waited += WAIT) {
            if (g_stop || left_ <= 0) return false;
            if (q_.pop_for(t, WAIT)) break;
            if (airspy_is_streaming(dev_) != AIRSPY_TRUE || waited + WAIT >= TIMEOUT)
                throw std::runtime_error("Airspy からデータが来なくなりました(抜けていないか確かめてください)");
        }
        size_t i = std::min<size_t>(skip_, t.size()), n = t.size() - i, o = buf.size();
        skip_ -= i;
        buf.resize(o + n);
        for (size_t k = 0; k < n; k++) buf[o + k] = t[i + k] / 2048.f;
        left_ -= n;
        return true;
    }

private:
    static int callback(airspy_transfer *t) {
        auto *self = (AirspyInput *)t->ctx;
        auto *p = (const int16_t *)t->samples;
        self->dropped_ += t->dropped_samples;
        if (!self->q_.try_push(std::vector<int16_t>(p, p + t->sample_count))) self->discarded_ += t->sample_count;
        return 0;
    }
    void check(int r, const char *what) {
        if (r == AIRSPY_SUCCESS) return;
        if (dev_) airspy_close(dev_);
        throw std::runtime_error(std::string("airspy ") + what + " 失敗: " + airspy_error_name((airspy_error)r));
    }
    airspy_device *dev_ = nullptr;
    Queue<std::vector<int16_t>> q_{400};
    std::atomic<uint64_t> dropped_{0}, discarded_{0};
    size_t skip_;
    long left_;
};
#endif
