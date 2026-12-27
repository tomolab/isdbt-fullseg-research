# isdbt-fullseg-research

[日本語](README.md)

> **This is software for research and experiments. It comes with no guarantee that it works.**
> It was made to study the signal processing of digital terrestrial broadcasting (OFDM demodulation and error correction). It is not meant for watching or recording TV.
> It has only been tried for short periods in the author's single environment, and has not been checked anywhere else.

> **About encryption**
> Japanese digital terrestrial broadcasts (full-seg) are encrypted. This software outputs the encrypted data as is. It has no function to remove the encryption, and there are no plans to add one.

A C++ program that demodulates all 13 segments of ISDB-T digital terrestrial broadcasts in software, from samples to an error-corrected transport stream (TS).

- Applies an FFT directly to the receiver's real samples (12096 points at 12 Msps, 20160 at 20 Msps), with no resampling or filtering
- Soft-decision error correction that takes the signal strength and noise of each carrier into account
- Ran in real time on a Core i5-7500 with about one core's worth of computation
- Depends only on FFTW (and libairspy, to read directly from an Airspy)

Built with [Claude Code](https://claude.com/claude-code).

## Documentation

- **[Demodulation step by step](docs/DEMODULATION.en.md)**: 12 steps from samples to TS, with equations and figures, and links to standards and papers

## Building

You need an x86-64 CPU with AVX2 and FMA (most products since around 2013), Linux, g++ (C++17) and FFTW (single precision).

```bash
make AIRSPY=0                        # files only (libairspy not needed)
make                                 # with Airspy support (needs libairspy)
make PREFIX="$CONDA_PREFIX"          # use libraries in a conda environment or similar
```

On Ubuntu, FFTW is in `libfftw3-dev` and libairspy in `libairspy-dev`. Tested with fftw 3.3 and libairspy 1.0.10 from conda-forge.

## Usage

### Try it with a test signal

You can try it with a computed signal, without radio waves or a receiver. Python 3 and numpy are needed.

```bash
python3 tools/gen_test_signal.py -o test.cf32 --ts-b original.ts
./fullseg_rx --ch 27 --iq-file test.cf32 -o out.ts

python3 tools/test_signals.py        # compare with the original TS byte by byte for various settings
```

The test signal is short, and its beginning and end cannot be decoded, so some packets are always reported as uncorrectable (訂正できず).

### Read recorded samples

| Option | Format |
|---|---|
| `--iq-file` | complex float32, 6 Msps, channel center at 0 Hz |
| `--raw-file` | real int16. With `--rate 12` (default), 12 Msps with the channel center at 3 MHz; with `--rate 20`, 20 Msps with the center at 5 MHz |

`--ch` (or `--freq`) is used to work out the sample rate error from the frequency offset, so give the channel that was actually received.

### Read directly from an Airspy

```bash
./fullseg_rx --serial 0123456789abcdef --ch 27 --seconds 30 -o out.ts              # 6 Msps
./fullseg_rx --serial 0123456789abcdef --rate 20 --ch 27 --seconds 30 -o out.ts    # 10 Msps
```

Only the Airspy Mini has been tried. According to the firmware source, 10 Msps is a standard setting on the Airspy R2, so it should work with `--rate 20`, but this has not been tested. The serial number is required (the `ISDBT_SERIAL` environment variable also works). Set the gains with `--lna`, `--mix` and `--vga` (default 10 / 10 / 8).

The default sample rate is 6 Msps (12 Msps real). Its bandwidth falls slightly short of 13 segments, but reception works because error correction makes up for it. `--rate 20` selects 10 Msps (20 Msps real), which receives the whole band evenly. However, the receiver does not list this rate, and samples were occasionally dropped in the test environment ([details and measurements](docs/DEMODULATION.en.md#the-receivers-bandwidth-is-not-quite-enough)).

`--layer-a FILE` also writes the central segment (layer A) to a separate file. `--nice` (default 10) changes the priority of the computing threads.

If data stop arriving during reception, for example because the Airspy was unplugged, the program waits up to about 5 seconds, prints an error and ends with exit code 1. What was received until then is kept. This was checked by simulating the loss of data; actually pulling the USB plug has not been tested.

Program messages and code comments are in Japanese.

## Test results

The equipment and software versions are listed under "[Environment and how to reproduce](#environment-and-how-to-reproduce)" below.

Real-time reception from the Airspy Mini, **at the default 6 Msps (12 Msps real)**:

| Channel | Duration | Layer B packets | Uncorrectable | SNR |
|---|---|---|---|---|
| 27 | 10 min | 6,717,358 | 0 | 34 dB |
| 22 | 1 min | 665,518 | 0 | 33 dB |
| 16 (gains 12/12/9) | 5 min | 3,356,053 | 0 | 30 dB |
| 30 (out-of-area station, gains 14/12/11) | 6 × 1 min | 3,995,533 | 1 (about 61% of packets needed correction) | 20 dB |

No samples were dropped and there were no continuity errors in any of these runs. The computation adds up to about one core, and memory use is about 24 MB.

Real-time reception also worked at 10 Msps (`--rate 20`). When channel 30 was received alternately at 6 and 10 Msps, 1 minute at a time and 6 times each, 28% of packets needed correction at 10 Msps against 61% at 6 Msps. None of the 3,994,988 packets in the 6 minutes at 10 Msps was uncorrectable.

At 10 Msps, however, samples are sometimes dropped. It happened once in 10 minutes on channel 27: 2,769 of about 6.71 million packets could not be corrected, and the data up to resynchronization was also lost. Together with earlier tests, that makes 3 times in about 34 minutes. The computation is only about 10% more than at 6 Msps.

The prototype, before the code was cleaned up, also received channels 21 and 23–26 for 1 minute each with no uncorrectable packets (with recorded samples, the prototype and the current version give identical output). With the prototype, however, samples were dropped once, and about 0.6 seconds of data was lost until it resynchronized. The current version no longer lowers the priority of the threads that receive from the device.

On a station with an SNR of only about 11 dB (channel 32), layer B could not be decoded but layer A could, both from recorded samples.

Packets that could not be corrected are not dropped but written with the TEI bit set, which marks them as containing errors.

With computed test signals, the output matched the original TS in all 18 cases, covering different modulations (QPSK, 16QAM, 64QAM), code rates, time interleaving, echoes and crystal errors. The very beginning and end of the signal are not compared.

## Environment and how to reproduce

| Item | Details |
|---|---|
| Receiver | Airspy Mini (firmware v1.0.0-rc10-0-g946184a) |
| Connection | USB 2.0 (480 Mbps), not through a hub |
| Antenna | UHF Yagi antenna on the roof, no booster. Its cable is combined with an FM antenna and shared with a second receiver and other equipment (the splitter arrangement and its loss are not known) |
| Location | in Tokyo, with Tokyo Skytree in direct view |
| Date | evening of December 26, 2026 |
| CPU | Intel Core i5-7500 (4 cores, 4 threads, up to 3.8 GHz, 6 MB L3), intel_pstate powersave governor |
| Memory | 16 GB |
| OS | Ubuntu 20.04.6 LTS, Linux 5.15.0-139-generic |
| Compiler | g++ 11.5.0, `-O3 -march=native -ffast-math` |
| Libraries | fftw 3.3.11, libairspy 1.0.10 and libusb 1.0.30 from conda-forge |
| Test tools | Python 3.12.16, numpy 2.5.5 |

During the tests, other processes on the computer used about 20% of the total CPU capacity.

**1. Libraries and build** (example that installs only inside a conda environment)

```bash
mamba create -n isdbt -c conda-forge python=3.12.16 numpy=2.5.5 fftw=3.3.11 libairspy=1.0.10 libusb=1.0.30
mamba activate isdbt
make PREFIX="$CONDA_PREFIX" CXX=/usr/bin/g++
```

**2. Tests without radio waves**

```bash
python3 tools/test_signals.py
```

The random seeds are fixed, so the signals are the same every time.

**3. Real-time reception** (channel 27 in the table, 10 minutes)

```bash
./fullseg_rx --serial <serial number> --ch 27 --seconds 600 --lna 10 --mix 10 --vga 8 -o ch27.ts --layer-a ch27_a.ts
```

For other channels the gains were changed as shown in the table. Good gains depend on the location and antenna. Adjust LNA, mixer and VGA in that order while watching the SNR printed at the end. For 64QAM 3/4, aim for 20 dB or more.

**4. Record first, demodulate later**

To try the same samples repeatedly, record them with `airspy_rx`, which comes with libairspy. This takes 40 MB per second at 10 Msps and 24 MB at 6 Msps.

```bash
# 10 Msps (20 Msps real), 5 seconds
airspy_rx -s 0x<serial number> -f 557.142857 -a 20000000 -t 3 -p 1 -l 10 -m 10 -v 8 -n 100000000 -r ch27_20.raw
./fullseg_rx --ch 27 --rate 20 --raw-file ch27_20.raw -o ch27.ts

# 6 Msps (12 Msps real), 10.5 seconds
airspy_rx -s 0x<serial number> -f 557.142857 -a 6000000 -t 3 -p 1 -l 10 -m 10 -v 8 -n 126000000 -r ch27_12.raw
./fullseg_rx --ch 27 --raw-file ch27_12.raw -o ch27.ts
```

`-t 3` selects unconverted real samples, and `-n` is the number of real samples. For `-a`, give the complex rate for 6 Msps, which is in the list, and the real rate (20000000) for 10 Msps, which is not. The receiver's output is not stable for about the first 0.5 seconds of a recording, so one resynchronization may be reported.

## Limitations

- **At 6 Msps, the bandwidth of the Airspy Mini is slightly too narrow for 13 segments.** Reception still works because error correction makes up for it, but less margin is left for weak signals. 10 Msps does not have this problem, but the receiver does not list that rate and samples are dropped more easily ([details and measurements](docs/DEMODULATION.en.md#the-receivers-bandwidth-is-not-quite-enough))
- Only mode 3, guard interval 1/8 and the "1 segment + 12 segments" layout are supported
- With real broadcasts, only QPSK 2/3 for layer A and 64QAM 3/4 for layer B have been checked
- Long runs have not been checked (10 minutes at most)
- Layers A and B go to separate files. There is no function to combine them into one TS as broadcast
- A change of broadcast settings during reception is not handled

## Notes

- The output contains broadcast content (still encrypted). Use it privately, within the limits of copyright law
- Do not redistribute received broadcasts or output files over the internet or elsewhere

## How this was made

This program was built with [Claude Code](https://claude.com/claude-code), Anthropic's AI coding tool. Claude Code wrote the code, tests and documentation under the author's direction and review.

For a lightweight tool that receives only the central segment (1seg), see [airspy-oneseg](https://github.com/tomolab/airspy-oneseg).

## License

Copyright (C) 2026 tomolab

GPL v3 or later (GPL-3.0-or-later). See [LICENSE](LICENSE). There is no warranty.

- The calculation of the pilot values (`Receiver::make_pilots`), the pseudo-random sequence for energy dispersal and the tables in `src/tables.h` are based on code from [gr-isdbt](https://github.com/git-artes/gr-isdbt) (GPL v3 or later, Universidad de la República, Uruguay)
- FFTW and libairspy are not included in this repository

## Acknowledgments

Much was learned from the source code of [gr-isdbt](https://github.com/git-artes/gr-isdbt) and its fork [Iwancof/gr-isdbt](https://github.com/Iwancof/gr-isdbt).
