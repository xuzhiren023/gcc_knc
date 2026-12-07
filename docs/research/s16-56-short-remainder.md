# S16-56 short-loop and remainder costs

## Model

The unit is one completed call on one hardware context. For an aligned 31-element three-array add, int32 and FP32 have one full vector and 15 remaining elements. FP64 has three full vectors and seven remaining elements. The distinct seven-tap FP64 case accumulates seven products into one output in source order. This reproduces the short convolution inner-loop shape. The paper does not supply its original source or a per-kernel worker count. Its speedups are hypotheses here. [R13, §§III and VI.D, pp. 1152, 1155–56, reported, production status unspecified](icc-knc-inventory.md#c1-masked-short-loops-and-remainders)

| Term per call | Inputs and estimate before native timing |
| --- | --- |
| Useful work and traffic | Addition executes N independent adds and consumes 3 × N × element width logical bytes. At N=31 this is 372 or 744 bytes. Each aligned array covers two or four cache lines respectively. Convolution reads 112 bytes and writes eight, with an ordered sum. Transfers beyond L1 and live program shares are unknown. |
| Scalar alternative | Count entry, complete scalar groups, any unrolling, address updates, branches and return. Include the cost of reaching the scalar copy. A single leftover after full vectors requires two scalar inputs, one add and one output. Actual instruction costs depend on type and selected instructions. |
| Masked alternative | Charge mask construction or constant materialization once per distinct mask, guarded reads and writes, arithmetic, address/control work and retries on the selected memory form. In the saved S15-72 FP64 scale assembly, lines 54–85 contain a shifted mask, a stack round trip and three mask-register moves, followed by gather, multiply, scatter and both retry branches. This older loop also broadcasts a scalar argument. |
| Entry and alignment | For each candidate subtract peeling for alignment and gaps before computing the remainder. Charge the prologue, dispatch and scalar fallback on each reachable path. The timing probe covers promised alignment, common one-element displacement, and three different displacements. |
| Issue and predicted time on a related trace | knc-twin 0.4.0, `card-7120-measured`, one context, `../_shared/S15-72/t.s:6`, complete `scale_f64` at N=7. With a base eight bytes into a line, seven FP64 lanes touch one line. The exact output check passed. Status `ok` for both commands. Of 51 dynamic instructions, the minimum 26 issue events give **51 core cycles** (`conditional_bound`). Core issue, L1 port and gather occupancy terms are 26, 11 and 7 cycles. The 35-cycle dependency figure is cold-start. The simulated schedule takes 39 issue events and **109 core cycles** (`unvalidated_scenario_estimate`). |

The trace has no unsupported instruction forms. The assembly adapter reports a missing generic `occupancy.scatter_cycles_per_line`; simulation uses the profile's context-specific scatter model. The twin reports 34 context cycles limited by issue spacing, 23 by dependencies, five by x87 serialization and four by the store interlock. It assumes L1 data and instructions, predicted branches, lowest-pending-line gather/scatter completion, no encoding or padding costs for assembly input, and one-cycle mask operations. Both summaries retain the full assumption list, calibration status and the statuses of individual parameters in `.scratch/scale-{bounds,simulate}/summary.md`. The model's issue interval follows `thread_issue_interval` (R01 pp. 19, 23–24, verified architectural description, stepping unspecified). [Machine inputs](knc-machine.yaml)

The candidate should prefer a scalar single-element leftover and favor masked execution when it replaces a near-full scalar tail with two predicated reads and one predicated store. An unknown trip count or displacement raises the cost of mask construction and may add retry branches. The probe compares the frozen compiler's generated alternatives to find where this prediction breaks. It covers aligned 31-element adds, the ordered seven-trip convolution, and fixed and runtime bounds for each access contract. A roughly 20% band is appropriate for interpreting the twin on these unvalidated shapes. Native measurements decide closer cases. A regression with an assumed profitable choice falsifies that choice for the measured form.

The measured share, native time, term/time ratios, candidate cycles and whole-program gain are pending. The scale trace supplies a reference for entry overhead. `.work/_shared/S16-56/tools/stage.py model` (measurement scaffolding, kept outside the repository with `probe.c`) computes separate bounds and predictions from linked add and convolution probes, with their exact inputs and return paths. No matched candidate or baseline native result exists in this ticket yet. For share p and regional speedup s the whole-program estimate is 1/(1−p+p/s).

### Linked diagnostic probes, before card timing

Each cell gives the **conditional bound / predicted core cycles per call** from knc-twin 0.4.0. All 56 bound and simulation runs returned `ok`, with exact outputs and empty unsupported lists. The four builds use frozen GCC-KNC `7fabe5e308c` at `-O3`. The scalar arm disables tree vectorization; the full-vector arm disables partial vectors; the last arm requests partial vectors and disables the leftover threshold. These are diagnostic arms for understanding the existing compiler.

| Region and bound | Frozen defaults | Scalar | Full vectors only | Partial vectors requested |
| --- | ---: | ---: | ---: | ---: |
| int32 add, fixed 7, 64-byte-aligned | 15 / 38 | 22 / 73 | 22 / 73 | 15 / 38 |
| int32 add, fixed 7, unknown alignment, operands shifted 4 bytes | 21 / 39 | 22 / 73 | 22 / 73 | 21 / 39 |
| int32 add, fixed 31, 64-byte-aligned | 19 / 44 | 189 / 317 | 49 / 156 | 19 / 44 |
| FP32 add, fixed 31, 64-byte-aligned | 19 / 43 | 189 / 410 | 95 / 174 | 19 / 43 |
| FP64 add, fixed 31, 64-byte-aligned | 25 / 58 | 189 / 410 | 55 / 98 | 25 / 58 |
| FP64 convolution, fixed 7, ordered sum | 45 / 73 | 45 / 73 | 45 / 73 | 45 / 73 |
| FP32 add, runtime 7, unknown alignment, operands shifted 4 bytes | 53 / 95 | 49 / 102 | 51 / 107 | 55 / 94 |

The model uses the linked instructions from function entry through return, one context on `card-7120-measured`, fixed L1 data, hot instructions and predicted branches. Shifted arrays in the two seven-element adds still fit in one cache line each. The timing class is `unvalidated_scenario_estimate`; the bound class is `conditional_bound`. Mask/merge costs, pairing of the encoded instructions, dependencies, and any gather/scatter retry loops apply on each executed path. The caller's dispatch and clock reads are outside the modeled function. Calibration status, assumptions, limiting constraints and parameter evidence by path are in `.scratch/<arm>-<function>-{bounds,simulate}/summary.md`. The wrapper log is `../_shared/S16-56/run-state/logs/s1656_probe_model-20261127-225657.log`.

The frozen compiler already realizes the large predicted gains for fixed 31. For int32 at 7 the parent assembly uses two masked loads, a register-only `vpaddd` and a masked store. Its register add can execute all lanes safely. All 18 fixed-bound parent assembly checks pass with the corrected memory-mask scan. The model ranks the runtime FP32 arms within the predeclared 20% band, and the ordered convolution has identical predictions. The next decision depends on measured crossovers, including whether ordinary `-O3` takes a slower alternative. Native times and measured utilization ratios remain unknown.

## Compiler decision and evidence needed

### First card comparison and runtime model

Job `claude-a5b3ffcaf3c54ea7a7b00c48fa3c477c` completed all correctness checks and five timed rounds per arm on CPU 1 (4 KiB pages, reported clock 1238.094 MHz). Parsing the card output gives 110 cases × four arms × five samples. The 31-element aligned constant adds already benefit from masking. There are five constant cases where the frozen median exceeded the best alternative by over 2%. At int32 N=7 scalar/full-vector-only took 32.41 ns versus 37.27 aligned or 35.65 shifted/mixed for frozen. For FP64 mixed alignment at N=15 and 31, full-vector-only took 59.13 and 82.61 ns versus 65.61 and 93.14 for frozen. Shifted addresses change which cache lines a partial access touches. Those measurements establish the ordering; isolating the contribution from each instruction requires separate evidence.

The following complete-call runtime traces use the model profile and cache assumptions above. Entries give **bound / predicted core cycles / measured median ns**. All 32 twin runs returned `ok` with exact outputs and no unsupported forms. Bounds are conditional and predictions are unvalidated for these shapes.

| Runtime region | Frozen | Scalar | Full vectors only | Partial vectors requested |
| --- | ---: | ---: | ---: | ---: |
| Aligned int32 add, N=1 | 21 / 35 / 30.85 | 13 / 23 / 22.75 | 15 / 28 / 24.37 | 47 / 75 / 66.47 |
| Aligned int32 add, N=7 | 51 / 98 / 80.19 | 49 / 83 / 89.90 | 51 / 88 / 63.19 | 47 / 75 / 66.42 |
| Aligned FP32 add, N=7 | 53 / 96 / 84.23 | 49 / 102 / 106.90 | 51 / 107 / 79.37 | 47 / 75 / 67.23 |
| Shifted FP64 ordered convolution, N=7 | 68 / 141 / 108.55 | 53 / 111 / 80.18 | 57 / 117 / 82.61 | 73 / 150 / 109.33 |

On the frozen int32 N=1 path, the twin executes 22 instructions, including four conditional branches and a jump. The scalar arm executes 14 instructions and two conditional branches. Neither sets up a vector mask. At N=7 the frozen int32 path executes 52 instructions: three entry/count branches, a jump, four mask moves and three zero-mask guards. The FP32 path has the same branch and mask counts in 53 instructions. Using partial vectors directly reduces both paths to two count/control branches, two mask moves and three guards, but makes int32 N=1 much slower. For aligned N=17 the full-vector-only median beats frozen for all types, by 4.05 ns for int32 and FP32 and 8.10 ns for FP64. Check length-one leftovers after a full vector separately from a whole short loop.

The runtime convolution has the clearest missed decision. On frozen's N=7 path, the full-vector check and leftover threshold precede three mask moves, two `vgatherdpd` operations with two retry tests, `vmulpd … {%k3}`, a product-vector spill and eight `faddl` instructions. The scalar path executes seven `fmull` and seven `faddp` operations in order. Frozen's five-run range is 108.520–111.588 ns, scalar's is 80.179–80.181, and full-vector-only's is 82.610–106.097. Before candidate timing, predict that selecting scalar cleanup while retaining full-vector iterations will approach the full-vector-only arm (1.31× from the measured medians). Its trace bound/prediction is 57/117 cycles; frozen's bound/time and prediction/time ratios are 0.51 and 1.05 using the reported clock. Unknown application shares preclude a whole-program estimate.

The parent's cost dump for this convolution prices the masked vector body at 148, the prologue at 4, and a scalar iteration at 20 in GCC cost units. Even seven scalar iterations cost only 140 before dispatch. The generic estimator reports seven iterations, but the later versioning pass installs the fixed four-iteration cutoff. For aligned int32 and FP32 adds GCC reports 16 for the vector body, 4 for the prologue, and 16 per scalar iteration. The target needs to charge the GPR mask construction and guarded/retrying memory forms and pass the resulting threshold to versioning. The opt-in comparison retains the measured frozen arm and uses the same candidate compiler for on/off. Per-case medians and ranges are in `.scratch/probe-summary.tsv`; raw output is in `../_shared/S16-56/probe.out`. The runtime twin wrapper log ends in `s1656_runtime_model-20261127-235226.log`.

The proposed KNC target parameter is `--param=knc-short-loop-cost=1`. The paired off arm uses `--param=knc-short-loop-cost=0` on the same build and retains the existing cutoff. Start with 0 as the default. Ordinary `-O3` enablement depends on the four-arm card comparison, the unrelated programs and the applicable whole-card rows. Both settings preserve an explicitly supplied `vect-masked-epilogue-min-niters` value.

The existing KNC backend has a common legality check, a known-remainder calculation, and `ix86_knc_short_masked_loop_p` and `ix86_knc_masked_epilogue_p` in `gcc/config/i386/i386-knc.cc`. The known-remainder rule uses the C6 x87 cutoff. The runtime threshold in `tree-vect-loop.cc` versions eligible scalar copies using one parameter. Reuse these decisions and the vectorizer's cost accounting. Preserve the memory-access legality checks, explicit threshold overrides and ordered FP reductions. S15-95 still owns the two-iteration solver reproducer.

The slot-2 candidate refines single-vector runtime epilogues with contiguous references. It charges twelve additional scalar instructions per initial `while_ult` mask, two per memory reference for the mask move and control test, and the indexed-access cost above the existing unaligned-move cost when alignment is unknown. The generic model already accounts for the scalar body, dispatch, peeling and ordered reduction. Versioning uses its computed iteration threshold for these priced candidates. For the measured convolution the additional body cost exhausts the full vector's modeled savings (parent 148 versus 8 × 20), so the prediction is scalar cleanup and a retained full-vector main loop. For elementwise adds the estimated crossover can move while the full-vector main loop remains available. This change does not introduce a dedicated N=1 entry path. Its net effect, including the one-element fallback cost, needs the paired card sweep.

The probe first checks every live output and all other bytes of its destination page. For naturally aligned C pointers it can terminate both input objects and the output independently at inaccessible pages. For a 64-byte-aligned partial vector, the legal end shares a page with padding, so the assembly scans also require two predicated memory reads and a predicated store at the near-full tails. Timings use one pinned worker, hot arrays, 8,192 calls per sample, and five rotated rounds. The final four-arm comparison includes TSVC s000 with 40 elements and PolyBench Jacobi-1D with its SMALL input. Record median, range, every loss above 2%, the matching disassembly and any applicable whole-card results before selecting the default.

## Candidate assembly and prediction before the four-arm run

The clean slot-2 build at `0cbbfd73cfa` passed all 18 fixed-bound scans and the runtime convolution scan with `--param=knc-short-loop-cost=1`. The on/off builds used the same compiler and source. All six candidate executables (probe, TSVC s000 and Jacobi-1D in each arm) passed ISA lint.

| Runtime function | Linked assembly with the switch off and on |
| --- | --- |
| Aligned int32, FP32 and FP64 adds | Both arms compare remainder minus one with 2 and keep the first masked remainder at four elements. This candidate leaves the measured aligned N=1 and N=7 entry overhead in place. |
| Int32 and FP32 adds with unknown alignment | In `i32_plain_runtime` at `40437e` and `f32_plain_runtime` at `4072fe`, the immediate changes from `cmp $0x2` to `cmp $0x7`, followed by `jbe` to scalar cleanup. Remainders of 4–8 now go scalar; masking starts at 9. |
| FP64 add with unknown alignment | Off emits a masked gather/scatter tail. On keeps the full-vector add (`40b806: vaddpd %zmm1,%zmm0,%zmm0`) and emits scalar cleanup (`40b839: faddl (%rdx,%rax,8)`). |
| Ordered FP64 convolution | Off emits `vgatherdpd` at `412d7d` and `412d89`, then `412d95: vmulpd %zmm0,%zmm1,%zmm5{%k3}`. On keeps `412c09: vmulpd %zmm3,%zmm0,%zmm2` in the main loop and uses `412c52: fmull (%r9,%rax,8)` in scalar cleanup. |

The linked artifacts are `.scratch/off.dis` and `.scratch/on.dis`. For the same runtime convolution, the frozen artifact contains `412d95: vmulpd %zmm0,%zmm1,%zmm5{%k3}` and GCC 5.1.1 emits `40655b: fmull (%rdx,%rax,8)` in its scalar loop. The following core-scale knc-twin results give **conditional bound / predicted core cycles per call** for the actual candidate. All 28 commands returned `ok` with exact outputs and empty unsupported lists. The predictions remain `unvalidated_scenario_estimate`, using the same single-context L1 assumptions as the diagnostic traces.

| Runtime region | Off | On |
| --- | ---: | ---: |
| Aligned int32 add, N=1 | 21 / 35 | 21 / 35 |
| Aligned int32 add, N=7 | 51 / 98 | 51 / 98 |
| Aligned FP32 add, N=7 | 53 / 96 | 53 / 96 |
| Shifted int32 add, N=7 | 51 / 94 | 57 / 95 |
| Shifted FP32 add, N=7 | 53 / 95 | 57 / 114 |
| Shifted FP64 add, N=7 | 53 / 95 | 49 / 105 |
| Shifted ordered FP64 convolution, N=7 | 68 / 141 | 57 / 117 |

The convolution prediction is 24 cycles lower with the option on. The shifted FP32 add prediction is 19 cycles higher, so the card comparison must also measure the cost of routing short adds to scalar cleanup. Measured candidate speedups, regressions and the default decision are pending.

The green, probe, breadth and model logs are under `../_shared/S16-56/run-state/logs/`, respectively `s1656_green-20261128-003657.log`, `s1656_candidate_probe-20261128-003708.log`, `s1656_candidate_breadth-20261128-003709.log` and `s1656_candidate_runtime_model-20261128-003818.log`. The subsequent GCC source edit clamps the signed indexed-minus-ordinary cost at zero before adding it to the unsigned accumulator. The figures above use the clean build preceding that edit.

### Four-arm reference check

The first four-arm job, `claude-7846009b07e6405fbcb6c3ef1c572277`, used the rebuilt candidate `0378f6356e2`. All four probe preflights and TSVC checks passed. Jacobi-1D's frozen live-out differed from GCC 5.1.1 at byte 97, the first byte of double `A[1]` after the 88-byte header. The job exited before checking candidate Jacobi output or collecting timing samples. The log records the byte position only.

The corrected driver compares the candidate on/off live-outs byte for byte with frozen, including the hexadecimal TSVC scalar result. For a GCC 5.1.1 array difference, it reports the first differing byte, the first differing numerical value from each arm, maximum absolute error and maximum symmetric relative error across the array. For values x and y the relative error is |x−y| / max(|x|, |y|), with zero for two zeros. The donor comparison is diagnostic; the candidate checks must pass before timing starts.

## Final card results and default

**Keep `--param=knc-short-loop-cost=0` as the default.** Enabling the cost model cut runtime seven-tap FP64 convolution time by 23.88% (1.314× speedup). It also raised the time for a runtime eight-element FP32 add with unknown alignment by 20.83%. An application with an unknown mix of these loops cannot assume a gain.

Job `claude-2162ac5b358e4ea5b6ba7b965182d9d7` exited 0 on November 28. One worker ran on CPU 1, with 4 KiB pages, no overlapping jobs and no foreign processes reported. All four arms passed the fixed and runtime checks at every N from 1 through 64 for int32, FP32 and FP64, including the guarded-end checks. Both candidate settings matched frozen GCC-KNC byte for byte on TSVC s000 and SMALL Jacobi-1D. TSVC also matched GCC 5.1.1, including the scalar result. Jacobi differed from GCC 5.1.1 at 82 values. The first difference was byte 97, at `A[1]`, with frozen `0.029820012512003245` and GCC 5.1.1 `0.029820012512003252`. Maximum absolute difference was 2.22045e-16 and maximum symmetric relative difference was 4.30108e-16.

Each cell shows the median [minimum, maximum] of five rotated rounds. The probes use ns/call over 8,192 calls per sample. The last two rows use µs for the suite's timed region. The four arms use ordinary `-O3` and the same kernel source, with only the candidate parameter varied between off and on. Raw samples are in `../_shared/S16-56/final.out`. The adjacent `final-summary.tsv` gives all four medians and ranges for each of the 1,156 rows (1,152 add shapes, two convolutions and two suites).

| Region | GCC 5.1.1 | Frozen GCC-KNC | Off | On |
| --- | ---: | ---: | ---: | ---: |
| Aligned int32 add, constant 31 | 235.635 [235.633, 241.908] | 42.933 [42.933, 42.936] | 42.933 [42.932, 42.937] | 42.935 [42.932, 42.936] |
| Aligned FP32 add, constant 31 | 309.313 [309.312, 310.935] | 42.936 [42.933, 42.936] | 42.935 [42.933, 59.414] | 42.936 [42.936, 45.248] |
| Aligned FP64 add, constant 31 | 310.932 [310.930, 328.613] | 50.226 [50.225, 50.231] | 50.228 [50.227, 50.232] | 50.224 [50.224, 57.198] |
| Shifted FP64 convolution, constant 7 | 45.363 [45.362, 45.369] | 45.365 [45.362, 45.366] | 45.365 [45.362, 45.366] | 45.365 [45.363, 45.368] |
| Shifted FP64 convolution, runtime 7 | 86.658 [86.656, 86.658] | 108.529 [108.527, 108.564] | 108.530 [108.527, 108.537] | 82.612 [82.609, 90.371] |
| TSVC s000, 40 elements (µs) | 7,838 [7,806, 8,027] | 1,136 [1,135, 1,309] | 1,055 [1,054, 1,115] | 1,055 [1,054, 1,055] |
| Jacobi-1D SMALL (µs) | 142 [141, 142] | 34 [33, 34] | 34 [34, 35] | 33 [33, 34] |

Frozen already masked the 31-element adds. In the earlier diagnostic run its speedups over its own scalar arm were 5.41× int32, 7.20× FP32 and 6.16× FP64. The candidate adds no measurable gain there or in the constant seven-tap convolution. Its runtime convolution median matches the pre-candidate estimate of 82.61 ns from full-vector-only cleanup. On/off both reach 1,055 µs for TSVC. The Jacobi medians differ by one timer increment and the ranges overlap.

### All paired regressions above 2%

The 20 rows below are the complete set whose median on-time exceeded off-time by more than 2%. Comparing on with frozen selects the same rows. Each row of the table covers two measured layouts. Percentages are increases in elapsed time, rounded to two decimals.

| Runtime add | Trip count | Equal one-element shift | Mixed displacements |
| --- | ---: | ---: | ---: |
| FP32 | 7 | 9.37% | 9.37% |
| FP32 | 8 | 20.83% | 20.83% |
| FP32 | 23 | 7.03% | 7.03% |
| FP32 | 24 | 15.62% | 15.62% |
| FP32 | 39 | 5.49% | 5.49% |
| FP32 | 40 | 12.19% | 12.19% |
| FP32 | 55 | 4.76% | 4.76% |
| FP32 | 56 | 10.58% | 10.58% |
| FP64 | 8 | 4.00% | 4.00% |
| FP64 | 16 | 2.30% | 2.30% |

Each FP32 case has seven or eight elements left in a 16-lane vector. The new cutoff selects scalar cleanup at `4072fe: cmp $0x7,%r8d` and `407302: jbe 4073e8`. Each additional scalar lane needs another load, `fadds` and store. At shifted N=8 this costs 93.946 ns versus 77.751 ns with the masked path. The same cutoff helps int32 at shifted N=7 (77.751 to 69.653 ns) and N=4 is the largest paired saving, 35.41% with mixed displacements. An equal cutoff for integer and FP32 addition misses their different scalar costs.

At FP64 N=8 and 16 the full-vector loop executes once or twice and exits with zero remainder. Both layouts lose about 1.62 ns per call, roughly two cycles at the reported clock. Removing the masked epilogue also changes the executed full-vector path. Off starts the short vector loop at `40b8e8`, loads the left operand first, and uses `40b824: lea 0x0(,%rcx,8),%eax` for the exit check. On starts at `40b8c0`, loads the right operand first, and uses `40b824: shl $0x3,%ecx`. Both then compare and return. The loss is on this full-vector path. The run cannot isolate which instruction or layout difference accounts for the two cycles.

### Comparison with the prior model

Entries are off/on ratios to measured time, converted using the card's reported 1.238094 cycles/ns. The issue-spacing term gives the largest applicable bound after excluding the twin's cold-start dependency estimate. The other terms show modeled resource occupancy relative to measured time. A dash means that the model returned no such term for that path.

| Runtime region | Measured ns, off/on | Issue-spacing bound | Predicted time | Core issue | L1 port | Gather | x87 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Aligned int32, N=1 | 30.850/30.851 | .55/.55 | .92/.92 | .29/.29 | .10/.10 | — | — |
| Aligned int32, N=7 | 80.179/80.179 | .51/.51 | .99/.99 | .26/.26 | .10/.10 | — | — |
| Aligned FP32, N=7 | 84.226/84.227 | .51/.51 | .92/.92 | .26/.26 | .10/.10 | — | — |
| Shifted int32, N=7 | 77.751/69.653 | .53/.66 | .98/1.10 | .27/.34 | .09/.26 | .15/— | — |
| Shifted FP32, N=7 | 77.750/85.039 | .55/.54 | .99/1.08 | .28/.28 | .09/.21 | .15/— | —/.07 |
| Shifted FP64, N=7 | 77.749/76.130 | .55/.52 | .99/1.11 | .28/.27 | .09/.23 | .15/— | —/.07 |
| Shifted FP64 convolution, N=7 | 108.530/82.612 | .45/.56 | 1.05/1.14 | .23/.28 | .14/.18 | .10/— | .07/.22 |

The twin predicted a 24-cycle reduction for the convolution. The median saving corresponds to 32.1 cycles. The observed directions for convolution and FP32 addition agree with the prediction. The near-tied int32 forecast and modest FP64 add forecast missed the direction of the card result. For the convolution off arm the twin reports 68 cycles from cold-start dependencies, while the largest applicable resource bound is 61 issue-spacing cycles.

ADR-0017 panel invocations use the default value of zero. Only an explicit parameter selects this ticket's cost path, so there is no affected default panel row. The native job measured one worker. Whole-card opt-in performance and post-rebase x86 identity have no measurement in this report.
