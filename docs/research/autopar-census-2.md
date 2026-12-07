# Automatic parallelization on frozen s16base (7fabe5e308c)

By program, the innermost accepted loop covers **19.17 / 15.13%** of serial time (accepted / accelerated), while the outermost candidate itself was accepted / accelerated for **0.995 / 0.443%**. Pooled by serial seconds the respective shares are **3.87 / 3.65%** and **0.290 / 0.285%**. **Large-only coverage is 26.23 / 24.27% by program.** These are the 49 output-matched cases from 25 programs after the S16-78 native rechecks (94,461 samples, 1,352.454 serial seconds). S15-83 reported 12.3% accepted over 23 programs. The supplement projected 26.8% accepted and 24.6% accelerated.

Each view charges a sample once. The serial PC, inline stack, loop containment and outlined call site identify the outer candidate or the innermost accepted loop containing that PC. A compiled region counts as accepted even when its guard never passes. Each program has one vote divided equally among its valid sizes. In the pooled view each serial second has equal weight.

**Sample floor.** Flag any program/size with fewer than 20 serial PC samples pooled over its workloads. Keep the flags visible in the all-case table. Removing the 12 flagged small cases gives **25.18 / 23.48%** coverage by program and **3.87 / 3.65%** by seconds (37 cases, 25 programs). Fannkuch-small has one PC sample, spectral-norm-small two, atax-small five. Q6-small and nbody-small supplied zero. [Every case and sample count](../../.work/_shared/S16-64/profile-samples.tsv) · [Both views for each program](../../.work/_shared/S16-64/program-views.tsv)

**Seconds weighting.** HPCG-large supplies 711.065 s (52.6% of the pool). Without HPCG the shares are 7.75 / 7.34%. NPB-CG-large supplies 24.876 of 49.327 accelerated seconds (50.4%). The preliminary 10.52% used 49.69 accepted seconds out of 472.57 s. Including HPCG-large, both MilkyWay sizes and the corrected Jacobi-large profile brings the total to 52.34 out of 1,352.45 s (3.87%). HPCG's SYMGS sweeps contribute 483.157 of the 682.162 outer genuine-dependence seconds (70.8%), also 74.3% of the 649.928 s in the coverage view.

| Exclusive class (%) | Outer mean | Inner accepted mean | Outer seconds share | Inner accepted seconds share |
|---|---:|---:|---:|---:|
| Accepted and accelerated | 0.443 | 15.127 | 0.285 | 3.647 |
| Accepted, within 3% | 0 | 0.006 | 0 | 0.004 |
| Accepted and slower | 0.101 | 0.325 | 0.002 | 0.031 |
| Accepted, guard never passed | 0.451 | 3.714 | 0.003 | 0.187 |
| Genuine dependence | 24.803 | 14.178 | 50.439 | 48.055 |
| Conservative alias | 1.451 | 1.297 | 15.738 | 15.684 |
| FP reduction order | 2.781 | 2.781 | 6.536 | 6.536 |
| x87 rounding requirement | 0 | 0 | 0 | 0 |
| Control flow or early exit | 7.590 | 6.152 | 2.206 | 1.884 |
| Unsupported nest or privatization | 2.574 | 2.574 | 1.273 | 1.273 |
| Unknown call effects | 0.291 | 0.291 | 0.051 | 0.051 |
| Runtime limitation | 0 | 0 | 0 | 0 |
| Unprofitable by cost model | 0 | 0 | 0 | 0 |
| Unresolved refusal | 6.694 | 5.145 | 1.905 | 1.847 |
| No candidate at mapped line | 22.840 | 18.431 | 17.020 | 16.257 |
| Unresolved PC | 25.979 | 25.979 | 4.539 | 4.539 |
| Insufficient samples | 4.000 | 4.000 | 0.003 | 0.003 |

| Phase | Kernel | Setup | Verify | Harness | Outside attributed candidates |
|---|---:|---:|---:|---:|---:|
| Exclusive serial seconds | 990.149 | 51.806 | 2.636 | 16.256 | 291.607 |
| Program mean % | 38.81 | 1.75 | 0.16 | 6.45 | 52.82 |
| Seconds % | 73.21 | 3.83 | 0.19 | 1.20 | 21.56 |

**Largest refusals.** HPCG's backward and forward SYMGS sweeps (247.071 and 236.086 s) carry neighbor updates. Its SpMV rows (210.595 s) are independent given disjoint output. For Bullet removal, the three axes can be split with a disjointness proof. Each axis's edge swaps are ordered, and the enclosing object removals change the same cache and free list. The ranked table gives a physical or legal verdict for each candidate and its best alternative. [All 15 verdicts and exclusive seconds](../../.work/_shared/S16-64/refusal-verdicts.md) · [Candidate and parent IDs](../../.work/_shared/S16-64/candidate-hierarchy.tsv)

HPCG SpMV row 61 and ludcmp column 113 both report `FAILED: data dependencies exist across iterations`. SpMV rows need proof that the output is disjoint from indirect inputs. In ludcmp the dependent row at 105 encloses independent columns at 113, each enclosing an ordered sum at 114. MG resid and psinv both report `FAILED: it is not a part of reduction.` Fannkuch's permutation loop and Bullet's removeHandle edge-sort loop 3 report `loop is !single_dom_exit`. Fannkuch carries permutation state. Bullet's processCollision, walkStacklessQuantizedTreeAgainstRay and solver iteration loop 4 report `FAILED: number of iterations not known`.

**Milestone B.** An accelerated region took over 3% less time across its dispatches. One worker executes the outlined body directly without team startup. The 60-worker clock brackets the real `GOMP_parallel` call, including any team startup and join inside it. Whole-process launch, other phases and gaps lie outside that clock. Despite at least one accelerated site, parallel wall time increased for STREAM-small (94.7%), zlib-small (183.4%), zlib-large (4.6%), Q4-large (13.9%), PB-gemm-large (4.6%) and HPCG-large (3.2%). Smaller increases were Bullet-small (0.6%), Bullet-large (1.4%) and NPB-IS-large (0.6%). These are observed timings. Across 23 accelerated site/input rows the gain rests on a single dispatch (`passes=1` in the trip table).

**Milestone C.** Seconds below are exposure in the measured code, with shares of the full serial pool. Each refused row uses exclusive outer time. STREAM Copy uses the accepted inner time. Q2 includes time already covered by its nested batch. The separate 2× end-to-end target uses the eight large inputs in ADR-0020 population B.

| Ticket | Phase | Serial s | Pool % | Class and measured target |
|---|---|---:|---:|---|
| S16-72 | Kernel | 15.381 | 1.137 | Unsupported nest. MG resid and psinv reuse row scratch. |
| S16-73 | Kernel | 210.595 | 15.571 | Conservative alias. HPCG SpMV rows have disjoint outputs on this input. |
| S16-10 | Kernel | 4.775 | 0.353 | IS histogram and cursor scatter. The former has an unresolved dependence proof, the latter a shared cursor. Small pooled target. |
| S16-11 | Harness | 9.388 | 0.694 | Control flow. Q2 case driver includes accepted inner work. No independent clox dispatch stream established. |
| S16-13 | Kernel | 1.118 | 0.083 | STREAM Copy at 314 already accelerated. No measured refused Copy target here. |
| S16-14 | Kernel | 58.781 | 4.346 | FP reduction order. EP batch includes map and fold. Only the independent map is eligible. |

| Accepted site, large input | Source calls | Iterations | Guard pass / fallback | Dispatches | Median gap (ms) |
|---|---:|---:|---:|---:|---:|
| Bullet, solver line 898 | 316,689 | 1,997,069 | 100 / 4,059 | 100 | 0.008605 |
| tramp3d-v4, makeOwnCopy:6724 | unknown | unknown | 4 / 0 | 4 | 0.204132 |
| zlib, fill_window:197 | 255 | 8,355,840 | 255 / 0 | 255 | 4.100083 |
| Q2, batch:9 | 105 | 8,391,345 | 2 / 94 | 2 | 43.998607 |
| Q4, bench<4>:23 | 4 | 640 | 4 / 0 | 4 | 89.096328 |
| NPB-MG, mg3p at inlined zero3:1425 (child 11) | 1,320 | 114,360 | 5 / 25 | 650 | 0.007455 |

The trip table covers 1,161 accepted site/input rows. Of these, 934 have source iterations, 1,094 have guard totals and 1,160 have dispatch counts. All 53 repeatedly dispatched rows have same-site median intervals. Gap measures idle time since the previous region. Source calls count serial loop invocations. Blank cells lack evidence. In `detail-a1.json`, `views` stores class fractions for both weightings and both views. The class summary lists each displayed class and its raw labels, including the four pooled unresolved refusals. [All site counts and timings](../../.work/_shared/S16-64/trip-counts.tsv) · [Class mapping and percentages](../../.work/_shared/S16-64/class-summary.tsv)

**Correctness.** The original NPB DIFFERENT verdicts were a harness defect: logger map fragments entered the semantic comparison. The corrected strict production comparisons matched. MG's old serial gcov build separately changed the printed relative error at both sizes. The cause remains open under S16-64 lead answer 6. Its replacement integer counters matched on the card. [MG differences and retained evidence](../../.work/_shared/S16-64/open-findings.md)

HPCG-large passed the native result gate. Serial took 711.065087788 s and parallel took 733.957768354 s, with 35,733 serial samples. On small (16³), the native serial reference failed its residual tolerance once in the iteration-count check. Both counts were 50, the scaled residual mean was 2.21055e-42, and HPCG declared the run INVALID. The host also failed that check. The small case is excluded from both views, all means and the serial fallback count. Only the valid large case represents HPCG.

MilkyWay-large passed the strict type A comparison. Serial and automatic parallelization both returned -2456.554095852806768 and matched all seven likelihood components. Serial took 153.309789418 s, parallel took 153.647777563 s, and the serial profile supplied 15,371 samples. The dispatch trace was empty. The original guard/direct replay returned -2449.989773812328167 (EMD -121.045081611610044 versus -127.093774416832119). Guard/plain returned -2456.556972588247845. S16-78 identifies the assembler error in `cm_correction_by_comp` at nbody_mixeddwarf.c:703. Its branch fell through before the scatter completed all lanes (R27, p.595, verified early architectural specification). On the host, omitting the x shift for light particles 34 and 35 reproduced every guard/direct likelihood field. Omitting it for dark particles 398 and 399 reproduced guard/plain. Repairing the single branch displacement on the card restored byte-identical production stderr with the same input and FP options. No numerical exception was used.

S16-78 also identified a gather retry in the Jacobi-large serial reference and a forward mask guard in each Bullet guard build. The same MilkyWay guard served the small input. All four corrected rechecks passed on the card. Jacobi-large matched the full output array and supplied a new serial time (0.716273508 s), parallel time (0.273204218 s), and 35 serial samples. Corrected guard replays supplied 44 dispatches for Bullet-small, 408 for Bullet-large and zero for MilkyWay-small, whose stderr matched production byte for byte. The inventory traces all seven flagged build paths and five staged copies, including the diagnosis-only copy, to their census consumers. [Path-by-path impact](../../.work/_shared/S16-64/s16-78-impact.tsv)
