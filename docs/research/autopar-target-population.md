# Automatic threading target population

S16-65 freezes the unit, input, source mode, timing boundary and denominator for ADR-0020 amendment 1. The selection uses serial profiles, source structure and fixed work. Collection for S16-64 was still in progress on 2026-11-28. Further samples can improve attribution within a row. They cannot add or remove a row. The prospective compiler baseline is GCC-KNC `7fabe5e308c` in `gcc-knc-16.2.0-s16base`. GCC 5.1.1 is a separate comparison.

## A. General panel

Keep the 44 S16-41 programs at both S15-90 sizes (88 cases), including the programs with explicit source teams. Add the six S15-83 programs outside that panel with a nonzero ordinary parloops taken count in its compiler dump. This is a coverage rule for A. The resulting denominator is **50 programs per size**. One program can have several workloads or manual versions. It still gets one vote. Preserve small inputs, serial fallbacks, unprofitable teams, wrong results, unavailable arms, timeouts and launch failures.

| S16-41 family | Members at both sizes |
| --- | --- |
| PolyBench/C 4.2.1 beta | gemm, atax, cholesky, ludcmp, jacobi-2d, heat-3d |
| Science and libraries | STREAM 5.10, NPB 3.4.2 CG/EP/MG/IS, HPCG 3.1, zlib 1.3.1, SQLite 3.46.1, MilkyWay-Nbody |
| Development drivers | Q1, Q2, Q4, Q6 |
| BOTS | alignment, concom, fft, fib, floorplan, health, knapsack, nqueens, sort, sparselu, strassen, uts |
| Rodinia | b+tree, bfs, cfd, heartwall, hotspot, hotspot3D, lavaMD, lud, nn, nw, pathfinder, srad_v1, srad_v2 |
| S15-83 additions | clox, nbody, fannkuch-redux, spectral-norm, tramp3d-v4, bullet |

The original 44 use the sources, defines, inputs, seeds and arguments of the S16-41 head panel. For BOTS and Rodinia use the S15-57 manifest and S15-90 small overrides, including required team arguments. Source-parallel panel-only arms retain their historical label and denominator wherever the ticket does not call for a fresh A2 arm. In particular, Rodinia LUD 2048² with verification has separate LU and verification phases. S16-66 located 99.98% of the matched wall saving outside the LU timer. [Panel](whole-card-panel.md) · [Input recipes and exact selectors](../../tools/s15_90.py) · [S16-66 audit](autopar-claims-audit.md)

For the six additions use S15-63's source pins and S16-64's two workload definitions. clox uses its nine timed scripts at the original bounds and the small bounds in S16-64's `card/clox-small/*.lox`. The conformance suite is a check. nbody uses 1,000 / 1,000,000 steps, fannkuch-redux 7 / 10, spectral-norm 100 / 1,000. tramp3d-v4 uses 2 steps on 16³ / 10 on 32³ with the same cartvis and density parameters. Bullet uses all seven demos, 10 / 100 frames per demo with `NO_TIME`. clox is pinned at `4a840f70`, the three Benchmarks Game sources at `40296663`, and both LLVM test-suite sources at `2919e551`. [Source pins and work definitions](../../tools/s15_63.py)

## B. Research population

Use the **large** input of a whole simulation, solver or NAS benchmark with (1) at least one second of one-worker wall time on that input, (2) a substantial numerical computation in the serial profile or existing program timers, and (3) source evidence of manual parallel work or independently owned outputs in the computation. For this freeze, substantial means at least 10% of serial time in useful numerical work, including application initialization. Where the new census is incomplete, use the original serial profile. No team time, speedup, dispatch count or successful output comparison is an inclusion criterion. The automatic arm must execute the serial source path. The small input of every selected program remains in A and gets its own speedup.

Eight large cases meet the rule. Report the four NAS cases as benchmark workloads within B and the other four separately as well. The membership column below identifies independent outputs or existing manual code. It makes no claim that a compiler can legally or profitably split every enclosing loop.

| Program and frozen large input | Serial evidence and parallel structure | Computational phase and exact comparison with serial C |
| --- | --- | --- |
| NPB-CG class A | A1 attributed 24.05 of 28.07 s to the `conj_grad` row loop. The hand team assigns whole rows and retains inner sum order. | Timed inverse-power iterations and CG solves. Matrix generation and warm-up are setup. Keep every residual, zeta and verification record. Compare final vectors for the S15-91 hand-team comparison. |
| NPB-MG class A | A1 attributed 10.88 + 4.46 of 21.24 s to `resid` and `psinv`. Source OpenMP privatizes scratch for independent grid lines. | Timed multigrid cycles and their required residual computations. Exclude generated input, warm-up and the result check. Keep norm, printed error and verification. |
| NPB-EP class A | A1 attributed 55.51 of 101.42 s to the batch loop. Its manual team distributes batches. The final FP sums constrain accumulation order. | Gaussian generation, binning and sums. Exclude warm-up and the call to `verify`. Keep pair count, both sums, every bin and verification. |
| NPB-IS class A | A1 attributed 4.10 of 11.56 s to the key-count loop alone. Integer counts admit private histograms. | Timed rank iterations. Classify partial verification inside `rank` and final `full_verify` as verification. Synthetic key generation and the warm-up rank are setup. Compare retained rank output and successful verification. |
| HPCG 3.1, 104³, rt=0, one CG set | S15-83 serial 709.94 s, with 28% in the SpMV row loop. Each row writes one output. The ordered smoother remains in the workload. | The fixed benchmark CG set with its multigrid preconditioner. Separate matrix generation, reference calibration, validation tests and report generation. Require a valid run, identical scaled residual and iteration counts, and the same fixed work. |
| tramp3d-v4, 32³, ten steps | A1 attributed 1.415 of 2.587 s to computational regions. Field assignments update distinct mesh cells and the source contains OpenMP evaluators. | Required mesh/field initialization plus time stepping. Report initialization separately within useful work. Compare the complete non-timing numerical output byte for byte. The upstream tolerance is an additional program check. |
| bullet, seven demos × 100 frames | A1 attributed 29.74 of 64.07 s to computational regions. Each demo constructs its own physics world and advances it over ordered frames. Ray queries also have per-ray result slots. | Include `initPhysics` and frame simulation. Separate printed progress and benchmark profiling. Compare the frozen frame output and successful exit. That oracle covers progress only and does not establish equality of internal body states. |
| MilkyWay-Nbody, 400 bodies including 36 light, seed 65477096 | S15-83 serial 153.27 s, with 15% in FP reductions. Source OpenMP assigns gravity outputs by body. S16-66 confirmed the guarded source path. | Include physical model construction, mass/likelihood computation and evolution. Separate Lua/input loading, benchmark logging and output comparison. Require the identical formatted likelihood on the same checkpoint-free input. The oracle has the precision of that output. |

The NPB small controls are class S. HPCG small is 16³ with rt=0. MilkyWay small is 40 bodies including four light, with the same seed, histogram and S15-90 workunit parameters. Use the frozen S15-90 NPB sources and generated class parameters, HPCG's recipe including its `ComputeResidual` clause fix, and the panel's patched MilkyWay source. Use the unchanged S15-63 LLVM large sources for Bullet and tramp3d. A1 times above are serial sample attributions scaled to wall time. Unmapped PCs remain unresolved. [Corpus recipes](../../tools/corpus.py) · [S15-83 serial profile](s15-83-serial-shape.md) · [S15-91 hand sources and flags](../../tools/s15_91.py)

The other cases have explicit reasons. clox, SQLite and zlib exercise interpreter, database or compression state without a documented substantial independent numerical output region in these inputs. The BOTS and Rodinia panel recipes exercise explicit source teams and have no matched directive-free A2 recipe in this ticket. The purpose-built kernels below stay in C even when they occupy nearly all serial time. This assignment keeps a fast microkernel and a failed application visible in their respective denominators.

## C. Mechanism kernels

Report both sizes of the following independently. None contributes to B's 2× target.

| Units | Small / large work | Phase and exact result |
| --- | --- | --- |
| PB-gemm, atax, cholesky, ludcmp, jacobi-2d, heat-3d | Small dimensions capped at 64, time steps 10 where present. Large gemm 512³, atax 4096², cholesky and ludcmp N=512, Jacobi 512² × 100, heat 64³ × 40. | Time the named kernel. Synthetic `init_array` is setup. Materializing and comparing the complete binary live-outs is harness/verification. |
| STREAM | 65,536 / 16,777,216 elements per array, 20 iterations | The four streaming operations. Split warm-up, validation and three-array capture. Compare validation and array bytes. |
| Q1, Q2, Q4, Q6 | Image 32×24 / 128×96, vector batch cap 257 / 1,048,576, BLAS dimension multiplier 1 / 4, nine-record parser passes 1 / 4,096 | Rendering, the batch operators, matrix multiplication variants or parsing respectively. Split reference generation, checks and formatting from the operation even when the driver's timer encloses both. Use each driver's complete result payload. |
| nbody, fannkuch-redux, spectral-norm | The Benchmarks Game sizes in A | Advance bodies, enumerate permutations, or run matrix/vector iterations. Keep printed energies, checksum and maximum flips, or norm respectively. |

The optional rectangular S15-91 hand-team demonstration belongs only to C if quoted. Its sizes are not extra applications or extra votes. The held-out set is outside all three populations.

## Source-mode check

Source inspection found OpenMP in NPB (including Fortran sentinels), HPCG, STREAM, MilkyWay's `nbody_grav.c`, and tramp3d-v4's evaluators (e.g. line 19539). PolyBench's six computational sources have no such directive, but their common `utilities/polybench.c:119` guards a cache-flush team with `_OPENMP`. The scan of the development Q drivers and their relevant library sources, zlib, SQLite, clox, the three Benchmarks Game units and Bullet found no source OpenMP directives. The full BOTS and Rodinia source-parallel panels retain their existing classification.

For A–E and donor H-autopar, keep directives inactive, including in support files. Use the serial recipe with an explicit final `-fno-openmp` for source-sensitive units, including after `-mphinix`, plus `HPCG_NO_OPENMP` for serial HPCG. Preserve Fortran conditional-compilation lines in their serial state. Before timing, check effective options, preprocessed workload/driver code and Fortran directive handling for the actual builds. A bundle that changes the source path must be marked confounded. G and H-source use the corresponding explicit OpenMP or identified hand implementation. Record their source differences, work and numerical oracle. S16-66's single-launch controls and S16-41's verdicts remain historical evidence.

## Timers and aggregation

* **Computational phase** is useful application initialization plus the algorithm. Record those two durations separately. Setup constructs benchmark fixtures or warms caches. Verification reruns a reference, compares answers or checks invariants. Harness includes logging, capture and result serialization. Keep a separate unknown residual when a timer or sample cannot assign it. Charge each interval once, including checks nested in a nominal kernel timer.
* **End to end** reports the full invocation from launch to exit, including input handling, all setup, verification, output and teardown inside the process. Also report staging/transfer and the corresponding inclusive elapsed time when measured, with reuse per job identified. A process clock alone cannot establish host-to-card elapsed time.
* At both sizes preflight exact results before timing. Use exclusive jobs and four fresh launches per available arm in forward, reverse, reverse, forward order over the entire arm list. Report median and min–max for each scope. Require positive times, matching work, successful verification and exact output throughout. A zero-resolution timer cannot support a phase ratio.
* Within each program and size choose the exact E configuration with the lowest median launch-to-exit time, retaining its identity for **both** reported ratios. Show the best fixed E and runtime-chosen E separately, with observed placement. Speedup is `T_C / T_E`; also give `T_E / T_C` explicitly when reporting normalized time. Show C2/C flag effects, G/E comparisons, and `(T_C − T_E) / (T_C − T_G)` separately by scope wherever G is faster than C. Keep negative captured savings.
* For each scope give the equal-program geometric mean of speedups, with coverage. For clox first take the geometric mean over its nine matched scripts. The B target uses large-input end-to-end application invocation times for **all eight** rows, alongside their phase geomean and the unfiltered A small and large distributions. If any required pair is missing or inexact, the full statistic is unavailable. A verified-subset statistic names its numerator, denominator and missing cases. A measured exact fallback contributes its measured ratio.
