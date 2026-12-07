# S16-59. Can two-dimensional packing beat the existing choices?

On one KNC hardware thread, opt-in packing sped up single and paired 4×4 products by 3.16× to 7.42× over frozen GCC in the four-arm comparison. On the final build, the speedups over the same compiler with packing disabled were 4.19× and 7.54× in FP32, and 3.14× and 6.07× in FP64. The 3×3, 8×8 and rectangular products kept their existing strategies. Across the development and S15-57 corpus, only four WRF routines selected packing. WRF's `algebra_short` eliminated six scatters, with a 0.45% decrease in whole-routine median time on the final build. The switch stays off by default because packing changes fractional paired-product results relative to x87, by up to 4 ULPs in FP32 and 11 ULPs in FP64 on the tested inputs.

The frozen compiler (`7fabe5e308c`, ordinary `-O3`) vectorizes one row of a single 4×4 FP32 product at a time. It uses four of sixteen lanes. For the paired product it hoists the right-hand input and uses x87. Neither path computes several rows in one packed result. The red assembly tests also fail on the clean slot-3 parent `db3a2158396`. The ordered 2×2 scalar reduction passes on both compilers.

## Frozen assembly

The functions in `tests/t1/knc-small-products.c` take ordinary nonoverlapping pointers with no vector alignment promise. The paired case computes both A·B and A·Bᵀ in one loop. The shared dimension is the innermost loop. Counts below come from `.scratch/frozen.s`. A gather or scatter site includes its mask-completion branch.

| Shape | Frozen code |
| --- | --- |
| Single 4×4 FP32 / FP64 | Both use mask 15, 16 gathers, 16 masked FMAs, 12 blends and four scatters. The active lanes belong to one row. |
| Paired 4×4 FP32 / FP64 | Both use four passes through an x87 row body. Each body contains 28 multiplies for 32 product terms, sharing the four diagonal terms. FP32 materializes all 16 right-hand values on the stack before the loop. |
| Single 3×3 FP32 | Straight-line x87, 27 multiplies, nine FP32 output stores. |
| Single 8×8 FP32 | Eight lanes per row, 64 masked gathers and FMAs, eight scatters. |
| 2×3 by 3×5 FP32 | Five lanes per row, six masked gathers and FMAs, two scatters. |
| Ordered 2×2 dot | Four scalar multiplies, one output. Its final broadcast transports the scalar return value. |

Selected instructions from the **linked probe binaries** under `.work/_shared/S16-59/`. Addresses refer to the named executable.

| Arm | Single 4×4 FP32 | Paired 4×4 FP32 |
| --- | --- | --- |
| Frozen and loop-only | `400ee8 vgatherdps (%rsi,%zmm1,4),%zmm3{%k2}`, `400f08 vfmadd231ps (%rdi){1to16},%zmm3,%zmm2{%k1}`, `400f91 vscatterdps %zmm2,(%rdx,%zmm1,4){%k6}` | `401184 fstps -0x10(%rsp)`, `4011fa fmul %st(1),%st` |
| Frozen scalar and SLP-only | `400f3d fmul %st(1),%st` | `40107a fmul %st(1),%st` |
| MPSS GCC 5.1.1 | `400ee6 fmul %st(5),%st`, `400f7b fstps (%rdx)` | `4012b0 fmul %st(1),%st`, `4012e7 fstps -0x10(%rdx)` |
| Diagnostic FP32 2D assembly | `400da0 vpermf32x4 $0x0,%zmm1,%zmm4`, `400da7 vfmadd231ps %zmm0{aaaa},%zmm4,%zmm2`, `400dd4 vpackstorelps %zmm2,(%rdx)` | `400e2a vpermd %zmm1,%zmm5,%zmm5` forms Bᵀ once. Separate accumulators consume the same swizzled A. |

## Model

One call computes 16 ordered, four-term dot products, or 32 for the pair. Model date 2026-11-27. The requested profile is one context on one reserved core of the production project 7120-class card. The native driver subsequently reported CPU 1. Inputs have distinct small signed integer entries. Their products and partial sums fit exactly in both formats. The model and driver use the same inputs. Matrix bases are 64-byte aligned at run time, with ordinary page backing. The alignment is invisible to the compiled kernels. Warm working sets are 192 B (single FP32) and 256 B (pair), excluding stack and constants. The largest case uses 768 B. No measured application share exists for the two 4×4 shapes. S15-55 identified MilkyWay's 3×3 symmetric FP64 matvec as an unrelated development case. Hot fixed-size matrix products were absent from its other surveyed development units. A whole-program speedup for this proposal is unknown.

The modeled pack assigns lane `4*i+j` to output `[i,j]`. Each step replicates one row of B into all four 128-bit groups, selects one element per row of A with a swizzle, and accumulates in increasing k order starting from positive zero. The pair pays for an index-vector load and transpose, then reuses both inputs. Both cases pay for unaligned load and store pairs, including at the probe's aligned addresses. The diagnostic uses contraction. Any automatic lowering must respect the language's evaluation precision, contraction setting, observable exceptions and ordering. When contraction is off it must cost separate multiply and add, including the initial addition.

knc-twin 0.4.0, `card-7120-measured`, one function invocation with hot L1 data and code, predicted branches, actual instruction encodings and return. The unit for the following tables is core cycles per call, except the instruction counts. The source for each term is the corresponding `.scratch/{frozen,proposed}-{single4f,paired4f}-{bounds,simulate}/result.json`. The frozen trace comes from the staged executable and the diagnostic trace from its assembled kernel object. Both passed the twin's expected-output check. Card time also includes the calling loop.

| Term | Frozen single | 2D single | Frozen pair | 2D pair |
| --- | ---: | ---: | ---: | ---: |
| Dynamic instructions | 118 | 16 | 468 | 29 |
| Minimum issue events | 71 | 14 | 455 | 25 |
| Thread issue spacing, 2 × events − 1 | 141 | 27 | 909 | 49 |
| L1 port occupancy | 38 | 7 | 189 | 10 |
| Gather unit occupancy | 112 | — | — | — |
| x87 unit occupancy | — | — | 394 | — |
| Trace dependency path, cold start | 48 | 35 | 68 | 41 |
| Resource lower bound excluding cold-start path | **141** | **27** | **909** | **49** |
| Twin reported trace bound (`conditional_bound`) | 141 | 35 | 909 | 49 |
| In-order prediction (`unvalidated_scenario_estimate`) | **305** | **56** | **1343** | **96** |

On the single product the pack replaces 16 masked gathers and four scatters with two input unpack pairs, four permutations, four swizzled FMAs, a zero and an output packstore pair. The pair has two independent result chains, two output store pairs and six live vector registers at peak in the sketch. Neither sketch spills, calls helpers or reduces horizontally. Useful matrix traffic is unchanged. The model excludes L2 and DRAM service after warmup and excludes interference and caller overhead. Its L1 access counts include issued half-loads/half-stores and the return.

The one-context issue spacing is verified architectural evidence (R01 pp. 19, 23–24; `thread_issue_interval`), and the 64 B lines and 32 KiB L1 are verified architectural geometry (R01 pp. 22–23; `cache_line_bytes`, `l1_data_capacity`). Four-cycle register arithmetic and six-cycle shuffle/permute dependencies are reported production-card inputs (S6-03; R17 slide 12, R02 pp. 32–33; `vector_arithmetic_latency`, `vector_long_latency`). The executable predictions apply in-order dependencies, issue spacing and interlocks. They allow eligible U/V pairs and overlap of gather occupancy with independent work. There are no sibling workers to cover a blocked context.

All four bounds and predictions returned `ok`, with `unsupported=[]`. Calibration state was `imported_microbenchmarks_with_compiled_heldout_check`. Matrix products have no validated shape in this profile. The leading simulated stall counts were dependency 107, spacing 93, resource 9 (frozen single); dependency 21, spacing 15, store interlock 2 (2D single); spacing 323, x87 serialization 296, dependency 180, store interlock 78 (frozen pair); dependency 37, spacing 27, store interlock 2 (2D pair).

The twin assumes resident instructions, fixed-level L1 hits, measured register latencies without extra bypass delays, and line-wise gather/scatter completion. It accounts for slow prefixes, assumes no separate penalty for crossing a fetch boundary, and serializes x87 memory operands. The derived or assumed inputs used across the traces include a one-cycle forward-transfer bubble, zero loop-back bubble, five-cycle vector load/merge, 11-cycle gather first-line latency, two-cycle gather mask delay, one-cycle mask operation, and 11.20 cycles per additional scatter line with one context. The latter marginal cost is inactive for a one-line row. Other inputs include a four-cycle post-store load interlock, seven-cycle same-line forwarding latency, load/store pairing enabled, branch excluded as the U member of a pair, three-cycle x87 loads and moves, and one extra cycle for x87 arithmetic memory operands. The result files retain each parameter's status and the full assumption lists.

**Prediction before card timing.** The FP32 diagnostic predicts 5.45× over the frozen single and 13.99× over the frozen pair. These ratios compare the two modeled instruction streams only. Four issued operations per arm in place of the folded A swizzles, a spilled shared transpose, or retaining masked gathers would change the comparison. An automatic choice must beat the fastest legal scalar, SLP and loop choice after such costs. Reject the proposed pack for a shape if its native median loses to the best existing choice, or exact outputs differ. Treat differences within 20% in the twin as undecided. Investigate native deviations above 15% from the prediction, starting with call overhead, x87 stack traffic and gather completion. The published R13 speedups have separate baselines.

## First card run

The handwritten FP32 diagnostic reduced the single median from 198.07 to 39.68 ns/call (4.99×, predicted 5.45×) and the paired median from 781.48 to 61.01 ns/call (12.81×, predicted 13.99×). Both scalar and SLP-only controls used x87 for the 4×4 products. The loop-only control reproduced the frozen single-product gains over scalar, including the 8×8 and rectangle.

All six arms passed the integer oracle before timing on CPU 1 of the production card. The exclusive reservation reported no overlapping jobs or foreign processes. All five 100,000-call samples per measured shape and arm are in `.work/_shared/S16-59/card-probe.json`, job `claude-e7dffca61a5b406aace2a05f78549d03`.

The run recorded wall time in ns. At the production 7120 nominal 1.238 GHz (`nominal_core_clock`, verified R15 Table I p. 1619 and R05 p. 5), the respective medians would correspond to 245.2, 49.1, 967.5 and 75.5 core cycles. The actual clock during this run is unknown. Ratios below divide each modeled cycle term by that conditional conversion.

| Model term / measured time | Frozen single | 2D single | Frozen pair | 2D pair |
| --- | ---: | ---: | ---: | ---: |
| Issue spacing and resource lower bound | 0.58 | 0.55 | 0.94 | 0.65 |
| L1 port | 0.15 | 0.14 | 0.20 | 0.13 |
| Gather unit | 0.46 | — | — | — |
| x87 unit | — | — | 0.41 | — |
| Cold-start dependency estimate | 0.20 | 0.71 | 0.07 | 0.54 |
| In-order prediction | 1.24 | 1.14 | 1.39 | 1.27 |

The frozen pair is within 7% of its issue bound at nominal clock. Reducing the instruction count has more headroom than rescheduling that x87 path. The simulator overpredicts the frozen pair most strongly. Its trace charges 296 stall cycles to x87 serialization and 78 to the store interlock, both sensitive to the handling of the stack temporaries visible in the linked disassembly. The frozen single includes one-line gather completion in the model, and the diagnostic pair includes a dependent transpose and two accumulation chains. Their residuals also exceed the 15% investigation threshold. Caller overhead would increase measured time and cannot explain the direction of those residuals. The available wall times cannot identify a hardware latency or isolate a single stall cause. The native compiler-generated comparison remains necessary.

## Implementation and rounding check

On slot-3 parent `db3a2158396`, making the existing complete unroller expose both output axes let basic-block SLP form the desired packs. In the late-unrolling diagnostic, `.scratch/late.s`, the single FP32 product has four full-width FMAs and one unaligned output-store pair. The paired product reuses swizzled A values for two output vectors. This diagnostic used unroll hints solely to test pass ordering.

That experiment also exposed a contraction change in the pair: frozen GCC uses x87 multiply and add, while ordinary full-width SLP introduced FMAs. A second diagnostic, `.scratch/blocked-mul.s`, found that the parent vectorizer drops a scalar expression barrier when emitting a packed assignment. The candidate preserves the barrier through SLP. It inserts barriers on scalar-path multiplies when exposing a nest that the loop vectorizer declined. For a chosen masked loop plan it keeps the original contraction setting. The assembly tests now distinguish the frozen single's contracted form from the pair's separate multiply/add form.

The switch is `--param=knc-small-nest-slp=1` (default 0). The implementation compares the existing loop plan or scalar fallback with the cost of exposing full output packs, using the memory dependences and byte steps along both output dimensions. The packed estimate includes data movement, rearrangements, arithmetic and a scalar tail. Scalar recurrences across output axes disqualify a pack. The existing unroller, redundancy elimination and SLP passes generate the code.

The clean slot-3 build at `a097cf0072a` passed all ten function-scoped product and scalar-control scans. With the switch off and on, `slp_barrier` emitted separate `vmulps` and `vaddps` instructions. The parent emitted a fused instruction across the explicit expression barrier. Host check log: `.work/_shared/S16-59/run-state/logs/s16_59_candidate_a097cf0-20261128-004942.log`.

### What the compiler selected

Costs are instruction estimates from `.scratch/products-on.vect`. The packed-body cutoff of **200 is an estimate (E)**. It reuses GCC's generic complete-peeling code-growth limit, `--param=max-completely-peeled-insns` (`gcc/params.opt`). The 8×8 estimate of 264 exceeds that limit even though its alternative costs 544. The first card probe measured only the retained 8×8 loop. A KNC calibration would compare the emitted packed and retained bodies on the same card with checked outputs, one worker and at least five interleaved samples for independent nests on both sides of the proposed cutoff. Both variants must actually emit the intended code. Record code size, spills, median and range in ns/call; use smaller and larger neighboring shapes to see whether cost predicts a repeatable crossover. The alternative column below gives the selected loop or scalar cost. Store pairs are IMCI low/high unaligned stores.

| Shape | Packed / alternative cost | Switch off | Switch on |
| --- | ---: | --- | --- |
| Single 4×4 FP32 | 34 / 144 | 16 masked gathers and FMAs, four scatters | Four full-register FMAs, one output store pair |
| Paired 4×4 FP32 | 56 / 480 | x87 row loop | Eight packed multiplies, eight adds, two output store pairs |
| Single 4×4 FP64 | 68 / 144 | 16 masked gathers and FMAs, four scatters | Eight full-register FMAs, two output store pairs |
| Paired 4×4 FP64 | 136 / 480 | x87 row loop | 16 packed multiplies, 16 adds, four output store pairs |
| Single 3×3 FP32 | 117 / 117 | 27 x87 multiplies | Retains scalar. Nine outputs leave only a scalar tail in the cost model. |
| Single 8×8 FP32 | 264 / 544 | 64 masked gathers and FMAs, eight scatters | Retains the loop. The packed body exceeds the growth budget. |
| 2×3 by 3×5 FP32 | 130 / 56 | Six masked gathers and FMAs, two scatters | Retains the cheaper loop. |
| Ordered 2×2 reduction | Ineligible | Four x87 multiplies | Same scalar reduction. There is only one output. |

The FP32 on binary emits `401194 vfmadd213ps %zmm8,%zmm1,%zmm0` and `4011ac vpackstorelps %zmm0,(%rdx)` for the single product. The pair reuses four swizzled A vectors, issues separate multiply/add at `40120c` and `401212`, and writes both outputs at `401244` and `4012c1` (low halves). It pays four indexed permutations for the transposed products. Off and frozen both use `401168 vgatherdps (%rsi,%zmm1,4),%zmm3{%k2}` in the single. GCC 5.1.1 emits `401156 fmul %st(5),%st` there. In FP64 the on single stores two vectors at offsets 0 and 64. The on pair combines permuted input halves with masks, multiplies at `4014d6` and adds at `4014fa`. Linked disassemblies and the complete on/off compiler listings are under `.scratch/`.

MilkyWay's `nbody_grav.c` spells out its symmetric 3×3 FP64 matrix-vector product. The S15-57 LLVM `Misc/matmul_f64_4x4.c` spells out all 16 dots and then copies the result. Neither presents a qualifying two-dimensional output loop at the selection point. Both produced byte-identical assembly text for the entire translation unit with the switch off and on, and neither dump contains a cost decision. MilkyWay kept its corpus flags, including disabled contraction. Files are `.scratch/milkyway-{off,on}.{s,vect}` and `.scratch/llvm-{off,on}.{s,vect}`. These two checks establish code identity for the selected programs. Broader whole-card performance has not been measured.

### Search beyond the two matrix examples

At ordinary `-O3` the switch selected eight nests in **four WRF routines**, including 6×6 and 7×7 output shapes. Two further WRF routines changed instructions with no nest selected. WRF's pinned Miami recipe compiles these Fortran modules at `-O2`, below the switch's activation level. The following results apply to an `-O3` build of the same preprocessed sources. They establish a compiler effect in a real program. They do not establish a change in Miami run time.

| WRF module and routine | Selection at `-O3` | What changed in the function |
| --- | --- | --- |
| `module_mp_jensen_ishmael.aggregation` | One 7×7 initialization, cost 49 versus 154 | The routine loses all 18 scatter sites in the initialization of ice-transfer arrays. |
| `module_ra_flg.qcfe` | Five 4×4 decisions, one at 2 versus 16 and four at 4 versus 20 | The coefficient work includes copies of 4×4 matrices. The routine goes from 12 gathers and 14 scatters to zero of either. |
| `module_sf_bem.algebra_short` | One 6×6 initialization, 8 versus 24 | The routine overwrites every matrix entry later. Unrolling exposes the redundant initialization, removing six scatters. |
| `module_sf_bem.algebra_long` | One 6×6 initialization, 8 versus 24 | Seven scatters become one. Two full low/high packed-store pairs appear. |
| `module_cu_kfeta.kf_eta_para` | Its 3×3 candidate was infeasible | Stack offsets and register moves change. Gather and scatter counts stay at 96 and 91, respectively. |
| `module_cu_mskf.mskf_eta_para` | Its 3×3 candidate was infeasible | Register allocation and instruction ordering differ. Gather and scatter counts stay at 99 and 134. |

These are all the functions with instruction or operand differences among the 52 candidate translation units. The comparison accounted for renamed local labels and constant-pool aliases. The two convection routines retained their original strategy. Their timing impact is unknown.

The source scan covered 883 readable C, C++, Fortran and header files, including the six S15-57 suites, MilkyWay, HPCG and 340 compiled WRF translation units in the physics, dynamics, frame, share and main directories. It looked for nearby small bounded loops, including named constants and nests without multiplication, to catch copies and stencils. The seven NPB-CG/EP/MG/IS source files were checked separately in the pinned source archive. MG's small halo-axis loops do not supply two independent small output axes. The search also used the earlier S15-55 profile census. Inlined code, cross-file constants and less direct loop forms limit what a source screen alone can establish.

Of the 52 candidate translation units, 47 had identical complete on/off assembly text and five contained the changes listed above. The Embench `minver` 3×3 FP32 product kept scalar at 117 versus 117. Rodinia CFD rejected its 4×3 candidate. Seven HPCG translation units, including problem generation and checking, produced identical assembly. A second compiler search covered another 125 S15-57 sources containing floating-point or matrix/stencil indicators, including the translation unit with all 151 TSVC loops. None selected packing. The last ten units across both searches used lead-preprocessed inputs on the clean rebased compiler `cdb87799763`. All four MilkyWay files, zlib CRC, BOTS knapsack and UTS, and the three Rodinia files emitted identical complete on/off assembly with no selection. The census excluded the held-out units. Logs in the ticket's run-state folder are `s16_59_census-20261128-005835.log`, `s16_59_corpus_nests-20261128-010031.log`, `s16_59_wrf_goddard-20261128-010501.log`, `s16_59_suite_discovery-20261128-010215.log` and `s16_59_finish_census_cdb8779-20261128-012752.log`.

The native control calls WRF's original `algebra_short` with fixed wall and window properties and positive, unequal dimensions. Both arms at `a097cf0072a` produced identical bytes for the full 6×6 matrix and six-element vector. The linked off routine contains `400f3c vscatterdps %zmm1,(%rbx,%zmm0,4){%k1}`. The on routine removes those six scatters and stores its first diagonal element with `400f20 movl $0xbf800000,(%rbx)`. Over five alternating samples of 10,000 complete calls on CPU 1, off took 12,339.11 ns/call (12,307.77–12,349.37) and on took 12,289.80 (12,246.15–12,318.69). The median decreased by 0.40%, and the sample ranges overlap. The measurement includes the routine's radiation calculations and math calls. Card output is in `.work/_shared/S16-59/card-bem.txt`, job `claude-7d5e6d0cd65b49f69d29b72758cb7b86`.

### Fractional outputs

All arms link one driver. It rounds signed numerators divided by 13 and 17 to the input element type. The host check interpreted the linked on, off and frozen functions in knc-twin 0.4 using those stored inputs, round-to-nearest-even and the default 64-bit-significand x87 control word. It compared each returned output buffer byte for byte. All 908 bytes (179 elements) matched frozen with the switch off. With the switch on, all five single products matched. In the pairs, 28 of 64 elements differed by one byte each.

| Paired output | Changed / 16 | Largest difference | Example at that difference, frozen → on |
| --- | ---: | ---: | --- |
| FP32 AB | 6 | 4 ULPs | [1,1] `3e0b0126` → `3e0b0122` |
| FP32 ABᵀ | 7 | 2 ULPs | [0,1] `beb705c9` → `beb705cb` |
| FP64 AB | 7 | 11 ULPs | [1,1] `3fc1602511602519` → `3fc160251160250e` |
| FP64 ABᵀ | 8 | 2 ULPs | [1,1] `bfd3b13b13b13b10` → `bfd3b13b13b13b0e` |

A separate rational calculation reproduced all 64 paired results in each arm. The first product in each example already rounds differently at the two working precisions. The packed path rounds every multiply and add to 24 or 53 significand bits. The frozen x87 path agrees with rounding each operation to 64 significand bits and then narrowing the final store. Near-cancellation in AB[1,1] makes the intermediate differences larger in ULPs of the final value. The dot order and separate multiply/add are preserved. GCC's `gcc/doc/invoke.texi` entry for `-fexcess-precision=fast` permits intermediates wider than their declared types and leaves narrowing points unspecified in the GNU C mode used here. The switch declines a previously scalar plan under `-fexcess-precision=standard`. On the card, off matched frozen in all 908 bytes. On matched all five single products and differed in the 28 paired bytes shown below. GCC 5.1.1 matched frozen on both pairs and the 3×3, and differed on 5 single FP32 4×4 elements, 6 single FP64 4×4 elements, 31 FP32 8×8 elements and 2 rectangle elements. Model and native comparison logs are `s16_59_fractional_a097cf0-20261128-005126.log`, `s16_59_fractional_rectangle-20261128-005150.log` and `s16_59_native_report-20261128-013052.log` under the ticket run-state log directory.

### Bytes of each paired result

The card, knc-twin and independent rational reference agreed on every paired element shown below. Each cell gives one element in little-endian memory order. An arrow separates the frozen bytes from the enabled bytes when they differ. A single value means both arms produced the same bytes. Row and column indices start at zero.

| Output | Row | Column 0 | Column 1 | Column 2 | Column 3 |
| --- | ---: | --- | --- | --- | --- |
| FP32 AB | 0 | `936ab440 → 926ab440` | `05b74abf → 06b74abf` | `4235fa3e` | `3043be40` |
|  | 1 | `074273c0` | `26010b3e → 22010b3e` | `75d7de40 → 76d7de40` | `b29e63c0` |
|  | 2 | `1af2dbc0` | `73c1ed40` | `2a17dcbf` | `6327d6c0 → 6227d6c0` |
|  | 3 | `7a03e140` | `a2048cc0` | `479480bf → 489480bf` | `2460d140` |
| FP32 ABᵀ | 0 | `edc40e40` | `c905b7be → cb05b7be` | `d8899d3f` | `020000c0` |
|  | 1 | `1c084dc0` | `d9899dbe → d7899dbe` | `7878d840` | `fd5e8640 → fc5e8640` |
|  | 2 | `ec23d5bf` | `bae0d640 → b9e0d640` | `9a3710c0` | `4fec84c0 → 4eec84c0` |
|  | 3 | `76ed0fc0 → 77ed0fc0` | `4ac062c0` | `491f29bf → 4a1f29bf` | `0e0f8f40` |
| FP64 AB | 0 | `3e528d3e528d1640` | `b8e056b9e056e9bf` | `1da9461fa946df3f → 1ea9461fa946df3f` | `ef65c8ef65c81740 → f065c8ef65c81740` |
|  | 1 | `df4068de40680ec0` | `192560112560c13f → 0e2560112560c13f` | `a0eeda9feeda1b40 → 9feeda9feeda1b40` | `4dd6734cd6730cc0` |
|  | 2 | `2f437e2f437e1bc0 → 2e437e2f437e1bc0` | `562eb8552eb81d40` | `5ae5825be582fbbf` | `4fecc44eecc41ac0` |
|  | 3 | `336f20346f201c40` | `45948045948011c0 → 46948045948011c0` | `b18812b08812f0bf → b08812b08812f0bf` | `a2042ca2042c1a40` |
| FP64 ABᵀ | 0 | `899dd8899dd80140 → 8a9dd8899dd80140` | `56b9e056b9e0d6bf` | `143bb1133bb1f33f → 133bb1133bb1f33f` | `feffffffffffffbf` |
|  | 1 | `7a03a17903a109c0` | `103bb1133bb1d3bf → 0e3bb1133bb1d3bf` | `0f0f0f0f0f0f1b40` | `90dfcb90dfcb1040 → 91dfcb90dfcb1040` |
|  | 2 | `1c7da41a7da4fabf` | `2b17dc2a17dc1a40` | `42f30642f30602c0` | `d9899dd8899d10c0 → d8899dd8899d10c0` |
|  | 3 | `e9aefde9aefd01c0 → e8aefde9aefd01c0` | `4509584409580cc0 → 4409584409580cc0` | `d5e823d5e823e5bf → d6e823d5e823e5bf` | `e2e1e1e1e1e11140` |

### Prediction for the compiler-generated FP32 products

The linked on functions, given the timed integer inputs, passed knc-twin's expected-output check. The same one-context, warm-L1, predicted-branch scenario and assumptions as the frozen model apply. Both bounds and both simulations returned `ok` with `unsupported=[]`. For single and paired respectively the traces contain 20 and 42 instructions. Their minimum issue-event counts are 18 and 38, L1 port terms are 7 and 13 cycles, and cold-start dependency estimates are 27 and 31 cycles. The conditional resource bounds are 35 and 75 cycles, both set by issue spacing. The `unvalidated_scenario_estimate` predictions are **55 and 134 core cycles per call**, or **5.55× and 10.02×** against the corresponding frozen predictions. The generated pair pays for its separate rounding and four indexed permutations. The model outputs are under `.scratch/on-{single4f,paired4f}-{bounds,simulate}/`.

### Four-arm card result

At `a097cf0072a`, enabling the switch sped up the four 4×4 products by **3.14× to 7.41× over turning it off**. All four arms passed the exact integer oracle before timing. Each cell gives median ns/call (minimum–maximum) over five rotated samples of 100,000 calls, one worker pinned to CPU 1. The exclusive reservation recorded zero overlapping jobs or foreign processes and exit code 0. The raw output is in `.work/_shared/S16-59/card-candidate.txt`, job `claude-2bcca53a48f64efa812939ddc5bbe8d1`.

| Product | On | Off | Frozen GCC | GCC 5.1.1 | Speedup over frozen |
| --- | ---: | ---: | ---: | ---: | ---: |
| Single 4×4 FP32 | 46.97 (46.96–47.35) | 196.46 (196.37–198.17) | 198.37 (196.57–200.23) | 425.39 (423.94–425.89) | 4.22× |
| Paired 4×4 FP32 | 105.61 (103.86–107.09) | 783.08 (781.74–783.72) | 783.20 (781.59–784.11) | 783.70 (781.43–787.24) | 7.42× |
| Single 4×4 FP64 | 64.14 (63.97–64.63) | 201.17 (201.03–201.45) | 202.38 (201.15–204.81) | 425.70 (424.02–425.93) | 3.16× |
| Paired 4×4 FP64 | 129.13 (128.85–130.77) | 783.36 (779.82–785.08) | 782.84 (781.32–785.21) | 788.14 (787.90–789.25) | 6.06× |
| Single 3×3 FP32 | 193.94 (193.76–195.60) | 195.62 (193.73–197.24) | 195.25 (193.84–195.65) | 210.25 (208.51–210.29) | 1.007× |
| Single 8×8 FP32 | 695.89 (694.71–696.05) | 693.64 (693.23–695.19) | 693.89 (692.48–695.84) | 3090.25 (3088.73–3091.62) | 0.997× |
| 2×3 by 3×5 FP32 | 88.86 (88.44–89.97) | 88.46 (88.38–90.55) | 88.46 (88.39–90.35) | 267.98 (266.56–268.45) | 0.995× |

None of the seven probe medians or the separately measured WRF routine regressed by more than 2% with the switch enabled. The largest slowdown against off was 0.46% on the rectangle, which retained its masked loop. The two 4×4 singles also beat the fastest frozen diagnostic arm in the first card run. Published R13 ratios use different baselines.

At nominal 1.238 GHz the second run's FP32 single and paired on medians correspond to 58.1 and 130.7 cycles per call (clock during timing unknown). The predicted-to-measured ratios are 0.95 and 1.02, the issue-bound fractions are 0.60 and 0.57, the L1-port fractions are 0.12 and 0.10, and the cold-start dependency estimates divided by measured time are 0.46 and 0.24. The speedup predictions exceed the observed speedups by 31% and 35%. Most of the discrepancy comes from the frozen estimates, 305 versus 245.6 nominal cycles for the masked single and 1343 versus 969.6 for the x87 pair. One-line gather completion and the x87 and store interlocks identified in the first run remain the relevant model uncertainties. The card results resolve the strategy choice without fitting new latency constants to these loops.

### Comparison after the x87 scheduling rebase

The clean slot-3 build at `cdb87799763` includes the S16-44 scheduler at `bc010429bf5`. All eight switch-on probe functions and seven of eight switch-off functions retain the measured assembly from `a097cf0072a`, including referenced constants and branches. Only switch-off `paired4f` changes instruction order. Both versions have 144 static instructions. The new linked entry starts with `401400 flds (%rsi)` and `401402 fstps -0x10(%rsp)`. Previously an integer register clear separated the load and store. All seven candidate costs and the ordered scalar control retain their earlier decisions.

All four WRF routines retain their selection costs and their on/off changes in gather and scatter counts. The rebase changes instruction order in both arms of each routine and in the BEM helpers `fnrm_ints` and `fprl_ints`. Static instruction counts and opcode counts for each arm agree across the two revisions. In the new linked `algebra_short`, off still emits `400f3c vscatterdps %zmm1,(%rbx,%zmm0,4){%k1}` and on emits `400f68 movl $0xbf800000,(%rbx)`. Assembly comparison logs are `s16_59_rebase_comparison-20261128-013052.log` and `s16_59_rebase_wrf_cdb8779-20261128-012826.log`.

### Rebased card results

Both native jobs at `cdb87799763` exited 0 with one worker pinned to CPU 1. The runner recorded no overlapping jobs or foreign processes. Each cell gives the median ns/call (minimum–maximum) across five alternating samples per arm, with 100,000 calls per product sample and 10,000 per WRF sample.

| Function | Packing on | Packing off | Off / on |
| --- | ---: | ---: | ---: |
| Single 4×4 FP32 | 46.96 (46.96–47.77) | 196.88 (196.44–200.09) | 4.19× |
| Paired 4×4 FP32 | 103.90 (103.85–104.16) | 783.23 (780.10–783.66) | 7.54× |
| Single 4×4 FP64 | 64.16 (63.97–66.04) | 201.41 (201.15–205.02) | 3.14× |
| Paired 4×4 FP64 | 128.96 (128.92–131.01) | 782.61 (781.68–784.01) | 6.07× |
| Single 3×3 FP32 | 195.23 (194.01–197.63) | 195.67 (193.86–197.20) | 1.002× |
| Single 8×8 FP32 | 694.60 (693.32–696.13) | 695.44 (694.34–697.08) | 1.001× |
| 2×3 by 3×5 FP32 | 88.48 (88.26–89.95) | 88.35 (88.25–88.43) | 0.999× |
| WRF `algebra_short` | 12,131.33 (12,126.23–12,159.00) | 12,186.05 (12,177.08–12,244.57) | 1.005× |

Both probe arms passed the exact integer oracle before timing. The fractional outputs matched each arm's pre-rebase result in all 908 bytes. This preserves the frozen comparison and the per-element rounding differences above. The reordered switch-off FP32 pair measured 783.23 ns/call, within the earlier switch-off range of 781.74–783.72. At the same nominal clock assumption, the final FP32 on medians correspond to 58.1 and 128.6 cycles. The pre-measurement predictions of 55 and 134 cycles are within 6% of those conversions. None of the rebased on/off medians regressed by more than 2%. The largest slowdown was 0.15% on the rectangle.

WRF matched all 42 output words and saved 54.72 ns/call (0.45%) at the median. Its sample ranges were disjoint after the rebase and overlapped before it. The raw product and WRF runs are `.work/_shared/S16-59/card-rebased.txt` (job `claude-8ef68e483f864b42875eb8417f25a7c9`) and `.work/_shared/S16-59/card-bem-rebased.txt` (job `claude-eea8a31d372845f18638866c344a42a5`). Their run-state summaries are `s16_59_native_rebased_products-20261128-021142.log` and `s16_59_native_rebased_wrf-20261128-021159.log`.

The switch stays **off by default**. Enabling it by default requires an owner decision because the paired products change intermediate precision and returned bytes. Ordinary builds receive no C4 speedup claim. The production WRF panel uses `-O2` for the affected Fortran sources. Whole-card performance and x86 identity were not run in this ticket.
