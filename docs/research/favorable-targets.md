# Favorable-case targets (S15-64)

Frozen 2026-11-19, before any S15 tuning reads them. Supplementary to ADR-0016: the pass
rule (median of units, one vote each) is unchanged. These cases are where KNC code should
be near the machine, so a many-easy-kernels average cannot hide a weak result on them.
No downloads and no card runs were used; every "not measured" cell is filled from existing
results by whoever next has them, and the target formula is not changed afterwards.

## Rule

Target = 90% of the best measured reference rate for equal work (same problem, same
threads, same precision, results checked). Attainment = GCC-KNC rate / target, reported
beside the ceiling fraction. A reference is any tuned code run on this card (vendor or
project hand code, e.g. tests/bench/membw for bandwidth); it is never a number from a paper.

## Ceilings (knc-machine.yaml; 7120, full profile)

- FP64 peak = 16 * C * f GFLOP/s (8 lanes x FMA; no x4 for threads). f = 1.238 GHz. C = 60 runner cores: 1188.5 GFLOP/s.
  One serial worker (the PolyBench units): one KNC thread issues at most every other cycle
  (knc-characterization.md point 1), so 8 * 1.238 = 9.9 GFLOP/s.
- Bandwidth (decimal GB/s, useful bytes, 60 cores, completion included; sweep-2, S11-06):
  copy 163.90, triad 168.23 (baseline triad configuration 163.70). Measured rates, not
  hardware maxima; serial-worker bandwidth is not in the machine file (not measured).

## Targets

| Case | Metric | Ceiling | Best reference (equal work) | GCC-KNC | Target |
| --- | --- | --- | --- | --- | --- |
| STREAM triad (OpenMP, 60 threads) | GB/s | 168.23 | not measured | not measured | 0.9 x reference |
| STREAM copy | GB/s | 163.90 | not measured | not measured | 0.9 x reference |
| Q4 reference dgemm (M5 size) | GFLOP/s | 1188.5 (threaded) or 9.9 (serial worker, as the corpus runs it) | not measured | not measured | 0.9 x reference |
| PB-gemm 512^3 (serial) | GFLOP/s | 9.9 | not measured | not measured | 0.9 x reference |
| PB-jacobi-2d 512, 100 steps (serial) | GFLOP/s | 9.9 | not measured | not measured | 0.9 x reference |
| PB-heat-3d 64, 40 steps (serial) | GFLOP/s | 9.9 | not measured | not measured | 0.9 x reference |

FLOP counts: gemm 2*NI*NJ*NK; jacobi-2d 10 per interior point per step (corpus kernel
form); heat-3d 15 per interior point per step. State the count used next to the filled
numbers. adi and durbin are held out and are not used.

## Filling the table

Reference rates come from a tuned build run through the same card_run path as the corpus
(lead launches; no run is part of S15-64). GCC-KNC rates come from corpus.py results.
Programs report through `tools/scoreboard.py`; this file holds the frozen targets.

## Style map

`tools/corpus/styles.json` follows ADR-0016 Amendment 2 exactly: H = Q4 dgemm, STREAM, HPCG,
FFTW; S = NPB CG/EP/MG/IS, PolyBench, WRF, MilkyWay N-body; N = Q3, Q5; C = Q1/Q2; G = Q6;
B = SQLite, zlib, bzip2. FFTW is a held-out unit (ADR-0016 choice C) and is not staged yet.
The LLM decode GEMV (S14-08) is H but not yet in the corpus (no program name); add it when it has one.
