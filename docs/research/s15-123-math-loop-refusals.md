# S15-123 math-loop vectorization refusals

Keep NPB-EP's shipped log loop scalar. Compaction enabled the vector log
call and passed the exact output comparison. In one native Class A pair,
it took 102.842 s versus 97.447 s, a 5.5% regression.

## Model

The first region is the NPB-EP Class A Gaussian transform and tally in
`ep.f90:188–201`. Each of 4,096 batches presents 65,536 random pairs
(`npbparams.h`, `ep_data.f90`). The transform consumes 16 input bytes
per attempted pair from the 1 MiB `x` array and updates ten double-precision
bins and two ordered sums. The acceptance fraction is about π/4 for uniform
pairs. The exact count is a benchmark result. S15-83 sampled 54.0% at the
loop's executable PCs and 37.2% outside the executable across 10,086 samples.
Only the latter share bounds time attributable to the external `log` call.
The profile used serial `-O3 -march=knc`. The staged comparison uses serial
`-O2 -march=knc -fno-math-errno` on installed revision `975d3a900ea6`.

The accounting unit is one attempted pair on one active context of a 7120
core in the full runner profile. The fixed work is Class A with the original
random sequence, acceptance test, tally and summation order. The staged
runner will record actual affinity and the benchmark will report native
seconds. Page backing and observed clock are unknown. Core cycles, TSC
ticks and seconds are kept in their respective units.

| Term | Formula and inputs | Source | Full, one context |
| --- | --- | --- | --- |
| Issue | One bundle per two cycles, at most two instructions per bundle | `thread_issue_interval`, `core_bundle_rate` [V, R01 pp. 19, 23–24 and R17 slides 10–14, architecture description]. Baseline assembly lines 507–648 | At least 26 cycles per rejected pair and 71 per accepted pair, excluding the callee and loop entry/exit. About 61 cycles per attempted pair at π/4 acceptance |
| Divide | One divide per accepted pair | Baseline `MAIN__` assembly; `x87_dependency.divide` [R, production 7120, S6-03] | 39.25 TSC ticks on the divide dependency per accepted pair, including neither sqrt nor the libm call |
| Input and tally | (16N) input bytes plus data-dependent tally and sums | `ep.f90:188–201`; baseline assembly | 16 bytes per attempted pair before tally, call spills and scratch traffic. Cache and DRAM service times unknown |
| Candidate staging | Three accepted inputs stored and read back, radius read again by log, log result stored and read | Planned 64-pair compacted block | Up to 2 KiB arrays, 72 bytes of source-level scratch traffic per accepted pair |
| Candidate log | Contiguous vector log work on accepted entries, scalar remainder where required | S12-18 native contiguous double log, full / 5100 / 3100 L2 results | Log-only time ratio 0.765 / 0.806 / 0.866 in the reuse workload. EP includes short chunks and ABI transfers |

S15-83 gives 100.288 s for the full Class A reference build, about 463
nominal core cycles per attempted pair using `nominal_core_clock.7120`
[V, production model, R15 Table I p. 1619]. This is a cross-build scale
estimate. The modeled whole-program time ratio before staging overhead
is 0.913–1.000 if the entire outside share were replaceable log time at
the fastest S12-18 median, or only a fraction of it were replaceable.
The best-case improvement is 1.096x. The log-only unlimited Amdahl cap
is 1.592x. A scalar compacted log pass has no modeled log throughput
gain. Actual candidate time could exceed baseline because of staging,
loop entry and tail costs. A slowdown or a difference inside 15% of the
regional model would not establish a new architectural limit.

The experiment moves the branch and ordered consumers out of the
contiguous log loop. It keeps the input order and computes divide and
sqrt in the scalar consumer. The lead specified NPB's own verification
as the acceptance gate under ADR-0014. Compare the Gaussian pair total
and bins exactly and report any printed sum differences, including the
largest absolute difference and the last printed place it affects.
ADR-0014's roughly 1 ULP accuracy target applies to the vector math
function against a high-precision reference. This workload check
does not measure the error of each individual `log` call.

The 0.4.0 knc-twin source adapter converted `MAIN__:.L15` (81 instructions,
including both accepted-bin selection paths) with no unknown forms. The
rejected-pair branch exits the converted region. With the linked ELF's
symbol addresses supplied, both `bounds --loop` and `simulate` returned
`invalid_input` at L526, `x87 stack underflow (st(1) is empty)`. Both lists
of assumptions, limiting constraints and unsupported forms are empty.
The profile's calibration state is
`imported_microbenchmarks_with_compiled_heldout_check`. Neither command
produced a result class or estimate. A trace of EP needs the actual live-in
x87 and random-input state, both branch paths and a costed scalar `log` call.
S12-18 supplies a second workload and profile sensitivity for the log
throughput term.

The 61-cycle caller issue floor gives about 13% of the historical O3
wall-time scale. The dependent divide estimate contributes about 31 TSC
ticks per attempted pair, about 7% on that same proxy using
`characterization_tsc_clock` [R, production 7120, S6-03]. The terms overlap.
The log, branch, conversion, sqrt, cache and spill terms lack a matched EP
prediction. The candidate's short-trip vector log body executes nine
caller instructions per eight elements in `.L7` of `log_batch.s`,
excluding libmvec internals and entry/remainder. That supplies a per-group
issue floor only. The pre-run model leaves whole-candidate `T_lb` and
`T_pred` open. The paired run measures the net effect of call replacement,
staging and ordered replay.

## Native Class A result and diagnosis

The lead ran one baseline/candidate pair on 2026-11-23 at 11:20–11:23
EST. The full runner profile allowed CPUs 1–240. Each build ran serially.
The capture does not establish core residency or effective clock.
The NPB timer covered the same fixed work for both builds.

| Arm | NPB internal time | NPB verification | Gaussian pairs |
| --- | ---: | --- | ---: |
| Scalar baseline | 97.447 s | SUCCESSFUL | 210,832,767 |
| Compacted vector log | 102.842 s | SUCCESSFUL | 210,832,767 |

The wrapper exited zero and reported exact output after removing timing
and throughput lines. Every printed bin matched. The largest printed sum
delta was zero. Candidate/baseline was 1.055363, or +5.395 s. Native log
`.scratch/ep/card.out`, lines 11–24, 64–77 and 108–109.

| Modeled term | Baseline | Candidate | Interpretation |
| --- | ---: | ---: | --- |
| Caller issue floor per attempted pair | 61.3 core cycles | 54.1 core cycles | 13.6% and 11.4% of nominal-cycle timing equivalents, respectively |
| Dependent divide, averaged over attempts | 30.8 TSC ticks | 30.8 TSC ticks | 6.9% and 6.5% of timing equivalents using the characterization TSC rate |

The caller floors use observed acceptance of 78.54%. The candidate
counts at least 23 instructions per rejected pair and 29 per accepted
pair in the producer, 32 per accepted pair in the replay, nine per
eight elements at the log call site, and 26 per batch for the common
log-helper entry and return. The floor charges scalar remainder
elements at the cheaper vector caller rate and omits library bodies.
See `candidate.s:477–645` and `log_batch.s:13–169`. These are resource
ratios based on machine-file clock proxies, without hardware counter
measurements. The terms can overlap. A whole-loop prediction-to-time
ratio is unavailable because the library, dependency and cache terms
were unpriced. The lower caller issue floor alongside a longer run
shows why caller instruction counts alone cannot explain this result.

- **Scalar remainder.** The 64-pair chunk has 0–7 accepted values left
  after groups of eight. There are 4,194,304 chunks, so at most 13.9% of
  accepted inputs can take the scalar remainder. A binomial estimate
  using the observed acceptance rate gives 3.46 scalar values per chunk,
  or 6.9% of accepted inputs. This is a model, with no native branch
  count. Even at the tail upper bound, the S12-18 log time ratio and
  S15-83 outside share would put lost vector savings at about 1.18 s
  on the 97.447 s baseline. The ordinary scalar log path retains its
  broadcast and pack-store bridge, with extra helper loop setup.
- **Masked epilogue.** The batch dump calls the masked candidate
  eligible. Its emitted code uses complete V8DF calls followed by a
  scalar `log` loop at `.L8`. There is no masked vector log epilogue
  or gather/scatter retry loop in the tested log pass. The install
  predates S15-72's minimum-remainder parameter, so that threshold
  could not have caused the observed regression.
- **Call overhead and loop shape.** The short-batch path at `.L7`
  calls `__knc_vmath_log_8` for each full group, about 24.5 million
  calls under the tail estimate. Each group has two unaligned load
  halves and two store halves. The outer loop also enters and exits
  `s15_log_batch_` 4.19 million times. The original fused loop keeps
  its acceptance test, log, transforms and reductions in one pass.
  The candidate adds the compacting stores and a scratch-backed scalar
  replay, whose per-pair chain still includes divide, sqrt, the bin
  update and both additions. The four staging arrays account for
  15.18 GB of source-level reads and writes over the run. This is gross
  array traffic across repeated reuse, with neither a measured cache or
  DRAM byte count nor a net comparison against the baseline spills.
- **Actual share of log.** The prior 37.2% outside the executable
  bounds scalar libm time in the historical O3 profile. The timed O2
  pair has no per-symbol profile. If the historical share and S12-18's
  0.7653 log ratio carried over, the expected scalar remainder would
  reduce the maximum modeled saving to 7.92 s. Across actual log shares
  from zero to that historical ceiling, explaining +5.395 s requires
  a combined overhead or model residual of 5.40–13.31 s. That residual
  covers staging, calls and any failure of the isolated log-rate
  assumption on EP's small batches and inputs. The pair cannot assign
  measured seconds to those causes.

Close the EP compaction proposal as a no-go for this build. A larger
batch would amortize helper entry and scalar remainders and would still
stage every accepted value and replay the ordered transform. Eliminating
the modeled scalar remainder alone recovers only about 0.59 s at the
historical log ceiling. A second native pair is unwarranted without a
variant that removes much of the staging and a matched profile that
justifies its expected gain. This single pair supplies the observed
result and gives no estimate of run-to-run spread.

## Ranked by run-time share

Shares come from the S15-83 serial `-O3 -march=knc` capture. Reusing its
PC attribution and joining on program, source basename and loop line
gives the following observed shares. A site with multiple O3 clones
shows the aggregate executable samples for that location. The join does
not establish the share of any particular O2 clone.

| Rank | Program and source loop | Attributed share | Vectorization diagnostic |
| --- | --- | --- | --- |
| 1 | NPB-EP `ep.f90:188` | 5,446 / 10,086 (54.0%) | Unsupported control flow before operation analysis. The compacted log pass ran 5.5% slower on the card. |
| 2 | bullet `btAlignedObjectArray.h:408` | 8 / 6,408 (0.125%) across 27 census clones | Unsupported SLP instances in the retained O2 blocks. |
| 3 | bullet `btBoxBoxDetector.cpp:223` | 1 / 6,408 (0.016%) | Rejected masked-tail candidate at O2. The newer no-errno dump also has trip-count, alignment and mode refusals. |

The other matched source locations received zero executable samples.
The outside-executable shares are program-wide ceilings on scalar libm
time. They are 37.2% for NPB-EP, 5.5% for tramp3d-v4 (14 of 256 samples
total), 4.9% for bullet, 0.9% for Q2, 0.8% for HPCG, 0.3% for PB-cholesky,
0.1% for NPB-CG and 0.05% for MilkyWay-Nbody. No O3 site was joined to
the tramp3d-v4 `exp`/`pow` loop. Its newer dump shows an emitted main
vector loop alongside the masked-tail diagnostic. The NPB-CG `sparse_`
`pow` is a setup expression at `cg.f90:877` before the row loop. Q2's
three prior scalar sites have unresolved source attribution. NPB-EP
is the only mapped loop with a share large enough to justify a timed
prototype under the model-first cutoff.

## Refusals and compiler changes

- **Control flow.** EP's opt-info and the `analyze_loop_nest`/
  `vect_analyze_loop_form` block at line 188 both give
  `not vectorized: unsupported control flow in loop.` followed by
  `bad loop form.` and `couldn't vectorize loop`. The accepted block in the
  optimized CFG contains `log`, divide, sqrt, an indexed read-modify-write
  tally and the two ordered accumulators. If-conversion would require a mask
  or safe inactive operands and must preserve exceptions and memory
  visibility. It also leaves the tally conflicts, ordered FP and supported
  divide/sqrt operations to solve. Splitting off the independent log pass
  lifted the control-flow refusal for that pass in the host prototype.
- **Masked epilogue.** The exact line from the `gcc-knc-16.2.0-5` install is
  `KNC rejected masked epilogue candidate: non-contiguous or backward masked access`.
  `ix86_knc_report_loop` describes a costed candidate. An emitted main loop
  can coexist with this line, as the matching tramp3d-v4, Adobe C++ and
  Rodinia LUD loops show. ADR-0009 amendment 4 and S15-72 select scalar
  handling for 1–3 leftover iterations of an otherwise eligible masked
  candidate. The supplied compiler predates that parameter. For eligible
  forward contiguous 4+ remainders, a measured cheaper masked load/store
  path is a potential improvement. Backward or non-contiguous accesses
  require separately legal lane remapping or a scalar remainder. Applying the
  trip-count threshold alone cannot make those accesses legal.
- **SLP.** In `llvm.Misc.dt` at `dt.c:42` the loop dump gives
  `conversion not supported by target.` and `unsupported SLP instances`.
  Check the node's source and destination modes and the packing sequence,
  then add or select a legal conversion, or retry without grouping that
  instance when its VF and costs can be recomputed. A generic switch to
  disable SLP would give no evidence that a supported vector loop remains.
- **Other refusals.** Nested-loop forms call for loop distribution or
  independent inner loops. Unknown accesses need dependence or alias
  proofs. Narrow trip counts and unreliable alignment need a profitability
  treatment with scalar fallback. Complex operations and unbound math calls
  need their own supported forms before these loop changes can help.

## Prototype and follow-up tickets

EP remained scalar in the original build. The hand prototype compacts up to
64 pairs at a time, preserving the radius test and order of the accepted
pairs. A standalone contiguous loop compiled with
`-fvect-cost-model=dynamic` invokes `__knc_vmath_log_8` for groups of eight
and scalar `log` for its remainder. The final scalar loop uses ordered
volatile double-precision sums, a scalar divide/sqrt and the original
histogram update. Both Class A ELFs passed `tools/knc_lint`.

1. **Distribute guarded math producers from ordered consumers — no-go.**
   The prototype lifted the control-flow refusal for the log pass and
   matched the native scalar output. Native time rose from 97.447 s to
   102.842 s (+5.5%), so retain the shipped scalar loop. Revisit only with
   a profitable producer/replay shape. Charge compaction, scratch traffic
   and vector call tails and test inactive inputs, repeated bins,
   rounding and exception behavior.
2. **Handle an eligible descending unit-stride masked tail.** First
   reduce a retained masked-tail case and identify its actual failing data
   reference. If a hot case is proven to be unit-stride backward, test
   lane reversal and masked memory bounds with all remainder sizes.
   Preserve the S15-72 scalar choice for 1–3 iterations. Compare the
   4+ remainder against the scalar tail and charge for the remapping.
   Keep non-contiguous accesses on the scalar fallback unless dependence,
   bounds and cost are separately established. No timed masked-tail
   promotion is supported by the current samples.
3. **Recover a supported loop when one SLP pack fails.** Reduce
   the unsupported conversion at `llvm.Misc.dt` `dt.c:42` and identify the legal scalar
   operations, vector modes and packing. Test either a legal lowering
   for that conversion or a retry without that pack, with fresh VF and
   cost analysis. Require emitted vector code and the original numerical
   behavior for the reduced case. Confirm applicability to a profiled
   loop before scheduling a card throughput test. Current bullet SLP
   samples do not justify a native optimization priority.

Host artifacts under `.scratch/ep/` include the source prototype, both ELFs,
the assembly and the compiler dumps. The NPB internal timing scope is
identical in the two arms. The card wrapper ran one serial A/B pair in
an exclusive allocation and compared stdout bytes after dropping timing
and throughput lines.

## S15-120 loop records

The retained `results/<program>@O2.json` records identify 53 distinct
program/file/line sites with one or more of the three diagnostic phrases.
There are 19 masked-epilogue, 26 control-flow and 10 SLP sites. Among sites
whose block names at least one bound math function, those counts are 17,
10 and six. These counts include a site in each matching class.

S15-120's written summary lists 21 masked-epilogue, seven control-flow
and seven SLP loops. No raw opt-info files remain under its three build
directories. The retained parser associates each math call with the
preceding `couldn't vectorize loop` block, omits diagnostic coordinates,
and keeps only the first 120 characters of the merged messages.
Some messages can come from adjacent statement or vector-mode analyses.
The table gives the loop anchors and excerpts that can be reproduced
from those records. The two counts cannot be reconciled from the
remaining evidence. No matching phrases were retained under these
three categories in the `O2-nomatherrno` and `phinix` JSON loop records.
The independent slot-5 dump confirms EP's control-flow failure in that
configuration even though its original JSON has no loop record.

The profile column gives executable samples joined to the S15-83 O3
loop location. Rows with known location shares come first. `Unmapped`
means a program capture exists but that loop location could not be
joined. Those rows are ordered by each program's outside-executable
share where available. A dash means no capture was available for that
program. Ellipses mark 120-character truncation in the retained excerpts.

| Program | Recorded loop | Class | Math named in diagnostic block | Executable samples | Retained diagnostic text |
| --- | --- | --- | --- | ---: | --- |
| bullet | `btAlignedObjectArray.h:408` | SLP | `acosf`, `sqrtf` | 8 / 6,408 | `unsupported SLP instances; not vectorized: more than one data ref in stmt: MEM[(struct btMatrix3x3 *)&trans].m_el[0] = M` …<br>`unsupported SLP instances; not vectorized: statement can throw an exception: btAlignedFreeInternal (_9);; not vectorized` …<br>`unsupported SLP instances; not vectorized: statement can throw an exception: btRigidBody::setupRigidBody (this_3(D), con` … |
| bullet | `btBoxBoxDetector.cpp:223` | masked epilogue | `atan2f`, `sqrtf` | 1 / 6,408 | `KNC rejected masked epilogue candidate: non-contiguous or backward masked access` |
| bullet | `btGeneric6DofConstraint.cpp:655` | control flow | `fmodf` | 0 / 6,408 | `not vectorized: unsupported control flow in loop.; not vectorized: more than one data ref in stmt: pointInA = MEM[(const` … |
| bullet | `btGeneric6DofConstraint.h:154` | SLP | `asinf`, `atan2f` | 0 / 6,408 | `unsupported SLP instances; not vectorized: more than one data ref in stmt: MEM[(struct btMatrix3x3 *)this_7(D) + 96B].m_` … |
| bullet | `btGeneric6DofConstraint.h:426` | control flow | `fmodf` | 0 / 6,408 | `not vectorized: unsupported control flow in loop.; not vectorized: more than one data ref in stmt: MEM[(struct btMatrix3` … |
| bullet | `btTriangleShape.h:141` | control flow | `acosf`, `sqrtf` | 0 / 6,408 | `not vectorized: unsupported control flow in loop.; not vectorized: more than one data ref in stmt: pa = this_11(D)->m_ve` … |
| PB-cholesky | `cholesky.c:33` | SLP | `sqrt` | 0 / 1,166 | `unsupported SLP instances` |
| MilkyWay-Nbody | `lvm.c:753` | control flow | `pow` | 0 / 15,378 | `not vectorized: unsupported control flow in loop.; not vectorized: more than one data ref in stmt: _1193->value = o2_536` … |
| MilkyWay-Nbody | `nbody_histogram.c:569` | control flow | `sqrt` | 0 / 15,378 | `not vectorized: unsupported control flow in loop.` |
| MilkyWay-Nbody | `nbody_mass.c:341` | control flow, masked epilogue | `sqrt` | 0 / 15,378 | `not vectorized: unsupported control flow in loop.; KNC rejected masked epilogue candidate: non-contiguous or backward ma` … |
| tramp3d-v4 | `tramp3d-v4.cpp:19571` | control flow, masked epilogue | `exp`, `pow`, `sqrt` | Unmapped | `KNC rejected masked epilogue candidate: non-contiguous or backward masked access; not vectorized: more than one data ref` …<br>`not vectorized: unsupported control flow in loop.; KNC rejected masked epilogue candidate: non-contiguous or backward ma` … |
| bullet | `btContactProcessing.cpp:89` | masked epilogue | `acosf`, `sqrtf` | Unmapped | `not vectorized: Infinite loop detected.; KNC rejected masked epilogue candidate: non-contiguous or backward masked acces` … |
| bullet | `btDiscreteDynamicsWorld.cpp:832` | SLP | `sqrtf` | Unmapped | `unsupported SLP instances; splitting region at control altering definition _58 = OBJ_TYPE_REF(_8;_6->13B) (_6, _42, prox` … |
| bullet | `btRigidBody.cpp:294` | SLP | `acosf`, `powf`, `sqrtf` | Unmapped | `unsupported SLP instances; not vectorized: statement can throw an exception: btAlignedFreeInternal (_12);; not vectorize` … |
| bullet | `btSoftBodyHelpers.cpp:793` | masked epilogue | `sqrtf` | Unmapped | `not vectorized: unsupported use in stmt.; KNC rejected masked epilogue candidate: non-contiguous or backward masked acce` … |
| bullet | `btSoftBodyInternals.h:278` | masked epilogue | `acosf` | Unmapped | `Loop costings not worthwhile.; KNC rejected masked epilogue candidate: non-contiguous or backward masked access` |
| HPCG | `CG.cpp:100` | control flow | `sqrt` | Unmapped | `not vectorized: unsupported control flow in loop.` |
| HPCG | `CG_ref.cpp:101` | control flow | `sqrt` | Unmapped | `not vectorized: unsupported control flow in loop.` |
| MilkyWay-Nbody | `nbody_caustic.c:171` | SLP | `hypot`, `sqrt` | Unmapped | `unsupported SLP instances; splitting region at dont-vectorize loop 12 entry at bb156; splitting region at loop 13 exit a` … |
| MilkyWay-Nbody | `nbody_checkpoint.c:794` | control flow | `atan2` | Unmapped | `not vectorized: unsupported control flow in loop.; not vectorized: more than one data ref in stmt: MEM <unsigned char[8]` … |
| MilkyWay-Nbody | `nbody_grav.c:51` | control flow | `sqrt` | Unmapped | `not vectorized: unsupported control flow in loop.` |
| MilkyWay-Nbody | `nbody_grav.c:227` | control flow | `sqrt` | Unmapped | `not vectorized: unsupported control flow in loop.` |
| MilkyWay-Nbody | `nbody_isotropic.c:257` | control flow | `sqrt` | Unmapped | `not vectorized: unsupported control flow in loop.` |
| MilkyWay-Nbody | `nbody_king_model.c:23` | control flow | `exp`, `sqrt` | Unmapped | `not vectorized: unsupported control flow in loop.; not vectorized: vectorization is not profitable.; not vectorized: mor` … |
| MilkyWay-Nbody | `nbody_mixeddwarf.c:218` | control flow | `sqrt` | Unmapped | `not vectorized: unsupported control flow in loop.; not vectorized: vectorization is not profitable.` |
| MilkyWay-Nbody | `nbody_plummer.c:145` | control flow | `sqrt` | Unmapped | `not vectorized: unsupported control flow in loop.` |
| Q1 | `stl_construct.h:225` | control flow | `sqrt` | — | `not vectorized: unsupported control flow in loop.` |
| Q1 | `vec3.h:128` | control flow | `sqrt` | — | `not vectorized: unsupported control flow in loop.; not vectorized: more than one data ref in stmt: *attenuation_15(D) = ` … |
| bots.alignment | `alignment.c:447` | SLP | `log` | — | `unsupported SLP instances` |
| bots.alignment | `alignment.c:517` | SLP | `log` | — | `unsupported SLP instances` |
| embench.wikisort | `libwikisort.c:366` | control flow | `sqrt` | — | `not vectorized: unsupported control flow in loop.; not vectorized: more than one data ref in stmt: *a_464 = *b_465;; not` … |
| llvm.Adobe-C++.functionobjects | `benchmark_results.h:88` | masked epilogue | `exp`, `log` | — | `KNC rejected masked epilogue candidate: non-contiguous or backward masked access` |
| llvm.Adobe-C++.functionobjects | `benchmark_results.h:118` | masked epilogue | `log` | — | `KNC rejected masked epilogue candidate: non-contiguous or backward masked access` |
| llvm.Adobe-C++.loop_unroll | `benchmark_results.h:88` | masked epilogue | `exp`, `log` | — | `KNC rejected masked epilogue candidate: non-contiguous or backward masked access` |
| llvm.Adobe-C++.loop_unroll | `benchmark_results.h:118` | masked epilogue | `log` | — | `KNC rejected masked epilogue candidate: non-contiguous or backward masked access` |
| llvm.Adobe-C++.simple_types_constant_folding | `benchmark_results.h:88` | masked epilogue | `exp`, `log` | — | `KNC rejected masked epilogue candidate: non-contiguous or backward masked access` |
| llvm.Adobe-C++.simple_types_constant_folding | `benchmark_results.h:118` | masked epilogue | `log` | — | `KNC rejected masked epilogue candidate: non-contiguous or backward masked access` |
| llvm.Adobe-C++.simple_types_loop_invariant | `benchmark_results.h:88` | masked epilogue | `exp`, `log` | — | `KNC rejected masked epilogue candidate: non-contiguous or backward masked access` |
| llvm.Adobe-C++.simple_types_loop_invariant | `benchmark_results.h:118` | masked epilogue | `log` | — | `KNC rejected masked epilogue candidate: non-contiguous or backward masked access` |
| llvm.Adobe-C++.stepanov_abstraction | `benchmark_results.h:88` | masked epilogue | `exp`, `log` | — | `KNC rejected masked epilogue candidate: non-contiguous or backward masked access` |
| llvm.Adobe-C++.stepanov_abstraction | `benchmark_results.h:118` | masked epilogue | `log` | — | `KNC rejected masked epilogue candidate: non-contiguous or backward masked access` |
| llvm.Adobe-C++.stepanov_vector | `benchmark_results.h:88` | masked epilogue | `exp`, `log` | — | `KNC rejected masked epilogue candidate: non-contiguous or backward masked access` |
| llvm.Adobe-C++.stepanov_vector | `benchmark_results.h:118` | masked epilogue | `log` | — | `KNC rejected masked epilogue candidate: non-contiguous or backward masked access` |
| llvm.BenchmarkGame.partialsums | `partialsums.c:41` | control flow | `pow`, `sqrt` | — | `not vectorized: unsupported control flow in loop.` |
| llvm.Misc.fbench | `fbench.c:661` | control flow | `asin` | — | `not vectorized: unsupported control flow in loop.` |
| llvm.Misc.mandel | `mandel.c:34` | control flow | `hypot` | — | `not vectorized: unsupported control flow in loop.; not vectorized: volatile type: accum.0_30 ={v} accum;; not vectorized` … |
| llvm.Misc.whetstone | `whetstone.c:110` | control flow | `exp`, `log` | — | `not vectorized: unsupported control flow in loop.` |
| polybench.cholesky | `cholesky.c:33` | SLP | `sqrt` | — | `unsupported SLP instances` |
| polybench.gramschmidt | `gramschmidt.c:34` | SLP | `sqrt` | — | `unsupported SLP instances` |
| rodinia.heartwall | `kernel.c:120` | control flow | `sqrt` | — | `not vectorized: unsupported control flow in loop.` |
| rodinia.srad_v1 | `graphics.c:121` | control flow | `exp`, `log` | — | `not vectorized: unsupported control flow in loop.` |
| rodinia.streamcluster | `streamcluster_omp.cpp:685` | masked epilogue | `log` | — | `not vectorized, possible dependence between data-refs *_25 and *_31; KNC rejected masked epilogue candidate: non-contigu` … |
| rodinia.streamcluster | `streamcluster_omp.cpp:758` | control flow | `log` | — | `not vectorized: unsupported control flow in loop.` |

### Cross-checks from the newer compiler

These selected no-errno dump blocks distinguish a rejected candidate
from a refused main loop. They use the supplied `gcc-knc-16.2.0-5` and
are separate evidence from the earlier O2 records above.

| Program and loop | Math | Dump result |
| --- | --- | --- |
| NPB-EP `ep.f90:188` | `log` | `not vectorized: unsupported control flow in loop.` followed by `bad loop form.` and `couldn't vectorize loop`. Optimized CFG puts `log` at line 193 behind the branch. |
| tramp3d-v4 `tramp3d-v4.cpp:19571` | `exp`, `pow` | Emitted main vector loop with `KNC rejected masked epilogue candidate: non-contiguous or backward masked access` and `Vectorization factor too high for epilogue loop.`. |
| bullet `btBoxBoxDetector.cpp:223` | `atan2f` | `not vectorized: iteration count smaller than vectorization factor.`, `no array mode for V16SF[2]` and `Loop costings not worthwhile.` are among the rejected modes. |
| bullet `btSequentialImpulseConstraintSolver.cpp:1114` | `cosf`, `sinf` | `not vectorized: unsupported control flow in loop.` and `bad loop form.`. No retained S15-120 record attributes this line. |
| llvm.Misc.dt `dt.c:42` | `cosf` at line 43, `sinf` at line 44 | `conversion not supported by target.`, then `unsupported SLP instances`. No S15-83 profile. |

The historical inputs are [S15-120](s15-120-vmath-census.md),
[S15-72](s15-72-masked-tail.md), [ADR-0009](../adr/0009-knc-tuning-model.md),
[ADR-0014](../adr/0014-knc-vector-abi-and-vmath-binding.md) and the S15-83
profile reports and captures in `.work/_shared/S15-83/`. The log-only
throughput estimate reuses [S12-18](s12-18-double-vmath.md).
