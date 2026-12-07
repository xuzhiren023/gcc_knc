# Which refused loops can GCC-KNC parallelize exactly?

**S16-109 · Frozen census, 1 December 2026.** The strongest remaining kernel opportunity is NPB-EP's outer batch loop. Each batch can generate its own random stream and prepare Gaussian pairs. Only the accepted contributions to the two FP sums need committing in serial order. Including callees gives **about 105 of EP’s 107.798 serial seconds** before eligibility and fallback. The same mechanism may apply to **up to about 150 of MilkyWay’s 168.809 seconds** in body-generation **setup**. A host inclusive profile confirms this call took 97.8% of process wall time on large and 47.1% on small. The KNC seconds remain inferred, and setup savings must be reported separately. For branchy code, the strongest case is an exact first-failure search in **verification**: 5.236 s in Q2 and 1.751 s in HPCG. Stateful VM/lexer dispatch accounts for 118.282 s, 98.7% in one clox instruction stream; no independent opcode stream was found.

**Scale of the opportunity.** The fixed census leaves **529.551 s** after subtracting 48.417 s in accepted children, 693.753 s in the two assigned HPCG mechanisms and 15.381 s in the delivered MG scratch sites from 1,287.101 classified seconds. Rank 1 could reach **roughly 40–50% on that scale** if the inferred KNC shares hold and the loops prove eligible. The inclusive estimate of up to 255 s is 48% of the frozen residual. The two quantities have slightly different boundaries: about 36 s of the EP estimate comes from unresolved library PCs outside the classified denominator. Counting only the original classified seconds gives about (69 + 150) / 529.55 = **41%** at the MilkyWay ceiling. These are gross opportunity estimates, not measured savings. For the ADR-0020 acceleration gate, EP is the kernel case; the MilkyWay setup and Q2/HPCG verification do not enter the kernel claim.

## Population and measurement

The census, the installed-release par60 study, M4 and the generality set overlap. The denominator counts each frozen S16-64 workload once. The historical par60 profile supplies a second view of source patterns, with its own input, binary, attribution rule and denominator.

| Development population | Membership in this report |
|---|---|
| S16-64 census | All 25 programs below. 65 output-matched serial workload captures in 49 program/size cases, including separate clox workloads. |
| M4 | HPCG, NPB-CG/EP/IS/MG, STREAM, SQLite, zlib, PB-atax/cholesky/gemm/heat-3d/jacobi-2d/ludcmp. All 14 appear in both census and par60. |
| S15-83 par60 | Those 14, Q1/Q2/Q4/Q6, MilkyWay-Nbody, Bullet, clox, fannkuch-redux, nbody, spectral-norm and tramp3d-v4. The installed-release report has usable shares for 23 of the 25. |
| S11-20 generality | The development drivers Q1, Q2, Q4 and Q6. Q1 and Q2 share a source family. Distinct drivers, benchmarks in one package and a source copied between programs are identified separately when weighing transfer evidence. |

The 94,461 serial PC samples and wall times come from the corrected s16base build `7fabe5e308c`. HPCG-small failed reference validation and is absent. The 12 cases below 20 samples remain in the denominator, including zero-sample Q6-small and nbody-small. A single sample can dominate the cap of a small program. Neither sealed units nor population V entered the analysis. [Frozen measurements and sample counts](autopar-census-2.md) · [Corpus membership and evidence rules](../adr/0020-automatic-whole-card-acceleration.md)

**Attribution.** For each workload, one PC hit has weight `times.one / samples` serial seconds. Start with the source-reviewed, outermost candidate in `reviewed-regions.tsv`, including its phase. Give it one primary pattern based on the operations inside its loop, splitting Q2 region 17 at its verified source lines. A region can contain other patterns. In particular, the EP batch contains a count, two FP sums and a conditional. It appears once. The crosswalk below covers all 330 sampled refused candidate records, including tiny regions, aggregated to 217 (program, region ID) pairs. IDs and candidacy belong to the frozen build. Large and small keep their own timings.

For the 230.181 s called `not a loop` in the raw file, expand the original `S83P` counts from `card/out/<program>-<size>.txt`. Use the serial binary named in `results/<build>@knc-ser.json`, `frames_at` and the function/line index in `attribute`. Retain frames with a source location that matched no outer candidate. Their workload totals reconcile to `detail-a1.json`. A source body can identify a search or a sweep even when the parloops index has no match. A library instruction alone cannot identify its dynamic caller. The **Inside** column counts the same seconds already inside a frozen accepted child, even if its guard failed. The ranked table preserves the original flat refusal buckets. The inclusive owner estimates below group callees with the invoking loop and are never added to the flat totals. Use the original `transfers` counts, splitting no-candidate transfers by their inline frames using the accepted-child matching rule. Subtract this column once when screening for additional coverage. [Attribution implementation](../../tools/s15_83.py) · [Region data](../../.work/_shared/S16-64/reviewed-regions.tsv) · [Per-workload weights and transfers](../../.work/_shared/S16-64/detail-a1.json)

**Installed compiler check.** On the host, compile 44 selected C, C++ and Fortran translation units across all 25 programs with `gcc-knc-16.2.0-5`. Reuse the large par60 recipe from each S16-64 `obj/build.log`, including source, language, target, include paths and size definitions. Replace optimized reporting with `-fopt-info-loop-missed`, compile to assembly, omit linking. STREAM uses `tools/corpus/stream_capture.c`, which includes the benchmark. These diagnostics help locate barriers. Many are vectorizer or loop-motion messages. The actual historical parloops verdict and candidate nesting come from the frozen `regions.json` and `.parloops2` files. The only new timing is the host-only inclusive call profile below. No card run was needed.

| Installed diagnostic location | What the source and frozen candidate establish |
|---|---|
| `ComputeSPMV_ref.cpp:68` and `ComputeRestriction_ref.cpp:51` | The compiler reports non-affine address evolution. An indirect **read** permits independent rows if stores are disjoint. In prolongation the indirect access is a **write**, requiring an injectivity/conflict check as well. |
| `ep.f90:160,188` and `randi8.f90:41,59–60` | Multiple inner loops and conditional control obstruct the Gaussian batch. The RNG is reported as a reduction used in the loop. Every intermediate state feeds an output, so a final-value reduction would be wrong. |
| `is.c:415,665,685` | A call to `randlc` clobbers memory in the report. Source identifies the seed passed by address. At 665 an indirect increment updates a counter. At 685 the old cursor chooses where the next element lands. Their exact parallel implementations differ. |
| `ludcmp.c:105–116` | The compiler reports consecutive inner loops, a varying inner trip count and control flow. At fixed row, columns below the diagonal read earlier column results. The upper columns read the completed lower part and write distinct cells. |
| `vm.c:546`, generated `parse_etc_passwd.c:202–203`, `nbody_mass.c:102,111` | Global-table mutation, lexer output to stderr, and calls to `log_rn` all produce memory-clobber diagnostics. The first two have observable effects. For the third the missing fact is the calling region and its FP/effect contract. |
| `btConvexHullShape.cpp:96–108` and `stream.c:287–288` | The diagnostics report complicated accesses and aliasing, respectively. The former carries a selected vertex and index. The latter illustrates why a vectorizer miss can coexist with an outlined loop. |

## Patterns ranked by serial seconds

**D** genuine dependence, **A** conservative alias, **C** control/early exit, **U** unresolved refusal (including untyped reductions), **F** FP reduction order, **P** unsupported nest/privatization, **K** unknown call effects, **N** no candidate at the mapped line. The last eight columns are disjoint **seconds**. Programs counts distinct census programs with positive weight. Inside is an overlapping annotation. A dash means zero at full precision.

| Pattern | Serial s | Pool % | Programs | Inside (s) | D | A | C | U | F | P | K | N |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Levels | 483.157 | 35.724 | 1 | 0.000 | 483.157 | — | — | — | — | — | — | — |
| SpMV | 210.595 | 15.571 | 1 | 0.000 | — | 210.595 | — | — | — | — | — | — |
| Dispatch | 118.282 | 8.746 | 3 | 0.000 | 116.757 | — | 0.011 | 1.514 | — | — | — | — |
| Math | 92.639 | 6.850 | 1 | 0.000 | — | — | — | — | — | — | — | 92.639 |
| Leaf | 80.057 | 5.919 | 11 | 0.419 | — | — | — | — | — | — | — | 80.057 |
| Map/fold | 58.991 | 4.362 | 2 | 0.000 | — | — | — | — | 58.781 | — | — | 0.210 |
| Fold | 31.573 | 2.334 | 6 | 0.000 | — | — | — | 1.953 | 29.620 | — | — | — |
| Iteration | 27.946 | 2.066 | 6 | 25.467 | 27.412 | 0.060 | 0.474 | — | — | — | — | — |
| Indirect | 26.653 | 1.971 | 4 | 0.010 | 11.162 | — | 0.266 | 2.586 | — | — | 0.010 | 12.629 |
| Search | 25.690 | 1.900 | 7 | 0.000 | — | — | 9.624 | 0.837 | — | — | — | 15.229 |
| Rows | 21.412 | 1.583 | 9 | 9.387 | — | 1.051 | — | 6.515 | — | — | — | 13.847 |
| Convergence | 20.199 | 1.494 | 2 | 0.000 | 19.776 | — | 0.157 | 0.266 | — | — | — | — |
| Scratch | 18.064 | 1.336 | 1 | 0.000 | — | — | — | 0.844 | — | 17.220 | — | — |
| State | 17.909 | 1.324 | 8 | 1.409 | 1.738 | — | 9.187 | 2.083 | — | — | — | 4.901 |
| RNG | 16.933 | 1.252 | 4 | 0.000 | 11.299 | — | — | — | — | — | 0.638 | 4.997 |
| Driver | 10.937 | 0.809 | 3 | 10.553 | 6.729 | — | 4.152 | 0.055 | — | — | — | — |
| Bins | 6.037 | 0.446 | 3 | 0.000 | 4.132 | — | — | 1.905 | — | — | — | — |
| Call | 5.701 | 0.421 | 7 | 0.148 | — | — | 3.092 | 2.569 | — | — | 0.040 | — |
| Extrema | 4.147 | 0.307 | 3 | 0.000 | — | 1.144 | — | 2.364 | — | — | — | 0.640 |
| Factor | 4.145 | 0.306 | 2 | 0.000 | — | — | — | — | — | — | — | 4.145 |
| Mask | 3.269 | 0.242 | 4 | 0.020 | — | — | 2.323 | 0.946 | — | — | — | — |
| Stencil | 1.878 | 0.139 | 3 | 0.765 | — | — | — | 0.990 | — | — | — | 0.888 |
| Case | 0.549 | 0.041 | 1 | 0.000 | — | — | 0.549 | — | — | — | — | — |
| Opaque | 0.260 | 0.019 | 1 | 0.239 | — | — | — | 0.260 | — | — | — | — |
| Checksum | 0.079 | 0.006 | 1 | 0.000 | — | — | — | 0.079 | — | — | — | — |
| **Total** | **1,287.101** | **95.168** | **25** | **48.417** | **682.162** | **212.850** | **29.835** | **25.765** | **88.401** | **17.220** | **0.687** | **230.181** |

Reconciliation to all serial wall time adds 3.928 s in directly accepted outer regions, 61.391 s with unresolved PCs and 0.034 s in zero-sample cases. An unresolved PC has no usable frame, while an N entry has a frame but no candidate. HPCG alone supplies 52.6% of the denominator. The same absolute savings would have different significance on a different workload mix.

**Ranking by program count.** Leaf 11, Rows 9, State 8, Search / Call 7 each, Fold / Iteration 6 each, Indirect / RNG / Mask 4 each, Dispatch / Driver / Bins / Extrema / Stencil 3 each, Map/fold / Convergence / Factor 2 each. Each remaining row occurs in one program. Leaf and Opaque are attribution limits. The reach of a compiler change can be much smaller than the reach of a pattern.

### Within two mixed parent regions

These subdivisions use the innermost matching source-file line from each serial PC’s inline stack after the original outer-candidate match. They are *inside* the ranked rows. Counts localize the sampled instruction; line motion or inlining can change which source operation receives the hit.

| Substage | Evidence from both sizes | Consequence |
|---|---|---|
| EP batch, region 11 | Of 58.781 s, 53.092 s fall on ep.f90:189–196 (predicate, transforms and bin selection), 3.925 s on :197–199 (bin write and the two sums), and 1.764 s on :188 (loop control). On large, lines 189–196 alone have 50.194 s. | A map before a serial fold targets a measured part of the region. Moving a binary64 store across the split, changing the rejected-pair path or losing serial exception behavior could still make it ineligible. |
| IS bucket ranking, region 27 | Of 0.932 s, 0.892 s fall on is.c:723–724 (per-bucket counting), 0.030 s on :731–732 (linear prefix), and 0.010 s on :715 (clear). The separate global histogram at :665–666 is 0.643 s; the moving cursor at :685–688 is 4.132 s. | A scan pass alone would miss almost the whole IS opportunity. A stable bucket scatter also has to reproduce intra-bin order and the post-loop cursors. |

## Inclusive ownership and phase

The flat table answers where a serial PC landed. The following estimates answer which loop a compiler would transform, including work in its callees. Each proposal charges shared work once.

| Owner and phase | Gross exposure across valid sizes | Basis and limit |
|---|---:|---|
| NPB-EP outer `k` loop, kernel, `ep.f90:160–205` | **about 105 / 107.798 s** (about 7.8% of the entire census) | Region 11 owns 58.781 s directly and calls vranlc (10.441 s). The serial executable maps put 1,802/5,090 large samples (35.907 s) and 238/640 small samples (2.371 s) in libm. Source and mapped samples at :193 identify the hot log call; attributing library PCs to this caller is an inference. The sum if all those PCs belonged to it is 107.499 s. About 105 s is the screening estimate, allowing for other callers and work outside the batch. |
| MilkyWay `dist_fun → gauss_quad(fun,…)`, body-generation setup | **up to about 150 / 168.809 KNC s**, inferred | The source path runs from nbGenerateMixedDwarfCore through vel_mag and dist_fun to :529 in nbody_mixeddwarf.c. The loop at :133–166 calls the integrand three times per interval. It reaches potential/density and gamma routines and their log_rn, exp_rn and pow_rn calls. The 92.639 s in those three callees, 25.058 s in the gamma fold and 19.776 s in gamma convergence are evidence for this owner. They receive no separate proposal credit. Other callers can reach the same functions. |
| Q2 region 17, verification inside the case driver | **5.236 / 9.951 s** (52.6%) | Serial inline frames at q2.cpp:35–36 contain 525/998 large hits (5.220 s) and 5/9 small hits (0.016 s). All belong to region 17; none falls in an accepted child. Move these seconds from Driver to Search. The remaining 4.152 s include initialization, case handling and printing. |
| HPCG CheckProblem, verification | **1.751 s** | Region 16 verifies a row and its neighbors with ordered assertions. With Q2 this makes 6.987 s of gross first-failure exposure. Both sites are reported separately from kernel acceleration. |

**EP exactness.** Give each batch private x, t1–t4, l, kk and the other seed/index temporaries. Compute its skip-ahead seed exactly as in the serial loop, generate the original uniform sequence, and retain the acceptance condition before evaluating log/sqrt. Private qq bins can merge in any order when the domain bound proves all integer-valued FP counts stay exactly representable (below 2⁵³ suffices). Buffer t3 and t4 at their original working precision and commit **each accepted pair** to sx and sy in serial **(k, i) order**. Per-batch partial sums change rounding. Preserve observable FP flags, traps, errno and timer calls, or take serial fallback. This is category A. Grouping the FP sums as ordinary parallel reductions is category B under explicit upstream reassociation options.

**MilkyWay exactness.** Generate the abscissae, step-size transition and termination decisions in their original FP order. Workers may evaluate independent integrand calls from that sequence; commit all three weighted terms to intv with the serial grouping and precision. Resolve the function pointer and the active get_potential switch arms, including their callees’ effects. Buffer the rare mw_printf warnings in gcf/gser and emit them in original call order where deferral is equivalent; retain serial execution for other effects or observable traps. Workers must inherit the x87 control word set by crlibm_init in nbody/src/main.c:178 and preserve the observable FP environment. Leave the random draws and rejection loops in body generation ordered.

**Host inclusive call profile.** With the pinned stock source and the corpus host `-O2 -ffp-contract=off -fno-strict-aliasing` recipe, bracket just the dynamic call at nbody_mixeddwarf.c:529 with a monotonic clock and accumulate elapsed nanoseconds across calls, including all descendants. Both arms used the corresponding S16-64 Lua input, histogram, seed and arguments. The reference was the uninstrumented S14-56 host executable. All eight printed likelihood fields matched exactly for each input.

| Host input | Calls | Inclusive quadrature s | Profiled process wall s | Inclusive share | Reference wall s |
|---|---:|---:|---:|---:|---:|
| Small | 584 | 1.414 | 3.001 | 47.1% | 2.684 |
| Large | 5,964 | 13.773 | 14.088 | 97.8% | 14.150 |

This single serial host pair per size confirms the caller dominates the large case and shows why the large share should not be applied to small. It does not measure KNC cycles, transformed eligibility or a speedup. The ~150 s KNC estimate remains a static call-graph interpretation of the card samples. ADR-0020 reports this as setup even if it improves process wall time. [Host profile and exactness log](../../.work/_shared/S16-109/run-state/logs/s16_109_mw_host_edge-20261201-031907.log) · [Frozen EP and Q2 sample split](../../.work/_shared/S16-109/run-state/logs/s16_109_owners-20261201-031607.log)

## Which transformations preserve the result?

Sizes are engineering estimates in changed compiler/runtime lines for a focused implementation reusing parloops and its fallback. They exclude qualification on programs, are not additive across related rows, and do not constitute ticket budgets. “A” requires the same observable behavior: dependencies including RAW, WAR and WAW, scalar evaluation and rounding points, contraction, exception state, traps, memory effects, exits and result order. Preserve them both in the outlined region and at chunk boundaries. A serial fallback is necessary whenever a proof or guard fails. [Numerical categories](../adr/0022-numerical-transformation-categories.md) · [Default FP contract](../adr/0003-fp-defaults-and-division.md) · [GCC option semantics](../adr/0023-gcc-compatibility-zero-additional-learning.md)

| Pattern | Source shape, legal technique and conditions | Rough size / prior work |
|---|---|---|
| Levels | HPCG forward and backward in-place sparse sweeps use newly written and old neighbors. A inspector/executor builds separate directional dependencies, honors the sweep barrier, preserves row FP order, and rechecks structure/alias validity on reuse. Multicoloring changes the solver (C). | Existing two-ticket runtime/compiler effort, roughly 1,000–1,400 lines together. S16-79, S16-107/108. |
| SpMV | HPCG reads sparse neighbors, writes one output per row. A guarded row ownership with unmodified inner product, including its last rounding. S16-101 reports 39.5× kernel including guard, 1.433× wall and an exact valid solver at 104³. | Already assigned/implemented under S16-73/101. Hundreds of lines per increment, zero new credit. |
| Dispatch | clox bytecode updates IP, operand stack, globals and GC. SQLite VDBE branches update registers, cursors and transaction state. Q6 consumes a variable-length lexer state and emits records. A case bucketing requires independent input items, disjoint outputs and identical observable order. A record batch around Q6 would need ordered diagnostics and first failure. | About 400–800 for an independent-item specialization. No legal per-opcode bucket demonstrated. S16-11 is about an enclosing call loop. |
| Math / Leaf | Math locates MilkyWay’s log, exp and pow routines. The gauss_quad call graph reaches all three. Leaf includes other arithmetic, container access, output, malloc/GC and straight-line tails. Attribute their cost to a parallel map only where the active caller and effects can be established. | No standalone library change. Include the call-effects work in rank 1. |
| Map/fold | EP batches and MilkyWay quadrature have independent expensive calls and a short ordered FP accumulation. A PS-DSWP separates preparation from ordered commit. Preserve serial operand precision, active predicates, FP control and exception behavior throughout. See the owner and legality analysis below. | 350–650 for the ordered map/fold plus 200–500 for a bounded interprocedural effects extension where needed. S16-14. A tree fold requires B authorization. |
| Fold | HPCG dot, CG/MG norms, STREAM verification and Bullet means contain ordered accumulations. A across independent outputs or pure contributions; an ordinary dot product may spend too much time in the fold to benefit. MilkyWay’s 14-term gammln keeps its original FP induction and sum inside the caller. | 250–500 for independent outputs. No standalone gamma target. S16-14/80/95. |
| Iteration | CG residual iterations, spectral-norm power iterations, nbody time steps, Bullet simulation steps and successive MG levels consume the preceding state. A only for independent work *within* a step or a dependency-preserving staged pipeline. The existing children already cover 25.467 of 27.946 s. | 300–650 for a specific nested-stage extraction. No defensible generic shortcut through the time dependence. |
| Indirect | Indexed increments, tree assembly, shared bodies and sparse ordered inserts. A pairwise-disjoint tile, conflict inspector or dependency levels must consider reads as well as writes and keep serial order on conflicts; S15-111 proposes ordered commit. A per-key FP atomic addition alone can reorder results. | 400–800 for one guarded family; broader scheduling needs separate compiler/runtime tickets. |
| Rows | One output row, column, element or axis per task. Regular initialization, GEMM, part of ATAX, upper LU columns, HPCG restriction and Bullet's three-axis removal are examples. A split at the proven output dimension; keep per-output order, alias checks, and phase boundaries. Bullet's two walks within an axis still mutate the same edges; three tasks alone are a poor team. | 250–500 using existing dependence tests, loop versioning and outlining. S15-93, S15-117/125, S16-73. |
| Search | clox hash probing, B-tree lookup, byte comparisons, Bullet trees and verification exits. A bounded read-only range can reduce the **first index**, carrying its serial payload; ties use original order. Prove later reads safe, including bounds, traps and object lifetime. Hash lookup must preserve tombstone/empty-slot semantics. A pointer-chasing next node, writes before exit or observable diagnostics rule out simple speculation. | 200–400 for first-hit; 450–800 for buffered ordered effects. S15-111 is a precedent for bounded commit, not a solution to arbitrary exits. |
| Convergence | MilkyWay gcf/gser and Bullet contact solvers need previous values to compute the next state and stopping condition. Preserve each solve’s test, grouping and diagnostic order. MilkyWay’s parallel opportunity is across integrand evaluations in gauss_quad; the continued fraction and series themselves stay serial. | No standalone gcf/gser transformation. Call-effects work belongs to rank 1. |
| Scratch | MG residual, smoother, restriction and interpolation reuse row temporaries. A privatize after same-row definition-before-read, no escape/live-out, and proof of disjoint outputs; preserve the scratch producer’s FP order. S16-72 already delivered the 15.381 s residual/smoother target, 3.12× exact process improvement on class A, MG-only. Remaining 2.683 s gross are restriction/interpolation, with strided coverage and alias obligations. | Existing S16-72. Estimate 150–350 for a bounded strided extension. |
| State | Fannkuch carries permutation and counter state; zlib carries dictionary/codes and stream position; Bullet swaps edges, partitions and mutates caches; SQLite merges and edits pages. A requires an exact composable boundary state or proved disjoint instances. Stable integer unranking might split fannkuch; copying its temporary does not split its generator. Independent compressed blocks that change output bytes fail exactness. | No common bounded-state implementation established. 300–650 for a single proved block summary; zero additional coverage inferred. |
| RNG / Checksum | EP and MG use masked integer multiplication mod 2⁴⁶; IS implements an integer-valued generator in split FP arithmetic. A compose block transitions in iteration order, jump to the exact seed, generate the original local sequence and final state. Prove IS intermediate precision, seed domain and consumer conversions. Adler carries two modular sums and block length; CRC uses a different linear operator over GF(2). | 200–400 for a single-state affine summary, 100–250 more for wider state/proved recognition. S15-109. Adler has 0.079 s; no separately sampled CRC recurrence. |
| Driver | Q2 allocation, case sequencing and printing remain in Driver. Its separately sampled inner verification is Search. Q4 times/checks matrix cases. STREAM trials overwrite input for the next trial. Preserve allocation/exception behavior, cross-trial data and the prefix of output before failure. | 300–600 for a restricted ordered driver. S16-11/13. STREAM’s 6.729 s already transferred to accepted children. |
| Bins / prefix | IS rank:665 counts bins, :685 advances per-bin cursors to scatter, :709 includes local counts and cumulative ranks. Full verification decrements cursors. CG setup and zlib code-length counting also index bins. A private counts plus merge if integer ranges are proved; stable scatter needs per-block counts, ordered exclusive prefix and local in-order writes. A user-visible general linear/affine prefix requires emitting **all** prefixes, not just the total. | 200–400 for bounded bins (S16-10); 350–700 for stable scatter including scan (S15-109). In IS the plain cumulative loop accounts for 0.030 s inside Bins (three samples on large, none on small; 0.0022% of the pool, one program, application cap 1.003×). |
| Call | Q1 writes one pixel per ray but calls through recursive/virtual hit code; clox markTable mutates the shared gray stack; Bullet invokes callbacks; HPCG allocates rows. A interprocedural mod/ref and escape summary or devirtualized version, disjoint write sets and identical failure/exception effects. The presence of a call is insufficient. | 200–500 for a restricted extension to existing mod/ref or S16-11. |
| Extrema | Bullet support vertex/cache lookup and bounding boxes, HPCG max residual, MG ordered top/bottom ten. A reduce value and original index for simple min/max/argmin. Respect first/last winner, initial value, NaN behavior, signed zero and observable exceptions. Top-k needs stable local lists and a proved tie-preserving merge. | 150–350 for a scalar plus index; 300–550 for bounded top-k. Most of Bullet’s small fixed cases pay little per dispatch. |
| Factor | Lower triangular LU and Cholesky read freshly factored entries. A wavefront or skew by a proven dependence vector, with ordered dot products and barriers; at fixed LU row the *upper* columns instead belong to Rows. A block factorization that regroups products would need separate numerical authorization. | 450–800 for one regular affine family. S15-117/125 address independent-output alternatives. |
| Mask | Conditional writes to body data or table entries, predicate counts, and contact filtering. A if-conversion within independent iterations, privatizing eligible temporaries. A packed output needs an exact prefix of predicate counts; calls or potentially faulting operations must remain predicated. Check repeated body pointers, marking effects and all shared counters. | 150–350 for a masked independent store; about 350–650 for compaction. S16-10/11 overlap the proof obligations. |
| Stencil | PB uses alternating grids with true dependence **between** half-steps; spatial outputs within a half-step are independent. Tramp flux/update bodies read field views and write a cell, sometimes with a conditional neighbor offset. A parallel planes or tiles with barriers; guard view aliasing and halo extent. An in-place stencil needs real wavefront order. | 200–450 for regular disjoint planes; roughly 450–800 for wavefront/skew. Keep the two-grid and in-place cases distinct. |
| Case | MilkyWay `nbMapForceBody:169` switches on the **same** potential type for every body. A unswitch/hoist once, then prove independent output and call effects for the active arm. Distinct *per-element* cases could use stable partitions with scatter-back and ordered effects, but no sampled region establishes an independent such stream. | Reuse GCC unswitching; 150–350 for guarded outer calls. Estimate 400–800 for varied-case partitioning, with zero evidenced net coverage here. |
| Opaque | Tramp domain/view construction is inlined at header helpers; some candidate blocks could not be uniquely matched. The remaining sites have too little evidence to establish the specific carried state. | No implementation estimate until the owner loop and memory effects can be proved. |

## Model and implementation order

For an application/size or fixed mix of launches, let T be its serial wall time, E its exclusive pattern seconds, I its accepted-child seconds, and q the fraction of the remainder that is legally eligible and actually takes the parallel path. Count only the eligible substage. Then covered seconds are H = (E − I)q. Under regional speedup s and added non-overlapped cost O, predicted wall time is T − H(1 − 1/s) + O. Even infinite speedup cannot remove the other T − H seconds. The application table below uses the looser exposure cap T/(T − E) so it also describes rejected serial shapes; it is deliberately optimistic. It combines valid sizes using their measured seconds. An infinite cap just means every sample in that mix landed in the same parent.

| Model term | Evidence and use |
|---|---|
| Work, measurement, unit | One complete frozen serial launch per input/workload, 1,352.454 s total. The sample weights estimate seconds; there are no repeated measurements of these proposed changes. |
| Conditional lower bound | For fixed work and eligibility, T′ ≥ T − H even with unlimited regional speed. The fold’s original accumulation chain, a prefix’s local generation and a factorization’s row dependencies impose further span. |
| Resource costs | Buffer traffic and ordered consumption for maps, seed setup per block for RNG, guard/dispatch cost per output slice for Rows. Stage fractions, cache traffic, critical-path cycles and effective team sizes for a new pass are unknown. No single-core assembly variant or same-scope candidate measurement exists here for a twin prediction or utilization ratio. |
| Evidence standard | For generality, show unchanged-source firings on the motivating program plus **three others**, or **67.623 eligible serial seconds** after fallback (5% of this pool). Measure exactness, wall gain and small-input safety. A static match on four programs is a reason to try that route. It supplies zero verified new firings. |

Rank below uses **expected covered serial seconds per changed line** under explicit screening assumptions. The fractions are scenarios for deciding what to investigate; current measured eligibility, fallback and savings for each new mechanism are unknown. Reject or reorder a proposal when measured firing fractions or implementation costs reverse the order.

| Rank and mechanism | Coverage/line scenario | Evidence required to justify implementation |
|---|---|---|
| **1. Parallelize the outer map; commit FP terms in order** (S16-14 plus interprocedural call effects) | About 105 s gross in the EP kernel alone. At 70% net eligibility, 73.5 s / 750 compiler and runtime lines = **0.098 s/line**. At 50% the estimate drops to 52.5 s. The 67.623 s share route is plausible if at least **64.4%** of EP’s inclusive estimate qualifies after fallback. MilkyWay setup receives zero kernel credit. | Demonstrate the exact outer-batch transformation and measure eligible dispatch seconds, producer buffers, ordered-consumer cost and fallback. The host profile confirms the active MilkyWay call chain; prove its effects and measure transformed eligibility separately. HPCG dot, MG norm, Bullet means and STREAM verification are transfer checks; flat Fold seconds do not increase the EP estimate. |
| **2. First-hit search with exact failure behavior** | Q2’s bounded verification loop and HPCG CheckProblem give **6.987 s in two programs**, all in verification or its harness. At 60% eligibility, 4.19 s / 300 lines = **0.014 s/line** (200–400 lines for a restricted implementation). | In Q2 reduce whether any component fails; if failure identity is required, reduce the lexicographically first element, component and predicate. In HPCG keep the first failing assertion and its source-specific diagnostic; preserve the successful nonzero count. Prove bounds, absence of observable speculative faults/FP exceptions, and identical short-circuit effects, or fall back/replay in order. Leave Q2’s case printing and allocation outside. These two examples do not by themselves pass the reach or share gate. |
| **3. Optional: own an output dimension and preserve its inner reduction** (S15-117/125, S15-93) | LU upper columns 3.934 s and GEMM kernel lines 0.757 s give **2.35 s / 350 lines = 0.0067 s/line** at 50% eligibility. Q4’s C outputs sit inside its 0.055 s Driver row, outside this estimate. | Recover the owning dimension in upper LU, GEMM and ATAX, check the Q4 traversal variants, and preserve the order and precision of each reduction. Use aliased Q2 buffers and lower triangular columns as fallback controls. Accepted children already cover most Gram setup. |

**RNG summaries are an alternative to third place.** Rank 1 already owns EP’s 10.441 s in vranlc. The remaining candidates are MG (0.868 s) and IS (5.596 s). At 75% and 25% eligibility respectively, that is **2.05 s / 300 lines = 0.0068 s/line**. IS needs a proof that its split FP arithmetic implements the same integer seed transition, generated sequence and final seed at every block boundary. Without IS only 0.65 s remains in this scenario. CG’s callee-only samples and zlib’s distinct Adler algebra receive no credit here.

For scale, at regional speedup 4 with zero added overhead, a 70% eligible share of EP’s roughly 105 s would give **52.67 s (2.05×)** from 107.798 s across both sizes; a 50% share gives **68.42 s (1.58×)**. If 60% of Q2’s 5.236 s check qualified at the same speedup, the harness would take **7.595 s (1.31×)** from 9.951 s. These scenarios are unmeasured.

**Why the other large rows stay off the shortlist.** Even with every VM instruction attributed to dispatch, a single instruction-pointer recurrence supplies no independent item stream. Of the 25.690 s Search row, 15.207 s is clox probing, with no probe-length distribution showing enough work to amortize a team. A generic ordered-commit runtime would add buffering and replay to these short, dependent walks. Each of mask, extrema, bins, the sampled stencils and factorization is below 0.5% of the pool on its own. Stable scatter, prefix and if-conversion warrant targeted hypotheses, but the census supplies no basis for claiming most refused seconds are exactly removable. CRC and a genuinely independent varied-key switch have **zero separately attributed seconds and programs**. The 0.549 s fixed-case loop and 0.079 s Adler loop are different operations.

## Source cross-check against the installed-release par60 population

S15-83 printed each workload's mapped loops at or above 2% of its serial samples. It often chose an inner loop where S16-64 charges an enclosing candidate. This is a crosswalk for those historical hot sites. The percentages in this section are local to the S15-83 workload. None enter the pooled ranking. “Outside” and “noloop” entries supply no historical loop identity. [Historical per-workload sites and dump reasons](../../.work/_shared/S15-83/report.md) · [Build and class inventory](../../.work/_shared/S15-83/census.md)

| Programs | Historical locations and source interpretation |
|---|---|
| HPCG, CG | SYMGS :67/72/86/91 and SpMV :62 split ordered inner row folds from Levels/SpMV. CG :522/623 are sparse row products inside a carried solver. The older 93.5% at :522 cannot be added to the 24.693 s S16-64 outer iteration. |
| EP, IS | EP :188 map/fold and vranlc :57 RNG. IS :459 RNG; :634/665/685, :549 bucket count/cursor scatter, local ranking and verification. The header/definition line can describe a much larger loop. |
| MG | :609/615 resid, :538/544 psinv and :700/708 restriction are producers/consumers of row scratch. :1145 selects coordinate extrema, :955 is a strict norm, and vranlc :57 is RNG. |
| Six M4 PolyBench programs | ATAX :79 row fold then :81 ordered updates to y; :37 accepted initialization. Cholesky :49 and LU :61 are setup Gram products; Cholesky :93 and LU :107 are dependent triangular work, LU :114 consumes independent upper-column results in fixed k order. GEMM :93 is per-output work. Heat :75/85 and Jacobi :76/79 are alternating stencil phases. GEMM :60, heat :52 and Jacobi :53 contain output calls. |
| STREAM, SQLite | STREAM :459 checks deltas with an ordered fold; timed Scale/Add/Triad were accepted in the old run. SQLite :93920 is the VM, :76575/76331 B-tree searches, :103669 first differing byte, :104153 the stateful sorter merge. |
| zlib | deflate :1921/1984, trees :902 and inffast :79/107/249 carry coding, output or dictionary state. deflate :1395/1452 search the match chain. adler32 :99 is an integer checksum despite the old FP-reduction label. Sliding-window copy sites :192/198 were taken. |
| Bullet | Contact conversion at btManifoldPoint.h:93, solver traversal at btAlignedObjectArray.h:148, cone/twist :319 and processCollision :238 involve shared bodies or callbacks. The quantized-tree walk at btAabbUtil2.h:218 is a dependent search. Proxy creation at btAxisSweep3.h:53, removal at :953 and island building at array header :285 mutate shared state. The old accepted soft-body loops supply no new refusal weight. |
| clox | Across nine workloads vm.c:397/477 are the VM and its opcode switch. :347 closes a stateful upvalue list. table.c:36 is hash probing, :207 marks entries, memory.c:56/86/106/273 participates in shared garbage collection and sweep. Table resizing at :87 sometimes outlined. Nine workloads count as one program. |
| fannkuch-redux, nbody, spectral-norm | Fannkuch :22/40/45/61 carries the permutation, reversal and checksum state; the scratch copy is nested. nbody :28 carries positions/velocities between steps. Spectral-norm's historical hot row operations were taken; its S16-64 outer power step carries the prior vector. |
| tramp3d-v4 | :1447 ReductionKernel is an FP fold. :15406 MultiArgKernel traverses field views; :1587, :4677 and :4649 appear in assign, pressure and directional momentum-flux operators. Validate the underlying field strides, neighbor set and overlapping views before parallelizing cells. Header line :1587 also appears in a different, already accepted expression kernel. |
| MilkyWay, generality set | MilkyWay :167 is convergence, :100 is an inlined gamma fold. Q2 common.h:16 is the result predicate; std headers :922/133 are array setup, q2.cpp:9 the alias-sensitive batch, :28 a constructed reference and :22 an accepted case. Q1 and Q6 lack usable old shares; Q4's old samples were all outside. Their S16-64 cases and current source supply the evidence in this note. |

## Per-application Amdahl bounds

Each entry is **gross exclusive serial seconds / maximum application speedup (×)** for that one pattern alone. For example, 4.079/1.006 means that eliminating all sampled HPCG dot-product time would save at most 4.079 s and move total HPCG wall time by only 1.006×. Apply the model above to estimate a particular size, fallback rate or finite regional speed. The caps include accepted descendants. NPB-CG Iteration has 24.693 s gross, of which 24.599 s are already inside accepted children; its 6.970× cap leaves only 0.094 s of incremental exposure. For the inclusive rank-1 owner estimates, the corresponding gross caps are about 38.5× for EP at 105 s and 9.0× for MilkyWay at the 150 s setup ceiling. Both are sensitive to the inferred share and ignore serial commit costs. Do not multiply the caps. Distinct M4 and generality memberships do not duplicate the exposure.

| Application | Serial wall s | Pattern seconds / application cap |
|---|---:|---|
| HPCG | 711.065 | Levels 483.157/3.120, SpMV 210.595/1.421, Fold 4.079/1.006, Iteration 0.139/1.000, Indirect 2.468/1.003, Search 1.751/1.002, Rows 2.109/1.003, State 0.199/1.000, Call 0.139/1.000, Extrema 0.040/1.000, Mask 0.040/1.000 |
| MilkyWay-Nbody | 168.809 | Math 92.639/2.216, Leaf 30.478/1.220, Map/fold 0.210/1.001, Fold 25.058/1.174, Indirect 0.010/1.000, Rows 0.010/1.000, Convergence 19.776/1.133, State 0.030/1.000, Call 0.010/1.000, Case 0.549/1.003 |
| NPB-CG | 28.829 | Fold 0.019/1.001, Iteration 24.693/6.970, Indirect 3.012/1.117, Rows 0.066/1.002, State 0.029/1.001, RNG 0.028/1.001, Bins 0.009/1.000 |
| NPB-EP | 107.798 | Leaf 0.040/1.000, Map/fold 58.781/2.199, RNG 10.441/1.107 |
| NPB-IS | 11.662 | RNG 5.596/1.922, Bins 6.016/2.066, Mask 0.010/1.001 |
| NPB-MG | 21.320 | Leaf 0.010/1.000, Fold 0.482/1.023, Iteration 0.060/1.003, Rows 0.794/1.039, Scratch 18.064/6.548, RNG 0.868/1.042, Extrema 1.005/1.049 |
| PB-atax | 0.516 | Rows 0.471/11.363 |
| PB-cholesky | 4.338 | Leaf 0.068/1.016, Rows 3.829/8.522, Factor 0.342/1.086 |
| PB-gemm | 0.934 | Leaf 0.031/1.034, Rows 0.767/5.606 |
| PB-heat-3d | 0.606 | Leaf 0.040/1.071, Stencil 0.332/2.217 |
| PB-jacobi-2d | 0.740 | Leaf 0.043/1.061, Stencil 0.575/4.486 |
| PB-ludcmp | 12.131 | Rows 8.289/3.157, Factor 3.803/1.457 |
| Q1 | 0.219 | Call 0.028/1.145 |
| Q2 | 9.951 | Search 5.236/2.110, Driver 4.152/1.716 |
| Q4 | 0.617 | Driver 0.055/1.098 |
| Q6 | 0.954 | Dispatch 0.011/1.012 |
| SQLite | 5.408 | Dispatch 1.514/1.389, Leaf 2.300/1.740, Search 0.554/1.114, State 0.339/1.067, Call 0.085/1.016 |
| STREAM | 7.499 | Fold 0.367/1.051, Driver 6.729/9.741 |
| bullet | 77.020 | Leaf 21.000/1.375, Fold 1.567/1.021, Iteration 0.335/1.004, Indirect 21.164/1.379, Search 2.874/1.039, Rows 5.077/1.071, Convergence 0.423/1.006, State 11.614/1.178, Call 3.357/1.046, Extrema 3.102/1.042, Mask 3.209/1.043 |
| clox | 173.530 | Dispatch 116.757/3.057, Leaf 24.992/1.168, Search 15.207/1.096, State 2.929/1.017, Call 1.883/1.011, Mask 0.010/1.000 |
| fannkuch-redux | 1.738 | State 1.738/∞ |
| nbody | 2.122 | Iteration 2.103/116.002 |
| spectral-norm | 0.616 | Iteration 0.616/∞ |
| tramp3d-v4 | 2.761 | Leaf 1.057/1.620, Search 0.020/1.007, Call 0.199/1.078, Stencil 0.971/1.542, Opaque 0.260/1.104 |
| zlib | 1.269 | Search 0.048/1.039, State 1.031/5.320, Bins 0.011/1.009, Checksum 0.079/1.066 |

## Frozen region lookup

Join the IDs below on **program, size, region** in the S16-64 tables. Restrict to positive-weight refused rows in the source-reviewed table. Each listed ID has the pattern shown in every size where it received such weight. Q2 region 17 is listed once under its Driver parent; within that ID, q2.cpp:35–36 is charged to Search in both sizes. IDs from different programs are unrelated. A dash means all classifiable exposure for this program came from N PCs. The hierarchy retains the original filename, source line, enclosing and outlined loop names; the reviewed table retains each workload’s reason, phase and seconds. [Candidate hierarchy](../../.work/_shared/S16-64/candidate-hierarchy.tsv) · [Reviewed rows](../../.work/_shared/S16-64/reviewed-regions.tsv)

| Program | Pattern and original region IDs |
|---|---|
| HPCG | Levels 66/68, SpMV 64, Fold 17/18, Iteration 7/10, Indirect 60/92, Search 16, Rows 62/119, Call 83/84/150, Extrema 61, Mask 124 |
| MilkyWay-Nbody | Fold 622, Indirect 767, Rows 319, Convergence 617/619, State 666, Call 398, Case 544 |
| NPB-CG | Fold 6, Iteration 7, Indirect 30, Rows 25/35/45, State 43, Bins 20 |
| NPB-EP | Map/fold 11, RNG 15 |
| NPB-IS | RNG 10, Bins 14/18/20/27, Mask 15 |
| NPB-MG | Fold 7, Iteration 95, Rows 11/48/50/79, Scratch 29/54/58/85, RNG 112, Extrema 74 |
| PB-atax | Rows 4 |
| PB-cholesky | — |
| PB-gemm | Rows 12 |
| PB-heat-3d | Stencil 9 |
| PB-jacobi-2d | — |
| PB-ludcmp | — |
| Q1 | Call 27 |
| Q2 | Driver 17 |
| Q4 | Driver 80/97 |
| Q6 | Dispatch 7 |
| SQLite | Dispatch 2171, Search 906/909/1663/1671, State 25/26/771/774/829/831/1730/1758/1766, Call 6/835/1722 |
| STREAM | Fold 9, Driver 19 |
| bullet | Fold 154/156/974/976/984, Iteration 595, Indirect 571/1108/1136/1195, Search 426/981/982/1014/1101/1742, Rows 83/161/173, Convergence 815/823/1664, State 36/37/133/135/165/420/429/643/649/897/898/905/945/986/1201/1203/1227/1732/1734, Call 169/172/177/194/249/396/399/575/576/1013/1109/1118/1119/1140/1141/1144/1234/1658/1663, Extrema 152/390/391/404/941/942/989/1677, Mask 167/568/572/574/580/592/598/944/1192/1196 |
| clox | Dispatch 53, State 32, Call 51, Mask 50 |
| fannkuch-redux | State 1 |
| nbody | Iteration 12 |
| spectral-norm | Iteration 25 |
| tramp3d-v4 | Search 1125/1131, Call 523/534/570/989/1806/2920/2980, Stencil 2038/2053/2075/2088/2101/2114/2127/2161/2176/2189/2226/2308/2321/2334/2346/2358/2473/2486/2499/2512/2525/2538, Opaque 400/2539/2552/2564/2588/2602/2617/2629/2642/2672/2684/2697 |
| zlib | Search 33, State 37/43/88/136/151/152, Bins 123, Checksum 7 |

### Locating the N seconds

Use the innermost resolved source function from each no-candidate inline stack, except where the Bullet rule explicitly uses its outermost frame. This table gives the full classification rule for the N column. Other mapped lines stay in Leaf, including setup, I/O, function boundaries and arithmetic where the sampled stack does not establish loop ownership.

| Program | Assignment and limits |
|---|---|
| MilkyWay-Nbody | Math is log_rn 34.484 s, exp_rn 29.762 s and pow_rn 28.393 s. Map/fold is gauss_quad at :133–166 (0.210 s). The remaining 30.478 s include cored_pot 6.479, gammln outside the mapped fold 5.450, get_potential 3.494, gcf outside the mapped convergence loop 2.985 and cored_den 2.226. These are the flat locations for the inclusive gauss_quad estimate. The gamma routines remain serial within each parallel integrand. |
| clox | findEntry/tableFindString → Search (15.207 s); sweep/adjustCapacity → State. The remaining 24.992 s include tableGet 7.274, valuesEqual 5.371, tableSet 2.570 and allocation/GC/call helpers. A type switch inside a value comparison supplies no independently dispatched loop. |
| Bullet | Outermost resolveSingleConstraintRow* → Indirect (12.629 s in body-pair solver helpers, including inline vector arithmetic); innermost convexHullSupport → Extrema (0.640 s); innermost sortMinDown/sortMaxUp/sortMinUp/sortMaxDown → State. Other 21.000 s are Leaf. The two solver-body references can alias across calls; no conflict-graph width follows from their samples. |
| PB-ludcmp, PB-cholesky | init_array → Rows. LU kernel :113–119 → Rows (3.934 s); remaining LU kernel and Cholesky kernel → Factor. The lower LU kernel contributes 3.803 s, Cholesky kernel 0.342 s. The bulk of the Gram-product setup is already covered by accepted children. |
| Other PolyBench | kernel_gemm and kernel_atax → Rows. The latter includes both row dot products and column-owned y updates with an ordering constraint. kernel_heat_3d and kernel_jacobi_2d → Stencil. All output/capture code → Leaf. |
| HPCG, NPB, zlib | HPCG ZeroVector and ReplaceMatrixDiagonal → Rows; FillRandomVector uses shared rand → State. NPB-IS/CG/MG randlc or randlc_ → RNG; IS alone has 4.958 s in that callee, without an observed return address establishing the generating loop. zlib longest_match → Search, pqdownheap → State. |
| Remaining programs | SQLite's 2.300 s are scattered among B-tree, record, pager and sorting helpers (largest sqlite3BtreeInsert 0.180 s). Tramp's 1.057 s are field, expression and view helpers. NPB-EP/MG residual lines remain Leaf. The other programs have no N weight. |

For a concrete overlap check, the accepted children of STREAM trial :307 account for all 6.729 s of that parent; Q2’s accepted children account for 3.791 s, all in the 4.152 s Driver portion of region 17. Its 5.236 s Search portion has no accepted-child overlap. PB-ludcmp’s no-candidate PCs include 4.268 s already in an accepted child, versus 3.804 s for PB-cholesky. These are examples of why recognizing more source shapes cannot directly be translated into a coverage claim.

**Evidence paths.** The corrected reference captures, binaries and dump hierarchy are under `.work/_shared/S16-64/`. S15-83's published 2% sites are in `.work/_shared/S15-83/report.md`. The fresh host diagnostic jobs, no-candidate replay, accepted-child overlap and line-attributed EP/IS substages are logged under `.work/_shared/S16-109/run-state/logs/` with names beginning `s16_109_missed`, `s16_109_stream_missed`, `s16_109_frames`, `s16_109_nested` and `s16_109_stages`. The successful STREAM job used compiler stderr after the compiler rejected a named dump destination. The host call profile is linked with its measurements above. This ticket changed no production code and used no card time.
