#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 tomolab
"""試験信号を作って復調し、元の TS と 1 バイトずつ比べる(電波も受信機も使わない)。

  make AIRSPY=0 && python3 tools/test_signals.py
"""
import os
import subprocess
import sys
import tempfile
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
RX, GEN = os.path.join(HERE, "..", "fullseg_rx"), os.path.join(HERE, "gen_test_signal.py")
CASES = [[], ["--real", "12"], ["--real", "20"], ["--ppm", "0"], ["--ppm", "20"], ["--ppm", "-20", "--real", "20"], ["--echo", "0.7", "--echo-us", "30", "--snr", "30"],
         ["--snr", "20"], ["--interleave-b", "4", "--frames", "8"], ["--interleave-b", "1"], ["--interleave-b", "0"],
         ["--rate-b", "1/2", "--snr", "18"], ["--rate-b", "2/3"], ["--rate-b", "5/6", "--snr", "30"], ["--rate-b", "7/8", "--snr", "33"],
         ["--mod-b", "16QAM", "--rate-b", "1/2", "--snr", "12"], ["--mod-b", "QPSK", "--rate-b", "1/2", "--snr", "6"],
         ["--mod-a", "16QAM", "--rate-a", "1/2", "--interleave-a", "2"]]


def compare(src, out):
    """(合ったか, 説明)。信号の始まりと終わりの境目(元のパケット数の 3% ずつ)は数えない。始まりでは送信側の
    インターリーバーがまだ空で、終わりでは信号がなくなって雑音だけになり、どちらも正しく復号できないため"""
    s, r = (np.fromfile(f, np.uint8).reshape(-1, 188) for f in (src, out))
    if not len(r):
        return False, "出力なし"
    no = (r[:, 4:8].astype(np.int64) * [1 << 24, 1 << 16, 1 << 8, 1]).sum(1)
    good = np.array([k < len(s) and (r[i] == s[k]).all() for i, k in enumerate(no)], bool)
    if good.sum() < len(s) * 0.15:
        return False, f"正しいパケットが少ない({int(good.sum())} / 出力 {len(r)})"
    lo, hi = no[good].min() + len(s) * 3 // 100, no[good].max() - len(s) * 3 // 100
    ends = [int(np.nonzero(good & (no == n))[0][0]) for n in (no[good & (no >= lo)].min(), no[good & (no <= hi)].max())]
    part = slice(ends[0], ends[1] + 1)
    bad = int((~good[part]).sum())
    lost = int(no[ends[1]] - no[ends[0]] - (ends[1] - ends[0]))
    return bad == 0 and lost == 0, f"{ends[1] - ends[0] + 1} 個を比べて不一致 {bad}、抜け {lost}"


failed = 0
for c in CASES:
    with tempfile.TemporaryDirectory() as d:
        f = {n: os.path.join(d, n) for n in ("sig", "a", "b", "oa", "ob")}
        subprocess.run([sys.executable, GEN, *c, "--ts-a", f["a"], "--ts-b", f["b"], "-o", f["sig"]], check=True)
        kind = ["--rate", c[c.index("--real") + 1], "--raw-file"] if "--real" in c else ["--iq-file"]
        r = subprocess.run([RX, "--ch", "27", *kind, f["sig"], "--layer-a", f["oa"], "-o", f["ob"]], capture_output=True, text=True)
        res = [compare(f[x], f["o" + x]) if os.path.exists(f["o" + x]) else (False, r.stderr[-200:]) for x in "ba"]
    ok = res[0][0] and res[1][0]
    failed += not ok
    print("OK " if ok else "NG ", " ".join(c) or "(標準)", "| B:", res[0][1], "| A:", res[1][1], flush=True)
print(f"{len(CASES)} 通り中 {len(CASES) - failed} 通り成功")
sys.exit(bool(failed))
