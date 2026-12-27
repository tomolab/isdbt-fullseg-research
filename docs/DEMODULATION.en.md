# Demodulating 13 segments step by step

[日本語](DEMODULATION.md)

This page follows the calculations from samples to the packets of the transport stream (TS). (→ `name`) gives the function that does the work.

[B31 §3.x] is a section number in ARIB STD-B31 version 1.6-E2 (English). Other numbers refer to the [references](#references) at the end. For the case of the central segment only, see [the airspy-oneseg document](https://github.com/tomolab/airspy-oneseg/blob/main/docs/DEMODULATION.en.md).

## Overview

The receiver undoes what the transmitter did, in reverse order.

![The eight transmitter steps side by side with the receiver steps that undo them in reverse order](fig_flow.en.svg)

The figure places each receiver step opposite its transmitter step. The program actually does step 6 (soft decision) first and reorders the resulting values in step 7. The result is the same either way.

| Transmitter (in this order) | Standard | Undone in |
|---|---|---|
| Add the RS code (204,188) | [B31 §3.3] | Step 12 |
| Split into layers, energy dispersal | [B31 §3.4–3.5] | Step 11 |
| Byte interleaving | [B31 §3.7] | Step 10 |
| Convolutional coding and puncturing | [B31 §3.8] | Steps 8 and 9 |
| Bit interleaving and mapping to signal points | [B31 §3.9] | Steps 6 and 8 |
| Combine layers, time and frequency interleaving | [B31 §3.10–3.11] | Step 7 |
| Add pilots (SP) and control signals (TMCC, AC) | [B31 §3.12–3.13] | Steps 4 and 5 |
| Inverse FFT and guard interval | [B31 §3.14] | Steps 1 to 3 |

## Structure of the signal

Values for the settings used in Japanese broadcasts (mode 3, guard interval 1/8).

| Item | Value |
|---|---|
| Carrier spacing | 250/252 kHz ≈ 992 Hz |
| Carriers | 5616 (432 × 13 segments), plus one at the right edge |
| Signal bandwidth | about 5.57 MHz (channels are 6 MHz apart) |
| Useful symbol / guard | 1.008 ms / 0.126 ms |
| One frame | 204 symbols (about 231 ms) |
| Carriers in a segment | 384 data, 36 SP, 4 TMCC, 8 AC |
| Layer A | the central segment: QPSK, code rate 2/3, time interleaving I = 4 |
| Layer B | the other 12 segments: 64QAM, code rate 3/4, I = 2 |

The modulation and other settings of layers A and B can differ between broadcasts and are read from the TMCC (step 5). The table shows the values of the stations tried.

![Segments are ordered 11, 9, 7, 5, 3, 1, 0, 2, 4, 6, 8, 10, 12 in frequency, and layer B data is dealt out to segments 1 to 12 in turn](fig_segments.en.svg)

Symbols used below: N is the useful symbol length in samples, G the guard length, k the carrier number (0–5615), l the symbol number, X(l,k) the FFT output, H(l,k) the channel response and σ² the noise power per carrier.

## The receiver's bandwidth is not quite enough

The 13-segment signal is 5616 carriers × about 992 Hz ≈ **5.57 MHz** wide. Ideally the receiver would pass ±2.79 MHz around the center evenly.

With the Airspy Mini used for testing, the result depended on the sample rate.

- **At 6 Msps the bandwidth falls slightly short, but reception still works because error correction makes up for it** (the default of this program)
- **At 10 Msps the shortage disappears** (`--rate 20`), but samples were dropped more easily

Msps is the unit of the sample rate (sampling frequency): 10 Msps is the same as 10 MHz, or 10 million samples per second. This is not the same thing as the width of the band that can be received, so MHz is reserved for that here.

The figures 6 and 10 count complex samples, each a pair of I and Q. Inside the receiver, twice as many measurements are made per second. The program uses those unconverted measurements (real samples), for which the rates are 12 and 20 Msps. It is the same setting counted in a different way.

### Measurements

![At 6 Msps the signal drops sharply at the upper edge and the SNR falls below 10 dB on about 100 carriers; at 10 Msps it is flat to the edges](fig_band.en.svg)

| Measured on channel 27 | 6 Msps | 10 Msps |
|---|---|---|
| Drop at the upper edge | about 40 dB | about 1 dB |
| Drop at the lower edge | about 19 dB | about 1 dB |
| Carriers with SNR below 10 dB | about 100 (1.8% of the total, or 0.1 MHz) | 0 |

The drop at 6 Msps was the same with samples converted to complex and with unconverted real samples. It comes from the analog filter inside the receiver, not from conversion in software. In the [firmware source](https://github.com/airspy/airspyone_firmware/blob/master/common/airspy_mini_conf.c), the tuner's filter width setting (`r820t_bw`) is 32 for 6 Msps and 59 for 10 Msps.

### Why reception works even at 6 Msps

The 100 or so missing carriers are made up for by a combination of three things.

1. **The SNR of each carrier is measured and its weight reduced** (steps 4 and 6). Values on unusable carriers are treated as almost "unknown". For the error correction, not knowing is far less harmful than trusting a wrong value
2. **Interleaving spreads the damage** (step 7). The missing carriers are bunched at the band edge, but after deinterleaving they are scattered thinly over all the data
3. **The error correction has room to spare** (steps 9 and 12). At code rate 3/4, one bit in four is redundant. With about 2% unknown, the data can still be recovered

Four stations were received at 6 Msps for 1 to 10 minutes each, with no uncorrectable packets ([table in the README](../README.en.md#test-results)). Where the level drops but the SNR remains, as at the lower edge, scaling is enough to restore the signal. Only the part that sinks into the noise is a problem.

A method that gives every carrier the same weight would not get away with this: the values at the edge would turn directly into errors.

### What 10 Msps improves

At 6 Msps, part of the error correction margin is always spent on the missing bandwidth, which leaves less for weak signals and echoes.

To see the difference, noise was added to recorded samples. The SNR is that of the added noise relative to carriers near the center of the band. The figures are the share of packets that could not be corrected.

| SNR of the added noise | Ch. 27, 6 Msps | Ch. 27, 10 Msps | Ch. 22, 6 Msps | Ch. 22, 10 Msps |
|---|---|---|---|---|
| 21 dB | 17% | 0% | 0% | 0% |
| 20 dB | 95% | 0% | 0.07% | 0% |
| 19 dB | 100% | 17% | 4.8% | 0% |
| 18 dB | 100% | 100% | 68% | 0% |
| 17 dB | 100% | 100% | 100% | 0.6% |

10 Msps could decode signals about 2 to 2.5 dB weaker. Each figure is the total of two 5-second recordings, with those at 6 and 10 Msps made alternately.

This was also checked by receiving a weak station. Channel 30 (SNR about 20 dB) was received alternately at 6 and 10 Msps, 1 minute at a time and 6 times each.

| Channel 30, 6 minutes each | 6 Msps | 10 Msps |
|---|---|---|
| Packets that needed correction | 61% | 28% |
| Packets that could not be corrected | 1 of 3,995,533 | 0 of 3,994,988 |

The displayed SNR was almost the same, 20 to 21 dB in both cases. A single average does not show that only the carriers at the edge are poor.

### Notes on using 10 Msps

- The Airspy Mini's 10 Msps rate **does not appear** in the list of supported rates (`airspy_get_samplerates`). It is in the firmware as an alternative (ALT) configuration. It was checked with v1.0.0-rc10-0. Heat and long-term stability are unknown
- Pass 20000000 to libairspy's `airspy_set_samplerate` when the sample type is real, and 10000000 when it is complex. Rates not in the list are converted to the real rate before being sent to the receiver. Passing 10000000 with a real sample type causes an error
- The amount of data over USB rises from 18 MB to 30 MB per second (packed to 12 bits). In the test environment, libairspy dropped samples 3 times in about 34 minutes in total, against none in about 43 minutes at 6 Msps. This is why 6 Msps is the default

1seg uses only the central 0.43 MHz or so and does not have this problem at either rate.

## Step 1. Use the samples as they are

The receiver delivers 20 million real samples per second (at 10 Msps) or 12 million (at 6 Msps). The wanted channel is centered at a quarter of that rate, 5 MHz or 3 MHz.

![In the spectrum of real 12 Msps samples the same signal appears twice, and the FFT bins fall on the carriers](fig_sampling.en.svg)

A well-known way to receive the full band is to resample to 512/63 ≈ 8.127 MHz and use an 8192-point FFT. But the useful symbol length of 1.008 ms is also a whole number of samples at 20 MHz and at 12 MHz.

| Real sample rate | FFT size |
|---|---|
| 20 Msps | 20160 = 2⁶ × 3² × 5 × 7 |
| 12 Msps | 12096 = 2⁶ × 3³ × 7 |

Both have only small prime factors, so their FFTs are fast too. Resampling and filtering can therefore be skipped and the FFT applied directly to the samples. The figure shows 12 Msps.

For files with complex 6 Msps samples, a 6048-point FFT is used. Everything else is the same.

## Step 2. Synchronize (→ `Receiver::acquire`)

**Symbol boundary and fractional frequency offset.** The guard is a copy of the end of the useful symbol, so the correlation between samples N apart peaks at the start of the guard [1]. 24 symbols are accumulated.

    P(n) = Σ_{m=0}^{G-1} x(n+m) · conj( x(n+m+N) )
    ε = −arg P(n) / 2π        (frequency offset in units of the carrier spacing)

![The guard is a copy of the end of the useful symbol, so the correlation peaks at the start of a symbol](fig_guard.en.svg)

**Integer frequency offset and SP position.** For every candidate offset from −40 to +40 carriers and each of the 4 SP positions, the received values are multiplied by the known pilots W(k) and correlated with their neighbors. The best pair is taken. If it does not reach 1.5 times the runner-up, the program treats it as no signal and moves on.

**Sample rate error.** The local oscillator and the sample clock come from the same crystal, so both are off by the same ratio. Once the frequency offset is known, so is the distance the window has to move for each symbol.

## Step 3. FFT (→ `Receiver::spectrum`, `rotate_carriers`)

The N samples in the window are transformed while the frequency correction is applied. The window starts G/4 early, inside the guard.

The correct window position usually falls between two samples. The window is placed at a whole sample, and the remaining fraction δ is corrected after the FFT by rotating each carrier by 2πkδ/N. This follows small sample rate errors without any resampling.

With real samples, the center of the channel is at −1/4 of the sample rate. Moving the window by one sample changes its phase by 90°, so this −1/4 has to be included in the phase of the frequency correction. If it is left out, decoding still works because the phase alignment in step 4 cancels the jumps, but the frequency correction ends up slightly off and the SNR drops by a few dB.

## Step 4. Estimate the channel (→ `Receiver::update_channel`, `interpolate`)

SPs are 12 carriers apart and move by 3 carriers each symbol. Their values are ±4/3, given by a pseudo-random sequence with polynomial x¹¹ + x⁹ + 1 [B31 §3.13.1]. Over 4 symbols they give the response at 1872 positions, every third carrier.

![SP positions move by 3 carriers each symbol, so 4 symbols fill every third carrier](fig_pilots.en.svg)

For each new set of 468 SPs:

1. **Compare with a prediction.** The value at each position is predicted from the estimates at the two neighboring positions. Neighbors differ in phase because of delay, so they are first corrected by the average difference u: `prediction = ( H(k−3)·u + H(k+3)·conj(u) ) / 2`
2. **Align the overall phase.** The average phase difference from the prediction is the phase shift of the whole symbol, which changes every time because of jitter in the local oscillator. The signal is rotated to cancel it, by at most ±0.6 radians (about 34°) at a time (see item 4 of [Easy mistakes](#easy-mistakes))
3. **Measure the slope.** A phase difference that grows in proportion to the carrier number means the window is off. 15% of it is applied to the next window position. If the phase keeps moving in one direction, it is gradually moved into the frequency correction
4. **Smooth.** `H ← H + 0.2 (h − H)` reduces noise, where h is the value from the new SP
5. **Measure the noise power.** The average prediction error |h − H|² gives `σ² = (16/9) · 0.9 · E|h − H|²` for each carrier. 16/9 is the power of an SP, and 0.9 corrects for the noise left in the smoothed estimate. The result is also averaged over 63 carriers in frequency
6. **Fill the gaps.** Third-order interpolation over 4 points turns every third carrier into all 5616

It matters that item 1 uses the **neighbors** and not the old estimate at the same position. SPs return to the same position every 4 symbols, so the estimates form four sets that are updated separately. If each set is compared only with itself, a phase difference building up between the sets does not show as an error: the pilots fit, yet the data are not restored correctly.

Noise is measured per carrier because [the signal gets weaker at the band edges](#the-receivers-bandwidth-is-not-quite-enough). The values there simply count for less.

## Step 5. Read the TMCC (→ `Receiver::sync_errors`, `parity_ok`, `configure`)

TMCC carries 204 bits per frame, sent on 52 carriers at once. Information is the difference from the previous symbol (DBPSK), so it is read as follows [B31 §3.13.3, §3.15].

    v(l) = Σ_{k∈TMCC} Re( X(l,k) · conj( X(l−1,k) ) ) ,  v < 0 means 1

Each term grows with the strength of its carrier, so a plain sum gives stronger carriers more weight. Dividing by |H(k)|² to even them out would hugely amplify the carriers that contain only noise at the [band edge](#the-receivers-bandwidth-is-not-quite-enough) and make the TMCC unreadable.

The sync word in B1–B16 marks the start of the frame. B20–B203 are checked with the difference-set cyclic code (184,102), and then the settings of each layer are read. If the sync word is missed in 3 consecutive frames, or the SNR stays too low, the receiver starts again from step 2.

## Step 6. Compute the certainty of each bit (→ `Receiver::soft_decision`)

Bits are not decided as 0 or 1. Instead a log-likelihood ratio (the log of the ratio between the probabilities of 0 and 1) is computed. On weak carriers it approaches 0 (unknown), so the error correction can weight each bit properly [2][3].

64QAM carries 3 bits on each axis. With the scaled horizontal position u = Re(X/H)·√42 (signal points at −7, −5, …, +7) and g = |H|²/σ², good approximations are [2]:

    LLR(b0) ≈ (4/42) · g · u
    LLR(b2) ≈ (4/42) · g · ( |u| − 4 )
    LLR(b4) ≈ (4/42) · g · ( ||u| − 4| − 2 )

![Values of the three bits on the horizontal axis: b0 is the sign, b2 inner or outer, b4 the position within the pair](fig_soft.en.svg)

b1, b3 and b5 are the same on the vertical axis. To avoid the division, X·conj(H)/σ² is used in practice. 16QAM and QPSK use fewer bits and different factors (4/10 and 4/2).

An error proportional to the signal, −27 dB of |H|², is added to σ². This figure is this program's own choice, not part of the standard.

## Step 7. Undo frequency and time interleaving (→ `make_carrier_maps`, `Layer::time_deinterleave`)

The transmitter reorders the signal points of layer B as follows [B31 §3.11].

1. **Time interleaving**: point i of each segment is delayed by I × (5i mod 96) symbols
2. **Inter-segment interleaving**: the 4608 points are dealt out to segments 1 to 12 in turn
3. **Carrier rotation**: the points in segment s are shifted by s
4. **Carrier randomizing**: the 384 points are permuted with a table

The receiver combines 2 to 4 into one map and undoes them at once. For c = 0–383 and s = 1–12, element 12c + (s−1) of the layer is on data carrier PERM[(c − s) mod 384] of segment s. Layer A uses only step 4.

Time is aligned by a delay of I × (95 − (5i mod 96)) symbols. With I = 2, up to 190 symbols (about 0.22 seconds) are stored.

![A burst concentrated in a short time is spread out in time by deinterleaving](fig_interleave.en.svg)

## Step 8. Undo bit interleaving and fill in punctured bits (→ `Layer::bit_deinterleave_and_depuncture`)

For 64QAM the transmitter delays b1 to b5 by 24, 48, 72, 96 and 120 carriers. The receiver delays the earlier bits more, so that all line up.

At code rate 3/4, X2 and Y3 are left out of X1 Y1 X2 Y2 X3 Y3, and only X1 Y1 Y2 X3 are sent. "Unknown" (0) is inserted at the missing positions.

## Step 9. Viterbi decoding (→ `Viterbi::run`)

This decodes the convolutional code with constraint length 7 and generator polynomials 171 and 133 (octal) [4][5]. The scores of 64 states are updated at each step, and at the end the best path is traced back.

Layer B needs about 18.3 million decoded bits per second. AVX2 instructions handle 16 states at a time. The branch scores for previous states 2j and 2j+1 differ only in sign, which halves the work.

![The stream is decoded in overlapping windows and only the middle parts are joined](fig_window.en.svg)

## Steps 10 and 11. Undo byte interleaving and energy dispersal (→ `Layer::packet`)

Viterbi decoding errors come in bursts, so the transmitter spreads the bytes over 12 paths. The receiver delays byte j of a packet (j = 0 is the byte after the sync byte) by 11 − (j mod 12) packets.

The data is then XORed with a pseudo-random sequence with polynomial x¹⁵ + x¹⁴ + 1, which is reset every frame. With 12 segments of 64QAM 3/4, a frame holds 2592 packets.

## Step 12. RS decoding (→ `ReedSolomon::decode`)

The Reed-Solomon code (204,188) corrects up to 8 bytes per packet [6]. The Berlekamp–Massey algorithm [7] finds the polynomial that gives the error positions, and Forney's algorithm the error values. Packets that cannot be corrected are not dropped but written with the TEI bit set, which marks them as containing errors.

The TS rate of layer B is 2592 packets × 188 bytes × 8 ÷ 0.231336 s ≈ 16.85 Mbps.

## Easy mistakes

These mistakes were actually made while writing this program. All of them were hard to notice because a strong signal could still be decoded.

1. **Comparing the phase of SPs at the same position** (step 4). The four sets of estimates drift apart. The pilots fit, yet errors in the data grow over time. Comparing with the neighboring positions prevents this
2. **Dividing by the carrier strength when summing the TMCC** (step 5). Carriers at the band edge that contain only noise are hugely amplified. Strong stations showed no problem; the settings became unreadable only when the SNR was lowered to 21 dB
3. **Forgetting the phase of the center frequency with real samples** (step 3). The phase jumps by 90° each time the window moves by one sample. Decoding still works because step 4 cancels the jump every time, but the frequency correction is thrown off. This lowered the SNR by about 2.5 dB at 6 Msps and about 5 dB at 10 Msps (measured with recorded broadcasts)
4. **Settling into a state that rotates 90° per symbol** (step 4). SPs repeat every 4 symbols, and 90° × 4 = 360°, so this state cannot be told from the correct one. It corresponds to a frequency error of about 220 Hz and can be entered after a deep fade. Limiting the rotation per symbol prevents it
5. **Making the same mistake in the test signal.** Mistake 3 was not caught by the tests because the signal generator was based on the same wrong assumption. It was found by comparing with recordings of real broadcasts
6. **Preparing the FFT after reception has started.** While FFTW searches for a fast method, which can take more than a second, samples overflow

What helped most in finding these was adding noise to recorded samples and checking where decoding fails. A strong signal decoding correctly does not reveal lost performance.

## Check against the standard

These values in the code were compared with ARIB STD-B31 (version 1.6-E2).

| Item | Result |
|---|---|
| SP pseudo-random sequence (Table 3-16, mode 3 initial values) | all 13 segments match |
| Carrier randomizing table (mode 3) | all 384 entries match |
| TMCC and AC positions (mode 3, synchronous modulation) | all match |
| Direction of carrier rotation, initial value for energy dispersal, puncturing patterns, generator polynomials, interleaving delays | match |

The relation between the start of a frame and the packet boundaries was confirmed with real Japanese broadcasts. 1.6-E2 is an old version; the code has not been compared with the latest version (in Japanese).

## References

**Standards**

- [B31] ARIB STD-B31, "Transmission System for Digital Terrestrial Television Broadcasting". [English version 1.6-E2 (PDF, ARIB website)](https://www.arib.or.jp/english/html/overview/doc/6-STD-B31v1_6-E2.pdf)
- [ITU-R BT.1306](https://www.itu.int/rec/R-REC-BT.1306): recommendation on error correction and modulation for digital terrestrial TV. ISDB-T is System C

**Papers**

1. J.-J. van de Beek, M. Sandell, P. O. Börjesson, "ML estimation of time and frequency offset in OFDM systems," IEEE Trans. Signal Processing, 45(7), 1997. [doi:10.1109/78.599949](https://doi.org/10.1109/78.599949) ([page at Lund University](https://lup.lub.lu.se/record/1055282))
2. F. Tosato, P. Bisaglia, "Simplified soft-output demapper for binary interleaved COFDM with application to HIPERLAN/2," IEEE ICC 2002. [doi:10.1109/ICC.2002.996940](https://doi.org/10.1109/ICC.2002.996940)
3. A. J. Awad, T. O'Farrell, "The Optimal Employment of CSI in COFDM-Based Receivers," London Communications Symposium 2004. [PDF](https://www.ee.ucl.ac.uk/lcs/previous/LCS2004/19.pdf) (free)
4. A. J. Viterbi, "Error bounds for convolutional codes and an asymptotically optimum decoding algorithm," IEEE Trans. Information Theory, 13(2), 1967. [doi:10.1109/TIT.1967.1054010](https://doi.org/10.1109/TIT.1967.1054010)
5. G. D. Forney, Jr., "The Viterbi Algorithm: A Personal History," 2005. [arXiv:cs/0504020](https://arxiv.org/abs/cs/0504020) (free)
6. I. S. Reed, G. Solomon, "Polynomial Codes Over Certain Finite Fields," J. SIAM, 8(2), 1960. [doi:10.1137/0108018](https://doi.org/10.1137/0108018)
7. J. L. Massey, "Shift-register synthesis and BCH decoding," IEEE Trans. Information Theory, 15(1), 1969. [doi:10.1109/TIT.1969.1054260](https://doi.org/10.1109/TIT.1969.1054260)

**Software**

- [gr-isdbt](https://github.com/git-artes/gr-isdbt): F. Larroca et al., "gr-isdbt: An ISDB-T 1-segment receiver implementation on GNU Radio," CLEI 2015. [doi:10.1109/CLEI.2015.7360050](https://doi.org/10.1109/CLEI.2015.7360050)
- [FFTW](https://www.fftw.org/): FFT library

**What was actually used while writing this program** was mainly the gr-isdbt source code and the received signals themselves. The standard was used mostly to check values. The papers are listed as sources of the methods; this code is not an implementation of any particular paper. The use of the FFT in step 1 and the phase alignment in step 4 were worked out by trying them on real signals.
