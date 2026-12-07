# Whole-card panel

The ADR-0017 headline compares whole-card GCC-KNC with one-worker GCC 5.1.1. It divides the faster one-worker GCC 5.1.1 wall time at `-O2` or `-O3` by GCC-KNC's fastest exact mode on the same input. The full report names the winning arms and reports the matched one-worker compiler ratios at both optimization levels. Both donor settings must be verified for the headline. SQLite's donor `-O2` build fails to assemble, so that case can show an `-O3` ratio and has no headline. M5 remains the engineering control.

The first matrix used `gcc-knc-16.2.0-5`, the S15-77 development recipes, and the S15-57 OpenMP recipes. Q1 renders at 32 by 24 and 128 by 96 pixels. Q2 caps its existing batches at 257 and 1,048,576 elements. Q4 uses its original dimensions and four times those dimensions. Q6 runs one or 4,096 passes over the same nine records. WRF and the LLM decode workload are outside this initial panel.

### First matrix

| Input | Verified headlines | Headline median | Headline geomean | Matched -O2 median | Matched -O3 median |
|---|---:|---:|---:|---:|---:|
| Small | 33 / 44 | 1.014x | 1.213x | 0.953x (33) | 0.970x (33) |
| Large | 28 / 44 | 1.228x | 2.009x | 1.024x (28) | 1.015x (28) |

The largest verified gains were small Heartwall at 26.29x with 60 workers, large NPB-IS at 31.18x with 60, large LavaMD at 17.39x with 240, and large STREAM at 12.24x with 60. These are single launch-to-exit measurements. Each statistic covers verified cases only, with the sample count shown. The per-arm wall times, winning modes, CPU seconds, sampled workers, peak RSS, regressions and exactness verdicts are in `.work/_shared/S15-90/first-results.md`.

The card runner returned success for 87 of 88 jobs. Of the 27 headline gaps, 18 had at least one differing donor output, including large LU decomposition (PB-ludcmp), whose donor `-O3` also timed out. Both donor launches timed out for large Cholesky. SQLite lacks a donor `-O2` build at both sizes. Six cases lack an exact GCC-KNC one-worker anchor: small HPCG and both BOTS Health sizes were unverified, large NPB-CG and UTS timed out, and large N-Queens lost its capture to an SSH download deadline (`rc=126`, runner infrastructure).

Nine Rodinia programs require an explicit thread argument, so their choice arm is unavailable at both sizes. An exact fixed arm can still win their headline. The choice arm was exact in 28 small and 27 large cases, all with one worker observed. Of the 28 exact small choices, 13 lost more than 5% to the one-worker arm: PB-ludcmp, zlib, BOTS Concom, FFT, Fibonacci, Floorplan, Knapsack, N-Queens, Sort, SparseLU and Strassen, and Rodinia NN and Pathfinder.

Each ratio cell below gives **small / large**. A dash marks an unavailable comparison.

| Pragma-free | Source OpenMP | Headline | Matched -O2 | Matched -O3 |
|---|---|---:|---:|---:|
| PB-gemm |  | 1.266x / 2.713x | 1.204x / 2.702x | 1.290x / 2.713x |
| PB-atax |  | 1.003x / — | 0.927x / — | 1.008x / — |
| PB-cholesky |  | 1.017x / — | 1.001x / — | 1.017x / — |
| PB-ludcmp |  | — / — | — / — | — / — |
| PB-jacobi-2d |  | — / — | — / — | — / — |
| PB-heat-3d |  | 1.908x / 2.967x | 1.654x / 2.264x | 1.908x / 2.960x |
|  | STREAM | 2.200x / 12.237x | 2.318x / 2.789x | 2.183x / 2.592x |
|  | NPB-CG | — / — | — / — | — / — |
|  | NPB-EP | — / — | — / — | — / — |
|  | NPB-MG | — / — | — / — | — / — |
|  | NPB-IS | 1.138x / 31.185x | 1.117x / 1.149x | 1.136x / 1.149x |
|  | HPCG | — / 1.386x | — / 1.074x | — / 1.061x |
| zlib |  | 1.035x / 1.085x | 1.006x / 1.001x | 1.037x / 1.077x |
| SQLite |  | — / — | — / — | 1.018x / 1.016x |
| Q1 |  | — / — | — / — | — / — |
| Q2 |  | 1.082x / 2.342x | 1.117x / 1.662x | 1.068x / 1.772x |
| Q4 |  | 0.959x / 0.997x | 0.953x / 0.989x | 0.958x / 0.997x |
| Q6 |  | 1.076x / 0.988x | 1.023x / 0.994x | 1.032x / 0.983x |
|  | MilkyWay-Nbody (source OpenMP) | 0.997x / 0.997x | 1.010x / 1.008x | 0.997x / 0.997x |
|  | bots.alignment | 1.577x / 1.620x | 1.023x / 1.023x | 0.825x / 0.823x |
|  | bots.concom | 0.963x / 1.149x | 0.952x / 0.972x | 0.968x / 0.970x |
|  | bots.fft | 1.028x / 1.282x | 1.028x / 1.009x | 1.007x / 1.013x |
|  | bots.fib | 0.795x / 0.842x | 0.790x / 0.845x | 0.795x / 0.840x |
|  | bots.floorplan | 0.712x / 0.834x | 0.711x / 0.602x | 0.715x / 0.601x |
|  | bots.health | — / — | — / — | — / — |
|  | bots.knapsack | 0.781x / 1.013x | 0.857x / 1.092x | 0.781x / 1.013x |
|  | bots.nqueens | 0.849x / — | 0.849x / — | 0.862x / — |
|  | bots.sort | 0.905x / 1.094x | 0.880x / 1.060x | 0.905x / 1.059x |
|  | bots.sparselu | 0.804x / 1.002x | 0.816x / 0.991x | 0.776x / 1.006x |
|  | bots.strassen | 1.755x / 3.536x | 1.769x / 2.076x | 1.753x / 2.178x |
|  | bots.uts | 1.076x / — | 0.940x / — | 0.970x / — |
|  | rodinia.b+tree | 1.192x / 1.175x | 1.160x / 1.162x | 1.192x / 1.175x |
|  | rodinia.bfs | 0.952x / 1.004x | 0.942x / 1.002x | 0.952x / 1.004x |
|  | rodinia.cfd | — / — | — / — | — / — |
|  | rodinia.heartwall | 26.295x / — | 1.168x / — | 1.112x / — |
|  | rodinia.hotspot | 0.932x / — | 0.946x / — | 0.925x / — |
|  | rodinia.hotspot3D | 1.014x / 1.440x | 1.006x / 1.051x | — / — |
|  | rodinia.lavaMD | 2.236x / 17.392x | 0.914x / 0.922x | 0.917x / 0.916x |
|  | rodinia.lud | 0.884x / 3.869x | 0.783x / 3.057x | 0.917x / 2.779x |
|  | rodinia.nn | 0.951x / 0.954x | 0.952x / 0.949x | 0.945x / 0.954x |
|  | rodinia.nw | 0.788x / 3.410x | 0.755x / 1.132x | 0.818x / 1.134x |
|  | rodinia.pathfinder | 0.886x / 1.013x | 0.859x / 0.998x | 0.893x / 1.007x |
|  | rodinia.srad_v1 | 2.750x / 11.553x | 0.991x / 1.026x | 1.000x / 1.026x |
|  | rodinia.srad_v2 | — / — | — / — | — / — |

Each input gets its own exclusive job. One-worker arms are pinned to one logical CPU and use the serial M5 flags or one OpenMP worker for S15-57 programs. Fixed teams use either compiler loop parallelization or OpenMP controls. The launch records CPU time and peak RSS from child resource usage. Sampled worker counts can miss short teams. Each launch has an address space limit of at most 6 GiB. The card compares result files with `cmp` and retains text result bytes after removing timing and metadata lines. A required empty or absent result blocks speedup. Programs that require an explicit team argument have no compiler-choice result.

### PB-gemm worker count check

| Input | One-worker wall ms | Fixed 60 / 120 / 240 wall ms | Fixed arms: observed workers |
|---|---:|---:|---|
| Small | 12.48 | 40.62 / 40.80 / 41.04 | 1 / 1 / 1 |
| Large | 883.59 | 894.94 / 1105.58 / 1044.87 | 60 / 120 / 240 |

All these arms passed the exact output check. The large run confirms that the launcher sees sustained teams at all three settings. The small fixed-arm disassembly has no `GOMP_parallel` calls or outlined loop bodies. Each large fixed arm has three calls and three outlined bodies. The small fixed arms used 40 ms of CPU time each and link `libgomp.so.1`, `libpthread.so.0` and `libdl.so.2`. The one-worker build does not link those libraries. The extra 28–29 ms is consistent with startup overhead from the extra libraries. The launch-to-exit measurements do not isolate that cost.

Evidence: `.work/_shared/S15-90/card/out/PB-gemm-small-matched.txt` and `PB-gemm-large.txt` in the same directory. Before restaging, the host inspection used `objdump -d` and `readelf -d` on the first matrix's `build/<case>/<arm>/workload` files.

### Head matrix results

The slot 1 `gcc-knc-16.2.0` build added an explicit `-mphinix -ftree-parallelize-loops=60` arm alongside its default `-mphinix` choice. It used the same frozen inputs and tested output against its own one-worker run. The GCC 5.1.1 binaries were unchanged. The 88 card jobs finished on November 27 at 12:41 EST. The full per-case headline and per-arm measurements are in `.work/_shared/S15-90/head-results.md`, from `.work/_shared/S15-90/card/out/*-head.txt`.

On November 28, S16-41 reran the small and large CG, MG and EP jobs with the original binaries and inputs. The table uses the measured times from those six captures, their retained output rejudged on the host, and the other 82 original head captures. EP added one verified headline at each size, 1.077x small and 1.078x large, both using the GCC-KNC `-O2` one-worker arm. CG and MG still lack byte-exact donor comparisons.

| Input | Verified headlines | Verified CG/MG/EP headlines | Headline median | Headline geomean | Matched -O2 median | Matched -O3 median |
|---|---:|---:|---:|---:|---:|---:|
| Small | 34 / 44 | 1 / 3 | 0.998x | 1.216x | 0.966x (34) | 0.976x (34) |
| Large | 30 / 44 | 1 / 3 | 1.142x | 2.135x | 1.035x (30) | 1.019x (30) |

For the original head matrix, among cases verified in both matrices, the head-to-first headline ratio had medians of 1.000x for small (33 cases) and 1.001x for large (28). Its geomeans were 1.006x and 1.123x. Each headline used its own one-worker GCC 5.1.1 run, with one observation per arm.

The explicit 60-worker arm had exact output in 35 small and 32 large cases. Its median speedup over the GCC-KNC one-worker run was 0.644x and 1.154x respectively. It won nine verified large headlines against one-worker GCC 5.1.1, including LUD at 119.39x (7.308 s versus 872.524 s at donor `-O3`), NPB-IS at 36.08x and STREAM at 12.63x. LUD's full invocation includes verification. The [claims audit](autopar-claims-audit.md) identifies autopar in its verifier and setup and source OpenMP in its LU kernel. The default choice was exact in 28 small and 24 large cases. It missed the small-input 5% limit in 23 of its 28 exact cases. The explicit 60-worker arm missed it in 26 of 35.

The S16-66 matched controls use a later frozen compiler. For LUD, 99.98% of the autopar saving is outside factorization, where the parloops dump identifies the verifier and matrix setup. Source OpenMP independently speeds up factorization. For NW, adding autopar to `-mphinix` yielded 1.67x and outlined four setup loops. The wavefront kernel uses source OpenMP at 60 workers in all arms. For MilkyWay, `-mphinix -fno-openmp` reduced the observed worker count from 240 to one and preserved the likelihood output at both sizes. [Claims audit and captures](autopar-claims-audit.md)

### Output differences

Of the 772 arm rows, 634 were exact, 85 different and 53 unverified. The different rows were NPB 38, Rodinia 32, PolyBench 9, Q1 4 and HPCG 2. The 47 non-NPB rows compare result files, live-out arrays, pixel values, residual or iteration values, or SRAD's printed array. The CFD and Heartwall donor differences have known numerical-sensitivity mechanisms from S15-126. All differing rows remain excluded by the byte-exact rule.

The selector drops both forms of `Initialization time` used by CG and MG, along with `CPU Time` in EP. The six one-worker reference launches passed benchmark verification. Large CG `one_o3` completed on the rerun after timing out in the original head matrix. The captures contain all 54 compared payloads in `.work/_shared/S16-41/card/out/NPB-*-head.txt`. Decoded files are in `.work/_shared/S16-41/compared/<job>/<arm>/result`.

The card captures contained partial `CORPUS_ENV` prefixes and memory-map lines split around Fortran output. Reapplying the selector to the retained bytes removed those diagnostic fragments and changed ten verdicts from `different` to `exact`.

| Program | Input sizes | Arms changed to exact |
|---|---|---|
| CG | Small and large | `one_o3` |
| MG | Small and large | `one_o3` |
| EP | Small and large | `donor`, `donor_o3`, `one_o3` |

The rejudging log lists the changed verdicts and the remaining first differences in `.work/_shared/S16-41/run-state/logs/s16_41_rejudge-20261128-060420.log`. The panel driver now directs the logger to a separate per-arm file for future builds that link the updated logger.

Selected lines kept from the small one-worker references follow. Each reference also retained `Verification    =               SUCCESSFUL`.

| Program | Kept lines |
|---|---|
| CG | Iteration 1: `0.13001915647356E-12` residual and `9.9986441579140` zeta. Final `Zeta is     0.8597177507865E+01`. |
| MG | `L2 Norm is  0.5307707005735E-04` and `Error is    0.1703096196405E-12`. |
| EP | `No. Gaussian Pairs =      13176389.`, `Sums =     1.051299420395176D+07    1.051517131857528D+07`, and the histogram under `Counts:`. |

CG's first difference in both donor arms and all five team arms is the first iteration's residual. MG's corresponding arms differ on the printed `Error is` value. EP's five team arms differ in `Sums` at both sizes. The two EP choice captures also have an extra leading blank line.

Hotspot3D's small and large `one_o3` differences are in `output.out`, which contains indexed temperatures only. At both sizes, both donor arms and all fixed `-O2` arms match `one`. The `-O3` and both `-mphinix` arms differ, including with one worker. In the outlined stencil, the `-O3` x87 path spills the west product to binary32 before adding it (`fstps` at `0x401d3d`, then `fadds`). The corresponding `-O2` path adds from the register stack. The staged compiler reports `__FLT_EVAL_METHOD__=2` for this GNU C build. A rational replay of that spill with the frozen inputs gives 327.783356 versus 327.783386 at first-step cell (0, 4, 7), one binary32 ULP. This is a numerical sensitivity of the exact comparison to excess precision. The replay (`.work/_shared/S15-90/hotspot3d-rounding.py`) demonstrates the mechanism. The captures cannot identify the actual first differing cell and provide no evidence of incorrect stencil code or a timing-text mismatch.

### Timeouts

The 21 `timeout=1` rows are included in the 53 raw unverified rows. All were large inputs and have no speedup.

| Program | Timed-out arms | Count | Limit |
|---|---|---:|---:|
| PB-cholesky | donor, donor_o3 | 2 | 36 s each |
| PB-ludcmp | donor | 1 | 54 s |
| BOTS Floorplan | choice, phinix_par60, fixed60, fixed120, fixed240 | 5 | 900 s each |
| BOTS Health | phinix_par60, fixed60 | 2 | 900 s each |
| BOTS N-Queens | choice, phinix_par60, fixed60, fixed120, fixed240 | 5 | 900 s each |
| BOTS UTS | one, donor, donor_o3, one_o3, choice, fixed240 | 6 | 900 s each |

Seven other arm launches exited nonzero without a timeout: two HPCG, two BOTS FFT and three BOTS UTS. Other exclusions include missing exact references for small HPCG, both BOTS Health sizes and large UTS, the unavailable SQLite donor `-O2`, and nine Rodinia programs whose choice cannot run without a thread argument.
