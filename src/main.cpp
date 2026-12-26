// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 tomolab
// 地上デジタル放送(ISDB-T)13 セグメントの復調の実験プログラム。研究用。動作は保証しない。
//   受信機またはファイル → OFDM 復調・軟判定(このスレッド)→ 誤り訂正(別のスレッド)→ TS
// 出力は放送されたままの TS で、暗号化を解除する機能はない。
#include <chrono>
#include <csignal>
#include <cstdlib>
#include <cstring>
#include <memory>
#include <string>
#include <thread>
#include <sys/resource.h>
#include <sys/syscall.h>
#include <time.h>
#include <unistd.h>
#include "ofdm.hpp"

std::atomic<bool> g_stop{false};

static double cpu_seconds(clockid_t c) {
    timespec t;
    clock_gettime(c, &t);
    return t.tv_sec + t.tv_nsec * 1e-9;
}
// 計算するスレッドだけ優先度を下げる。USB の受け取りまで下げると取りこぼしやすくなる
static void lower_priority(int nice) { setpriority(PRIO_PROCESS, syscall(SYS_gettid), nice); }

static const char *USAGE =
    "使い方: fullseg_rx --ch N -o 出力.ts [オプション]\n"
    "  --ch N              UHF チャンネル(13〜62)。または --freq Hz\n"
    "  --iq-file F         複素 float32、6 Msps のファイルを読む\n"
    "  --raw-file F        実数 int16 のファイルを読む(レートは --rate)\n"
    "  --rate N            実数のサンプルレート 12 または 20 [Msps](既定 12)\n"
    "  --serial X          Airspy のシリアル番号(16 進)。環境変数 ISDBT_SERIAL でもよい\n"
    "  --lna/--mix/--vga N Airspy のゲイン(既定 10 / 10 / 8)\n"
    "  --seconds S         処理する秒数。省くと Ctrl-C かファイルの終わりまで\n"
    "  --layer-a F         階層 A(部分受信の 1 セグメント)も別のファイルに書く\n"
    "  --nice N            計算するスレッドの優先度(既定 10、0〜19)\n";

int main(int argc, char **argv) try {
    std::string out, out_a, iq, raw, serial = getenv("ISDBT_SERIAL") ? getenv("ISDBT_SERIAL") : "";
    int ch = 0, lna = 10, mix = 10, vga = 8, nice = 10;
    double seconds = 0, freq = 0, rate = 12;
    for (int i = 1; i < argc; i++) {
        std::string a = argv[i];
        if (a == "-h" || a == "--help") {
            fputs(USAGE, stdout);
            return 0;
        }
        if (i + 1 >= argc) throw std::runtime_error(a + " の値がありません");
        std::string v = argv[++i];
        if (a == "--ch") ch = std::stoi(v);
        else if (a == "--freq") freq = std::stod(v);
        else if (a == "--iq-file") iq = v;
        else if (a == "--raw-file") raw = v;
        else if (a == "--rate") rate = std::stod(v);
        else if (a == "--serial") serial = v;
        else if (a == "--lna") lna = std::stoi(v);
        else if (a == "--mix") mix = std::stoi(v);
        else if (a == "--vga") vga = std::stoi(v);
        else if (a == "--seconds") seconds = std::stod(v);
        else if (a == "--layer-a") out_a = v;
        else if (a == "--nice") nice = std::stoi(v);
        else if (a == "-o") out = v;
        else throw std::runtime_error("知らないオプション: " + a);
    }
    if (ch >= 13 && ch <= 62) freq = 473.142857e6 + (ch - 13) * 6e6;
    if (freq <= 0 || out.empty()) {
        fputs(USAGE, stderr);
        return 2;
    }
    if (rate != 12 && rate != 20) throw std::runtime_error("--rate は 12 か 20 です");
    const bool real = iq.empty();
    rate = real ? rate * 1e6 : 6e6;
    signal(SIGINT, [](int) { g_stop = true; });
    signal(SIGTERM, [](int) { g_stop = true; });

    auto open = [](const std::string &p) {
        FILE *f = fopen(p.c_str(), "wb");
        if (!f) throw std::runtime_error(p + " に書けません");
        return f;
    };
    FILE *file_b = open(out), *file_a = out_a.empty() ? nullptr : open(out_a);

    Queue<Symbol> queue(400);
    // FFT の準備に時間がかかるので、受信を始める前に作る(あとにすると、その間のサンプルがあふれる)
    Receiver rx(real, rate, freq, file_a != nullptr, [&](Symbol &&s) { queue.push(std::move(s)); });

    std::unique_ptr<Input> in;
    if (!iq.empty() || !raw.empty()) {
        in.reset(new FileInput(real ? raw : iq, real, real ? rate : 2 * rate, seconds));
    } else {
#ifdef WITH_AIRSPY
        if (serial.empty()) throw std::runtime_error("--serial で Airspy のシリアル番号を指定してください");
        in.reset(new AirspyInput(std::stoull(serial, nullptr, 16), freq, rate, lna, mix, vga, seconds));
#else
        (void)lna, (void)mix, (void)vga;
        throw std::runtime_error("Airspy に対応せずにビルドされています。--iq-file か --raw-file を使ってください");
#endif
    }
    struct { long ok = 0, corrected = 0, bad = 0; } total_a, total_b;
    double fec_cpu = 0;
    std::thread fec([&] {
        lower_priority(nice);
        std::unique_ptr<Layer> a, b;
        auto finish = [](std::unique_ptr<Layer> &l, auto &t) {
            if (l) t.ok += l->ok, t.corrected += l->corrected, t.bad += l->bad;
            l.reset();
        };
        Symbol s;
        while (queue.pop(s)) {
            if (s.is_config) {                                     // 同期を取り直したときも、ここから新しく始める
                finish(a, total_a);
                finish(b, total_b);
                b.reset(new Layer(s.b, file_b));
                if (file_a) a.reset(new Layer(s.a, file_a));
            } else {
                b->symbol(s.soft_b.data());
                if (a) a->symbol(s.soft_a.data());
            }
        }
        finish(a, total_a);
        finish(b, total_b);
        fec_cpu = cpu_seconds(CLOCK_THREAD_CPUTIME_ID);
    });

    lower_priority(nice);
    auto t0 = std::chrono::steady_clock::now();
    std::string error;
    double cpu0 = cpu_seconds(CLOCK_THREAD_CPUTIME_ID);
    try {
        rx.run(*in);
    } catch (const std::exception &e) {
        error = e.what();
    }
    double ofdm_cpu = cpu_seconds(CLOCK_THREAD_CPUTIME_ID) - cpu0;
    in.reset();                                                    // 受信機を止めて、取りこぼしの数を表示する
    queue.close();
    fec.join();
    fclose(file_b);
    if (file_a) fclose(file_a);
    double wall = std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count();
    fprintf(stderr, "%.1f 秒ぶんを %.1f 秒で処理。CPU: 復調 %.1f 秒、誤り訂正 %.1f 秒、全体 %.1f 秒\n", rx.symbols * 1.134e-3, wall,
            ofdm_cpu, fec_cpu, cpu_seconds(CLOCK_PROCESS_CPUTIME_ID));
    fprintf(stderr, "フレーム %ld、同期の取り直し %ld、SN 比 %.1f dB\n", rx.frames, rx.reacquired, rx.snr);
    fprintf(stderr, "階層 B: 正常 %ld(うち訂正 %ld)、訂正できず %ld\n", total_b.ok, total_b.corrected, total_b.bad);
    if (!out_a.empty())
        fprintf(stderr, "階層 A: 正常 %ld(うち訂正 %ld)、訂正できず %ld\n", total_a.ok, total_a.corrected, total_a.bad);
    if (!error.empty()) throw std::runtime_error(error);
    if (rx.frames == 0)
        throw std::runtime_error(raw.empty() ? "放送の信号に同期できませんでした"
                                             : "放送の信号に同期できませんでした。--rate が、記録したときのサンプルレートと合っているか確かめてください");
    return total_b.ok ? 0 : 1;
} catch (const std::invalid_argument &) {
    fprintf(stderr, "エラー: オプションの値が数として読めません\n");
    return 1;
} catch (const std::exception &e) {
    fprintf(stderr, "エラー: %s\n", e.what());
    return 1;
}
