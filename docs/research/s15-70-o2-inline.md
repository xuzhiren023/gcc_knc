# S15-70: KNC -O2 inline limits

**Decision.** KNC -O2 takes the -O3 inline limits 200/30/14 (o3vals): tramp3d-v4 runs 0.697 of today's -O2
time, 1.058x GCC 5.1.1 -O2, with no real loss over 2% elsewhere and development-unit geomean 0.997. The GCC 5
values (gcc5vals) gain the same on tramp3d-v4 but lose 3.8% on SQLite.

**Question.** GCC 10+ cut the -O2 inline limits (max-inline-insns-single 70, max-inline-insns-auto 15,
early-inlining-insns 6; GCC 5.1.1 -O2: 400/40/14; GCC-KNC -O3: 200/30/14, checked with
`-Q --help=params` on gcc-knc-16.2.0-5). tramp3d-v4 at KNC -O2 runs 0.738 of GCC 5.1.1 -O2, and -O3 runs
1.484 (S15-63 card). Which KNC -O2 setting removes the gap without losing more than 2% elsewhere?

## Arms

All `-O2 -march=knc` with installed gcc-knc-16.2.0-5 (no GCC change):

| Arm | Added params |
| --- | --- |
| O2 | none (today) |
| single400 | `--param=max-inline-insns-single=400` |
| auto40 | `--param=max-inline-insns-auto=40` |
| early14 | `--param=early-inlining-insns=14` |
| gcc5vals | all three at GCC 5.1.1 -O2 values (400/40/14) |
| o3vals | the three at GCC-KNC -O3 values (200/30/14) |

GCC -O3 also changes inline-heuristics-hint-percent (200 -> 600) and inline-min-speedup (30 -> 15); the
ticket's arms leave those at -O2 values. gcc511 = GCC 5.1.1 `-O2` (donor), tramp3d-v4 only.

Programs: tramp3d-v4, clox (nine benchmarks) and Bullet built as S15-63 built them, and the 18 M5
development units (Q1 and Q2 as two jobs). Held-out units are not built. Pairs whose B code equals O2's are
dropped (objdump). tramp3d-v4 also runs gcc511 against every KNC arm for the acceptance ratio.

## Model

Region / fixed work / p / s / cap: tramp3d-v4 whole program (`--cartvis 1.0 0.0 --rhomin 1e-8 -n 10 --domain 32 32 32`).
The share p of time spent in calls to small out-of-line POOMA helpers is unknown (no KNC profile of
tramp3d-v4). The only evidence is whole-program: KNC -O3 removes those calls and runs 2.01x faster than
KNC -O2.
Hardware / profile / cores / threads: 7120 card, serial, one core, one thread, Turbo on (S15-63).
Compiler: gcc-knc-16.2.0-5. Accounting unit: one launch; seconds.

| Term | Formula | Inputs | Source | Value |
| --- | --- | --- | --- | --- |
| T(KNC -O2) | measured | 3.55 s / 0.738 | S15-63 card, 3 rounds, 0.736-0.749 | 4.81 s |
| T(KNC -O3) | measured | 3.55 s / 1.484 | S15-63 card | 2.39 s |
| T(GCC 5.1.1 -O2) | measured | | S15-63 card | 3.55 s |
| Call overhead per out-of-line call | unknown | knc-machine.yaml has no call/return cost key | | unknown |
| Inlining-removable time | T(O2) - T(O3) upper estimate | also includes -O3's other flags | | <= 2.42 s |

T_lb: not derivable (no instruction-level bound applies to an inlining decision; the call cost is unknown).
T_pred (gcc5vals and o3vals): between T(O3) and T(GCC 5.1.1 -O2), 2.4-3.6 s, so B/A against O2 0.50-0.75
and speedup over gcc511 1.0-1.48. Assumption: the 2.0x -O3 gain is mostly the inlining (S15-63 host check:
GCC 5 -O2 and KNC -O3 both have none of the out-of-line helper calls) and not -O3's other flags.

Predicted B/A against O2:

| Program | single400 | auto40 | early14 | gcc5vals | o3vals |
| --- | --- | --- | --- | --- | --- |
| tramp3d-v4 | 0.55-0.90 (in-class members are `inline`) | 0.95-1.00 | 0.70-1.00 | 0.50-0.75 | 0.50-0.75 |
| clox | 0.98-1.01 | 0.97-1.01 | 0.97-1.01 | 0.96-1.01 (S15-63: -O3 0.97-1.04x of -O2 per benchmark) | same |
| Bullet | 0.98-1.01 | 0.98-1.01 | 0.98-1.01 | 0.97-1.00 (S15-63: -O3 2% faster than -O2) | same |
| zlib | 0.99-1.02 | 0.99-1.03 | 0.99-1.02 | 1.00-1.04 (S15-09: -O3 inline params 1.029) | 1.00-1.04 |
| SQLite | 0.98-1.02 | 0.98-1.02 | 0.98-1.02 | 0.98-1.03 (S15-09: 1.014) | 0.98-1.03 |
| other units | 0.98-1.02 | 0.98-1.02 | 0.98-1.02 | 0.98-1.02 | 0.98-1.02 |

What would reject the mechanism: gcc5vals or o3vals at B/A above 0.85 on tramp3d-v4 (then the -O3 gain
comes from other -O3 flags, not inlining). Decision rule for step (2): adopt the setting with tramp3d-v4 at or
above 0.98x gcc511, exact against O2 everywhere, no other job at B/A > 1.02, and development-unit geomean
not above 1.00.

## Text size (host builds, bytes of .text; change against O2)

| Program | O2 | single400 | auto40 | early14 | gcc5vals | o3vals |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| tramp3d-v4 | 1929075 | +1.5% | -0.1% | +7.1% | +10.7% | +11.1% |
| clox | 41651 | +0.0% | +28.8% | -1.4% | +27.5% | +12.9% |
| Bullet | 1320398 | +10.9% | +5.1% | -0.8% | +15.5% | +12.4% |
| SQLite | 1163397 | -0.6% | +16.6% | -0.1% | +21.6% | +22.2% |
| Q1 | 19927 | +49.4% | +1.4% | +0.0% | +50.7% | +27.2% |
| MilkyWay-Nbody | 5157112 | +0.3% | +1.1% | +0.0% | +1.4% | +0.8% |
| other 15 units | | 0 to +0.6% | 0 to +10.3% | 0 to +2.8% | 0 to +10.3% | 0 to +4.3% |

GCC 5.1.1 -O2 tramp3d-v4: 1428144. The full table is in `.work/_shared/S15-70/card/README.md`.
32 candidate pairs have code identical to O2 and are not staged (single400 on most C units, Q4 and Q6 in
every arm).

## Card plan (staged, not run)

116 jobs, about 438 card minutes in all; `bash .work/_shared/S15-70/card/lead.sh [PATTERN]`.
Suggested order: `tramp3d` (11 jobs, about 14 min) decides which settings stay in the running; then
`'^(gcc5vals|o3vals)-'` (about 194 min, HPCG 40 min of it) for the two combined settings on clox, Bullet and
the units. The single-param arms on the other programs (about 230 min) are diagnostic and can be skipped.

## Card result (lead window 2026-11-20; captures `.work/_shared/S15-70/card/out/`)

ABBA, serial one core; B/A = median B / median A (below 1 is faster). All jobs `exact yes`. Run: tramp3d (all
arms) and the two combined arms on clox, Bullet and the units; the single-param arms elsewhere were not run.

| tramp3d-v4 | single400 | auto40 | early14 | gcc5vals | o3vals | O2 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| B/A against O2 | 0.701 | 0.994 | 0.919 | 0.697 | 0.697 | |
| B/A against GCC 5.1.1 -O2 | 0.946 | 1.343 | 1.245 | 0.944 | 0.945 | 1.346 |

| Program | gcc5vals | o3vals |
| --- | ---: | ---: |
| clox (9 benchmarks) | 0.977-1.000 | 0.970-1.000 |
| Bullet | 0.984 | 0.984 |
| SQLite | **1.038** (all 5 B launches above all 5 A) | 0.982 |
| PB-cholesky | 1.006 | 1.023 (noise: A 10.36-11.74 s, B 9.98-11.30 s; per-pair geomean 0.980) |
| STREAM | 1.001 | 1.020 (B 9.04-9.07 s against A 8.69-8.90 s; identical text size, so code placement noise, not inlining; lead 2026-11-20) |
| NPB-CG | 0.998 | 0.937 |
| Q1 | 1.014 | 1.003 |
| other units | 0.989-1.008 | 0.981-1.005 |
| development-unit geomean (identical code = 1.0) | 1.003 | 0.997 |

Model check: predicted 0.50-0.75 for the combined arms on tramp3d-v4, measured 0.697 (inside). single400 alone
carries nearly all of it (0.701): the POOMA helpers are in-class members, so `inline`. The mechanism stands:
the -O3 gain over -O2 on tramp3d-v4 (2.01x) is mostly inlining; the three limits give 1.43x of it.
SQLite was predicted 0.98-1.03 and measured 1.038 with gcc5vals (outside: larger limits hurt it); o3vals
0.982. Not measured: single400 alone on Bullet, NPB-IS, SQLite, Q1, MilkyWay and HPCG, so the smaller
single-param change has no full A/B.

## Host check: llvm-test-suite Misc/lowercase (lead, from S15-57)

S15-57: 104 s at GCC-KNC -O2 against 5 ms with GCC 5.1.1 -O2 and -mphinix; `result` is never read. Slot 3 xgcc,
`-O2 -march=knc -S -fopt-info-inline-optimized`, host only. With the old limits (70/15/6 given as params),
`lower_StringImpl` is inlined only late as `lower_StringImpl.isra` and the 10M-iteration loop stays
(`movl $10000000`; three `malloc` calls). With the new default (200/30/14) the early inliner
puts it into `doTest`, and the loop and the result buffer are deleted (no 10000000 constant;
`main` calls only `printf` and `malloc`). Not run on the card.

## Takeover validation (2026-11-23)

The approved red project commit is `dafba684`; the implementation is GCC commit
`e7cdab502fa` (`gcc/config/i386/i386-knc.cc`). Slot 3 is clean on `s15/S15-70`
at `ae563e891ff` (merge of `knc`), which contains that implementation. Its
`.gcc-build-stamp.json` names the same commit and records a clean build.

Existing host validation is reused, without rerunning passing tests:
`.work/_state/logs/check_gcc16_t1-20261122-111200.log` reports
`PASS t1 knc-inline-params.c` and `PASS t1 knc-inline-params-os.c`, with no FAIL
lines. Build log: `.work/_state/logs/gcc_build_s15_70-20261122-102227.log`.
The card measurements and text sizes above remain the evidence for the policy;
no new native execution was performed during takeover.

The ticket-specific torture log
`.work/_state/logs/s15_70_torture-20261122-115640.log` is empty and provides no
ICE-sweep result. x86 identity was not run by this engineer. Both acceptance
items require lead evidence or the corresponding batch check before closure.
