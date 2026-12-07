# Model for adaptive live row inspection

One middle-grid SpMV call in HPCG 104³ has 140,608 rows. The S16-73 merged production 7120P run at `34033148043` spent 6.516 s inspecting 157 such calls out of 501.861 s wall time (1.30%). Across all levels the guard took 10.334 s (2.06%). Eliminating the middle scan alone could give at most 1.0132× whole-program speedup. The S15-88 adaptive canary at `b15e4b432f8` separately observed 240 inspectors and 60 compute workers on the fine grid.

| Middle-grid term | Basis | ms/call |
| --- | --- | ---: |
| Serial inspection | Merged solver, full live guard, 295 ns/row | 41.502 |
| Serial compute | 10.771 s / 157, 488 ns/row | 68.604 |
| Compute with 60 workers, including dispatch | (6.752 s kernel − 6.516 s guard) / 157 | 1.507 |
| Parallel scan work at 60 × 1 | Fine-grid solver guard less ready dispatch, scaled by 1/8 for the row count | 1.089 |
| Serial scan, then compute with 60 | Measured serial scan plus measured parallel compute | 43.008 |
| Scan and compute with 60 | Scan work + compute work + two ready dispatches, or one sleeping then one ready | 2.634–5.268 |
| Both forks sleeping | Zero spin or delayed submission between scan and compute | 7.903 |

S16-67 ready/sleeping fork-plus-join medians in microseconds were 10.0/691.6 at 15 × 1, 16.3/1,303.2 at 30 × 1, 37.9/2,672.5 at 60 × 1, 68.6/3,116.1 at 60 × 2 and 118.0/4,227.0 at 60 × 4. These are reported production card measurements in `knc-machine.yaml`, key `autopar_runtime_costs`. Creation and resize have no isolated S16-67 row. The shared predictor substitutes sleeping dispatch for each. S15-88 saw 37–44 ms on first use of 60 workers. A middle scan alone may lose on first use, while an accepted compute call can reuse the inspection team.

The S16-73 knc-twin 0.4.0 strip models returned `ok`, functional check `ok`, unsupported forms `[]`, with classes `conditional_bound` and `unvalidated_scenario_estimate`. The scalar guard reads a byte count and two pointers per active row and, when needed, four bytes per column. Compute reads the values and gathers from x, performs an ordered sum and stores one double per row. The models assume a 104-row strip, hot instructions, private LRU caches, 4 KiB pages, prefetch and isolated-core memory service. Cache residency, actual page backing, imbalance and shared traffic in the solver are unknown. The span-only guard can skip all column loads.

Scaling the strip to the middle level gives conditional serial bounds of 19.5 ms for the scan (context issue spacing) and 32.4 ms for compute (cold-line concurrency). Those are 47% of each serial measurement. The serial predictions are 37.1 and 88.8 ms, or 0.89× and 1.29× measured. The latter exceeds a ±25% transfer band. Use the measured compute slope for this level. Under ideal 60-way division the sequential phases have a combined conditional work bound of 0.325 + 0.540 = 0.865 ms. Actual pool state, dispatch and DRAM service can raise elapsed time.

For the 2.634 ms ready-pair prediction, scan work, compute work and the two dispatches are respectively 2.53%, 3.42% and 0.18% of the old measured 43.008 ms call. At zero spin the two dispatches alone are 12.43%. The combined conditional bound is 2.01%. These ratios compare modeled terms to the measured baseline. The exact, VALID native rerun at GCC `6fb7a514cb5` took 3.169 s in the guard and 500.41 s wall, versus the predicted 4.00–4.41 s and 495.5–496.4 s. See `.work/_shared/S16-101/solver-104.log`.

The implementation compares serial compute, parallel compute after a serial scan, and a scan and compute on the same team. It prices 25 ns per row plus 10 ns per column when inspection reads columns, and 30 ns per row plus 17 ns per column for compute. Two workers per core are preferred where the placement and thread limit allow. The warm fixture gives 1.47× scan and 1.35× compute speedups at two workers per core over one, modeled as 1.5× and 1.33×. S16-67 prices 60 × 2 forks at 68.6 µs ready and 3.116 ms sleeping. User binding and dynamic teams keep the existing live-inspection cutoff of 4,096 rows per requested worker.

The original 60-worker policy predicted 1.13–3.76 ms per middle call, or 4.00–4.41 s across all levels. Applying the fixture's measured 120-worker scan rate to the 3.169 s result predicts roughly 2.2 s total guard time under comparable pool states. A sleeping 120-worker fork costs 0.44 ms more, so realized savings depend on how often teams sleep. The solver gate uses the S16-73 baseline of 14.520835 s for SpMV including the guard and retains the 10.3 s guard cap, exact output and VALID requirements. The paired serial and candidate wall times remain in the report.

Sources are [S16-73 models and native measurements](s16-73-spmv.md), [S15-88 dispatch costs and adaptive integration](s15-88-adaptive-workers.md), and [machine inputs](knc-machine.yaml). The per-level native observations are in `.work/_shared/S16-73/s16-72-merge-104.log` and the adaptive canary transcript is in `.work/_shared/S15-88/card/out/final-spmv.txt`.

The exact native fixture at GCC `6fb7a514cb5` measured 17.53, 12.59, 12.14 and 12.02 ms combined at 60, 120, 180 and 240 workers. For S16-68, price all four densities for independent row loops that gather indirectly. Two contexts per core improved this fixture by 1.39× over one, and three and four were within 5% of two. The integrated adaptive binary used 60 workers. See `.work/_shared/S16-101/canary.log`.
