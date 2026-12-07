# S15-62: hard cases with little headroom

Breadth only: these 19 units are held out from tuning, like S15-57. Builds: GCC 5.1.1 `-O2` (donor) and
GCC-KNC 16.2.0-5 `-O2 -march=knc`, `-O3 -march=knc` and `-mphinix`. Sources, pins and licences are in
`.work/_shared/S15-62/manifest.json` (written by `tools/s15_62.py`); card outputs are in `.work/_state/s15-62-card/`
(`solvers.out`, `olden.out`, `ptrdist-r2.out`, `search-r2.out`).

## Method

- Solvers (ODEPACK DLSODA, QUADPACK): each launch times 50 single solves one after another (latency); the first
  solve is cold and left out. 5 launches per configuration, configuration order alternating. Checks: istate or
  ier, the actual error against the analytic value, and nst/nfe/nje or neval equal to the DLSODA demo run and
  identical across the GCC-KNC configurations.
- LLVM test-suite programs (Olden, Ptrdist, Fhourstones, minisat): one launch is one run on the fixed upstream
  input, timed from fork to wait, 5 launches per configuration. Check: stdout+stderr plus `exit N` against the
  upstream `reference_output`: exact or within the test's fpcmp tolerance, except bc, ft and yacr2, which are
  compared by the md5 of stdout plus `exit N`, because upstream's reference output for them is that md5
  (`HASH_PROGRAM_OUTPUT`). Later launches must give the same stdout as the first: `s62run` reports a 64-bit FNV-1a
  value of stdout per launch, an identity check between launches, not a record of the content.
- Ratio = median time of B / median time of A, with a 95% bootstrap interval. Above 1 means B is slower. For the
  solvers the bootstrap resamples the 245 warm solves (49 per launch x 5) as one pool, so their intervals show
  within-launch spread and are narrower than a launch-level interval would be. One launch is disturbed:
  dlsoda-vdp `-mphinix` launch 4 has a median of 3.638 ms against 2.881 to 2.897 ms for the other four; the
  median ratio is not moved by it.

All 76 unit/configuration results pass their checks (`manifest problems: 0`). Counts are identical across the
GCC-KNC configurations and match the donor.

## Results

| Unit | GCC-KNC -O2 / GCC 5.1.1 | -O3 / -O2 | -mphinix / -O2 |
|---|---|---|---|
| odepack/dlsoda-vdp | **1.334 [1.328, 1.339]** | 0.967 [0.963, 0.974] | 0.970 [0.965, 0.976] |
| odepack/dlsoda-linear | 0.672 [0.669, 0.672] | 0.923 [0.923, 0.927] | 0.914 [0.914, 0.918] |
| quadpack/qags-invsqrt | 0.941 [0.941, 0.941] | 0.976 [0.975, 0.976] | 0.977 [0.976, 0.977] |
| quadpack/qag-oscill | 0.925 [0.925, 0.926] | 0.997 [0.997, 0.997] | 0.997 [0.997, 0.997] |
| olden/treeadd | 0.594 [0.593, 0.596] | 0.989 [0.985, 0.994] | 0.989 [0.985, 0.991] |
| olden/bisort | 0.912 [0.867, 0.936] | 1.005 [0.955, 1.056] | 1.000 [0.978, 1.051] |
| olden/mst | 0.964 [0.957, 0.980] | 0.975 [0.960, 0.985] | 0.981 [0.966, 0.990] |
| olden/health | 0.949 [0.938, 0.965] | 0.987 [0.971, 1.003] | 0.992 [0.975, 1.009] |
| olden/perimeter | 0.923 [0.919, 0.928] | 0.991 [0.988, 1.002] | 0.991 [0.987, 0.999] |
| olden/em3d | 0.995 [0.994, 0.997] | 1.001 [0.999, 1.014] | 1.001 [0.999, 1.003] |
| olden/tsp | 0.978 [0.975, 0.983] | 0.983 [0.978, 0.985] | 0.981 [0.977, 0.987] |
| ptrdist/anagram | 0.880 [0.878, 0.881] | 1.002 [0.999, 1.004] | 1.001 [0.999, 1.003] |
| ptrdist/ks | 0.936 [0.936, 0.937] | 1.000 [0.997, 1.000] | 1.000 [0.999, 1.000] |
| ptrdist/ft | 1.014 [1.009, 1.029] | 0.998 [0.988, 1.006] | 1.003 [0.988, 1.013] |
| ptrdist/yacr2 | 1.006 [1.006, 1.007] | 0.835 [0.834, 0.835] | 0.834 [0.834, 0.835] |
| ptrdist/bc | 0.971 [0.965, 0.976] | 1.009 [1.004, 1.016] | 1.010 [1.004, 1.013] |
| fhourstones/fhourstones | 0.954 [0.951, 0.966] | 0.980 [0.968, 0.984] | 0.984 [0.974, 0.987] |
| fhourstones/fhourstones3.1 | 0.857 [0.855, 0.859] | 0.922 [0.920, 0.924] | 0.920 [0.918, 0.924] |
| minisat/minisat | 0.996 [0.992, 1.010] | 1.005 [0.990, 1.012] | 0.999 [0.991, 1.009] |

Limits: `-O3` and `-mphinix` stay within 5% of `-O2` on every unit (the largest point ratio is 1.010, ptrdist/bc;
olden/bisort's interval reaches 1.056 but its point ratio is 1.005, so this is noise, not a repeatable loss).
`-O2` loses more than 5% to GCC 5.1.1 only on odepack/dlsoda-vdp (33%). ptrdist/ft (1.4%) and ptrdist/yacr2 (0.6%)
are small repeatable losses below the threshold.

## The dlsoda-vdp loss

Van der Pol, 2 equations, jt=2 (finite-difference full Jacobian), 695 steps, 1365 f calls and 30 Jacobians per
solve in every build. The donor median is 2.243 ms per solve and GCC-KNC `-O2` is 2.994 ms, so about 1.1 us more
per step, with the same arithmetic. The 25-equation banded problem (dlsoda-linear) is 33% faster with GCC-KNC, so
the extra cost is per call or per loop entry, not per element.

Assembly diff of the ODEPACK objects (host, `-S` and `nm -S`), donor `-O2` against GCC-KNC `-O2 -march=knc`:

| Routine | Donor bytes | GCC-KNC bytes |
|---|---|---|
| dstoda (one step) | 9049 | 29261 |
| dprja (Jacobian) | 2624 | 8009 |
| dlsoda | 14063 | 14744 |
| dintdy | 1311 | 4386 |
| dewset | 169 | 4584 |
| dmnorm | 103 | 1410 |
| dfnorm | 196 | 2233 |
| dsolsy | 342 | 753 (dgesl inlined) |

- GCC-KNC `-O2` vectorizes DSTODA's n-loops (V8DF, factor 8) with masked epilogues (`-fopt-info`: opkda1.f
  4021, 4042, 4152, 4316 and others), and versions 4042, 4152 and 4316 for possible aliasing. The vector code does
  run at n = 2: a loop shorter than 8 goes straight to the masked epilogue, and the predictor loops over NQ*N
  elements (up to 24) also reach the vector body. The KNC masked epilogue accesses memory with `vgatherdpd` and
  `vscatterdpd` retry loops (`jknzd`) even on contiguous data: dstoda alone has 26 gathers and 17 scatters. The
  card shows the vector code runs: `err` is 2.14478e-4 with vectorization on (`-O2`, `-O2` nodist, nosched2) and
  2.14476e-4 with it off (donor, `-O2 -fno-tree-vectorize`), since the vector code rounds to double where x87
  keeps extended precision.
- Loop distribution turns copy and zero loops into library calls the donor does not make: dstoda calls
  `memcpy` 3 times and `memset` once, dprja `memset` twice (the donor calls neither). With n = 2 each call moves 16
  bytes.
- Both builds use x87 for scalar double, call glibc `pow` the same 10 times in dstoda and link the same libm.

Card attribution (`.work/_state/s15-62-card/vdp-diag.out`, staged by `.work/_shared/S15-62/diag/vdp_ablation.py`):
the same dlsoda-time source rebuilt with one GCC-KNC `-O2` sub-option off at a time, 5 launches x 49 warm solves
each, order alternating. Every build gives the same counts (695/1365/30) and passes the checks.

| Build | Median per solve | / GCC-KNC -O2 | / GCC 5.1.1 -O2 |
|---|---|---|---|
| GCC 5.1.1 -O2 | 2.246 ms | 0.748 [0.747, 0.753] | 1 |
| GCC-KNC -O2 | 3.001 ms | 1 | 1.336 [1.327, 1.338] |
| -O2 -fno-tree-vectorize | 2.419 ms | 0.806 [0.806, 0.810] | 1.077 [1.070, 1.083] |
| -O2 -fno-tree-loop-distribute-patterns | 2.874 ms | 0.958 [0.956, 0.961] | 1.280 [1.271, 1.283] |
| -O2 with both off | 2.340 ms | 0.780 [0.779, 0.783] | 1.042 [1.035, 1.043] |
| -O2 -fno-schedule-insns2 | 3.000 ms | 0.999 [0.997, 1.003] | 1.336 [1.326, 1.337] |

Of the 0.755 ms gap, `-fno-tree-vectorize` recovers 0.58 ms (77%); it also turns off SLP, so 77% is an upper
bound for the loop vectorizer's masked gather/scatter epilogues. Turning off the loop-distribution
`memcpy`/`memset` calls recovers 0.13 ms (17%), both together 0.66 ms (88%). Scheduling plays no part. With both
off, GCC-KNC is 4.2% slower than the donor, within the limit.

- Library calls: S15-66 (merged on `knc`, 7820a5f9320) keeps such copy and fill loops as loops, so it should
  remove this part on the knc head. Not confirmed on the host: no stamped build tree contains that merge yet. With
  S15-66 those loops become vector loops, so for n = 2 their cost may move into the vectorization part.
- Vectorization: the main cause, not fixed on `knc`. Follow-up: S15-72.
