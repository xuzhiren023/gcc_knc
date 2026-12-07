# S16-185 | When do repeated computations see identical inputs?

## Model before host measurement

One invocation at one source site is the accounting unit. The workload is serial.
Region share, native compare cost and S16-149 exclusive seconds are unknown.

| Term | Prediction and test |
|---|---|
| Baseline | Sum elapsed compute time on calls at this site. A call may do less work on a hit than on a miss. |
| Gross recoverable time | Sum compute time on the calls with byte-equal keys in the preceding 32 invocations. This is an optimistic ceiling for that history. |
| Runtime reuse | Subtract key construction, hashing, equality, history maintenance and copying results. Reject if costs exhaust the ceiling. Treat margins within 20% as unresolved. |
| Compile time | An invariant pure call can avoid both lookup and compute after the first execution. Require proof at the actual call edge. |
| Incremental | Price the cost to identify changes plus recomputation of their dependents, preserving original evaluation order. A whole-key hit rate alone cannot price this. |

The pamscale Lanczos tap should revisit coordinates for integer-ratio resizing. The genann ordered dots should usually see different weight bytes during training. In KPP the zero-coefficient WAXPY path already returns before reading either vector. Count its hits at their own cost. For Opus each reduction stage can exit partway through its output prefix.
The native lower bound, prediction-to-measurement ratio and whole-program Amdahl gain remain unknown without a priced native candidate and matching region seconds.

The N6 trace found 53,101 of 53,164 calls hit within 32. Test whether a direct-mapped 64-slot scalar cache repays probing on the staged axes. Compare paired host times for all list construction, including border handling. This optimistic scenario assumes a stable, masked FP environment and omits any required environment replay. Report exact output comparison and reject gains within 20% as unresolved.
For the C and B checks, predict many repeat transitions while emitting JSON text but little arithmetic to save, and few equal child chaining values at the live portable BLAKE3 parent reduction. Apply the same 32-invocation model.

## Host results, 2 December 2026

**One candidate merits follow-up.** In Netpbm the filter input changed on every call, yet 99.88% of tap arguments matched a recent one. A 64-slot scalar cache saved **0.00136–0.00138 s** building both weight lists for a 4096² to 1024² resize. Four alternating-order pairs measured 0.002652–0.002657 s ordinary and 0.001278–0.001297 s cached (2.04–2.08×). An untimed comparison checked every coefficient's bits and position. This is host coordinate replay with the staged dimensions and selected Lanczos function. Target GIMPLE still has two versions of the indirect call inside depth-two blocks. Native seconds and FP-environment equivalence remain open.

Each fraction below uses **all** invocations, including the first compulsory miss. The first count is equality with the previous invocation, the second with any of the preceding 32. Input and output sizes are bytes. Gross seconds sum compute time on the actual hits. Net seconds subtract measured key packing, hash, collision-checked comparison and ring stores on all calls. A negative value gives zero recoverable time for that policy. Restoring results at the caller, guards and invalidation would cost extra.

| Stratum and source line | Calls | Hits, previous / 32 | Rates, % | In → out | Compute ns/call | Gross s | Net s |
|---|---:|---:|---:|---:|---:|---:|---:|
| N6 pamscale.c 1100 | 53,164 | 0 / 53,101 | 0 / 99.88 | 8 → 8 | 60.95 | .003208 | −.000472 |
| N10 genann.c 239 | 3,000,600 | 0 / 4 | 0 / .00013 | 76 → 8 | 10.87 | .000000047 | −.2726 |
| N10 genann.c 265 | 2,250,450 | 0 / 3 | 0 / .00013 | 76 → 8 | 10.84 | .000000039 | −.2041 |
| S10 interpol_hydro.f90 363 | 19,708 | 388 / 5,111 | 1.97 / 25.93 | 44–1,284 → 16–512 | 467.41 | .001810 | −.004411 |
| H8 encode_pulses.c 113 | 2,020 | 561 / 1,314 | 27.77 / 65.05 | 68 → 36 | 12.98 | .00001685 | −.000537 |
| H8 encode_pulses.c 115 | 2,020 | 572 / 1,461 | 28.32 / 72.33 | 36 → 20 | 10.10 | .00001479 | −.000494 |
| H8 encode_pulses.c 117 | 2,020 | 588 / 1,636 | 29.11 / 80.99 | 20 → 12 | 8.41 | .00001371 | −.000489 |
| H8 encode_pulses.c 119 | 2,020 | 617 / 1,830 | 30.54 / 90.59 | 12 → 8 | 7.11 | .00001296 | −.000476 |
| C8 serializer.hpp 405 | 151,924 | 381 / 80,062 | .25 / 52.70 | 2–6 → 5 | 8.12 | .000643 | −.008878 |
| G2 corpus_Integrator.c 627 | 4,884 | 0 / 0 | 0 / 0 | 1,192 → 592 | 44.75 | 0 | −.002211 |
| G2 corpus_Integrator.c 632 | 4,884 | 3,256 / 4,069 | 66.67 / 83.31 | 8–1,192 → 0–592 | 13.94 | .00003206 | −.000727 |
| B2 blake3.c 335 | 71 | 0 / 0 | 0 / 0 | 169 → 72 | 268.69 | 0 | −.000249 |

The serial x86-64 Cygwin probes retain the original computation and compare output bytes on every hit. The fenced timestamp counter is calibrated against monotonic elapsed time per process. The minimum empty bracket is subtracted from aggregate costs. Timers and spills perturb short bodies. Cold storage and a general fixed-capacity ring inflate costs, especially for B2's 71 calls. Only the paired N6 measurements directly time skipping work.

N10 ran the seeded Iris training and evaluation (147/150 correct). Keys cover the active dot bound, bias, weights and input vector before activation. S10 completed the staged Sedov problem. Its key packs the active rows of five Fortran columns and `nn`, excluding inactive storage. H8 used Opus VOIP wideband at 12 kb/s on the two-second N12 PCM fixture, a host proxy. Each key records the input pair prefix through the first failure and the global pulse limit. Outputs include the return and only the written prefix, even when input overlaps output.

C8 used the staged JSON round trip. Its immutable decode table is fixed by the binary. The transition reads the old code point only on a continuation. G2 ran the generated five-day box model. For fixed unit stride and length 74, a zero coefficient reads neither array and writes nothing. B2 ran the records workload with portable compression, covering the child bytes, child count, key and flags. The selected implementation is fixed for each run. Pointer identity alone would have missed changed contents at these sites.

The S16-184 G2 WAXPY knc-twin 0.4.0 model reports `timing_prediction: OK`, `unvalidated_scenario_estimate`, functional exactness and 54 / 339 predicted core cycles for zero / nonzero coefficients with one context, fixed L1 and disjoint unit-stride vectors. Its adapter flagged scatter occupancy on an untaken path. This supports charging the cheap zero path at its own cost. Native measured time, bound utilization and prediction/measurement ratios are unknown. Source: S16-184 checkpoint b3aa9977, `docs/research/s16-184-small-loops.md`, Model.

## What the 68 caller nominations contain

S16-184 screened all 60 IDs. Its short-loop nominations in N/S/H/C/G/B order are 50/182/2/17/15/2 and its caller nominations are 18/28/6/12/0/4. The table covers every caller line. Fresh GCC-KNC 16.2.0-5 dumps cover all 32 caller source files (for C5, the workload TU including the header). Of 68 lines, 60 matched a statement or an inline diagnostic, eight had no location match. A line disappearing or an inner loop unrolling is insufficient evidence of hoisting. The same dumps include 41 of the 268 nested-loop nominations. The remaining 227 lack this second inspection.

| Program and caller lines | Compiler evidence, legality and execution on the named input |
|---|---|
| N6 coder 611,859 and subdivide 309 | Statistics I/O, frame state and recursive updates. Calls remain at 611 and 309. Location unresolved at 859. All 11 N6 seed sites are in other executables, giving zero calls and zero recoverable seconds in pamscale. |
| N6 pamtogif 418,422,426 and pnmtoddif 307,312 | Helpers inline. They advance reader or writer state. A constant tag still has to be emitted once per component. |
| N6 pamtopfm 220, pfmtopam 337, pamsistoaglyph 319 | Two inlined endian conversions use successive samples. The eye-separation call remains and reads the selected row. |
| N12 sox 2333,2406,2410,2485,2913,2915 and N13 minimp3_test 838 | Successful SoX rate conversion avoids all six usage/error exits. Five retain a call at depth zero, 2485 unresolved. The minimp3 driver returns from its retained self-test only with the test option. Zero calls and seconds for each on staged inputs. |
| S3 icosahedron 300,310 | Inlined nine-element copies to different matrix slots, respectively 16 and 20 per compute_matrices invocation. The generating matrix changes. Total workload invocations and byte repeat rates unknown. |
| S3 extern_gr 426 and relaxem 68 | The first live particle runs the exact tensor calculation at most once per enclosing call, then existing code copies the result. Location unresolved. Relaxation changes particles and consumes new accelerations. Line 68 retains loop-local state. Counts and savings unknown. |
| S6 ncmesh 2570,2609,2638 | First iterator index inlines and changes as the iterator advances. The two old-order lines are preprocessor alternatives excluded in the ordinary build, giving zero calls. Live-branch count unknown. |
| S6 ncnurbs 407,560,1774,2576 | Three retained orientation calls read face-specific vertices and allocate temporaries. SlaveEdgeToParent writes the edge mapping. The staged meshes have no NURBS section. No instrumented counts for these four. |
| S6 mesh 4163,4237,4321 | All three mesh-construction calls remain inside loops. Each adds geometry with new indices. Omitting these writes would change the mesh. |
| S10 tracer_utils 81,190, rho_fine 280,313,859, synchro_fine 52,188, move_fine 46,167, move_tracer 44 | Each has a retained in-loop call and **zero** measured invocations on Sedov. Operations move particles or deposit or synchronize grid data. |
| S10 interpol_hydro 375 and flag_formation_sites 579 | Both counted zero. Line 375 requires a different limiter selection and retains its call. No location match for Jacobi at 579. The live limiter at 363 is measured above. |
| S10 refine_utils 83,95 | Retained in-loop calls executed **1 and 8** times. Both take a grid from the global free list and update the mesh. One call gives zero hits. No complete read-set trace for the eight. Skipping allocation has zero legal recovery. |
| H1 bli_thrinfo 124,283 | Recursive freeing remains after unrolling. Recursive printing partially inlines. Deallocation and I/O preclude call elimination. Execution counts unknown. |
| H8 encode_pulses 113,115,117,119 | All four calls inline. The early-exit sums and overlapping buffers feed later stages. See the four measured rows. |
| C3 lodepng 1020,1053,1070,1086,1168,1188 and ImfDwaCompressor 2051,2096,2689,2738 | Six inlined bit readers advance the cursor. Four retained encoder/decoder calls mutate block state. The staged sphere has no input texture and writes PFM. These PNG and DWA paths have zero calls by workload construction. |
| C5 unicode 700 and C6 json11 690 | C5 decodes at an advancing iterator, unresolved in the staged inference TU. C6 retains parse_string inside the loop and advances parser/error state. Dynamic counts, hit rates and savings unknown. |
| B2 blake3 376 | The portable KNC build sets maximum degree to one, excluding the wider-only block at preprocessing. Zero calls. The live parent reduction at 335 inlines and produced zero hits on the host. |
| B4 pcre2grep 2246,2469 and B6 quickjs 21533 | Both retained ord2utf8 calls require non-ASCII UTF output and write the global utf8_buffer. Neither path runs with the staged ASCII pattern and options. The async-generator await inlines, mutates promise state and is unused by the synchronous staged JS module. |

Cross-TU controls linked genann and KPP with all four combinations of LTO and IPA pure/const at the par60 settings. Across the four driver sites (genann train/run and both KPP updates), **zero additional whole computations** proved invariant with either flag. LTO exposes the training body and specializes WAXPY, which still updates changing arrays. The ordinary genann TU shows the weight loads inside the dot. S16-111 recognizes call effects for parloops. It implements no hoist or CSE and directly unlocks zero here. Unmeasured corpus-wide effects remain unknown.

## Decisions

1. **Compile-time hoisting/CSE — no implementation go on current evidence.** Require an invariant callee binding and all read bytes invariant across intervening writes, including aliases and globals. Preserve control dependence, exceptions, errno and FP environment on every path. Volatile, atomic, I/O, allocation and observable synchronization block elimination. The four cross-TU controls offer no new qualifying site.
2. **Runtime reuse — hold implementation.** N6 leads on naive code and measured recoverable host seconds. The portable x64-oriented B2 and H8 checks add no positive seconds. No second stratum has a demonstrated net saving. A production key must include every observable input and variable range length, confirm equality after hash matches, and restore exactly the written bytes at the current destination. Require thread-private state, lifetime/alias proof and a stable callee. Exclude volatile/atomic effects. For strict FP, prove rounding, exception enables, flags and errno unobservable or preserve their full behavior, including traps. N6 verified output bytes alone.
3. **Incremental recomputation — no implementation go.** The G2 zero path and S3 first-particle reuse are already in the source. Other traces establish whole-key repeats but no priced unchanged subset with a proven dependency footprint. Require versioning across aliases and threads, exact writes and original FP evaluation order, flags, errno and side effects. No implementation ticket meets these gates.

**Reproduction and remaining scope.** From the ticket worktree use the bundled Cygwin Python via `tools/run.py`. Run `tools/devcorpus/repeat_static.py ../S16-184/.scratch/sites.tsv` and again with `--measured` for the three additional target locations. Outputs are `.scratch/knc-sites.tsv` and `.scratch/knc-measured.tsv`. Run `repeat_ipa.py` and `repeat_inputs.py PROFILE` in the same tools directory, keeping the worktree as the current directory. Profiles are N6, N6-price, N10, S10, H8, C8, G2 and B2. Logs are in `../_shared/S16-185/run-state/logs/s16_185_*.log`. For S10 the completed measurement is `s16_185_S10_workload-20261202-001606.log`. The earlier process truncated its namelist path and exited before simulation.

The 12 priced sites span all six strata. The other nominations, the remainder of the corpus beyond S16-184's lexical screen, and the additional dozen once onboarded still require coverage. Host fixtures differ in work and duration. No whole-program or cross-program sum is justified. S16-149 per-region seconds were unavailable. Join them by workload, source and inline context when released and count each exclusive interval once.
