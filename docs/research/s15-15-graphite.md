# S15-15: graphite (-floop-nest-optimize) on KNC, measured

Build: slot 3 (gcc3) with isl-0.24, static, `--with-isl` for slot 3 only (`ISL_SLOTS` in tools/gcc_build.py). T1
`check.py t1 --compiler gcc16 --graphite` red 8efea2dd, green f2a29e88. Card A/B: `.work/_shared/S15-15/out/`
(24 jobs, 7120, one thread, medians of 3, region seconds). Compile-time opt-info: `.work/_shared/S15-15/optinfo.txt`.

**Conclusion: no-go. Graphite transforms none of the PolyBench-style nests, and where it does transform
(restrict) it makes them slower, because the vectorizer then sees gathers.**

| Nest (ref variant) | today | graphite | today, restrict | graphite, restrict |
| --- | --- | --- | --- | --- |
| init t-r-s | 11.53 | 10.38 | 11.09 | 10.68 |
| lu ijk | 6.90 | 6.18 | 7.21 | 6.94 |
| gemm i-k-j | 0.763 | 0.762 | 0.756 | timed out (60 s limit, no RUN line kept) |
| atax | 0.209 | 0.209 | 0.134 | 0.517 (3.9x slower) |
| jacobi (unfused) | 0.562 | 0.566 | 0.567 | 6.60 (11.6x slower) |
| heat (unfused) | 0.410 | 0.400 | 0.397 | 0.392 |
| gemm k-blocked (hand) | 0.645 | 2.191 (3.4x slower) | 0.622 | not run |

- Exactness: every SUM is identical between the today and graphite builds for the ref variants (jacobi sums agree
  to 1e-14 in the one mixed pair; max_rel_diff <= 1.1e-14 everywhere). No correctness finding.
- Plain (PolyBench-like pointers): graphite ref = today ref within noise on atax, gemm, jacobi, heat. The 10-12% on
  init and lu has no graphite event in opt-info (those nests are not transformed), so it comes from the slot 3 compiler
  (newer than the -4 installed one) or layout, not from graphite. Graphite transformed only the beta loop of
  gemm_kblock, and that function got 3.4x slower (0.645 -> 2.191 s); the cause beyond that loop is not established.
- Restrict (upper bound: needs an aliasing guarantee PolyBench does not give): graphite transforms init_trs, gemm_ikj,
  atax_ref, jacobi_ref. Re-compiling with `-fopt-info-vec-missed` shows the loops that vectorize today at lines
  36, 55, 56, 60, 63, 70, 71 and 86 of nests-restrict.c no longer do: "not suitable for gather load". Graphite's
  generated subscripts are not recognised as unit stride by the KNC vectorizer. Time: atax 3.9x, jacobi 11.6x slower,
  gemm at least ten times slower (timed out). The gain graphite should give (jacobi fusion 1.39x, gemm tiling) was not
  produced anywhere; init 1.04x and lu are not graphite effects (lu not transformed).
- 5% on two programs with exact results (ticket rule): zero programs reach it; jacobi-2d, atax and gemm lose.

**Release isl: no.** It costs a library dependency and about 10 min of build for a flag that regresses the nests it
transforms. Graphite flags do not belong in KNC -O3 or -mphinix.

**What would change this (for S15-57, S15-59).** (1) Aliasing: graphite acts only with proven no-alias (restrict), so
the Polly-style runtime alias checks of S15-59 are a prerequisite. (2) Even with aliasing known, graphite's output
loses vectorization (gathers): its access functions need to reach the vectorizer as unit-stride before any
graphite arm on public suites can win. Check this on S15-57 with `-fopt-info-vec-missed` first.
