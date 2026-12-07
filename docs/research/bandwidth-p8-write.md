# P8: the C1 write discrepancy as a controlled experiment (S15-36)

Source: P8 of `docs/research/knc-bandwidth-moonshot.md` (S14-68). Question: is C1's 204.5-226.1 GB/s NGO
write (S8-01 rerun 2026-11-08, 60 cores x 4 threads, ECC on) evidence of write headroom above the 171-176 GB/s
envelope plateau (S11-06 sweep 2, S15-68 `wblock@60` 171.57), or an artifact of loop body, extent, page size
or timing metric? Status: **stage 1 run, KILLED; NO-GO** (section Result). Stage 2 not run (needs a GAP).

## What differs between C1 and the envelope harness

| | C1 (`c1.store.ngo`, S8-01) | Envelope harness (`bwprobe`, S15-68) |
| --- | --- | --- |
| Body | 32 straight-line `vmovnrngoaps` of 8 registers per 2 KiB, then address update | per line one `vmovaps` load of an L1-resident pattern and one `vmovnrngoaps`, 4 lines per loop |
| Extent | 4 MiB per thread, rewritten every round | 2048 MiB split over the workers (34 MiB at 60) |
| Threads | 60 x 4 | 60 x 1 (sweep 2: 60/120/240 flat) |
| Pages | malloc, 4 KiB (THP unused) | 2 MiB hugetlbfs |
| Metric | per-worker TSC ticks; 226.1 = median worker x 240, 204.5 = slowest worker x 240 | lines completed / (earliest start to latest finish), fence included |
| Card state | ECC on, Turbo state not recorded; ticks converted at about 1.24 GHz | ECC on, Turbo on |

## Probe

`tests/bench/s15-68/bwprobe.c` gains three write cases (S15-68's cases unchanged; its host test passes):
`wext<E>` (current body, `write_ngo`), `cext<E>` (C1 body: 32 register stores per burst, 35 instructions per
32 lines in `.work/_shared/S15-36/bwprobe.s`), `sext<E>` (4 register stores per burst, 17 instructions per 8
lines). Worker i writes its own E MiB at i x E MiB, `@T` threads, `!P` passes of fixed work. Every case uses
the same completion protocol: barrier start, per-worker `lock addl` fence before its finish time, rate over
the earliest-start to latest-finish envelope; per-worker rates are printed too, so C1's two metrics are
recomputed from the same samples. Validation: a poison pass before the case; after it every owned line must
hold its register value (line L gets register L mod 8; never a pattern or poison value), then the pattern is
restored and the whole array checked. Host test: `tests/bench/s15-36/test_s15_36.py` (7 tests; a register
writer that skips one line fails the case).

Stage 1, `card.sh p8`: one 2160 MiB 2 MiB-page mapping, 240 workers (60 x 4), `wext4!18 cext4!18 wext9!8
cext9!8` in ABBA order (each case twice, 10 samples pooled), all 72 MiB per worker (equal written work);
`wblock@60` opening and closing reference. Control probe: the 4 MiB pair on 4 KiB pages (C1's mapping class).
Stage 2, `card.sh burst` (only on a stage-1 GAP): `cext` against `sext` and `wext` at 240 threads (4 MiB) and
60 threads (16 MiB), equal written work.

## Model (standard tier)

```text
Region / fixed work: NGO write of 72 MiB per worker, 240 workers (18.12 GB per sample); p, Amdahl: N/A (probe)
Hardware: 7120P, ECC off and Turbo on since 2026-11-20 15:03 EST; 60 cores x 4; GCC-KNC 16.2.0-5 -O2
Accounting unit: one sample (every worker completes its passes, fence included); time unit ms
```

| Term | Formula | Inputs | Source | Value |
| --- | --- | --- | --- | --- |
| Pins | bytes / 352 GB/s | 18.12 GB | V: R01 p.27 | 51.5 ms |
| Channel service | bytes / (16 x 12.66 GB/s) | one-channel NGO write | R: S15-68 `wconc1@8`, ECC on | 89.5 ms (ECC on; off unknown) |
| Write-out pool | 60 x 16 x 64 B / residence | 16 entries, 349-359 ns | V: R02 p.68; R/E: S15-68 | 171-176 GB/s, 103-106 ms (ECC on) |
| Issue, `wext` | lines/core x 3.0 instr / 1 per cycle | 1.333 GHz | counted `bwprobe.s`; E: one instruction per core cycle | 10.6 ms |
| Issue, `cext` / `sext` | x 1.09 / x 2.13 | | counted `bwprobe.s` | 3.9 / 7.5 ms |

T_lb: 51.5 ms (pins; rigorous), 89.5 ms conditional on the ECC-on channel rate. T_pred: the write-out pool term,
the same for every body, since issue is at most 12% of the sample and overlaps with draining.
knc-twin is not used: it costs the weakly ordered store as the ordered one and cannot model the write ceiling
(S15-68 section 3).

Predictions [E], before any run:

| Quantity | Prediction |
| --- | --- |
| `wext` envelope, ECC off | 175-215 GB/s, central 188 (ECC on plateau 171-176; ECC off scenario of P8's table 195-235) |
| `cext` / `wext` envelope, each extent | 0.97-1.05, central 1.00: **KILLED expected** |
| 9 MiB / 4 MiB, each body | 0.97-1.03 |
| worker-median x 240 / envelope | 1.05-1.20 (C1: 226.1 / 204.5 = 1.106 between median and slowest alone) |
| slowest worker x 240 / envelope | 1.00-1.05 |
| 4 KiB / 2 MiB pages, each body | 0.90-1.02 |

The cadence hypothesis is falsified by KILLED; it survives only on GAP.

## Decision rules (`analyze.py`, fixed now)

Medians of five samples per case, pooled over the two occurrences.

| Phase | Rule |
| --- | --- |
| every probe | INVALID unless every case and the final check validate and the main probe is on 2 MiB pages; INCOMPLETE on a failed probe, skip row, missing case or `end` row; p8 INVALID if the closing `wblock@60` differs from the opening one by over 3% |
| p8 | per extent `cext`/`wext`: **GAP** if at least 1.05 with non-overlapping samples at either extent (run `burst`); **KILLED** if within 5% at both extents (cadence hypothesis dead, C1 is no headroom evidence); **NO GAP** if the C1 body is at least 5% slower without overlap; else UNDECIDED. Reported, not gating: worker-median and slowest-worker aggregates over the envelope (a C1-style metric at 1.05 or more names the metric as the source of C1's headline), extent ratios, 4 KiB-page control |
| burst | **NO-GO** unless `cext4` beats `wext4` again (1.05, no overlap) at 240 threads; then **GO**, naming long bursts as the mechanism if `cext` beats `sext` by 1.05 without overlap at 60 or 240 threads, else the register source alone |

Go/no-go for the release: GO only on a `burst` GO; KILLED, NO GAP, UNDECIDED or a burst NO-GO is NO-GO.

## Card lines (lead; main checkout root; one exclusive job each; about 1 card minute each, cap 10 for both)

```text
mkdir -p .work/_state/s15-36-card
python tools/card_run --benchmark --threads 240 --timeout 300 --file .work/_shared/S15-36/bwprobe.mic .work/_shared/S15-36/card.sh p8 > .work/_state/s15-36-card/p8.out
python .work/_shared/S15-36/analyze.py p8 .work/_state/s15-36-card/p8.out
# only if the p8 verdict is GAP:
python tools/card_run --benchmark --threads 240 --timeout 300 --file .work/_shared/S15-36/bwprobe.mic .work/_shared/S15-36/card.sh burst > .work/_state/s15-36-card/burst.out
python .work/_shared/S15-36/analyze.py burst .work/_state/s15-36-card/burst.out
```

Both bodies run in the same card job; the ECC-off numbers are compared with ECC-on history only as a labelled
cross-boot comparison.

## Phase 2 ticket text (for a GO only; not used, the result is NO-GO)

> KNC runtime: size-dispatched large fill with register-sourced NGO bursts (code, depth standard). S15-36
> measured on the 7120P (ECC off, Turbo on, 2 MiB pages, 240 workers, completion envelope) the C1 store body
> (32 `vmovnrngoaps` of registers per 2 KiB) at [R] GB/s against [R] for the pattern-load body (+[R]%). Do: a
> `memset`/constant-fill path in the KNC runtime for fills of at least [threshold from the 4/9 MiB results]
> per thread, aligned to 64 bytes, that stores whole lines from registers in 32-line bursts with
> `vmovnrngoaps` and ends with the `lock addl` fence (`knc_storent_fence`); smaller or unaligned fills keep
> the current path. Opt-in until the gate shows no program slower. Acceptance: exact results (every byte
> written once, head and tail bytes untouched), x86 unchanged, the membw write class reproduces at least +5%
> at 240 threads on the card, no loss under the threshold or on the OpenMP panel; never the held-out programs.

## Result (lead run 2026-11-20 15:50 EST, card.sh p8, rc 0)

Raw output `.work/_state/s15-36-card/p8.out`; `analyze.py p8` at the commit after 55e5c7ca (only change:
the parser skips card_run's own JSON record). Same boot before and after, 0.42 card minutes, ECC off, every
case and both final checks valid, main probe on 2 MiB pages and control on 4 KiB pages, 14 case rows as
staged. **Clock flag:** micras reported 1,238,095 kHz before and after (S15-68's jobs read 1,333,333), so Turbo
was not in effect in this job although the card state says Turbo on: the card has run at the base clock since
the ECC-off reboot (lead, 2026-11-20). Both bodies ran in this one job at that clock, so the comparison is
unaffected; cross-boot comparisons carry both the ECC and the clock change. All R; decimal GB/s; envelope = pooled median of 10 samples (range).

| Case (240 workers, 72 MiB each) | Envelope | Worker-median x 240 | Slowest x 240 | Finish spread |
| --- | ---: | --- | --- | --- |
| `wext4!18` (current body) | 168.55 (164.5-173.6) | 188.4, 183.4 | 180.9, 180.2 | 0.35, 0.14 |
| `cext4!18` (C1 body) | 165.00 (156.8-177.6) | 206.8, 193.5 | 191.3, 186.8 | 0.75, 0.76 |
| `wext9!8` | 166.49 (164.4-171.6) | 188.4, 183.1 | 182.1, 178.6 | 0.35, 0.30 |
| `cext9!8` | 164.88 (156.9-175.7) | 198.5, 187.7 | 189.6, 183.5 | 0.73, 0.27 |
| 4 KiB pages `wext4!18` / `cext4!18` | 167.10 / 164.09 | 187.0, 182.2 / 189.6, 187.6 | | |
| `wblock@60` reference, time-boxed, 60 threads | 175.57, 175.68 (drift 0.06%) | | | |

Rule outcomes: `cext`/`wext` 0.979 at 4 MiB and 0.990 at 9 MiB, both within 5%: **KILLED**. The C1 body
does not write faster than the current body under one completion protocol, at either extent or page size
(4 KiB control 0.982). Extent 9/4: 0.988 (`wext`), 0.999 (`cext`). 4 KiB / 2 MiB pages: 0.991, 0.995.

Where C1's number comes from: the timing metric. On the same samples the per-worker metrics overstate the
envelope by 4-16% (worker-median 1.06-1.16 x, slowest worker 1.04-1.12 x), and most for the C1 body, whose
workers finish less evenly (finish spread up to 0.76 of the envelope against 0.14-0.35): a C1-style
worker-median reached 206.8 GB/s in a sample set whose envelope was 164. The rest of C1's 226.1 (ECC on,
S8-01 boot, 2026-11-08) is not reproduced on this boot; that comparison is cross-boot and unexplained.

Against the model and predictions: `cext`/`wext`, extent and page ratios fell inside the predicted bands; the
worker-median ratio (1.06-1.16) inside 1.05-1.20; slowest worker 1.04-1.12 partly above 1.00-1.05. Missed:
the ECC-off envelope (predicted 175-215, measured 164.9-168.6 at 240 workers; 175.6 at 60 threads,
time-boxed, against S15-68's ECC-on 171.57: +2.4%, cross-boot and at a 7% lower core clock, so the ECC
effect on writes is not separated here). T_pred (write-out pool, 171-176 ECC on) / measured: 1.02-1.07.

Decision: **NO-GO.** P8's runtime route (register-burst large fill) has no measured gain; no phase 2 ticket.
Retire C1's 204.5-226.1 as write-headroom evidence (machine-file key `c1_completed_store_bandwidth`: the
lead may add that its per-worker metrics overstate a matched envelope by 4-16%, S15-36). Write delivery here
is the same for every producer cadence tried; the write ceiling question stays with the server/pool probes.
