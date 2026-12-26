#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 tomolab
"""13 セグメントの試験信号(ISDB-T モード 3、ガードインターバル 1/8)を計算で作り、ファイルに書く。電波は出さない。

  python3 tools/gen_test_signal.py -o test.cf32 --ts-b b.ts --ts-a a.ts

階層 A は中央の 1 セグメント、階層 B は残りの 12 セグメント。中身は番号と乱数で、放送の内容は含まない。
受信側のプログラムとは別に、ARIB STD-B31 の送信側の処理を numpy で書いている(番号の表だけは src/tables.h を使う)。
"""
import argparse
import os
import re
import numpy as np

RATES = ["1/2", "2/3", "3/4", "5/6", "7/8"]
PUNCT = [("1", "1"), ("10", "11"), ("101", "110"), ("10101", "11010"), ("1000101", "1111010")]
MODS = {"QPSK": 2, "16QAM": 4, "64QAM": 6}
SYNC = [int(c) for c in "0011010111101110"]
ORDER = [11, 9, 7, 5, 3, 1, 0, 2, 4, 6, 8, 10, 12]         # 左から並ぶセグメントの番号
K = 5616


def table(name):
    src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src", "tables.h"), encoding="utf-8").read()
    return np.array([int(x) for x in re.search(name + r"\[\d+\] = \{(.*?)\}", src, re.S).group(1).split(",") if x.strip()])


TMCC_C, AC_C, PERM = table("TMCC_C"), table("AC_C"), table("PERM")


def packets_per_frame(seg, bits, rate):
    a, b = map(int, RATES[rate].split("/"))
    return 204 * 384 * seg * bits * a // b // 1632


def rs_encode(p):
    """(n, 188) → (n, 204)"""
    exp = np.zeros(512, int)
    x = 1
    for i in range(255):
        exp[i] = x
        x = (x << 1) ^ (0x11d if x & 0x80 else 0)
    exp[255:510] = exp[:255]
    log = np.zeros(256, int)
    log[exp[:255]] = np.arange(255)

    def mul(a, b):
        return np.where((a == 0) | (b == 0), 0, exp[log[a] + log[b]])
    g = np.array([1])
    for i in range(16):
        g = np.append(g, 0) ^ np.append(0, mul(g, exp[i]))
    r = np.zeros((len(p), 16), int)
    for k in range(188):
        fb = p[:, k].astype(int) ^ r[:, 0]
        r = np.concatenate([r[:, 1:], np.zeros((len(p), 1), int)], 1) ^ mul(fb[:, None], g[None, 1:])
    return np.concatenate([p, r.astype(np.uint8)], 1)


def prbs15(n):
    """エネルギー拡散の乱数(x^15 + x^14 + 1)を n バイト"""
    reg = [1, 0, 0, 1, 0, 1, 0, 1, 0, 0, 0, 0, 0, 0, 0]
    out = np.zeros(n * 8, np.uint8)
    for i in range(n * 8):
        b = reg[13] ^ reg[14]
        out[i] = b
        reg = [b] + reg[:14]
    return np.packbits(out)


def delay(x, d):
    return np.concatenate([np.zeros((d,) + x.shape[1:], x.dtype), x[:len(x) - d]]) if d else x


def make_ts(n, pid, seed):
    """番号と乱数の入ったパケット n 個"""
    p = np.random.default_rng(seed).integers(0, 256, (n, 188), dtype=np.uint8)
    i = np.arange(n)
    p[:, 0], p[:, 1], p[:, 2], p[:, 3] = 0x47, pid >> 8, pid & 255, 0x10 | (i & 15)
    for k in range(4):
        p[:, 4 + k] = (i >> (24 - 8 * k)) & 255
    return p


def layer_symbols(ts, frames, seg, bits, rate, il):
    """TS → 時間インターリーブまで済んだ信号点 (シンボル数, 384×seg)"""
    n, nc = packets_per_frame(seg, bits, rate), 384 * seg
    pk = rs_encode(ts)
    pk = np.concatenate([pk[:, 1:], pk[:, :1]], 1)            # 同期バイトの次から数える
    pr = prbs15(n * 204).reshape(n, 204)
    pr[:, 203] = 0
    pk ^= np.tile(pr, (frames, 1))
    s = delay(pk, n - 11).reshape(-1, 12)                     # 送受のバイトインターリーブと合わせて 1 フレーム
    s = np.stack([delay(s[:, b], 17 * b) for b in range(12)], 1).ravel()
    u = np.concatenate([np.zeros(6, np.uint8), np.unpackbits(s)])
    xy = []
    for taps in (0o171, 0o133):
        y = np.zeros(len(u) - 6, np.uint8)
        for d in range(7):
            if (taps >> (6 - d)) & 1:
                y ^= u[6 - d:len(u) - d]
        xy.append(y)
    px, py = PUNCT[rate]
    keep = np.array([[c == "1" for c in pair] for pair in zip(px, py)])
    b = np.stack(xy, 1).reshape(-1, len(px), 2)[:, keep].reshape(-1, bits)
    # ビットインターリーブの遅れは、送受でちょうど 1 フレームにする。実際の放送では、復号後のパケットの区切りが
    # OFDM フレームの先頭と一致していた
    b = delay(b, 204 * nc - 120)
    b = np.stack([delay(b[:, k], 120 // (bits - 1) * k) for k in range(bits)], 1).astype(np.float32)

    def axis(k):                                              # 符号のビットと、振幅のビット(外側が 0)
        amp = {2: 1, 4: 3 - 2 * b[:, min(k + 2, bits - 1)],
               6: np.where(b[:, min(k + 2, bits - 1)] == 0, 7 - 2 * b[:, min(k + 4, bits - 1)],
                           1 + 2 * b[:, min(k + 4, bits - 1)])}[bits]
        return (1 - 2 * b[:, k]) * amp
    z = ((axis(0) + 1j * axis(1)) / np.sqrt({2: 2, 4: 10, 6: 42}[bits])).astype(np.complex64).reshape(-1, nc)
    z = delay(z, {0: 0, 1: 109, 2: 14, 4: 28}[il])
    for c in range(nc):
        z[:, c] = delay(z[:, c], il * ((5 * (c % 384)) % 96))
    return z


def tmcc_parity(info):
    g = sum(1 << e for e in (82, 77, 76, 71, 67, 66, 56, 52, 48, 40, 36, 34, 24, 22, 18, 10, 4, 0))
    r = 0
    for b in list(info) + [0] * 82:
        r = (r << 1) | b
        if r >> 82:
            r ^= g
    return [(r >> (81 - i)) & 1 for i in range(82)]


def tmcc_word(frame, a, b):
    def f(v, n):
        return [(v >> (n - 1 - i)) & 1 for i in range(n)]

    def layer(seg, bits, rate, il):
        return f(bits // 2, 3) + f(rate, 3) + f({0: 0, 1: 1, 2: 2, 4: 3}[il], 3) + f(seg, 4)
    cur = [1] + layer(*a) + layer(*b) + [1] * 13              # 先頭は部分受信あり
    info = ([0, 0] + [1] * 4 + [0] + cur + cur + [1] * 102)[:102]
    w = SYNC if frame % 2 == 0 else [1 - x for x in SYNC]
    return [0] + w + [0] * 3 + info + tmcc_parity(info)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    for n, m, r, i in (("a", "QPSK", "2/3", 4), ("b", "64QAM", "3/4", 2)):
        ap.add_argument(f"--mod-{n}", default=m, choices=list(MODS))
        ap.add_argument(f"--rate-{n}", default=r, choices=RATES)
        ap.add_argument(f"--interleave-{n}", type=int, default=i, choices=[0, 1, 2, 4])
        ap.add_argument(f"--ts-{n}", help=f"階層 {n.upper()} の元の TS も書く")
    ap.add_argument("--frames", type=int, default=6, help="OFDM フレームの数")
    ap.add_argument("--snr", type=float, default=25.0, help="信号と雑音の比(キャリアあたり)[dB]")
    ap.add_argument("--echo", type=float, default=0.3, help="遅れて届く波の強さ(振幅比)")
    ap.add_argument("--echo-us", type=float, default=5.0, help="その遅れ [μs]")
    ap.add_argument("--ppm", type=float, default=-4.0, help="受信機の水晶のずれ [ppm]。周波数とサンプルレートの両方がずれる")
    ap.add_argument("--freq", type=float, default=557.142857e6, help="中心周波数 [Hz](周波数ずれの計算に使う)")
    ap.add_argument("--real", type=int, choices=[12, 20], help="実数 int16、この値 [Msps] で書く(--raw-file 用)。省くと複素 float32、6 Msps")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("-o", "--output", required=True)
    a = ap.parse_args()
    rng = np.random.default_rng(a.seed + 1000)
    prm = [(seg, MODS[m], RATES.index(r), i) for seg, m, r, i in
           ((1, a.mod_a, a.rate_a, a.interleave_a), (12, a.mod_b, a.rate_b, a.interleave_b))]
    z = []
    for (seg, bits, rate, il), pid, path in zip(prm, (0x101, 0x100), (a.ts_a, a.ts_b)):
        ts = make_ts(a.frames * packets_per_frame(seg, bits, rate), pid, a.seed + seg)
        if path:
            ts.tofile(path)
        z.append(layer_symbols(ts, a.frames, seg, bits, rate, il))

    # 周波数インターリーブ: セグメント間 → 回転 → 並べ替え。データの並び (シンボル, 物理位置, 384)
    ns = a.frames * 204
    data = np.empty((ns, 13, 384), np.complex64)
    data[:, ORDER.index(0), PERM] = z[0]
    for s in range(1, 13):
        data[:, ORDER.index(s), PERM] = np.roll(z[1][:, s - 1::12], -s, axis=1)
    data = data.reshape(ns, 13 * 384)

    w = np.ones(K, int)                                       # パイロットの乱数(x^11 + x^9 + 1)
    for k in range(11, K):
        w[k] = w[k - 9] ^ w[k - 11]
    pilot = 4 / 3 * (1 - 2 * w)
    dbpsk = 1 - 2 * (np.cumsum([tmcc_word(f, *prm) for f in range(a.frames)], 1) % 2)
    ac = 1 - 2 * (np.cumsum(rng.integers(0, 2, (a.frames, 204, len(AC_C))), 1) % 2)
    ctl = np.zeros(K, bool)
    ctl[TMCC_C] = ctl[AC_C] = True

    # OFDM。水晶のずれは、シンボルの位置を端数まで計算して入れる。前後に雑音だけの区間を付ける
    N = {12: 12096, 20: 20160}.get(a.real, 6048)
    G, S, lead = N // 8, N + N // 8, 12345
    fs, center = (a.real * 1e6, -N // 4) if a.real else (6e6, 0)
    kk = np.arange(K) - K // 2
    H = 1 + a.echo * np.exp(2j - 2j * np.pi * (kk * 250e3 / 252) * a.echo_us * 1e-6)
    x = np.zeros(lead + int(ns * S * (1 + abs(a.ppm) * 1e-6)) + 12 * S, np.complex64)
    for l in range(ns):
        c = np.empty(K, complex)
        sp = np.arange(3 * (l % 4), K, 12)
        is_data = ~ctl
        is_data[sp] = False
        c[is_data] = data[l]
        c[sp] = pilot[sp]
        c[TMCC_C] = pilot[TMCC_C] * dbpsk[l // 204, l % 204]
        c[AC_C] = pilot[AC_C] * ac[l // 204, l % 204]
        pos = lead + l * S * (1 + a.ppm * 1e-6)
        p = int(round(pos))
        X = np.zeros(N, complex)
        # 中央の周波数(実数では −fs/4)の位相は、シンボルをまたいで続く
        X[(center + kk) % N] = c * H * np.exp(2j * np.pi * (kk * (p - pos) / N + (center / N * p) % 1))
        t = np.fft.ifft(X) * np.sqrt(N)
        x[p:p + S + 1] = np.concatenate([t[-G:], t, t[:1]])
    n = np.arange(len(x))
    x *= np.exp(2j * np.pi * ((-a.ppm * 1e-6 * a.freq / fs * n) % 1)).astype(np.complex64)
    noise = np.sqrt((1 + a.echo ** 2) / 10 ** (a.snr / 10) / 2)
    x += (noise * (rng.standard_normal(len(x)) + 1j * rng.standard_normal(len(x)))).astype(np.complex64)
    if a.real:
        # 複素の信号の実部を取ると、±fs/4 に像が 1 つずつできる
        np.clip(np.rint(x.real / np.sqrt(np.mean(np.abs(x) ** 2)) * 400), -2048, 2047).astype("<i2").tofile(a.output)
    else:
        (x / np.sqrt(np.mean(np.abs(x) ** 2)) * 0.2).astype(np.complex64).tofile(a.output)


if __name__ == "__main__":
    main()
