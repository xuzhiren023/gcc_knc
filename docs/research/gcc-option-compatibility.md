# GCC-KNC option compatibility (S16-81)

This audit applies [ADR-0023](../adr/0023-gcc-compatibility-zero-additional-learning.md) to the GCC 16.2.0
KNC build at `3ce3091e643` (S16-82). T1 requires a `knc` build at or after
that revision. It prints the slot and the revision and dirty state recorded
at build time. Its driver preflight rejects builds that still enable OpenMP
implicitly under PHINIX. The x86 comparisons use the ordinary
x86 options of the existing `portability/x86-a` GCC 16 build at `4bb66c69fa7`
with `-march=skylake-avx512`. The portability tree contains KNC source, so
these results are references for its upstream x86 paths.

`KNC_GCC_SLOT=2 python tools/check.py --option-compat` selects T1. Use a
current KNC build with Fortran enabled and an existing `portability/x86-a`
build. T1 compiles one macro-selected C fixture. The Fortran companion
exercises language defaults and native Fortran MIN/MAX IR. It checks
function-local assembly, compiler diagnostics and selected GIMPLE dumps.
The matrix runs on the host. Assembly tests establish the worker count passed
to libgomp. Runtime environment resolution below is based on the libgomp
source. S16-82 separately ran the bare and fixed forms on the card.
T1 reports the measured compatibility gaps as XFAIL under their follow-up
ticket IDs. An XPASS fails the check and identifies the assertion to remove
from the expected-gap list. Any unexpected assertion failure also fails T1.
The audited build passes 321 assertions and reports 13 XFAILs.

## Option inventory

The sources are `gcc/config/i386/i386.opt`, `i386-options.cc`, `i386-knc.cc`,
`linux-k1om.h`, `knc-driver.cc`, `gcc/common.opt`, `gcc/params.opt` and
the KNC code in libgomp and libgcc. The adaptive slot supplies the S15-88
experimental control.

| Option or value | ADR-0023 classification | Behavior and justification |
|---|---|---|
| `-march=knc`, `-mtune=knc` | Production | Existing architecture and tuning selectors identify the target and its costs. |
| `-mknc` | Internal | Undocumented ISA mask representation selected by `-march=knc`. |
| `-mphinix` | Production | Driver profile for KNC execution and tuning with a terminal presentation. `-O3` alone cannot express target selection, autodetection or presentation. |
| `-mphinix-banner`, `-mno-phinix-banner`, `-mprogress`, `-mno-progress` | Production | Driver presentation controls. Upstream optimization reporting has no terminal banner or job progress control. |
| `-mknc-card=` | Production | Selects a card tuning, with `native` autodetection under PHINIX. `-mtune=knc` is shared across the cards and cannot specify their separate prefetch distances. |
| `-mknc-huge-alloc` | Production, explicit | Link-time allocator selection. Compiler optimization levels and libgomp tuning do not select a program's allocator. |
| `-mveclibabi=knc` | Default under upstream authorization, named exception | Uses the upstream library selector. The KNC value names its ABI. Calls that require no errno side effect are eligible under ADR-0014. |
| `-Wknc-unsafe-cbrtl` and its negative | Production | A target-specific diagnostic for the MPSS cbrtl substitution. Existing generic warnings do not identify that compatibility fallback. |
| `--param=knc-threads-per-core` | Production tuning | Models active contexts for generation costs. The runtime OpenMP team-size control cannot provide a compiler cost assumption. |
| `--param=knc-prefetch-l1-distance`, `knc-prefetch-l2-distance` | Production tuning | Adjust the two distances independently. The driver supplies model defaults when unspecified. Upstream `prefetch-latency` is a single latency estimate. |
| `-mknc-indirect-prefetch` and its negative | Default under upstream authorization | Enabled at KNC `-O2` and above for speed and subject to `-fprefetch-loop-arrays`. The target switch permits ablation of the bounded reduction path alone. |
| `-mknc-indexed-prefetch`, `-mknc-per-thread-integer-costs`, `-mknc-adaptive-autopar` and their negatives | Experimental | Ablate bounded indexed lookahead, integer cost tables and adaptive worker choice respectively. Promotion for indexed lookahead and adaptive autopar is conditional on their application gates. |
| `--param=knc-mask-gpr-move-cost`, `knc-short-loop-cost`, `knc-small-nest-slp` | Experimental controls | Vary mask register cost, short-loop tail costing and small-nest SLP costing independently of enabling the vectorizer. The move-cost parameter defaults to the current production cost. |
| `--param=knc-indirect-prefetch-min-trips`, `knc-indirect-prefetch-min-span-kib` | Experimental controls | Vary the bounded prefetch admission gates independently of hint distance. Zero selects the built-in thresholds. |
| `-mprefer-vector-width=`, `-malign-data=cacheline`, `-munroll-only-small-loops` | Upstream selectors used by KNC | The latter two are PHINIX defaults. Explicit data alignment and loop-unroll settings win. |

### Additions in generic option files

| Option | Classification | Point 5 justification |
|---|---|---|
| `-floop-column-walk` | Production default on KNC at `-O3` | `-floop-interchange` cannot tile the independent output dimensions while keeping each cell's reduction order and providing an alias-checked serial fallback. Graphite's `-floop-nest-optimize` is a separate polyhedral pass, with different legality and availability. The generic switch gives this category A pass its own override. S15-117 exercises the admitted shape. |
| `--param=parloops-max-alias-checks` | Under `-ftree-parallelize-loops`, all targets | Limits pairwise runtime range checks. `parloops-min-per-thread` governs work size and cannot bound the check count. Zero disables alias versioning. |
| `--param=prefetch-unknown-trip-unroll` | Production tuning under `-fprefetch-loop-arrays` | Bounds prefetch-driven unrolling of unknown-trip loops on targets with two-level tuning. `-funroll-loops` controls general unrolling, and `prefetch-latency` sets neither a trip threshold nor an unroll cap. |
| `--param=vect-masked-epilogue-min-niters` | Production tuning under vectorization | Selects the crossover between the scalar and masked copies at runtime. `vect-partial-vector-usage` permits partial vectors and supplies no runtime crossover. |
| `--param=tablejump-index-reg` | Production code-generation tuning | Shares one register load for the switch range check and index. GCC's jump-table controls select table use and do not select index operand reuse. |
| `--param=ldist-keep-vector-loops` | Production tuning under loop pattern distribution and vectorization | Keeps full-width vectorizable copy, move or fill loops. The upstream `-fno-tree-loop-distribute-patterns` switch disables the entire pass. |
| `--param=cunrolli-grow-size` | Production tuning under early complete unrolling | Limits code growth before vectorization while leaving late complete unrolling available. General unroll flags and limits do not independently select this early growth policy. |
| `--param=colwalk-min-stride`, `colwalk-tile-bytes`, `colwalk-tile-rows` | Production tuning under `-floop-column-walk` | Supply the stride admission threshold and output tile dimensions of the order-preserving pass. Cache-size params and Graphite tile settings do not specify these three quantities for this pass. |

### Driver and runtime environment

| Control | Classification | Consumer |
|---|---|---|
| `GCC_KNC_FORCE_TERMINAL`, `GCC_KNC_CARD_ROOT` | Experimental test controls | Driver terminal detection and card discovery test root. |
| `MAKEFLAGS` | Existing environment contract | Driver avoids disruptive terminal output under parallel make. |
| `GOMP_KNC_THREADS_PER_CORE` | Production runtime tuning | Sets density when libgomp supplies KNC placement. The OpenMP variables `OMP_PLACES`, `OMP_PROC_BIND` and `OMP_NUM_THREADS`, and upstream `GOMP_CPU_AFFINITY`, retain their roles. |
| `GOMP_KNC_DELAY`, `GOMP_KNC_FORK_PREFETCH`, `GOMP_KNC_PARK` | Experimental runtime controls | Allow spin-delay, fork-prefetch and pool-parking ablations independently of the standard OpenMP controls. Libgomp supplies defaults. |
| `KNC_HUGE_ALLOC_REPORT` | Experimental diagnostic | Emits allocator statistics when the KNC allocator is linked. |
| `OMP_NUM_THREADS`, `OMP_DYNAMIC`, `OMP_THREAD_LIMIT`, `OMP_WAIT_POLICY`, `OMP_STACKSIZE`, `GOMP_STACKSIZE`, `GOMP_SPINCOUNT`, `MALLOC_ARENA_MAX` | Existing environment contracts | Standard or inherited runtime controls. KNC derives some defaults in their absence. The KNC libgomp arena policy honors an explicit `MALLOC_ARENA_MAX`. |

## Authorization and diagnostics matrix

| Mechanism | Policy and T1 evidence | Result |
|---|---|---|
| KNC vector lowering and masked tail | `-O2`, `-O3` and explicit vectorization at `-O1` with a permissive cost model emit a masked packed tail. `-O1` and disabling loop or all vectorization suppress it. The vectorizer reports the actual masked epilogue in unfiltered and vector output. | Pass |
| KNC `-O2` vector cost model | KNC defaults to `cheap` at `-O2` as a target tuning under ADR-0023 point 2. S8-09 chose it to admit profitable versioning and masked epilogues. Explicit `-fvect-cost-model=very-cheap` restores the upstream default and suppresses both the masked tail and the epilogue vectorization record for the fixture. | Pass |
| Basic-block SLP | Packed multiply and the basic-block optimized record under `-fopt-info-vec`, with loop vectorization disabled. | Pass |
| Streaming and bounded indirect prefetch | At `-O2` and above for speed, shared prefetch authorization produces both forms. KNC's default `-O1` and `-Os`, and explicit `-fno-prefetch-loop-arrays`, suppress them. At `-O1`, explicit `-fprefetch-loop-arrays` enables the stream hints. The target-specific negative suppresses bounded indirect prefetch alone. | Pass |
| Prefetch distances | Default stream displacements are 1024 and 2048 bytes. The 5100 driver tuning yields 1024 and 1856 even with `prefetch-latency=1`. Individual overrides yield 512 and 4096. The bounded-indirect and indexed forms use a separate 32-iteration policy in `ix86_knc_indirect_prefetch_policy`. The driver distances apply to the stream hints. | Pass for card-tuned stream displacements |
| Indexed prefetch | Authorization includes experimental `-mknc-indexed-prefetch`. The lookahead produces a scalar fallback clone and a register-address hint. The shared negative disables it even with the experiment enabled. | Pass, production promotion pending S16-49's gate |
| Prefetch records | Streaming, bounded indirect and indexed transformations appear in assembly or the detailed aprefetch dump. The pass omits the optimized or missed records in both unfiltered and loop opt-info. | XFAIL, S16-90 |
| Loop distribution | The KNC default preserves a vectorizable copy. Explicit `--param=ldist-keep-vector-loops=0` emits a `memcpy` call. Loop-group opt-info omits the decision to keep the copy as a loop. | Pass for code generation and override. XFAIL for the keep record, S16-90. |
| Bare and fixed autopar | Default off, explicit off and `-O0` keep the loop serial. `-O1` honors explicit authorization. Fixed requests four workers. Bare passes zero as the third argument to `GOMP_parallel`, even with `OMP_NUM_THREADS=7` in the compiler process. In `libgomp/parallel.c`, `gomp_resolve_num_threads` reads the ICV initialized by `libgomp/env.c` for that zero argument. | Pass at T1 |
| Autopar guards and records | The fixed matrix sees an iteration cutoff, a runtime alias-range guard and the serial path when `omp_in_parallel()` is true. Parallelization and alias versioning have loop-group records. The iteration and nesting guards are silent. | Pass for assembly and alias/parallel records. XFAIL for guard records, S16-90. |
| FP autopar | Fortran MIN/MAX reductions parallelize at strict defaults. C float sum parallelizes only with effective associative math. The tested enable cases are unsafe, fast and associative with both prerequisites. Standalone associative, finite-only, non-trapping alone, reciprocal-only and fast with a final no-associative override leave sum serial. | Pass |
| Vector math | C `expf` binds under `-fno-math-errno` or fast math. Default C errno, explicit errno, disabled vectorization, another ABI and `-O1` suppress that binding. Fortran `-O2` binds with its default settings. | Pass, ADR-0023 point 2 exception |
| Double `erf` and `erfc` | Both bind without unsafe math when errno is disabled, and `erf` binds at default C errno because GCC already treats it as const. ADR-0023 reports 1.05 and 1.75 ULP respectively. The lead adopted an unsafe-math gate for the current vector implementations unless measurements establish scalar-class accuracy. Under unsafe math, ordinary errno and const semantics still govern call replacement. | XFAIL against the accuracy gate, S16-89 |
| Vector math records | Unfiltered and vector opt-info show generic vectorized-loop records and omit the KNC library binding. | XFAIL, S16-90 |
| Reciprocal division and square-root estimates | x86 SF estimates require unsafe, finite and non-trapping math together and respond to the vector reciprocal mask. Individual flags or removing a prerequisite suppress that form. X86 emits ordinary double-precision division and square root. KNC uses the corrected sequences in all rows. The estimate opcodes inside those sequences are intermediate steps. | Pass for authorization. S15-53 tracks the absent fast KNC forms as a missed optimization under point 1. |
| Middle-end reciprocal fold | Shared divisor is reused as a reciprocal under `-freciprocal-math` on both targets. It leaves the backend authorization unchanged. | Pass |
| FMA contraction | `fast` fuses the update. `off` leaves separate operations and preserves explicit `fmaf`. Under `on`, the initial C gimplification contracts a single expression when the target has a scalar FMA optab. The x86 reference has one and fuses. KNC lacks one, so the split code follows upstream semantics. Both targets keep a multiply and add in separate statements unfused under `on`. | Pass |
| PHINIX | Both flag orders preserve the selected optimization level and explicit tree vectorization, prefetch, OpenMP, fixed autopar and FP settings. The profile supplies `-fprefetch-loop-arrays` at either position of `-O1` and produces hints for a row-strided stream, as does explicit prefetch at `-O1`. An explicit `-fno-prefetch-loop-arrays` wins. The pragma produces a fork only with explicit `-fopenmp`. Bare PHINIX leaves autopar off pending S16-69. | Pass for the compared overrides and the profile's stream prefetch default |

The column-walk materialization already reports the guarded tiling under the
loop group (`gimple-loop-colwalk.cc`). Loop distribution reports materialized
distribution and builtin generation (`tree-loop-distribution.cc`), while the
KNC choice to preserve a vectorizable loop has no specific decision record.
The KNC-specific cost decisions for small-nest SLP and unrolling are
heuristics. The vectorization passes report the resulting transformation.
RTL-only instruction-selection decisions, including corrected div/sqrt,
table-jump register reuse and machine FMA selection, have no optgroup at the
point of selection. ADR-0023 point 6 calls out this limitation for RTL
lowering. Driver/profile controls and libgomp runtime decisions are outside the
GIMPLE optimization-record interface.

## Follow-up proposals

| Ticket | Proposed change | ADR-0023 rule and fix layer |
|---|---|---|
| S16-89 | Require unsafe math for double vector erf and erfc | Point 2. Gate declaration selection for these two functions in the KNC veclib hook and preserve ordinary errno semantics. |
| S16-90 | Report streaming, bounded indirect and indexed prefetch decisions in opt-info | Point 6. Use the existing loop-prefetch optgroup and emit optimized or missed records at each decision site. |
| S16-90 | Report the autopar iteration and active-team fallback guards | Point 6. Emit loop-group records from parloops at guard construction alongside the parallelization and alias record. |
| S16-90 | Identify actual KNC vector library bindings in opt-info | Point 6. Emit a vector-group record at the vectorizer's committed call-lowering point. |
| S16-90 | Explain why loop distribution kept a KNC copy, move or fill loop | Point 6. Report the production keep decision in the loop distribution pass. The matrix exercises a retained copy. |
