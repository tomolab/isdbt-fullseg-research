#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 tomolab
"""docs/DEMODULATION.md の図(docs/fig_*.svg と docs/fig_*.en.svg)を作る。

  python3 tools/gen_figs.py
"""
import os
from html import escape

FONT = "'Hiragino Sans','Noto Sans CJK JP','Noto Sans JP','Yu Gothic',Meiryo,'Segoe UI',Helvetica,Arial,sans-serif"
INK, SUB, BLUE, ORANGE, GREEN, RED, GRAY = "#1f2328", "#57606a", "#1f6feb", "#b35900", "#1a7f37", "#cf222e", "#d0d7de"
ORDER = [11, 9, 7, 5, 3, 1, 0, 2, 4, 6, 8, 10, 12]            # 左から並ぶセグメントの番号
DOCS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "docs")


class Fig:
    def __init__(self, w, h, title):
        self.w, self.h, self.title, self.o = w, h, title, []

    def text(self, x, y, s, size=14, col=INK, anchor="start", bold=False):
        self.o.append(f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" fill="{col}" text-anchor="{anchor}"'
                      + (' font-weight="700"' if bold else "") + f'>{escape(s)}</text>')

    def rect(self, x, y, w, h, fill="#fff", stroke="none", op=1, rx=0, sw=1.5):
        self.o.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" rx="{rx}" fill="{fill}" '
                      f'fill-opacity="{op}" stroke="{stroke}" stroke-width="{sw}"/>')

    def line(self, x1, y1, x2, y2, col=SUB, w=1.5, dash=""):
        self.o.append(f'<path d="M{x1:.1f} {y1:.1f}L{x2:.1f} {y2:.1f}" stroke="{col}" stroke-width="{w}" fill="none"'
                      + (f' stroke-dasharray="{dash}"' if dash else "") + "/>")

    def arrow(self, x1, y1, x2, y2, col=SUB, w=1.8):
        d = ((x2 - x1) ** 2 + (y2 - y1) ** 2) ** 0.5
        ux, uy = (x2 - x1) / d, (y2 - y1) / d
        self.line(x1, y1, x2, y2, col, w)
        a = (x2 - 8 * ux - 4.5 * uy, y2 - 8 * uy + 4.5 * ux)
        b = (x2 - 8 * ux + 4.5 * uy, y2 - 8 * uy - 4.5 * ux)
        self.o.append(f'<path d="M{a[0]:.1f} {a[1]:.1f}L{x2:.1f} {y2:.1f}L{b[0]:.1f} {b[1]:.1f}" stroke="{col}" '
                      f'stroke-width="{w}" fill="none"/>')

    def dot(self, x, y, r, col, op=1, stroke="none"):
        self.o.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r}" fill="{col}" fill-opacity="{op}" stroke="{stroke}"/>')

    def save(self, name):
        with open(os.path.join(DOCS, name), "w", encoding="utf-8") as f:
            f.write(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {self.w} {self.h}" width="{self.w}" '
                    f'height="{self.h}" role="img" font-family="{FONT}">\n<title>{escape(self.title)}</title>\n'
                    f'<rect width="{self.w}" height="{self.h}" rx="10" fill="#f6f8fa"/>\n' + "\n".join(self.o) + "\n</svg>\n")


def flow(en):
    T = [("RS 符号を付ける", "RS 復号", "Add RS code", "RS decoding", "12"),
         ("エネルギー拡散", "エネルギー逆拡散", "Energy dispersal", "Undo energy dispersal", "11"),
         ("バイトインターリーブ", "バイトデインターリーブ", "Byte interleaving", "Byte deinterleaving", "10"),
         ("畳み込み符号化", "ビタビ復号", "Convolutional coding", "Viterbi decoding", "8, 9"),
         ("ビットを信号点に割り当て", "軟判定", "Map bits to points", "Soft decision", "6"),
         ("時間・周波数の並べ替え", "並べ替えを戻す", "Time / freq. interleaving", "Undo interleaving", "7"),
         ("パイロット・TMCC を加える", "伝送路の推定・TMCC の読み取り", "Add pilots and TMCC", "Channel estimate, read TMCC", "4, 5"),
         ("逆 FFT、ガードを付ける", "同期、ガードを外して FFT", "Inverse FFT, add guard", "Sync, remove guard, FFT", "1, 2, 3")]
    f = Fig(880, 640, "Transmitter and receiver mirror each other" if en else "送信側の処理と、それを逆の順に戻す受信側の処理")
    f.text(210, 38, "Transmitter (broadcaster)" if en else "送信側(放送局)", 17, BLUE, "middle", True)
    f.text(670, 38, "Receiver (this program)" if en else "受信側(このプログラム)", 17, GREEN, "middle", True)
    f.text(210, 64, "TS packets" if en else "TS のパケット", 14, SUB, "middle")
    f.text(670, 64, "TS packets" if en else "TS のパケット", 14, SUB, "middle")
    for i, t in enumerate(T):
        y = 90 + i * 58
        f.rect(70, y, 280, 38, BLUE, op=0.1, rx=5)
        f.rect(530, y, 280, 38, GREEN, op=0.1, rx=5)
        f.text(210, y + 24, t[2] if en else t[0], 14, INK, "middle")
        f.text(670, y + 24, t[3] if en else t[1], 14, INK, "middle")
        f.line(358, y + 19, 522, y + 19, GRAY, 1.5, "4 4")
        f.rect(395, y + 7, 90, 24, "#f6f8fa")
        f.text(440, y + 24, ("step " if en else "手順 ") + t[4].replace(", ", "・" if not en else ", "), 13, SUB, "middle")
        f.arrow(210, y - 18, 210, y - 3, BLUE)
        f.arrow(670, y - 3, 670, y - 18, GREEN)
    y = 90 + 8 * 58
    f.arrow(210, y - 18, 210, y + 20, BLUE)
    f.arrow(670, y + 20, 670, y - 18, GREEN)
    f.rect(70, y + 24, 740, 40, ORANGE, op=0.12, rx=5)
    f.text(440, y + 49, "Radio channel: noise, echoes, frequency offset" if en
           else "電波の通り道: 雑音、反射波、周波数のずれ", 14, INK, "middle")
    return f


def guard(en):
    f = Fig(880, 330, "Guard interval correlation" if en else "ガードインターバルの相関で、シンボルの境目を見つける")
    x0, G, N = 40, 60, 330
    for s in range(2):
        x = x0 + s * (G + N)
        f.rect(x, 50, G, 46, ORANGE, "#fff", 0.35)
        f.rect(x + G, 50, N, 46, BLUE, "#fff", 0.12)
        f.rect(x + G + N - G, 50, G, 46, ORANGE, "#fff", 0.35)
        f.text(x + G / 2, 78, "guard" if en else "ガード", 13, INK, "middle")
        f.text(x + G + (N - G) / 2, 78, "useful symbol" if en else "有効シンボル", 13, INK, "middle")
        f.o.append(f'<path d="M{x+G+N-G/2} 46C{x+G+N-G/2} 12 {x+G/2} 12 {x+G/2} 42" stroke="{ORANGE}" stroke-width="1.8" fill="none"/>')
        f.o.append(f'<path d="M{x+G/2-4.5} 34L{x+G/2} 42L{x+G/2+4.5} 34" stroke="{ORANGE}" stroke-width="1.8" fill="none"/>')
        f.text(x + G + N / 2 - G / 2, 38, "copy" if en else "同じ波形の写し", 13, ORANGE, "middle")
    f.text(40, 142, "|P(n)|: how well a stretch of length G matches the stretch N samples later" if en
           else "|P(n)|: 長さ G の区間と、N サンプル後の区間がどれだけ似ているか", 14)
    base = 270
    f.line(x0, base, x0 + 2 * (G + N) + 20, base, SUB)
    pts = []
    for i in range(0, 2 * (G + N) + 1, 2):
        d = min(abs(i - c) for c in (0, G + N, 2 * (G + N)))
        pts.append((x0 + i, base - max(0, 1 - d / G) * 100 - 3 - 2 * ((i * 7919) % 13) / 13))
    f.o.append(f'<path d="M' + "L".join(f"{x:.1f} {y:.1f}" for x, y in pts) + f'" stroke="{BLUE}" stroke-width="2" fill="none"/>')
    for c in (0, G + N):
        f.line(x0 + c, 156, x0 + c, base, RED, 1.3, "5 4")
        f.text(x0 + c + 8, base + 22, "start of a symbol" if en else "シンボルの先頭", 13, RED)
    for i, t in enumerate(("The phase of P at the peak", "gives the frequency offset") if en
                          else ("山の頂上での P の位相から、", "周波数のずれが分かる")):
        f.text(x0 + G + N + 80, 190 + 20 * i, t, 13, SUB)
    f.text(40, 315, "N = 12096 samples, G = 1512 samples at 12 Msps (the guard is drawn wider than it is)" if en
           else "12 Msps では N = 12096 サンプル、G = 1512 サンプル(図ではガードを実際より長く描いています)", 12, SUB)
    return f


def pilots(en):
    f = Fig(880, 360, "Scattered pilot positions" if en else "SP(分散パイロット)の位置")
    x0, y0, dx, dy = 130, 70, 19.5, 26
    f.text(x0, 32, "Carrier number k →" if en else "キャリア番号 k →", 14)
    f.text(24, 54, "Symbol l ↓" if en else "シンボル l ↓", 14)
    for k in range(0, 37, 3):
        f.text(x0 + k * dx, 54, str(k), 12, SUB, "middle")
    for l in range(8):
        f.text(100, y0 + l * dy + 5, str(l), 12, SUB, "middle")
        for k in range(37):
            sp = k % 12 == 3 * (l % 4)
            f.dot(x0 + k * dx, y0 + l * dy, 7 if sp else 4, ORANGE if sp else "#8c959f", 1 if sp else 0.35)
    y = y0 + 8 * dy + 22
    f.text(24, y + 5, "4 symbols" if en else "4 シンボルで", 13)
    for k in range(37):
        on = k % 3 == 0
        f.dot(x0 + k * dx, y, 7 if on else 4, GREEN if on else "#fff", 1, "none" if on else "#8c959f")
    f.dot(134, 330, 7, ORANGE)
    f.text(148, 335, "SP: known value" if en else "SP(値が決まっている)", 13)
    f.dot(320, 330, 4, "#8c959f", 0.5)
    f.text(332, 335, "data etc." if en else "データなど", 13)
    f.dot(430, 330, 7, GREEN)
    f.text(444, 335, "every third carrier is known; the rest are interpolated" if en
           else "3 本おきに特性が分かる。間は補間で埋める", 13)
    return f


def soft(en):
    f = Fig(880, 400, "Soft decision for 64QAM" if en else "64QAM の軟判定")
    x0, sc = 440, 48
    f.text(40, 32, "Values of the three bits carried by the horizontal axis (u is the scaled position)" if en
           else "横軸が運ぶ 3 つのビットの値(u は目盛りをそろえた横の位置)", 15, INK, "start", True)
    rows = (("b0", lambda u: u, "sign" if en else "左右どちらか"),
            ("b2", lambda u: abs(u) - 4, "inner / outer" if en else "内側か外側か"),
            ("b4", lambda u: abs(abs(u) - 4) - 2, "within the pair" if en else "その中のどちらか"))
    for r, (name, fn, note) in enumerate(rows):
        y = 100 + r * 88
        f.text(40, y - 2, name, 16, INK, "start", True)
        f.text(40, y + 18, note, 12, SUB)
        f.line(92, y, x0 + 8.4 * sc, y, GRAY)
        pts = []
        for i in range(-80, 81):
            u = i / 10
            pts.append((x0 + 20 + u * sc * 0.95, y - max(-1, min(1, fn(u) / 3)) * 30))
        f.o.append('<path d="M' + "L".join(f"{a:.1f} {b:.1f}" for a, b in pts) + f'" stroke="{BLUE}" stroke-width="2.2" fill="none"/>')
        for u in range(-7, 8, 2):
            v = fn(u) > 0
            f.dot(x0 + 20 + u * sc * 0.95, y - max(-1, min(1, fn(u) / 3)) * 30, 5, BLUE if v else ORANGE)
    for u in range(-7, 8, 2):
        f.text(x0 + 20 + u * sc * 0.95, 330, f"{u:+d}", 13, INK, "middle")
    f.text(x0 + 20, 352, "u: the 8 signal positions" if en else "u: 信号点の 8 つの位置", 13, SUB, "middle")
    f.dot(60, 380, 5, BLUE)
    f.text(72, 385, "above the line: 0" if en else "線より上: 0", 13)
    f.dot(210, 380, 5, ORANGE)
    f.text(222, 385, "below: 1" if en else "下: 1", 13)
    f.text(330, 385, "distance from the line = certainty (scaled by the strength of the carrier)" if en
           else "線からの離れ具合 = 確からしさ(キャリアの強さを掛けて使う)", 13)
    return f


def segments(en):
    f = Fig(880, 330, "Segments and layers" if en else "セグメントの並びと階層")
    x0, w = 50, 60
    f.text(x0, 34, "Segments in order of frequency (each 432 carriers, about 429 kHz)" if en
           else "周波数の順に並べたセグメント(1 つ 432 本、約 429 kHz)", 15, INK, "start", True)
    for i, s in enumerate(ORDER):
        c = ORANGE if s == 0 else BLUE
        f.rect(x0 + i * w, 54, w - 3, 52, c, op=0.45 if s == 0 else 0.15, rx=3)
        f.text(x0 + i * w + w / 2 - 1, 86, str(s), 16, INK, "middle", True)
    f.text(x0 + 6 * w + w / 2, 126, "layer A: 1seg" if en else "階層 A: ワンセグ", 13, ORANGE, "middle", True)
    f.text(x0, 126, "layer B: the other 12 segments" if en else "階層 B: 残りの 12 セグメント", 13, BLUE, "start", True)
    f.text(x0, 176, "Layer B data is dealt out to segments 1 to 12 in turn (inter-segment interleaving)" if en
           else "階層 B のデータは、セグメント 1〜12 に 1 つずつ順に配られる(セグメント間インターリーブ)", 15, INK, "start", True)
    for i in range(12):
        x = 120 + i * 58
        f.rect(x, 196, 50, 26, BLUE, op=0.15, rx=3)
        f.text(x + 25, 214, str(i), 13, INK, "middle")
        f.arrow(x + 25, 224, x + 25, 250, SUB, 1.3)
        f.text(x + 25, 268, ("seg %d" if en else "seg %d") % (i + 1), 12, SUB, "middle")
    f.text(50, 214, "data" if en else "データ", 13)
    f.text(50, 306, "Data 12 goes to segment 1 again. Damage to part of the band is thereby spread over the whole data." if en
           else "12 番のデータは、またセグメント 1 へ。帯域の一部が傷んでも、影響はデータ全体に薄く散らばる", 13, SUB)
    return f


def sampling(en):
    f = Fig(880, 300, "Real samples to carriers without resampling" if en else "実数サンプルから、レート変換なしでキャリアを取り出す")
    x0, W, base = 70, 740, 150

    def pos(mhz):
        return x0 + (mhz + 6) / 12 * W
    f.text(40, 32, "Spectrum of the real 12 Msps samples: the channel appears twice" if en
           else "実数 12 Msps のサンプルの周波数成分: 同じ信号が左右に 2 つ現れる", 15, INK, "start", True)
    f.line(x0, base, x0 + W, base, SUB)
    for m in range(-6, 7, 3):
        f.line(pos(m), base, pos(m), base + 6, SUB)
        f.text(pos(m), base + 22, f"{m:+d}" if m else "0", 12, SUB, "middle")
    f.text(x0 + W + 8, base + 5, "MHz", 12, SUB)
    for c, col, t in ((-3, GREEN, "used" if en else "使うほう"), (3, "#8c959f", "mirror image" if en else "鏡像")):
        f.rect(pos(c - 2.786), 70, 5.572 / 12 * W, base - 70, col, op=0.28)
        f.text(pos(c), 112, t, 14, INK, "middle")
    f.text(40, 212, "Useful symbol 1.008 ms × 12 MHz = 12096 samples exactly, so FFT bins fall on the carriers" if en
           else "有効シンボル長 1.008 ミリ秒 × 12 MHz = ちょうど 12096 サンプル。FFT の目盛りがキャリアの位置と重なる", 14)
    f.text(40, 240, "Carrier spacing = 12 MHz ÷ 12096 ≈ 992 Hz.  5616 of the 12096 bins are the carriers; the rest are ignored" if en
           else "キャリアの間隔 = 12 MHz ÷ 12096 ≈ 992 Hz。12096 個のうち 5616 個がキャリアで、残りは見ない", 14)
    f.text(40, 268, "No resampling and no filter are needed: the FFT itself separates the mirror image" if en
           else "レート変換もフィルターもいらない。鏡像とは FFT の中で分かれる", 14)
    return f


def interleave(en):
    f = Fig(880, 390, "Time deinterleaving spreads a burst of errors" if en else "時間デインターリーブで、まとまった乱れが散らばる")
    W, H, SPAN, n = 340, 250, 300, 64
    for p in range(2):
        x0, y0 = 60 + p * 430, 70
        f.text(x0 + W / 2, 36, (("Received: a short burst" if p == 0 else "After deinterleaving: spread out") if en
                                else ("受信したまま: 短いあいだに集中した乱れ" if p == 0 else "並べ替えを戻したあと: 散らばる")), 15,
               RED if p == 0 else GREEN, "middle", True)
        f.rect(x0, y0, W, H, "#fff", GRAY)
        for i in range(n):
            c = i * 6 + 1                                  # 384 本のうち 64 本を描く
            d = 2 * (95 - (5 * c) % 96) if p else 0
            f.rect(x0 + (40 + d) * W / SPAN, y0 + i * H / n + 0.4, 20 * W / SPAN, H / n - 0.8, RED, op=0.75)
        f.text(x0 + W / 2, y0 + H + 24, "time (symbols) →" if en else "時間(シンボル)→", 13, SUB, "middle")
        f.o.append(f'<text transform="translate({x0-14} {y0+H/2}) rotate(-90)" font-size="13" fill="{SUB}" text-anchor="middle">'
                   + ("carrier" if en else "キャリア") + "</text>")
    f.arrow(410, 195, 450, 195, SUB, 2.2)
    f.text(440, 376, "A 20-symbol burst (about 23 ms), I = 2. One in six of the 384 carriers of a segment is drawn" if en
           else "20 シンボル(約 23 ミリ秒)の乱れ、I = 2 の例。1 セグメント 384 本のうち 6 本に 1 本を描いています", 13, SUB, "middle")
    return f


def window(en):
    f = Fig(880, 270, "Overlapping Viterbi windows" if en else "ビタビ復号の窓の重ね方")
    K, O, x0 = 200, 34, 90
    f.text(40, 34, "The stream is decoded in overlapping windows; only the middle of each is used" if en
           else "長い信号を、前後に重ねた窓に切って復号し、まん中だけを使う", 15, INK, "start", True)
    for i in range(3):
        x, y = x0 + i * K, 60 + i * 44
        f.rect(x - O, y, O, 30, RED, "#fff", 0.25)
        f.rect(x, y, K, 30, GREEN, "#fff", 0.3)
        f.rect(x + K, y, O, 30, RED, "#fff", 0.25)
        f.text(x + K / 2, y + 20, ("window %d" if en else "窓 %d") % (i + 1), 13, INK, "middle")
        for e in (x, x + K):
            f.line(e, y + 30, e, 200, GRAY, 1.2, "4 4")
    f.rect(x0, 200, 3 * K, 24, GREEN, "#fff", 0.55)
    f.text(x0 + 1.5 * K, 217, "decoded bits, joined" if en else "つなぎ合わせた復号結果", 13, INK, "middle")
    f.rect(90, 240, 14, 14, GREEN, op=0.3)
    f.text(110, 252, "used: 8160 bits" if en else "使う部分 8160 ビット", 13)
    f.rect(290, 240, 14, 14, RED, op=0.25)
    f.text(310, 252, "discarded: 160 bits on each side (not enough context, more errors)" if en
           else "捨てる部分 前後 160 ビットずつ(前後の情報が足りず、誤りやすい)", 13)
    return f


# Airspy Mini での実測(48 キャリアごとの平均 [dB])。27 ch、2026-12-26。LEVEL は中央値を 0 dB とした強さ
LEVEL_6M = [-19, -16, -13, -11, -9, -8, -7, -5, -3, -2, -1, 0, 0, 1, 1, 1, 1, 0, 0, 0, 0, -2, -2, -2, -2, -2, 0,
            0, 0, 0, 0, 0, -1, -2, -3, -1, 0, 1, 1, 1, 0, 0, 1, 3, 4, 4, 4, 4, 4, 4, 3, 3, 4, 4, 4, 5, 4, 2, 0,
            -1, -2, -2, -2, 0, 0, 1, 2, 2, 3, 4, 4, 4, 3, 3, 2, 2, 2, 2, 2, 1, 0, -3, -4, -5, -5, -3, -1, -1, 0,
            1, 2, 2, 1, 1, 0, 1, 0, 0, -1, -2, -2, -2, -3, -4, -3, -2, -2, -1, 1, 1, -1, -6, -10, -17, -25, -36,
            -40]
SNR_6M = [20, 22, 24, 26, 28, 29, 29, 31, 33, 33, 33, 34, 34, 35, 35, 34, 34, 34, 34, 34, 34, 32, 32, 32, 32,
          32, 33, 33, 33, 33, 33, 33, 32, 32, 31, 32, 33, 33, 33, 33, 33, 33, 33, 33, 33, 34, 33, 33, 33, 33,
          33, 33, 33, 33, 33, 33, 32, 32, 31, 31, 31, 30, 31, 31, 31, 31, 31, 31, 31, 31, 31, 31, 31, 31, 30,
          30, 31, 30, 30, 30, 29, 29, 28, 28, 28, 28, 29, 29, 29, 29, 29, 29, 29, 29, 29, 29, 29, 29, 28, 28,
          28, 28, 27, 27, 27, 28, 27, 27, 28, 28, 27, 26, 25, 21, 13, 2, -3]
LEVEL_10M = [-1, -1, -2, -2, -2, -2, -3, -2, -1, 0, 0, 0, 1, 1, 1, 1, 1, 0, 0, -1, -1, -2, -2, -2, -3, -2, -1, 0,
             0, -1, -1, -1, -1, -2, -3, -1, 0, 1, 1, 1, 0, 0, 1, 3, 3, 3, 4, 4, 4, 4, 3, 3, 3, 4, 4, 4, 4, 2, 1,
             -1, -1, -2, -1, 0, 0, 1, 2, 2, 3, 4, 5, 4, 3, 3, 3, 2, 2, 3, 2, 1, 0, -2, -3, -5, -4, -3, -1, 0, 1,
             2, 3, 3, 2, 2, 1, 1, 1, 1, -1, -2, -2, -1, -2, -3, -3, -2, -3, -2, -1, 0, 0, -1, 0, -1, -2, -2, -1]
SNR_10M = [34, 33, 33, 33, 33, 33, 32, 33, 34, 35, 34, 35, 35, 36, 35, 35, 35, 34, 34, 34, 34, 33, 33, 33, 33,
           33, 34, 34, 35, 34, 34, 34, 34, 33, 32, 34, 35, 35, 35, 35, 35, 34, 35, 36, 36, 36, 36, 36, 36, 36,
           35, 35, 35, 35, 35, 35, 35, 34, 34, 32, 32, 32, 32, 33, 33, 33, 33, 33, 33, 33, 33, 33, 33, 33, 32,
           32, 32, 32, 32, 31, 31, 30, 30, 29, 29, 30, 30, 31, 31, 31, 31, 31, 31, 31, 30, 30, 30, 30, 29, 29,
           29, 29, 29, 28, 29, 29, 28, 28, 29, 29, 29, 28, 29, 28, 28, 28, 28]


def band(en):
    f = Fig(880, 560, "Measured level and SNR across the band at 6 and 10 Msps" if en else "帯域の中での信号の強さと SN 比(6 Msps と 10 Msps の実測)")
    x0, W, H = 70, 760, 190
    f.text(40, 30, "Airspy Mini, channel 27" if en else "Airspy Mini、27 ch の実測", 15, INK, "start", True)
    for n, (level, snr, name) in enumerate(((LEVEL_6M, SNR_6M, "6 Msps"), (LEVEL_10M, SNR_10M, "10 Msps"))):
        y0 = 64 + n * 236

        def pt(i, v):                                          # 縦軸は +40〜−40 dB
            return x0 + (i + 0.5) * W / len(snr), y0 + (40 - v) / 80 * H
        f.rect(x0, y0, W, H, "#fff", GRAY)
        if n == 0:
            f.rect(x0 + W * 5516 / 5616, y0, W * 100 / 5616, H, RED, op=0.2)
        for v in (40, 20, 0, -20, -40):
            f.line(x0, pt(0, v)[1], x0 + W, pt(0, v)[1], GRAY, 1)
            f.text(x0 - 8, pt(0, v)[1] + 4, f"{v:+d}" if v else "0", 12, SUB, "end")
        f.line(x0, pt(0, 20)[1], x0 + W, pt(0, 20)[1], SUB, 1.3, "6 4")
        f.text(x0, y0 - 8, name, 15, RED if n == 0 else GREEN, "start", True)
        f.text(x0 + 440, pt(0, 20)[1] + 15, "about 20 dB: needed for 64QAM 3/4" if en else "約 20 dB: 64QAM 3/4 に必要な目安", 12, SUB)
        for data, col, label, dy in ((snr, GREEN, "SNR" if en else "SN 比", 18),
                                     (level, BLUE, "signal level (relative)" if en else "信号の強さ(相対値)", 22)):
            f.o.append('<path d="M' + "L".join("%.1f %.1f" % pt(i, v) for i, v in enumerate(data))
                       + f'" stroke="{col}" stroke-width="2.2" fill="none"/>')
            f.text(pt(30, 0)[0], pt(30, max(data[24:37]))[1] + dy, label, 13, col, "middle", True)
        for i, sg in enumerate(ORDER):
            f.text(x0 + (i + 0.5) * W / 13, y0 + H + 17, str(sg), 12, SUB, "middle")
    f.text(x0 + W / 2, 64 + 236 + H + 36, "segment (left: lower frequency, right: higher)" if en else "セグメント番号(左が低い周波数、右が高い周波数)", 13, SUB, "middle")
    f.rect(70, 538, 14, 14, RED, op=0.3)
    f.text(90, 550, "SNR below 10 dB: about 100 of 5616 carriers at 6 Msps, none at 10 Msps" if en
           else "SN 比 10 dB 未満: 6 Msps では 5616 本のうち約 100 本、10 Msps では 0 本", 13)
    return f


for name, fn in (("flow", flow), ("guard", guard), ("pilots", pilots), ("soft", soft), ("interleave", interleave), ("window", window),
                 ("segments", segments), ("sampling", sampling), ("band", band)):
    fn(False).save(f"fig_{name}.svg")
    fn(True).save(f"fig_{name}.en.svg")
