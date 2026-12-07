# S16-73 · Exact parallel SpMV rows in HPCG

On 104³, the guarded source-OpenMP prototype sped up all SpMV calls by **40.29×** and the full HPCG process by **1.4209×**. Both arms passed full HPCG validation and matched bit for bit. These measurements establish the opportunity for a compiler transformation under ADR-0022 point 7. [104³ card log](../../.work/_shared/S16-73/card-104.log)

## Selection evidence, 2026-11-28

| ADR-0020 amendment 2, point 8 | Evidence for Phase 1 |
| --- | --- |
| Phase and serial share | S16-64 attributes 210.595 s to the SpMV row loop on 104³. That is 29.62% of the 711.065 s HPCG process and 15.57% of the 1,352.45 s census. The lead selected this mechanism for those seconds. |
| Legality obstacle | Row `i` writes one double, but another row can read it through an indirect column, a value pointer, an index pointer or row metadata. In-place SpMV has a real loop-carried dependence. |
| Demonstrated manual acceleration | At 104³ the hand prototype reduced accumulated SpMV time from 211.129 s to 5.240 s. At 16³ it took 0.104 s against 0.661 s serial, with the known invalid HPCG reference. |
| Memory and synchronization | Keep the existing per-row allocations and row order. Each passing call needs a constant number of range checks, a static row partition and a join. A compact matrix summary can be built during the existing setup traversal. |
| Other applications | Block-row or sparse matrix products with independently owned output rows, bounded indirect reads and a provable lifetime for the sparsity structure have the same proof obligation. In-place smoothers carry different dependences. |
| Smallest exact prototype | Compile the upstream inner product unchanged. Guard the source OpenMP outer loop and call the original serial function on failure. All other computational loops use the frozen serial build options. |
| Compiler mechanism if Phase 1 succeeds | Extend S15-93's parloops versioning to consume proven read extents for indirect accesses. Prove structural invariance, access validity and the output stride first. Absent such proof, retain serial code. A source-level setup summary assumes knowledge a compiler must independently obtain. |
| Vectorization | Each worker owns whole rows. The serial multiplication/addition order and precision within a row remain fixed. There is no horizontal parallel reduction, contraction change or fast-math requirement. |

Sources are the [frozen census](autopar-census-2.md), [S15-93 guard](s15-93-parloops-alias-guard.md) and [ADR-0022](../adr/0022-numerical-transformation-categories.md).

## Implemented hand prototype

The non-MPI generator allocates the row tables, count array and 27 slots per index/value row. It initializes only the active entries. The prototype records the owning matrix, table addresses and extents at the end of generation. During the existing index copy, `SetupHalo_ref` checks each global column against the local column count before accepting the converted indices and records two envelopes covering active value and local-index storage. It reads only the active entries of generator-owned rows. Unknown construction, a bad extent, a null required pointer or an unrepresentable endpoint leaves the matrix uncertified.

Each call checks the matrix identity, certified shape and table pointers, the current vector lengths and the live input/output ranges. Byte extents use checked unsigned arithmetic. The contiguous written range must miss seven ranges: the input vector's certified column extent, both row envelopes, the two pointer tables, row counts and the matrix descriptor. The upstream loop captures both vector bases before dispatch. Half-open ranges may touch. An envelope can cover holes and conservatively select serial execution. The call guard does no indirect input load.

**The matrix summary is reused. The guard decision is computed afresh on every SpMV call.** Generation and halo setup establish the table identities, storage extents and column bounds for each matrix level. `ComputeSPMV_ref` calls `spmv::allowed(a, x, y)` before dispatch so a new or aliased vector can select the serial path even after a previous call passed. In this closed build, `TestCG` replaces diagonal values in place, preserving the addresses and valid columns. Regeneration, destruction or a fallback that could overwrite structural metadata invalidates the summary. A general compiler would also need to account for escaping writers, concurrent mutation, observable FP flags and trapping arithmetic. [Dispatcher](../../tools/s16_73/dispatch.cpp) · [Guard](../../tools/s16_73/guard.hpp)

## Model

One SpMV call over a cubic grid with side (n) has (R=n^3) rows and (Z=(3n-2)^3) products. The latter counts the boundary rows too. For 16³ these are 4,096 and 97,336. For 104³ they are 1,124,864 and 29,791,000. Each row has one ordered accumulator. The scalar inner path in frozen S16-64 `knc-ser/HPCG/obj/workload` at `0x40baa0` executes an index load, an indirect x87 load, a memory multiply, an increment, an x87 add, a comparison and a backedge. A separate outer path can use prefetching.

The core model uses that linked function, frozen revision `7fabe5e308c`, with one context and a generated 104-row strip at mid-depth and mid-height of the 104³ stencil. It includes both x-boundaries. Index/value row strides are 128/224 bytes, x is all ones, and expected output is computed from stencil degrees. The addresses, cache residency and starting data are scenario inputs. The complete run uses a production 7120P full-profile scheduling assumption of 60 cores with one worker per core. The native launcher recorded the one-worker-per-core placement. Page backing and achieved bandwidth were unmeasured. The nominal clock used to convert core cycles is 1.238 GHz, verified for the production model in R15 Table I p. 1619 and R05 p. 5. [Machine inputs](knc-machine.yaml)

| Term | Source and units | Before measurement |
| --- | --- | --- |
| Core lower bound | knc-twin 0.4.0, cycles per 104-row strip | 29,684 conditional on cold-line concurrency. Other terms are 20,839 context spacing, 10,420 issue, 8,811 L1 port, 8,474 x87 occupancy and 2,950 optimistic dependency cycles. The separate cold-start dependency estimate is 4,205 cycles. |
| Core prediction | Same trace, one context, 20,839 dynamic instructions | 81,548 core cycles, or 784.115 per row. Largest attributed stalls are x87 serialization (25,143 cycles) and misses (22,850). Both tools report `ok`, functional check `ok`, unsupported forms `[]`. Classes are `conditional_bound` and `unvalidated_scenario_estimate`. |
| Memory | Source payload at L1 is (20Z+25R) bytes, including repeated x reads, two pointers, the count and one output per row | 2.05 MB / 623.94 MB for small / large. With ideal x reuse in a cold pass the unique payload is (12Z+33R), or 1.30 MB / 394.61 MB. Allocator gaps, reloads, write allocation and page walks can add traffic. Cache-level and DRAM transactions remain unknown. |
| Shared bandwidth sensitivity | Large-grid unique payload divided by 23.3–186.14 GB/s | 2.12–16.96 ms. The upper rate is the production-card S11-06 read-stream measurement. One eighth of it is a sensitivity assumption for scattered rows. Neither endpoint is a measured SpMV rate. |
| Dispatch | S16-67 full, 60 × 1 on this card, `static_n4096` and `fork_cold` | About 44 µs warm with the static split, up to 2.67 ms in the sleeping-team scenario. The measured static cost includes its join. |
| Guard | S16-67 full, 60 × 1, `overlap_guard` | 13.77 ns per simple range-pair probe. Eight such pairs would take about 0.11 µs before descriptor checks and timing overhead. This is an order-of-magnitude estimate. Record setup time once, guard time/call and pass/fallback counts by level. |

The twin assumes private LRU caches, a cold start, 4 KiB pages, stream prefetching, a per-core memory service rate, hot instructions and an isolated core. The memory-concurrency bound ignores the prefetcher. The model's exact assumptions, assumed/derived parameters and calibration state are in `.work/_shared/S16-73/twin-bounds.json` and `twin-prediction.json`. The historical S12-31 knc 104³ comparison gives 726.03 predicted versus 701.33 measured cycles per 27 nonzeros on its binary. The ratio is 1.035. The native results below compare finest-level timing against the extrapolated strip model.

**Prediction before the card run.** Extending the strip uniformly gives about 0.71 s per large serial call. Ideal 60-way division gives a conditional core bound of 4.32 ms and roughly 11.9 ms of modeled worker time. Taking the maximum of worker time and shared bandwidth time, then adding warm or sleeping dispatch, gives about 12–20 ms per large passing call. This assumes the same row throughput on each active core, near-even partitions and concurrent memory service. It omits one-time setup and conservatively rejected matrices. For 16³ the same sensitivity gives roughly 2.6 ms serial and 0.09–2.72 ms parallel. Cache residency and boundary mix make the small-grid extrapolation especially uncertain. An overhead-dominated coarse call can lose.

If the **whole SpMV phase**, including all levels, speeds up 10×, Amdahl's law predicts 1.36× for HPCG-large and 1.16× for the census by seconds. The upper limits at zero SpMV cost are 1.42× and 1.18×. A comparable end-to-end gain requires the full-program measurement. Treat deviations above 25% from the modeled large-call band as grounds to examine guard pass rate, team wakeup and traffic before tuning.

**Guard break-even.** At the nominal clock, the prior 0.11 µs estimate is 136 cycles per call, or 0.17 of a modeled serial row. Perfect 60-way partition saves at most 771 modeled cycles per row. Guard alone therefore costs one row rounded up. Including the S16-67 60-worker warm static split or sleeping-team entry raises the estimated crossover to 71 or 4,292 rows respectively. These are sensitivity estimates. At the end of the actual solver the driver measures 4,096 guard decisions on the fine matrix and the original input/output pair, subtracts an empty loop and reports nominal core cycles and both updated crossovers. It records the pass count so a rejected pair is identifiable.

## Verification and measurement

The 16³ host test links the original serial HPCG row loop as its oracle. The green call with disjoint vectors used one team and the in-place call used zero. Both results matched the oracle byte for byte. The red used one team on the in-place call. The frozen KNC driver built and linted both executables and the corpus launcher. Logs under `.work/_shared/S16-73/run-state/logs/` are `s16_73_red-20261128-163603.log`, `s16_73_green-20261128-164132.log` and `s16_73_stage-20261128-164214.log`. [Prototype build](../../tools/s16_73/stage.py) · [Guard](../../tools/s16_73/guard.hpp)

The paired card driver uses 16³ and 104³ fixed work, one CG set each. The serial process uses one pinned CPU. The candidate uses one worker on each of 60 cores for SpMV and retains serial code elsewhere. Both use the same `-O3 -march=knc` frozen compiler and original row expressions. The candidate also links the original serial function for fallback. The full HPCG report describes the serial configuration of the rest of the program. The launcher records the requested worker placement and the dispatcher counts guarded team entries.

The driver compares every completed CG call's iteration count and hexadecimal residual pair, the complete product of the initial randomized SpMV and the final solution vector. HPCG's full validity checks run in both arms. At 16³ the lead accepts bitwise equality with serial and the report retains the actual validity verdict. At 104³ both arms must also report VALID. The corpus supervisor measures launch to exit, including setup, binary output, and the candidate's guard calibration. Kernel time sums actual SpMV calls, including guard and team entry/join, and excludes calibration. Per-level halo times include the original index copy, so candidate minus serial estimates the additional one-time setup cost. Each size yields one pair with no run-to-run spread. [Card driver](../../tools/s16_73/pair.sh)

## Native results, 2026-11-29

Each grid ran once per arm on the production card, serial first, then guarded with 60 workers. Both pairs matched every recorded CG residual and iteration count, the initial SpMV product and the final solution byte for byte.

| Grid | HPCG validity, both arms | All SpMV calls, serial → guarded | SpMV speedup | Launch to exit, serial → guarded | Process speedup |
| --- | --- | ---: | ---: | ---: | ---: |
| 16³ | INVALID, known serial reference | 0.660915 → 0.103552 s | 6.3825× | 2.210792 → 1.654056 s | 1.3366× |
| 104³ | VALID | 211.128563 → 5.239590 s | 40.2949× | 710.766724 → 500.226809 s | 1.4209× |

At 16³ both arms failed the same HPCG iteration-count check after one residual-reduction failure. The pair passed its exact-equality criterion. At 104³ both arms completed 50 reference and 51 optimized iterations per set and reported a final scaled residual of 4.39675e−08. Within HPCG’s timed CG set, its SpMV timer fell from 30.1864 to 0.748031 s, MG from 191.602 to 156.379 s, and total CG time from 223.487 to 158.821 s. The table uses all calls across the process, including SpMV inside MG. [16³ card log](../../.work/_shared/S16-73/card-16.log) · [104³ card log](../../.work/_shared/S16-73/card-104.log)

**Guard and row count.** All 651 small-grid and 659 large-grid SpMV calls passed their individual guards and opened teams. The 104³ finest level accounted for 345 of those calls. In the separate 4,096-call fine-matrix calibration, every guard passed. After subtracting the empty-loop time, a decision cost 105.653 ns at 16³ and 97.969 ns at 104³, or 130.80 and 121.29 nominal core cycles respectively. That is 0.167 and 0.155 of the modeled 784-cycle serial row. Both measurements yield modeled break-even counts of one row for the guard alone, 71 rows with a warm team and 4,292 with a sleeping team. The small grid’s 64-row level illustrates the dispatch cost: 155 calls took 2.354 ms serial and 9.128 ms guarded in total. [16³ card log](../../.work/_shared/S16-73/card-16.log) · [104³ card log](../../.work/_shared/S16-73/card-104.log)

**Setup cost.** On 104³, HPCG setup rose from 4.94713 to 5.37277 s (+0.42564 s). Within that interval, halo setup rose by 0.390822 s across four levels, including 0.342930 s on the finest. During the original index copy the guarded build also checks every active column and records each row’s index and value extents. That work occurs once per level. The halo interval accounts for about 92% of the measured setup increase. Its timer includes the original copy as well as the extra checks. The remaining 0.034818 s falls outside the halo timers and has no separate attribution in this pair. Both setup costs are included in the launch-to-exit result. [Setup instrumentation](../../tools/s16_73/stage.py) · [104³ card log](../../.work/_shared/S16-73/card-104.log)

**Model comparison.** The finest 104³ call averaged 576.80 ms serial and 14.34 ms guarded. The guarded mean lies within the predicted 12–20 ms range. The extrapolated 4.32 ms conditional lower bound is 30% of the observed guarded mean. The serial strip extrapolation of 0.71 s was about 23% high. These are whole-level comparisons against a generated strip. No matching native strip or hardware-counter measurement was collected. [104³ card log](../../.work/_shared/S16-73/card-104.log)

Phase 1 passed. The measurements apply to the hand prototype. Phase 2 opened in GCC slot 3 on November 29.

## Phase 2 model for checking live row inputs, 2026-11-29

The slot 3 red test compiles the unchanged HPCG translation unit. Its outer loop loads a signed byte count per row, two pointer-table entries for each active row, values and signed 32-bit columns, and eight-byte elements from the gathered input. It writes one eight-byte element per row. The descriptor fields holding the bases and row count have already been loaded before the loop. This function provides no proof of matrix lifetime or stable index contents between calls. Repeating a decision based on a previous call could miss an in-place update or changed metadata. The red dump is in `.scratch/compiler-spmv.parloops`.

The proposed parloops version first tries the existing static and affine range proofs. For the counted nest above, it can check the live read ranges against the output. The guard checks the entire count and pointer tables before using their contents, then checks each active row's index and value spans. When the representable range of all signed column offsets misses the output, checking individual column values is unnecessary. Otherwise the guard reads the active columns and accepts a nonnegative prefix whose complete eight-byte elements are representable and disjoint from the output. A rejected call takes the original serial path. There is no setup summary to maintain. The proposed compiler change is restricted to KNC under the existing parloops option.

A program for which GCC emits the row guard requires the matching GCC-KNC `libgomp` at link time and at run time. The current compiler emits `GOMP_knc_indirect_row_guard_team`. A local KNC link confirmed that it and the serial entry `GOMP_knc_indirect_row_guard` both export version `GOMP_KNC_1.0`. The x86 preprocessor omitted the KNC node. The lead's x86 code-generation identity check matched all 1,962 cases on GCC `34033148043`. [ABI check log](../../.work/_shared/S16-73/run-state/logs/s16_73_row_guard_prefix-20261130-062525.log)

| Term | Evidence | Fine-grid estimate |
| --- | --- | ---: |
| Work | 104³ HPCG, including boundaries, on the full column-check path | 1,124,864 rows, 29,791,000 columns, 138.29 MB of metadata and indices before cache-line traffic |
| Guard bound | knc-twin 0.4.0, one context, 104-row interior strip from the Phase 1 model, 17,885 instructions. Context issue spacing binds at 17,885 cycles. Memory concurrency contributes 9,717 cycles, issue 8,943 and the L1 port 3,113. | 156 ms conditional strip extrapolation |
| Guard prediction | 34,018 core cycles per strip, or 327.096 per row, at the production 7120 nominal 1.238 GHz. Clock evidence is verified in R15 Table I p.1619 and R05 p.5 as indexed in the machine file. | 297 ms per fine call |
| Kernel and guard together | Add the measured Phase 1 fine-grid parallel call of 14.34 ms to the predicted inspection. The serial mean was 576.80 ms. | 312 ms, or 1.85× for this level |
| Whole-process scenario | Apply the difference to the 345 finest-level calls only. Keep the rest of the measured 710.77 s process fixed. | 91.5 s saved, or 1.15× |

The twin used the complete frozen-compiler inspector function and the generated index strip. Both bounds and simulation returned `ok`, with a passing functional check and unsupported forms `[]`. The result classes were `conditional_bound` and `unvalidated_scenario_estimate`. The model assumes hot code, private LRU caches, 4 KiB pages, stream prefetching and isolated-core memory service. The concurrency bound ignores prefetching. Full-grid page walks, allocator placement and residency in a solver call can change the estimate. A ±25% sensitivity on inspection gives 237–386 ms including the kernel. The model artifacts and complete assumptions are in `.scratch/live-bounds/summary.md` and `.scratch/live-simulate/summary.md`. The run log is `../_shared/S16-73/run-state/logs/s16_73_live_model-20261129-211313.log`.

The inventory priced a reusable check at 0.250 µs per call. Checking live columns changes that assumption substantially. The requested native probe times one 104³ disjoint serial call and one live-guarded call, with a separate guard timer. It checks the complete output and repeats the exactness check in place, where opening a team fails the test. A disjoint base gap below 16 GiB confirms that this call required inspecting the columns. As a screening rule, require at least 103.01 ms saved on the paired disjoint call. Across 345 calls that would recover 5% of the Phase 1 process time.

### Native probe and compiler build

The live-inspection probe passed on November 29. At 104³ and 60 workers the serial call took 588.469 ms and the guarded call took 337.429 ms, saving 251.040 ms in one pair. The bases were 22,159,360 bytes apart, which exercised the full column check. The disjoint path opened one team and the in-place path opened none. Both results matched serial byte for byte. The in-place decision took 2.483 µs. These measurements apply to the hand dispatch used for the build decision. [Native probe](../../.work/_shared/S16-73/live-probe.log)

The disjoint inspection took 315.087 ms. The predicted-to-measured ratio was 0.943 and the conditional bound-to-measured ratio was 0.496. The corresponding ratios for memory concurrency, issue, L1 port and optimistic dependency time were 0.269, 0.248, 0.086 and 0.004. These are modeled terms. The native timer covered the complete guard and did not collect hardware counters. The 337.429 ms guarded call fell within the predicted 237–386 ms range. One paired observation provides no run-to-run spread.

On November 30, GCC `bfc6db805bb` compiled the original HPCG translation unit with its original headers, `-O3 -march=knc -ftree-parallelize-loops=60`, and upstream source OpenMP disabled. The optimization remark identifies the outer loop at line 61 and its live indirect-row check. The assembly calls the guard and then conditionally calls `GOMP_parallel`. Four other candidate translation units from the inventory were compiled with the same parloops option. NPB-CG, spectral-norm, PB-ludcmp and Q2 each produced zero live indirect-row remarks and zero calls to the inspector. The remaining counting route is 5% of the 1,352.45 census seconds, weighted by actual eligible calls. [Compiler green log](../../.work/_shared/S16-73/run-state/logs/s16_73_compiler_green-20261130-000739.log) · [Reach scan](../../.work/_shared/S16-73/run-state/logs/s16_73_reach-20261130-001324.log)

The staged solver pair isolates SpMV. Both arms use the slot compiler, common serial solver objects and the same observation code. Only the candidate SpMV translation unit gets parloops. No summary is built in setup. The driver pairs each call with its serial counterpart in execution order and weights every dispatch by that call's measured serial time. It reports the size, nested-team and range fallback counts by level, guard time, kernel and process time, exact residuals and final arrays, and HPCG validity. A separate 4,096-row fixture observes the actual team inside the outlined region at 15 and 60 workers and requires exact output on both disjoint and in-place inputs. [Solver staging](../../tools/s16_73/stage.py) · [Pair analysis](../../tools/s16_73/pair.sh)

### Native compiler results, 2026-11-30

GCC `bfc6db805bb` parallelized the unchanged SpMV row loop. The 4,096-row fixture observed exactly 15 and 60 workers in the respective runs. At both worker counts the disjoint call opened one compute team, the in-place call opened zero, and both products matched the serial oracle byte for byte. [Uneven-worker card log](../../.work/_shared/S16-73/compiler-canary.log)

| Grid | Full HPCG verdict, both arms | All SpMV calls, serial → compiler | SpMV speedup | Launch to exit, serial → compiler | Process speedup |
| --- | --- | ---: | ---: | ---: | ---: |
| 16³ | INVALID, known serial reference | 0.655670 → 0.461404 s | 1.4210× | 2.197938 → 2.007665 s | 1.0948× |
| 104³ | VALID | 214.141408 → 120.671054 s | 1.7746× | 711.531705 → 618.468625 s | 1.1505× |

Both pairs matched the product and final solution byte for byte and matched every recorded residual and iteration count. At 16³ the 64-row level took the size fallback on all 155 calls. The other 496 calls opened teams. At 104³ all 659 reached calls opened teams, so the original serial seconds eligible after fallback cover **15.57137% of the 1,352.45 s census**. The 104³ process used **13.07926% less wall time**. Both 5% gates passed in this single paired run. [16³ solver log](../../.work/_shared/S16-73/compiler-16.log) · [104³ solver log](../../.work/_shared/S16-73/compiler-104.log)

| 104³ rows per call | Calls | Mean guard time | Total guard time |
| ---: | ---: | ---: | ---: |
| 1,124,864 | 345 | 315.109 ms | 108.713 s |
| 140,608 | 157 | 38.768 ms | 6.087 s |
| 17,576 | 157 | 4.731 ms | 0.743 s |

Multiplying the unrounded per-level means by call counts gives **115.542 s in the guard**, or **95.75%** of the compiler's SpMV time. The remaining 5.129 s includes team execution and timing overhead. The fine-grid scan averaged 315.109 ms in the solver, close to the 315.087 ms standalone measurement and within the model's ±25% band around 297 ms. With every other cost fixed, removing all guard time would reduce the 618.469 s process to 502.927 s, or 1.415× against the matched serial run. This ceiling excludes the cost of any replacement check. [104³ solver log](../../.work/_shared/S16-73/compiler-104.log)

### Parallel live-inspection probe model, before the card run

| Term | 104³ fine-grid call, one worker per core on 60 cores |
| --- | --- |
| Work | The same 1,124,864 rows and 29,791,000 active columns as the serial inspector. Each worker checks its contiguous slice against the complete output range. |
| Core and memory sensitivity | Dividing the previous 156 ms conditional issue bound by 60 gives 2.6 ms under ideal balance and comparable instructions per row. Moving 138.29 MB at the earlier 23.3–186.14 GB/s sensitivity rates gives 0.74–5.94 ms. Actual traffic and parallel efficiency remain unmeasured. |
| Prediction | Assume 8–32× effective speedup on the measured 315.109 ms scan, then add 0.044–2.67 ms for the separate inspection team. This gives roughly **10–42 ms per fine guard**. Effective speedup includes contention and imbalance. |
| Process sensitivity | At 345 fine calls, holding the subsequent SpMV and all other levels fixed, the projected saving is **94–105 s**. The single-fixture experiment measures the combined guard and SpMV interval, so it can expose a change in kernel time after inspection. |

The probe uses the compiled `bfc6db805bb` SpMV object and its serial oracle. Both guards use the same matrix, buffers and affinity in one process. Two timed disjoint calls per arm run in serial/parallel/parallel/serial order. The comparison uses the mean combined time of each arm. The probe-only cutoff is 4,096 rows per permitted inspector, which selects the finest grid at 60 workers while leaving all the smaller solver levels on the current inspector. Rejection tests check the output before serial fallback and against the serial oracle after it. The inspector team must be absent on immediate in-place rejection, and exactly one inspecting worker must reject the late-column alias. Both rejections require zero compute teams.

### Native inspection probe and integrated solver prediction

At 104³ on November 30, the two disjoint calls per arm gave the following times with 60 permitted workers. Each product matched the serial oracle byte for byte. Immediate in-place overlap opened zero teams. When only the last active column overlapped the output, one of 60 inspectors rejected its slice. The output was untouched at guard return, zero compute teams opened, and serial fallback produced the exact result. The probe source was kept in scratch. [Card log](../../.work/_shared/S16-73/team-inspection.log)

| Timing scope | Serial inspection, mean | Parallel inspection, mean | Parallel observations |
| --- | ---: | ---: | ---: |
| Guard | 311.750 ms | 6.593 ms | 6.577–6.609 ms |
| Guard plus SpMV | 329.922 ms | 17.049 ms | 17.042–17.056 ms |

Inspection accelerated by 47.3× in the fixture. The prior 10–42 ms prediction was 1.5–6.4 times the measured guard time. It underestimated the effective parallel speedup on this placement. The conditional 2.6 ms issue bound gives a bound-to-measurement ratio of 0.39. The memory-service sensitivity corresponds to 0.11–0.90 of measured guard time. The probe did not measure memory traffic or stalls.

The cutoff assigns at least 4,096 rows per permitted inspector. At the measured serial rate of 277 ns per row, the cutoff at 60 workers represents about 68 ms of serial inspection. S16-67 measured about 0.044 ms for a warm team and 2.67 ms for a sleeping team at this density. The finest solver level qualifies, and the 140,608- and 17,576-row levels keep the serial scan. The probe measured one fine-grid size. The crossover for other worker counts, row densities and placements remains unmeasured.

Applying the measured combined saving of 312.873 ms to 345 fine calls projects 107.94 s saved, a 510.53 s solver and 1.39× against the measured 711.53 s serial process. This assumes the probe's placement and timing carry over to every fine call and the other work takes the same time. The integrated 104³ pair must measure process time and report inspection teams separately from compute teams while checking exact solver outputs. [Prior integrated solver log](../../.work/_shared/S16-73/compiler-104.log)

### Integrated parallel inspection, before the S16-95 merge

On GCC `8903de4117e`, the 104³ pair passed. Both solvers were VALID. Products and final solutions matched byte for byte, as did the recorded residuals and iteration counts. SpMV took 214.012 s serial and 14.573 s with compiler dispatch (14.685×). Process time fell from 719.301 s to 502.431 s (1.432×, a 30.15% reduction). All 659 reached calls opened compute teams, giving 15.57137% fallback-weighted census coverage. [Native pair log](../../.work/_shared/S16-73/parallel-inspection-104.log)

All 345 finest-level calls opened inspection teams, with a maximum observed size of 60. Their guard averaged 8.772 ms, compared with 6.593 ms in the isolated probe. Both smaller levels used serial inspection. Their guard means were 41.482 ms at 140,608 rows and 5.072 ms at 17,576 rows. The measured candidate process was 8.10 s below the 510.53 s projection. The serial and candidate process times above come from the same pair.

### Native checks after the S16-72 merge

GCC `34033148043` and its matching libgomp passed the 4,096-row canary at 3, 15 and 60 workers. Both disjoint and in-place products matched serial. Each disjoint run opened the requested compute team. Each in-place run opened zero compute teams. All eight S16-95 reduced cases matched serial at 1, 2, 8, 15 and 60 workers, for 40 of 40 comparisons. Class A MG matched serial at 3, 15 and 60 workers. The first MG attempt used a launcher without `panel` mode. The lead reran with the S16-72 launcher. [Canary log](../../.work/_shared/S16-73/s16-72-merge-canary.log) · [Reduced FP regression log](../../.work/_shared/S16-73/s16-72-merge-fp-tail.log) · [MG rerun log](../../.work/_shared/S16-73/s16-72-merge-mg-rerun.log)

At 104³, all three candidate runs matched the serial reference in product and final solution bytes, residuals and iteration counts. All solver reports were VALID. The first compute team had the requested size at 3, 15 and 60 workers. At 60 workers, SpMV fell from 210.888 s to 14.521 s (**14.523×**) and launch-to-exit time fell from 709.460 s to 501.861 s (**1.414×**, **29.26%** less time). All 659 calls opened compute teams. The fallback-weighted share was **15.57137%** of the 1,352.45 s development census. Both 5% gates passed. [104³ card log](../../.work/_shared/S16-73/s16-72-merge-104.log)

| Rows per call at 60 workers | Calls | Inspection placement | Mean guard time | Total guard time | Serial SpMV time |
| ---: | ---: | --- | ---: | ---: | ---: |
| 1,124,864 | 345 | Up to 60 inspectors | 8.754 ms | 3.020 s | 198.824 s |
| 140,608 | 157 | Serial | 41.502 ms | 6.516 s | 10.771 s |
| 17,576 | 157 | Serial | 5.083 ms | 0.798 s | 1.293 s |

The two serial scans together account for **7.314 s**, or **50.4%** of the candidate's SpMV time. The 140,608-row scan is the largest remaining inspection cost. A follow-up can evaluate whether parallel inspection repays its team cost at that level or whether the compiler can prove that the relevant pointer relationships and metadata remain stable across calls and reuse the inspection. [Per-level card measurements](../../.work/_shared/S16-73/s16-72-merge-104.log)

### Sealed measurement

The lead completed the sealed panel with the frozen candidate `1cbd9a6b73a` and S16-95 baseline `7afef18b57f`. The plan uses the matching runtimes, each unit's frozen input and oracle, matched `-O3 -march=knc -ftree-parallelize-loops=60` flags and the full-card profile with one allowed worker per core. The lead keeps the per-unit results and any omissions in the sealed record. The panel is a separate result from the development-census share.
