# Screening results

## Summary

83 screens. **35 GO**, **33 NO-GO**, **10 MODEL-NO-GO**, **4 UNRESOLVED** and **1 DEFERRED**. Each row is counted once using its first verdict. Mixed results retain their original scope in the detailed table.

### GO ranked by measured gain

Ranked by the reported gain in the comparison that supports each GO. The baselines and scopes differ. Kernel, phase and calibration results carry no implied whole-program gain.

| ID | Gain | Qualifying scope |
| --- | ---: | --- |
| I60 | 2,807× | Avoiding nested-team launches at 256 rows. The explicit clone missed its own gate against the serialized control. |
| I61 | 65.83× | STREAM Copy bandwidth when Copy pattern recognition was disabled and autopar used 60 workers. |
| I96 | 25.98× | Exact integer reuse on the late sparse case. |
| I95 | 24.40× | Dirty frontier on sparse multi-step cases. |
| I77 | 17.21× | NPB-IS histogram and cursor phase. |
| I40 | 15.78× | Staggered 64-page chase at 2T. The staggered stream gained 1.410×. |
| I16 | 14.39× | Guarded numeric clone on the reduced VM trace versus stock. |
| I85 | 11.25× | Synthetic 64 MiB K4 scanner at 60 workers. |
| I79 | 10.58× | Reusable levels at 104³, per symmetric sparse sweep. |
| I49 | 8.61× | Direct arena construction in the unfragmented build-dominated case. |
| I55 | 7.90× | Whole independent Q2 validation harness at 60 cores. |
| I112 | 7.060× | Native ceiling versus postfix at 10,000 evaluations. |
| I99 | 5.468× | Copy-and-patch versus postfix at 10,000 evaluations, including setup. |
| I75 | 4.95× | Whole stock-contract class A run with serial generation. |
| I87 | 2.856× | Contract-matched 512³ GEMM with default contraction. |
| I71 | 2.367× | Persistent sibling add workers versus x2 on one context. |
| I02 | 2.139× | Hand interleave versus the density-1 compiler arm. The hand rolled-to-interleaved comparison was 1.949×. |
| I89 | 2.034× | Packed edit-distance batch versus the fixed-query scalar control. |
| I32 | 2.03× | Output-register tile at odd N513. |
| I46 | 1.902× | Memory-bound W0 walk at 64 MiB and 4T. |
| I10 | 1.748× | Forced imul for the tested 69069 recurrence. |
| I94 | 1.642× | Largest compiled bit-plane win over words. |
| I41 | 1.618× | Fused 64 MiB loop at 240 workers. Strip forwarding reached 1.703× there and lost at the one-worker 24 KiB control. |
| I100 | 1.613× | Postfix over recursive interpretation at 10,000 evaluations. |
| I38 | 1.566× | Page-budget copy-add versus best fixed tile at 2T with 4 KiB pages. |
| I23 | 1.442× | One-context x87 multiply-add interleave. |
| I20 | 1.2143× | zlib spread between measured link offsets. |
| I15 | 1.137× | Fixed clox handler fusion on the fib family. |
| I14 | 1.100× | SQLite PGO versus o3vals. Bullet passed on the timing and text-size gates. |
| I97 | 1.031× | Growing case versus dense. Adaptive fallback retained at least 99.99% of sparse savings with 0.50% overhead on the Boolean active case. |

Other GO results with proof, timing-delta or calibration metrics. **I06** saved about two ticks per trip on integer and interpreter paths. **I22** proved exactness for Gram N512 and affine heat N64/T40. **I68** verified warm one-line publication at 114 ns. **I109** measured 9.042 ticks per aggregate imul in its shared occupancy test. **I111** bracketed the translation knee above 64 and by 80 total pages for the tested split.

### NO-GO

- **I03** — Post-RA order peaked at 1.030× at the required one context.
- **I08** — The issue-count rule selected no unroll factor in ten cells.
- **I11** — GCC already hoists the divisor-only setup. Masked reciprocal remains on the exception path.
- **I19** — Spread placement lost to packed placement for the matched 48 KiB footprint. The real-program footprint is still open.
- **I24** — Both scan variants missed the short-run gate, and no target qualified.
- **I25** — The long-run winner, strcspn, missed the short-run gate.
- **I26** — Line classification cost outweighed the benefit even on one line.
- **I27** — Every inspector/executor configuration missed the 1.10× gate.
- **I29** — Aligned guarded tails lost at both context densities.
- **I37** — Neither grid met the region or launch gate for time tiling.
- **I42** — Rolling stencil buffering missed the full-card gate and lost at 1T.
- **I43** — Recomputation lost to materialization and rolling buffers at large size.
- **I47** — Packet traversal lost to scalar and AMAC in the decisive comparisons.
- **I48** — Charging the shadow copy erased the win at every reuse point.
- **I50** — Relative-offset lookups lost in all nine cells.
- **I52** — Both small-input cases exceeded the 5% budget.
- **I53** — Serial/team dispatch missed the wall gate on both small keys.
- **I62** — Active wait and the explicit barrier share both missed their gates.
- **I63** — Attributed startup savings were 60 µs and total eager launch slowed.
- **I64** — Loaded synchronization gains peaked at 13.2%, below 15%.
- **I65** — No tested 240-worker launch descriptor share exceeded 5%.
- **I66** — The same-core map missed its L1 go gate and lost on larger working sets.
- **I70** — Siblings did not raise aggregate imul throughput.
- **I72** — Two plain workers lost to alternatives in the launch-inclusive cases.
- **I73** — Two useful siblings beat the scatter helper.
- **I74** — Relay overhead outweighed the benefit in both warm and random cases.
- **I76** — Ordered per-key routing missed 1.50× at every tested key count.
- **I80** — Default ludcmp fell inside the 15% close gate. Other cells remain between the saved thresholds.
- **I83** — The one-context LCG path reached only 1.66× at 1 MiB.
- **I84** — Ungated parallel checksum blocks lost heavily at 4 KiB.
- **I98** — Neither representative Jacobi activity case skipped any work.
- **I106** — Issue-only budgets stayed below native time but reversed the GEMM and Jacobi ranking.
- **I107** — Marked coverage overshot the calibration references by 12.0 and 16.9 percentage points.

### MODEL-NO-GO

- **I04** — No default hot loop passed the address-pair density gate.
- **I07** — No confirmed recurrence-fold site in the required two development programs.
- **I09** — Fewer than two confirmed hot programs with a removable lifetime or invariant transfer.
- **I12** — No eligible profiled C/C++ caller met the 10% native libm gate.
- **I13** — The profiled MilkyWay guard-and-call ceiling was 1.082×. LTO already handled the stencil wrapper.
- **I17** — The clox equality trace had at most 0.52 eligible predicates per dispatch.
- **I44** — The covered hot loops supplied no long, compute-heavy L2 stream of the proposed kind.
- **I54** — The trained-team replay could no longer reach the two-key gate.
- **I81** — The cited site was a direct scalar accumulation with a 4.06% source-only ceiling.
- **I82** — The proposed speculation lacked a qualifying indirect target.

### UNRESOLVED

- **I01** — Wait for S15-57 to identify a surviving regression, then screen a reduced development case.
- **I18** — A layout policy must preserve the two measured gains and pass the 2% loss gate on the affected clox inputs.
- **I21** — Find a verified development loop with the blocked dot-product shape and at least 10% whole-program share, then test transfer.
- **I110** — Test comparable issue demand in a second kernel. The warm handoff passed, with throughput between the kill and go thresholds.

**Deferred.** I108 waits for a staffed card reboot window. The owner is away until 2026-12-01, and S15-29's PMU incident blocked work until reboot. [Lead decision](answers-66.md)

## Detailed verdicts

| ID | Name | Arms | Ratios | Exact? | Verdict and reason |
| --- | --- | --- | --- | --- | --- |
| I100 | Flattened interpreter | A recursive, B postfix, C native | A/B 1.573× and 1.613× at 100 and 10,000. B/C 6.973× and 8.678×. | Yes, all arms and planted check | **GO.** All five pairs at each size cleared 1.10×. The native ceiling also clears the I99 prerequisite. |
| I112 | Native ceiling and W^X | A recursive, B postfix, C native | B/C 1.410×, 5.930×, 7.060× at 1, 100, 10,000. A/C 1.393×, 9.191×, 11.143×. | Yes, all arms, planted check, and W^X returned 37 | **GO.** All five pairs at 10,000 cleared 1.50× (7.057–7.076×). Actual compilation break-even remains open under I99. |
| I11 | Hoist exact division setup | Current GCC, two source shapes | Divisor-only seed and refinement outside both inner loops | N/A, host gate | **NO-GO.** GCC already hoists the invariant setup. In-loop masked reciprocal is on the exception path, driven by a lane mask. |
| I54 | Profile choice replay | A corrected cost model, B fixed trained team, oracle fastest arm | No >5% wins in eight keys with a trained team | Prior arm checks in S15-91 | **MODEL-NO-GO.** Even a ninth win on CG cannot meet the two-key gate. See screens/I54/README.md. |
| I81 | Per-tile inspector | Target census | 4.06% source-only ceiling at cited site | N/A | **MODEL-NO-GO** for the compiler path. The cited site is a direct scalar domain accumulation. |
| I82 | Bounded speculation | Same target screen as I81 | Same 4.06% ceiling | N/A | **MODEL-NO-GO** for the proposed compiler path. The inspector and speculation lack the required target. |
| I94 | Compiled bit planes | Dense, words, compiled IMCI, prior asm IMCI | Words/compiled 1.642×, 1.043×, 1.492×, 1.014× in table order below | Yes, 48/48 byte comparisons | **GO.** All four compiled medians within ~2.3% of published asm, and all required wide cases beat words in all three repetitions. Life single-step gain is small. |
| I95 | Dirty frontier | Dense, 64×64 frontier with fallback | A/F 8.39–24.40× sparse, 0.975–0.997× active | Yes | **GO** at 12–32 steps. All sparse and active control thresholds pass. |
| I96 | Value-equality reuse | Dense, blocked, frontier, packed Boolean | Integer D wins 20.21× expanding and 25.98× late. Boolean P beats D by 2.92× and 2.37×. | Yes | **GO** for the independent integer source at 32 steps. Boolean packed remains faster on both sparse screens. |
| I97 | Adaptive fallback | Dense, frontier, adaptive | F/A 1.0050× Boolean and 1.0045× integer active. F retains ≥99.99% of sparse savings. | Yes | **GO** on the saved gates. On the growing case, switch at 32 leaves F only 1.031× over A versus D's 2.28×. |
| I63 | Residual libgomp startup | Default and eager binding, ept loader control | 60 µs control-adjusted constructor saving. egomp total 5,767→5,993 µs. | Yes, places, ICVs and Q1/Q4 | **NO-GO.** The saving misses the 300 µs attribution gate and launch slows. |
| I70 | Multiply recurrence across siblings | 1/2/4 siblings and mixed x87/logic | Best 2T/1T rate 1.001× | Yes | **NO-GO.** Same-core siblings did not increase aggregate imul throughput. |
| I109 | imul occupancy calibration | I70 shared probe | C8 18.118 ticks/imul/context. E8 9.042 ticks/aggregate imul. X/L 10.077/10.057. | Yes | **GO** for a shared occupancy term, with ~11% mixed slowdown retained for calibration. |
| I02 | Interleaved vector map | GCC default/density1, hand rolled/interleaved | A/D 1.916×, B/D 2.139×, C/D 1.949× | Yes | **GO.** D clears 1.15×. Rolled-to-x4 hand code supports the scheduling opportunity. Compiler arms also differ in folding, so A/D alone does not isolate scheduling. |
| I66 | Same-core parallel map | GCC -O3 and hand x4, 1/2/4 contexts | D2 over best A3/D1 1.510× L1, 0.595× at 384 KiB, 0.548× at 768 KiB. Warm crossover ≈65 vectors in L1. | Yes | **NO-GO.** Misses the L1 go gate and is below the 1.10× cache-sized kill gate. |
| I110 | Same-core handoff crossover | I66 shared map plus warm, futex and cold dispatch | D2/D1 rate 1.510×, warm round trip 0.211 µs, first futex 14.95 µs, create/join 139.63 µs | Yes | **UNRESOLVED.** Warm dispatch meets its gate, throughput is between the 1.50× kill and 1.75× go gates. A second kernel with comparable issue demand would test generality. |
| I98 | FP value equality | x87 Jacobi activity census | Fixed/late-boundary 0% work skipped, 256/256 majority-dirty. Localized control 86.92% skipped. | Bitwise activity census | **NO-GO** at the host gate on the two nonuniform cases. The favorable localized control does not qualify representative Jacobi for the card stage. |
| I23 | Interleaved x87 rows | Stock and x2/x3/x4 on 1/2 contexts | Best add 1.035×/1.046×, multiply-add 1.442×/1.528×, divide-add 1.087×/1.058× | Yes | **GO** for multiply-add, which clears the 1.30× 1T gate. Add-only and divide control are **NO-GO**. |
| I71 | Two x87 sibling workers | Serial, x2 same context, two siblings, launch inclusive | C/B add 2.367×/2.325×, multiply-add 1.523×/1.561×, divide-add 1.020×/1.026× at 1,536/4,096. | Yes | **GO** for persistent add and multiply-add workers. C also beats serial on both. Launch-inclusive L loses at both sizes for every operation. |
| I107 | Region marker overhead | Stock and marked gemm/jacobi | B/A launch +0.86%/−0.29%. Observed coverage 97.77–97.84%/97.78–97.82%. | Yes, full binary64 outputs | **NO-GO** for the saved coverage calibration. Overhead and repeatability pass, but the medians exceed the 85.8%/80.9% references by 12.0/16.9 points. |
| I68 | Ordinary-store publication | Same-core release/acquire and fenced, cross-core control | Empty 97 ns, release 114/269/741/2,538 ns at 1/8/32/128 lines, cross 3,839 ns at 32 | Yes, zero stale in all arms and planted stale line detected | **GO** for the tested warm protocol at one line. The default release path has no lock. Larger payloads cost more. |
| I74 | Decoupled access cost | 8-slot ring, serial, in-thread prefetch, helper, full relay | Queue B32 was 5.1% of random baseline. Full relay reaches 0.379× warm and 0.117× random vs best arm. | Yes | **NO-GO.** Relay costs 24.02 ticks/entry vs 9.09 warm serial, and 385.36 vs 44.92 random with in-thread prefetch. |
| I99 | Runtime staging | Recursive, postfix, compiled C, copy-and-patch | B/C 8.681× and B/D 5.468× at 10,000. B/D 1.949× at 100. | Yes, all outputs and alternate tree | **GO.** Copy-and-patch breaks even by 100 evaluations including its setup, below the 1,000 gate. |
| I72 | Launch-inclusive scatter teamwork | 1W, 1W+1H, 2W, 2W+2H | 2W vs 1W+1H 1.000× at 65K, 0.886× at class A. 2W+2H vs 2W 1.010×/1.349×. | Yes | **NO-GO** for the proposed 2W rule. Plain 1W wins at 65K; 2W+2H wins at class A in this launch-inclusive harness. |
| I111 | Asymmetric translation and L1 occupancy | Single/sibling chases, page layout and load/store controls | With a 32-page sibling, foreground 32→48 jumps 3.93→32.94 ticks/load. 2T copy 1.471×. | Yes | **GO** for calibration. Knee is bracketed above 64 and by 80 total pages for that split. Retain the 32 pages/sibling qualification limit. |
| I29 | Runtime-aligned guarded tails | Prior gather/pair and new aligned masked halves | Gather/guarded at n8/n10 0.965×/0.921× (1T) and 0.965×/0.912× (4T) | Yes, including protected page ends | **NO-GO.** Guarded lowering lost at both densities despite exact outputs. |
| I42 | Rolling stencil line buffer | Full temporary vs rolling | A/B cheap 4096² 0.639×/4.407×/1.037× at 1/4/240 workers | Yes | **NO-GO** under the saved whole-card and 1T gates. Retain the large 4T win as shape-specific. |
| I43 | Recompute stencil producer | Full temporary, rolling and recompute | At 240 and 4096², A/C 0.861× cheap and 0.579× divide. B/C 0.830× cheap. | Yes | **NO-GO.** Recompute loses to both controls at the decisive large size, even with the cheap producer. |
| I19 | Hot code placement | Packed 24/48 and spread 48, profile footprint census | S48/P48 time 1.033×. P48/P24 1.339×. Profile mapper matched zero PCs. | Yes, ordered output and identical bodies | **NO-GO** for the spread gate. Packed text above L1I reach costs more in this probe. Real-program footprint is unresolved. |
| I38 | Footprint-driven tile size | Untiled, fixed and page-budget tiles | Rule/best-fixed speedup for copy-add 1.162×/1.566× on 4 KiB and 1.054×/1.171× on 2 MiB (1T/2T). Transpose 1.043×/0.667× on 4 KiB. | Yes, all output and padding checks | **GO** for the tested copy-add shape at 4 KiB, with an advantage retained at 2T on huge pages. **NO-GO** for applying the same rule to transpose. |
| I40 | Staggered page pitches | Power-of-two vs staggered chases and RMW streams | 2T even 64-page chase 57.14→3.62 ticks/load. 29-stream 4 KiB RMW 1.410×/1.402× (1T/2T). | Yes | **GO** for these layouts. Staggering shifts the observed chase knee and clears the 1.15× stream gate. |
| I10 | Constant multiply recurrences | GCC, forced imul, signed-digit synthesis, interleaved and sibling rows | Forced imul 1.310–1.437× faster for 0x01000193 and 1.497–1.748× for 69069 across widths and loop types. | Yes, all checkpoint arrays | **GO** for preferring imul on those recurrence cases. No hand chain beat an existing imul lowering. |
| I22 | Constructive FP exactness | Host range/width proof and rational witnesses | Gram N512 proved with 28 numerator bits and 60.65% profile share. Affine heat N64/T40 proved with a 16-bit bound and 63.26% share. | Host proofs and exact rational oracle | **GO** for a data-specific proof. Inexact witnesses for gemm, atax, jacobi and heat N120. Later MG V-cycle remains unproven. |
| I46 | Interleaved dependent walks | Plain, next hint, AMAC 2/4/8/16, two plain workers | 64 MiB/4T AMAC16 vs best plain/hint: 1.902× at W0, 0.974× at W48. | Yes, sums and visit traces | **GO** for the memory-bound W0 case. W48 misses the gate at every density. |
| I48 | Hot/cold field packing | Random 128-byte nodes vs charged 16-byte shadow | A/B at R1/4/8/16/64: 0.256/0.590/0.752/0.875/0.999×. | Yes, sums and visit traces | **NO-GO** for S15-103. No measured break-even and no 1.30× win at large R. |
| I76 | Ordered per-key fold | Serial, shared ordered fold, stable per-key routing and ownership | At K8/64/1024, ordered/routed was 1.249/1.225/1.102×. The consumer took 33.9/33.9/34.4% of ordered time. | Yes, all bins and planted difference rejected | **NO-GO**. Routing overhead leaves every cell below 1.5×. |
| I84 | Split checksum combination | Serial, one-context four chains, 60-context blocks | CRC/Adler four-chain gains at 1 MiB: 1.024/1.417×. Block gains at 64 MiB: 18.25/19.38×. At 4 KiB blocks lose 73.6/69.2×. | Yes, splits, tails and known vector | **NO-GO** for the tested ungated strategies. Large-block results support a separate size-guard check. CRC is FYI. |
| I64 | Neighbor readiness in place of global barriers | Serial, OpenMP barrier, padded neighbor epochs, and zero-work controls | Largest loaded cut 13.2% (254.536→220.924 µs at 120 workers). Empty controls cut 60–70%. | Yes, both banks on all loaded arms | **NO-GO** on the measured matrix. No loaded cell reached 15% and no corpus synchronization share reached the evidence gate. |
| I79 | Reusable sparse relaxation wavefronts | Serial, inspected forward/backward levels at 60 cores | Symmetric 64³/104³: 8.39/10.58× per sweep, break-even 2. Corrected nonsymmetric 64³: 6.80×, break-even 3. | Yes at 1/2/8/32, stale plan rejected | **GO** for this CSR screen. Estimated payback is below 50 calls. |
| I49 | Arena allocation at construction | Malloc, charged walk-order copy, bump arena | Arena 2.18–2.86× fragmented at R≥8 and 2.66–8.61× unfragmented. Charged copy 0.67–0.91× across all cells. | Yes, results and visit IDs | **GO** for direct construction in this build-dominated workload. |
| I50 | Relative-offset pointer compression | 64-bit pointers vs 32-bit relative offsets in the same arena | Pointer/offset steady lookup 0.275–0.323× across all nine footprint/stride cells. | Yes, results, visit IDs and host decoder | **NO-GO**. The tested offset representation lost in every cell. |
| I47 | Grouped and broadcast tree walks | Scalar, AMAC16, packet broadcast with masked gather | Scalar/packet 0.572× coherent and 0.547× shuffled. Coherent AMAC16/packet 0.507×. | Yes, every sum | **NO-GO**. Coherence lowered line count and increased broadcast, but the measured packet lost both comparisons. |
| I52 | Work-guarded automatic parallelism | Plain serial, hand serial clone with runtime, par60, work-checked par60 | At spectral-100, h0/par60g +7.65/+7.39%. At rows-small +20.23/+25.05%. Spectral-1000 par60g 13.53×. | Yes, final vectors and stdout | **NO-GO**. The large-input gate passed, but both small keys exceeded the 5% wall budget. |
| I65 | Read-only launch descriptor | Host symbol audit and card region-count census on staged programs | Highest estimated 240-worker share 1.91% (40 calls, spectral-1000). Jacobi's 60-worker control was 3.33%. | Stable stdout, import coverage checked | **NO-GO** at the census gate for tested keys. No 240-worker key exceeded 5%. |
| I53 | Model-based serial or team dispatch | S15-91 plain serial, fixed h0/4/15/60/120/240, repaired dispatch | Within 5% of best fixed wall on 7/9. Spectral-100 and rows-small were 81.9% and 428.0% slower than plain serial. | Yes, nine keys with C retry and native CG | **NO-GO** for the tested rule. Both small keys fail the mandatory gate. |
| I21 | Lane-per-output recurrences | Scalar, four-row interleave, IMCI gather or transposed loads | At 1/4 contexts, row hash 0.46/0.73×, row block dot 5.23/7.69×. Transposed hash 4.57/4.58× and dot 8.63/9.73×. | Yes, all tails and output words | **UNRESOLVED** for transfer. Row hash is **NO-GO**. Row block dot passed the kernel gate, with no verified ≥10% whole-program target yet. |
| I89 | IMCI edit-distance batches | Per-pair Myers, fixed-query scalar, IMCI batch with scalar fallback | 4,024.97M → 2,067.24M → 1,016.52M ticks. Packet 2.034× over hoist and 3.960× over per-pair Myers. | Yes, every score and first-best result, boundaries and planted difference | **GO** on S15-112 suggest. Packet clears the 2× gate with packing charged. |
| I26 | Line-aware indirect loads | Scalar, forced gather, charged line classifier with permute and fallback | Best baseline/line-aware at 1/2 lines: FP32 0.916/0.868×, FP64 0.790/0.775×. Random time +3.7/+5.1%. | Yes, outputs and protected-page cases | **NO-GO**. The charged classifier loses to gather even on one line. |
| I27 | Reusable index inspector | Scalar, charged exact inspector and executor, executor alone | Best charged through K25: 0.918× random, 0.960× blocked, 0.666× CSR. Best executor through K75: 0.924/0.992/0.720×. | Yes, all outputs and stale-plan fallback | **NO-GO**. Every executor missed 1.10×. No CSR group qualified for vector execution. |
| I83 | Exact LCG block summary | Scalar recurrence, IMCI jump-ahead, 60-core blocks, blocks with IMCI | One-context vector 2.65× at 4 KiB and 1.66× at 1 MiB. 60-core scalar/vector blocks 27.45/31.65× at 16M states. | Yes, full outputs, three seeds and tails | **NO-GO** for the saved one-context gate. 1 MiB was below 2×, so IS/EP transfer remains unmeasured. |
| I87 | Contract-matched FP64 GEMM | S15-10 stock nest, packed register tile, reverse-order information arm | Stock/ordered 2.856× default and 2.415× with contraction off. | Yes, both modes and planted byte rejected | **GO** for the 512³ contract-matched replacement. The ordered arm passed both timing gates. |
| I60 | Serial clone inside an active OpenMP team | Compiler parloops nested disabled/enabled, active-team serial dispatch, serial reference | At 60 outer workers B was 2,807×/190× slower than A at 256/4096 rows. Best C gain over A was 2.65%; C lost 7.17% at 60/256. | Yes, all outputs and live scalar | **GO** for avoiding active inner teams. The explicit clone itself missed the 5% gain gate against the already serialized A. |
| I75 | Parallel Gaussian map and ordered fold | Serial, consumer-only, tiled map with ordered fold, whole run with serial generation | W 9.39× preseeded/5.98× whole. Class A stock-contract split 20.236 s vs stock 100.155 s, 4.95×. | Yes, all twelve stock class A words in five samples | **GO** for the hand split with serial generation and stock rounding. |
| I77 | Exact private integer bins | Stock NPB-IS USE_BUCKETS, 1 and 60 workers, histogram and population phase instrumentation | Histogram plus cursors 0.7411→0.04306 s, 17.21×. Projected serial launch cut 5.62%. | Yes, both arrays and stock verification | **GO** on class A's phase and projection gates. |
| I85 | Block DFA enumeration | Scalar scanner, IMCI summaries with sequential emit, parallel summaries and event stitching | At 64 MiB, 60-worker speedups were 11.25/6.10/3.16× for K4/8/16. The one-context IMCI path was about 0.53×. | Yes, all events and terminal states | **GO** for the synthetic FYI gate. Compiler transfer remains unresolved without a qualifying scanner profile. |
| I32 | Output-register tiling | Stock FP64 GEMM, 4×16 tile and 1×16 strip | Tile 1.57–1.82× at N1000, 1.57–2.03× at N513, and 1.18–1.24× at N512. | Yes, all four jobs, odd tails and planted bytes | **GO** for the larger and padded odd shapes. The N512 cell misses this screen's 1.30× gate. |
| I08 | Issue-aware unroll selection | GCC default and pragma factors 1/2/4/8 on five loops | Static audit selected factor 0 in all ten cells. Unselected 1T affine f1 was 1.073×. | Yes, all 50 timed arms | **NO-GO** for the tested issue-count rule. No factor met its selection threshold. |
| I73 | Restartable scatter helper | NPB-IS stock, in-thread hint, sibling helper, two useful siblings | 11.408/11.220/10.528/9.223 s. Helper 1.066× versus hint, but two useful workers were 1.141× faster than the helper. | Yes, both arrays and stock verification | **NO-GO** against the two-sibling alternative. |
| I03 | Post-RA stencil schedule | Archived GCC .L71, saved twin order, twin order with an independent vector chain | At 1T, 1.030× twin and 1.014× independent. At 2T, 1.072× and 1.037×. | Yes, all ABBA legs | **NO-GO** at the one-context gate. The twin-only order passed 5% at two contexts. |
| I61 | Resident STREAM autopar | Stock allocator, huge allocator, and Copy pattern recognition disabled | Copy 1.839 / 1.865 / 121.056 GB/s. Triad 148.989 / 152.381 / 148.027 GB/s. | Yes, both loops in all arms | **GO** for keeping Copy as a loop under autopar. It ran on 60 workers and gained 65.83× over stock. **NO-GO** for the Triad gate. The best rate was 82.1% of 185.67 GB/s. |
| I16 | Guarded numeric VM loop | Post-S15-74 switch, trained switch, guarded numeric clone | A/C 14.39× and B/C 13.95×. PGO cut stock ticks by 3.02%. | Yes, all arms | **GO** for the reduced numeric trace. The result includes dispatch fusion and numeric state retention. |
| I17 | Cross-handler predicate propagation | Host upper bound on eligible predicates in clox equality | At most 45 semantic tag predicates per 87 dispatches (0.52/dispatch) in the equality body | Host-only | **MODEL-NO-GO** at the saved density gate for this trace. The bound credits both operands of every equality. |
| I37 | Time-tile layout, prefetch and worker density | S15-98 t1/t4, 240-worker and small-tile variants, two-distance prefetch | Best tile vs best t1, region/launch. Grid2 1.020×/0.999×. Jacobi XL 0.911×/0.904×. | Yes, 18 two-array comparisons; 410/410 planted mismatches detected | **NO-GO.** Neither grid reached 1.30× region or 1.15× launch. This closes the I34–I36 extensions under the saved gate. |
| I24 | Word-at-a-time delimiter scan | Scalar bytes, SWAR, IMCI | At 16–256 bytes, SWAR 1.72–3.67× and IMCI 1.07–6.44×. At one mixed-offset byte, their times rose 13.2% and 39.3%. | Yes, including protected-page cases | **NO-GO.** Both arms miss the short-run gate. The published profiles identify no qualifying target. |
| I25 | Bounded inline libc idioms | MPSS libc and SWAR for four byte scans | At 64+ bytes, strcspn 2.04–2.92×, other calls at most 1.46×. Empty strcspn was 2.82–2.94× slower. | Yes, including protected-page cases | **NO-GO.** Only strcspn meets the long-run gate. It fails the short-run gate. |
| I06 | Compare and conditional branch issue | Integer, vector back edge, reduced clox dispatch, two orders each | Median paired savings 2.0023 / −0.0027 / 1.9931 ticks per trip. | Yes, all arms, trip counts and invalid opcode | **GO** for integer/interpreter ordering. One issue group saved and static candidates in clox and SQLite. The tested vector back edge is **NO-GO**. |
| I80 | Ready-panel LU scheduling | Archived serial controls, 60-worker barrier and one-step lookahead | Barrier/ready solve at default/off was 1.095×/1.197× for ludcmp and 1.270×/1.228× for DGETF2. Ready beat xt whole by 1.064×/1.079×. | Yes, all 40 comparisons and the plain-autopar control | **NO-GO** for ludcmp at default contraction. Its barrier is within 15%. **UNRESOLVED** for the other cells between the 15% close gate and the 2× go gate. |
| I15 | Profile-guided clox handler pairs | Host census and fixed fib-derived stock/fuse1/fuse4 comparison | Fuse4 speedups on fib, method_call and callback were 1.137×, 0.989× and 1.006×. Text grew 0.22%. | Yes, 246 tests per arm and exact workload output | **GO** for the fib family on a different trip count. **NO-GO** for transfer of that fixed set to method_call or callback. |
| I18 | Profile-guided clox layout | Stock, normal PGO, layout-focused PGO and tilted PGO | Layout/stock speedups on equality, trees and zoo were 1.003×, 1.054× and 1.073×. Tilted increased tree and zoo time by 8.55% and 12.89%. | Yes, all four passed 246 tests and all workload comparisons | **UNRESOLVED** under the combined gate. Layout clears 5% on two inputs, and tilted PGO misses the 2% loss gate on both. |
| I04 | Address producer scheduling | Hot-loop host census at default and density 1 | Zero adjacent pairs in all eight default loops. One in density-1 ludcmp, at 0.05–0.10 per issue group. | Host-only | **MODEL-NO-GO.** No default loop passes the saved density gate. |
| I62 | OpenMP wait policy and synchronization share | Default versus active at fixed placement, separate call census | Default/active 0.981–1.004×. Highest estimated explicit barrier share 3.29% (CG), highest warm-fork plus barrier share 5.41% (MG). | All benchmark verifiers passed. Stdout exactness unresolved due to run diagnostics. | **NO-GO** for the five development workloads. Both quantitative gates missed even before requiring byte equality. |
| I20 | Hot code placement by link offset | Same clox, zlib and SQLite application objects at four offsets | Max/min median 1.0006× clox, 1.2143× zlib, 1.0032× SQLite. | Yes, all outputs and zlib files | **GO** for a targeted placement ticket on zlib. Clox and SQLite both closed below 1%. |
| I14 | Targeted PGO versus blanket inline settings | S15-70 O2, single400 and o3vals, plus PGO | SQLite PGO 1.100× over o3vals and 34.0% smaller than stock. Bullet PGO 0.28% slower than o3vals and 38.2% smaller than stock. | Yes, 24 launches per workload | **GO** for both. PGO meets the 3% timing and text-growth gates. |
| I106 | Core issue budget | Host-only bounds on archived PolyBench, intdot and characterization loops | 13/13 conditional budgets below native. Predicted order ludcmp, gemm, heat, jacobi, atax. Observed ludcmp, jacobi, heat, gemm, atax. | Archived native timing denominators | **NO-GO** for ranking under the saved gate. The issue-only guard stayed below native in every tested row. |
| I55 | Parallelize enclosing loops around early exits | Q2 stock, extracted serial cases, extracted cases on 60 distinct cores | Median 9.935 / 10.027 / 1.258 s. Stock / parallel 7.90×. | Yes, 15 stdout checks, both 130-case finite-array checks, planted failure at case 8 | **GO** for the independent Q2 validation harness. Workers run separate cases and the caller reports the first failure in serial order. |
| I07 | Choose the correct operand to fold | O2/O3 dev loop census with M2 controls | Zero fixed %rsp read-before-write candidates | N/A, host gate | **MODEL-NO-GO** for covered loops. CG's matched slots carry products into the x87 reduction. The sampled LU reductions lack a stack bridge in their inner backedges. No recurrence-fold case substantiated in two dev units. |
| I09 | Shorten lifetimes / rematerialize cheap invariants | O3 and phinix dev loop census with M2 controls | Fewer than two confirmed hot eligible programs | N/A, host gate | **MODEL-NO-GO** for covered loops. GEMM and ATAX broadcasts depend on the outer iteration. CG bridges carry changing reductions. MG coefficient setup is a candidate with no isolated hot-loop share. |
| I44 | Calibrated near/far software prefetch | Profile and footprint census for compute-heavy L2 streams | Hot GEMM inner body has 1 vector FMA and 4 candidate data reads. Heat-3D has 40 and 105 per sweep backedge. | N/A, host gate | **MODEL-NO-GO** for covered loops. ATAX's high-arithmetic site generates values and writes them. CG and HPCG are sparse. No hot L2 stream matches the proposed high-arithmetic cell. |
| I12 | Exact reuse of repeated libm results | Published native profile and archived caller symbol census | Bullet ≤4.9%, tramp3d ≤5.5%. High-outside C/C++ binaries have no target symbol. | N/A, model gate | **MODEL-NO-GO** for the profiled dev set. No eligible caller clears the 10% libm gate. NPB-EP is Fortran. |
| I13 | LTO ready-state clone for stable program state | S14-07 LTO call audit and S15-83 MilkyWay native PC attribution | Wrapper 6.20%, both fun bodies 1.36%, set_model_params 0 samples. Guard-and-call ceiling 1.082× on that profile. | N/A, host gate | **MODEL-NO-GO** for ready-guard cloning on the profiled MilkyWay target. The measured samples in math callees cannot be credited to eliminating the ready check. Ordinary LTO already removes the stencil probe wrapper. |
| I41 | Forward same-point temporaries / array contraction | NPB-MG attribution, materialized vs fused vs strip FP64 | 64 MiB A/B 1.845×, 1.805×, 1.618× at 1, 4 and 240. A/C 0.635×, 0.995×, 1.703×. | Yes, both arrays for every arm | **GO** for fusion. Full-card A/B was 1.235× and 1.286× on the cache controls. Strip forwarding also cleared the full-card gate but lost at one worker on 24 KiB. The MG application gain is unmeasured. |
| I01 | Fix specific lower-tail regressions | S15-57 breadth reruns | No screen measurement | N/A | **UNRESOLVED.** TASK.md assigns active S15-57 and its breadth suite to the lead's workflow. A reduced development case can be screened once the ticket identifies a surviving regression. |
| I108 | PMU counter calibration lane | Single non-root instruction counter and scaling probe | No screen measurement | N/A | **DEFERRED.** The S15-29 PMU hang required a card reboot. No staffed reboot window is available while the owner is away until 2026-12-01. Resume in a recovery window. |

Batch 1 is VERIFIED on the card, 11:18–11:19 EST, runner exit 0 for both.
Paired A/B for I100 was 1.569–1.574× at 100 and 1.608–1.613× at 10,000.
Normalized medians below include parsing, plus flattening for B.

| Case | Evaluations | A ticks / ns | B ticks / ns | C ticks / ns |
| --- | ---: | ---: | ---: | ---: |
| I100 | 100 | 1986.30 / 1608.25 | 1263.01 / 1022.62 | 181.12 / 146.65 |
| I100 | 10,000 | 1951.17 / 1579.81 | 1209.67 / 979.44 | 139.39 / 112.86 |
| I112 | 1 | 4781.14 / 3871.17 | 4840.66 / 3919.36 | 3433.43 / 2779.95 |
| I112 | 100 | 1513.56 / 1225.49 | 976.57 / 790.70 | 164.69 / 133.34 |
| I112 | 10,000 | 1484.84 / 1202.23 | 940.85 / 761.78 | 133.26 / 107.90 |

Sources are card-1-out/I100.txt, card-1-out/I112.txt, and card-1-out/host.txt.
The initial compiler invocation failed on its relative executable path. The
lead used an absolute path and reported both builds and lint clean. The host
log reports the arithmetic model completed. Its scope is the hypothetical
register-only expression. The verdicts use native measurements.

Batch 2 is VERIFIED from answers-batch2.md and card-2-out. I11 reciprocal
seed/refinement starts before .L3 at I11.s:24–42 and in the outer row
header .L15 at :176–198, before the .L14 inner loop. The exceptional
paths use a masked reciprocal after zeroing its source at :108–109 and
:267–268, with mask conditions computed from the current vector.

I94 chain-mode median launch times (ms). The asm references are rounded
from the dense times and speedups in docs/research/s15-113.md:169–190.

| Case | Dense | Words | Compiled IMCI | Prior asm IMCI |
| --- | ---: | ---: | ---: | ---: |
| morph 251×251×40 | 2516.612 | 18.594 | 11.324 | ~11.08 |
| morph 2039×2039×1 | 4352.731 | 224.226 | 214.994 | ~215.35 |
| life 1531×257×150 | 2346.709 | 73.563 | 49.310 | ~49.02 |
| life 349×349×1 | 14.339 | 9.944 | 9.808 | ~9.67 |

Grid jobs exited 2 after printing the successful ragged-grid exactness
gate, before printing any timing sample. Batch 3 preserves the input
sizes and keeps each sample based on whole trajectories with equal
work across arms. The revised horizon is listed in card-3.md.

Batch 3 is VERIFIED from answers-batch3.md and card-3-out. All four jobs
exited 0. Grid medians use per-trajectory ticks. I95 expanding and late
ratios were 11.90×/24.40× at 1024² and 8.39×/8.91× at 2039². The active
grid stabilizes after the first steps, so these active controls price the
switch trigger and the decision to stay dense through subsequent quiescence.
On I97's natural growing case the switch retained ~5.4% of D's savings.
The I109 shared aggregate rate is an empirical roof for this register
probe. The pre-existing intdot mixed trace remains a separate validation.

Batch 4 is VERIFIED from card-4-out and the I98 full host log
`screen_I98_host-20261123-214600.log`: both fixed and late-boundary
cases were fully dirty for all 256 steps. The summary tail alone shows
the localized control. All map arms passed exact checks. A/B emitted
two paths with groups of four vectors and reused zmm0 down the
chains (I02-a.s and I02-b.s, .L71 onward for 2,048 elements).
At L1, measured D1/D2/D3/D4 were 11.81/7.83/7.33/7.23 ticks/vector.
At one command per map, D1/D2 were 1.286/0.925 µs. Warm one-way was
0.169 µs, timer floor 0.129 µs. The ~65-vector crossover uses raw
260 warm round-trip ticks and 3.99 ticks/vector saved.

Batch 5 is VERIFIED from card-5-out. All builds, lint, exact checks, and
three card jobs passed. In I23-rows.s the two-row add and multiply-add
steady-state loops keep their accumulators on the x87 stack. The best
four-row multiply loop keeps them live until its exit narrowing stores.
For I107, coverage uses each paired marked launch's elapsed wall time
and the measured TSC rate. The full-launch check excludes raw dumps.
The earlier percentages were derived from a separate region run and
profile; reconcile that denominator before using them as a collector
acceptance baseline.

Batch 6 is VERIFIED from card-6-out. All three jobs exited zero. In
I68.s:405–421 the default publisher is a plain movl and the explicit
control uses lock orl. I68 tests an ordinary-store publication pattern
with acknowledgments, including 10 million blocks per arm. I99's D
time relative to the faster interpreter is 6.916 at one evaluation
(A), then 0.513, 0.213 and 0.183 against B at 100, 1,000 and 10,000.
These are arithmetic-expression results with bounded templates.

Batch 7 is VERIFIED from card-7-out. All jobs exited 0. The I111 idle
chase increased from 4.27 at 64 to 37.63 ticks/load at 80 pages.
The 48+32 even-page control was 57.42 ticks/load, compared with
32.94 at ordinary pitch. The confirmed 2 MiB 96+64 control was
3.56 ticks/load. The 64-page background already starts at 80 total
with the smallest foreground case, so that arm cannot test a knee
below 64. These are placement-specific observations.

Batch 8 VERIFIED host builds and lint passed. I42.s contains scalar
x87 divides in the expensive arm. The lead handoff has no card
runner lines, and card-8-out has only host.txt and I42.s. No native
verdict can be scored. Batch 9 uses literal commands and the same
binaries, including the original S14-54 artifact.

Batch 9 is VERIFIED from answers-batch9.md and card-9-out. All 24 jobs
exited zero. I29 historical rot wall ns/unit shows the old pair losing
at 1T and winning at 4T; its reported per-worker TSC fields are
inconsistent with wall time, so they are not used for the verdict.
The new, matched gather/guarded comparisons decide the screen.
I42's expensive full-card A/B was 0.974×. I19's measured layout
had 1,027-byte bodies on 48 distinct spread pages. The missing
profile mapping does not affect its independent slowdown gate.

Batch 10 is VERIFIED from card-10-out. All eight jobs exited zero
with the requested backing confirmed. With 4 KiB and a 2T even
split, power-of-two pitch was already slow at 48 pages. Staggered
stayed near 3.6–3.8 ticks at 48 and 64 before rising above 21 at 80.
At 1T the 48-page chase was 37.43→3.02 ticks/load, and the 2 MiB
48-page control was ~3.02 in both layouts. The large 2T/29-stream
2 MiB contrast (171.25→25.58 ticks/line) persists without the
small-page TLB pressure, so page translation alone cannot explain
every stream result. I38's winning copy-add rule changes both
column width and tile height relative to 32×32. Treat it as a
shape measurement, with a compiler rule still requiring a width control.

Batch 11 is VERIFIED from card-11-out and answers-batch11.md. Both
native jobs exited zero. In I10.s, A uses synthesized sequences for
k2/k4 and imul for k3/k5/k6 at both widths and in both recurrences.
For the latter LCG cases, interleaving on one context takes about
12.59 vs 16.14 ticks/element serial. Sibling spread takes 16.64–16.72,
consistent with the shared multiplier result under dispatch. The
I22 proofs cover initialization and the affine dataset as stated,
and do not prove exactness of the subsequent ludcmp divisions.

Batch 12 is VERIFIED from card-12-out and answers-batch12.md.
All seven card jobs passed and lint passed. The host build had
one unused shared-header pinning helper warning. At 16 MiB,
the W0 AMAC16 speedups at 1/2/4 contexts were 4.959/3.716/1.975×.
At 64 MiB they were 4.355/3.446/1.902×. Best W48 speedup over
plain/hint across the six cells was 1.063×. I48 at R64 differs
by about 0.1%, too close to claim a win.

Batch 13 is VERIFIED from card-13-out and answers-batch13.md.
All three jobs exited zero and both binaries passed lint. At all
I76 key counts, ordered throughput was 65–66% of map-only, so
the 90% early-out did not apply. I84's four-chain CRC lost 2.0%
and four-chain Adler gained 1.41× at 4 KiB. Neither reached 2×
at 1 MiB. The 60-context outputs list CPU bounds only, so the
physical-core spread of those runs is unverified.

Batch 14 is VERIFIED from card-14-out and answers-batch14.md.
Host build and lint passed, with only unused helper warnings.
All three card jobs passed at the requested physical densities.
At 120 workers the empty cost fell from 15.516 to 4.637 µs per step.
The fastest loaded global-barrier step was 82.360 µs. The
intended 20 µs loaded regime remains unmeasured.

Batch 15 is VERIFIED from card-15-out and answers-batch15.md.
Build and lint passed. The symmetric jobs exited zero and
rejected the planted index mutation. Their retained plans
were 28.5 and 123.7 MB. The nonsymmetric job exited 1 at
the first vector check. In the original backward inspector a
row could propagate an old level to later rows before incorporating
its own predecessors. Reciprocal edges can hide that defect.
Batch 16 acquires all predecessor levels before propagating
and checks every dependency outside the timed interval.

Batch 16 is VERIFIED from card-16-out and answers-batch16.md.
All seven jobs and host checks passed. I79's corrected 64³
nonsymmetric inspector and acquisition totaled 525.0 million
ticks, against 261.5 million saved per sweep. Both directions
had 442 levels. I49's 256 MiB malloc same-page edge fractions
were 0.000005 fragmented and 0.000010 unfragmented. Its result
includes allocation, construction and cleanup, and does not
isolate steady lookup gains. I50's offset loss includes decode
and generated loop costs. The screen does not apportion them.

Batch 17 is VERIFIED from card-17-out and answers-batch17.md.
Both card jobs passed, and the build and lint passed with
signedness and unused-helper warnings. Coherent versus shuffled
packet stats were 4.084 versus 10.521 active distinct lines per
step and 42.36% versus 6.39% broadcast, with 85% lane occupancy
in both. The measured packet includes scalar lane and binary64
sum handling as well as the masked gathers.

Batch 18 is VERIFIED from card-18-out and answers-batch18.md.
PowerShell parsed the unquoted linker option comma as syntax
in the extracted host script. No guard binary was built. Both
jobs were refused at staging with exit 125 and used zero card
minutes. Batch 19 quotes the linker option and retries both.

Batch 19 is VERIFIED from card-19-out and answers-batch19.md.
All six card jobs and host checks passed. I52's guarded entry
selected serial for rows-small and the par60 entry for all
three spectral sizes. The par60 entry can still reject a loop
using its compiler-generated trip guard. I65 imports showed
only GOMP_parallel in all four families. Spectral-1000/3000
made 40 calls and each non-small rectangular case made two.
CG and the small spectral and rectangular cases made zero.
Shares use measured wall and the predeclared reference costs,
so they estimate achievable coverage.

Batch 20 is VERIFIED from card-20-out and answers-batch20.md.
All builds and lint passed. CG chose from 60 places and 240
contexts and was 3.13% above best fixed wall. CG's CPU-minimum
fixed arm was h15 at 37.89 CPU s, versus dispatch's 59.76 CPU s.
The rebuilt spectral and rectangular binaries failed the h0
vector comparison, at byte 49 and byte 337 respectively, before
any timed runs. The exactness failure is in the rebuilt C arm.
Batch 21 retains the original C binaries and measures the
repaired decision in a preload constructor, with its child
load and initialization overhead included in wall time.

Batch 21 is VERIFIED from card-21-out and answers-batch21.md.
The C replay build and lint passed. Both jobs exited zero and
all vector comparisons passed. Dispatch saw 60 places and 240
contexts. The two misses against fixed wall were spectral-100
(+39.1%) and rows-small (+168.0%). Seven keys, including CG,
passed the fixed-wall comparison. For all eight C keys the
lowest CPU-seconds fixed arm was h0. For CG it was h15 at
37.89 CPU s versus 59.76 CPU s for dispatch. The C retry
includes preload startup in disp, so the small-key deficits
do not isolate the cost of the place query.

Batch 22 is VERIFIED from card-22-out and answers-batch22.md.
Both jobs passed and the build and lint passed with unused
common helper warnings. Transposed ratios use the fastest
scalar in that layout, with packing excluded. The row-major
block-dot arm is the transfer candidate. Its integer MACs
are independent across outputs, and each float fold preserves
the original order. Existing intdot reports give a roof gap,
without establishing a qualifying whole-program profile share.

Batch 23 is VERIFIED from card-23-out and answers-batch23.md.
The job exited zero and build and lint passed with unused common
helper warnings. All three arms matched the natural C oracle
for every score and first-best result. The 2.034× ratio includes
dictionary packing, generation and selection for this workload.

Batch 24 is VERIFIED from card-24-out and answers-batch24.md.
The job exited zero and build and lint passed with an unused
helper warning. Both precisions passed protected-page checks
for full and partial groups. The line-aware CSR arm took
1.31× the gather time in FP32 and 1.62× in FP64.

Batch 25 is VERIFIED from card-25-out and answers-batch25.md.
All three jobs exited zero and passed exact mutation and output
checks. Build and lint passed with an unused helper warning.
All 32,768 scatter packs used vector execution. Zero of 32,768
CSR packs met the line gate. The planned CSR executor still
paid for the route checks.

Batch 26 is VERIFIED from card-26-out and answers-batch26.md.
Both jobs exited zero and passed seed/tail checks. Build and
lint passed with unused helper warnings. At 1 MiB the 60-core
vector block arm was only 0.64× versus the matched scalar,
including dispatch. The large-stream gains are separate
from the gate for a one-context code transformation.

Batch 27 is VERIFIED from card-27-out and answers-batch27.md.
Both jobs exited zero and build and lint passed with unused
helper warnings. Stock assembly included vector FMA only in
the default build. Whole timed trajectories include the input
setup, A prescaling and B packing. The reverse-k information
arm also matched on this fixed dataset. The ordered arm ran
faster than reverse in both modes.

Batch 28 is VERIFIED from card-28-out and answers-batch28.md.
Both jobs and all host checks passed. At 256 and 4096 rows
the compiler issued one 60-worker inner request per outer
task. A admitted one worker per inner region. B admitted up
to 60 at 60 outer workers and one at 240 outer workers under
the process thread cap. C entered no nested regions.

Batch 29 is VERIFIED from card-29-out and answers-batch29.md.
Build and lint passed with unused helper warnings. All six
class W splits reached 2× preseeded and whole, with exact
binary64 sums and bins against the C reference. Batch 30
tests the best split on the class A pair count and compares
its outputs with an instrumented stock Fortran run.

Batch 30 is VERIFIED from card-30-out and answers-batch30.md.
Both jobs exited zero and stock class A verified. The exact-word
comparison matched all ten bins. The C sums were signed, while
the staged stock source accumulates absolute magnitudes at
lines 194–199. The stock binary's map also narrows the radius
to binary64 for the log argument and denominator, uses x87
fsqrt and retains extended terms. Its sums spill to binary64
at the next accepted pair's log call. Batch 31 tests those
rounding points against the saved stock words directly.

Batch 31 is VERIFIED from card-31-out and answers-batch31.md.
Build and lint passed with OpenMP master deprecation and
unused-helper warnings. The one job exited zero. Every class
A sample matched both stock sums and all ten histogram words.
The 20.236 s median includes serial generation. The 100.155 s
stock reference is the instrumented class A run from batch 30.

Batch 32 is VERIFIED from card-32-out and answers-batch32.md.
The run, build and lint passed. One- and 60-worker launch
medians were 12.422 and 0.393 s. The 5.62% projection credits
only the change in histogram plus cursor time. Scatter and
per-key population also accelerated in the existing hand
OpenMP program. Direct comparisons matched both arrays.

Batch 33 is VERIFIED from card-33-out and answers-batch33.md.
Both jobs, build and lint passed. At 1 MiB the 60-worker
ratios for K4/8/16 were 7.24/3.86/1.97×, including serial
stitching and event emission. At 64 MiB all arms matched
1,417,259 events and the final state for each DFA.

Batch 34 is VERIFIED from card-34-out and answers-batch34.md.
All four jobs exited zero and both builds passed lint. The
4×16 tile beat the 1×16 strip in every measured cell. At N512,
large strip costs inflate that contrast. This probe charges
A transposition and B packing, and uses padded rows in the
odd cases. I87 used a different packing arrangement and its
N512 result is a separate measurement.

Batch 35 is VERIFIED from card-35-out and answers-batch35.md.
Both jobs and host checks passed. All five vector bodies were
identified at both densities. The conservative issue count
did not predict the affine f1 improvement. At 4T the dispatch
cost was large relative to these small loops, so small timing
differences are diagnostic.

Batch 36 is VERIFIED from card-36-out and answers-batch36.md.
Both builds and lint passed. The stock, hint and helper
verification launches completed, and the helper reported
92,257,840 hint attempts. The fourth launch exited at the
two-worker placement guard. No five-launch medians exist.
Batch 37 configures an explicit OpenMP place list before exec
and checks the runtime's actual place IDs.

Batch 37 is VERIFIED from card-37-out and answers-batch37.md.
The retry exercised both useful workers on CPU 1 and CPU 2.
All four arms passed stock verification, and the three modified
arms matched both arrays. The medians use five timed launches
per arm and include helper creation, parking and join.

Batch 38 is VERIFIED from card-38-out and answers-batch38.md.
Build and lint passed and both jobs exited zero. The baseline
and twin preserved a 51-instruction body with identical
instruction multisets. Ratios use the median of three ABBA
blocks at each density. The 2T gain does not satisfy the
predeclared 1T gate.

Batch 39 is VERIFIED from card-39-out and answers-batch39.md.
All three binaries built, linted and exited zero. The huge
allocator backed all three arrays with 2 MiB pages. Both
default-pattern builds called serial memcpy for Copy. The
pattern-disabled parent entered a 60-worker Copy outline.
The assembly audit found zero no-read stores and fences in
the tested outlines.

Batch 40 is VERIFIED from card-40-out and answers-batch40.md.
The -5 compiler rejected the S15-74 switch parameter. No
binaries were produced, so lint had missing inputs and both
card jobs were refused before execution (rc 125). The
installed -6 compiler reports the parameter enabled with
the requested value and resolves its KNC libgcov archive.

Batch 41 is VERIFIED from card-41-out and answers-batch41.md.
The -6 builds and lint passed. Both jobs exited zero on
one pinned context. The guarded clone matched the stock
switch, including the type-error controls. Training passed
and produced switch-profile.gcda. The result measures the
reduced trace, which combines dispatch fusion and numeric
state retention. The PGO comparison remains pending.

Batch 42 is VERIFIED from card-42-out and answers-batch42.md.
The restored profile built with missing and mismatched profile
diagnostics treated as errors. Lint and the native run passed.
The medians were 30.135, 29.224 and 2.094 ticks per original
opcode for stock, PGO and guarded. This scores the reduced
trace. Whole-clox transfer remains unmeasured.

Batch 43 is VERIFIED from card-43-out and answers-batch43.md.
Both hinted builds and lint passed. All timed launches used
the intended 120/2 or 240/4 worker placement. The fastest
tile on both inputs was t4w4pf. Grid2 t1w2 took 1.4583 s
region and 4.0620 s launch, against 1.4298 s and 4.0671 s
for t4w4pf. Jacobi XL t1w2 took 2.0686 s and 2.4170 s,
against 2.2712 s and 2.6729 s for t4w4pf.

Batch 44 is VERIFIED from card-44-out and answers-batch44.md.
Build and lint passed. Both jobs exited zero. All 30
delimiter and 112 libc timing cells had exact results after
the protected-page checks. The long-input gains do not
meet the saved short-input gates.

Batch 45 is VERIFIED from card-45-out and answers-batch45.md.
Build, lint and the pinned native run passed. All three
shapes completed 21 shuffled pairs. The integer and dispatch
medians moved from 6.0076 to 4.0064 and 12.0162 to 10.0239
ticks per trip. Static interpreter sites still need execution
weights before projecting a whole-program gain.

Batch 46 is VERIFIED from card-46-out and answers-batch46.md.
Both jobs exited zero after the four builds and lint passed.
All parallel LU runs reported 60 distinct cores. For DGETF2,
the shared 60-worker barrier already ran in 0.594/0.584 s
versus stock's 14.222/14.047 s. The scheduling comparison
is the smaller ready-over-barrier increment. Plain autopar
took 5.899 s versus 16.516 s on its own serial harness and
matched the serial arrays. A panel-width comparison at 16
and 64 columns would test whether the remaining cells are
limited by the measured ownership granularity.

Batch 47 is VERIFIED from card-47-out and answers-batch47.md.
Both training jobs and the host dispatch census passed.
The I15 coverage ranks are computed separately per input.
Fib and method_call exceed 25%; the callback trace falls
short. Both I18 profiles have data for all ten clox source
files.

Batch 48 is VERIFIED from card-48-out and answers-batch48.md.
Profile restoration succeeded. The profiled builds found
the files but could not match the static functions after
the build directory changed. The card runner refused the
missing binaries before execution (rc 125). The GCC driver
trace for the retry gives the same auxiliary prefix and
module basenames as batch 47. Missing and mismatched
profiles remain build errors.

Batch 49 is VERIFIED from card-49-out and answers-batch49.md.
All profiled builds and lint passed. The pinned job passed
four language suites and 27 normalized stdout comparisons.
Normal PGO sped up trees and zoo by 1.053× and 1.063×.
Layout-focused PGO produced 37,062 text bytes versus
41,659 stock as reported by size. A second training mix
with a similar workload balance would test whether the
observed layout benefit transfers across profiles.

Batch 50 is VERIFIED from card-50-out and answers-batch50.md.
All builds, lint and the pinned run passed. Fib(27) selected
the recorded four pairs. On fib(35), fuse1 gave 1.029× and
fuse4 gave 1.137× at +0 and +64 text bytes. Using the prior
1.232 GHz TSC calibration and the dynamic pair counts, the
wall-time savings were approximately 8.55 and 14.66 ticks
per removed dispatch. These estimates also include code
layout and any secondary handler changes.

Batch 51 is VERIFIED from card-51-out and answers-batch51.md.
The build produced assembly with encoded DWARF line tables
and .LM labels. The census expected .loc directives and
mapped none of the regions. The card script correctly
reported INCOMPLETE and skipped the timing probe. The retry
requests textual .loc directives and uses the archived
source's full stencil expression ranges.

Batch 52 is VERIFIED from card-52-out and answers-batch52.md.
The revised census mapped all 16 region/density cells.
The eight default loops had zero qualifying adjacent
producer-load pairs under the parser. The single density-1
hit was in ludcmp. The gate skipped the native timing.

Batch 53 is VERIFIED from card-53-out and answers-batch53.md.
All 50 timing launches passed their benchmark verifiers.
The comparison included variable mapping addresses and
STREAM timing diagnostics. The saved diffs do not establish
full non-timing byte equality. The call census found 2,073
explicit CG barrier epochs and 321 MG regions. No arm
exceeded a 0.41% speedup. No protected breadth workload ran.

Batch 54 is VERIFIED from card-54-out and answers-batch54.md.
Windows Python could not start the compiler with its
relative executable path. No objects or stage list were
produced. The card runner returned rc 126 for the missing
file list before any workload ran. The retry uses absolute
tool paths and keeps the text placement audit.

Batch 55 is VERIFIED from card-55-out and answers-batch55.md.
All 12 links passed the symbol offset and size audit and
lint. The pinned run completed 36 exact launches. Zlib's
medians at 0, 16, 32 and 48 bytes were 1.253, 1.385, 1.522
and 1.464 s. This is a placement result in a controlled
link layout.

Batch 56 is VERIFIED from card-56-out and answers-batch56.md.
The instrumented builds, lint and both training jobs passed.
The Bullet archive lacks only btBroadphaseProxy, whose
instrumented object has no defined symbols. SQLite's
archive contains both compiled units.

Batch 57 is VERIFIED from card-57-out and answers-batch57.md.
All eight builds and lint passed. SQLite medians were
1.734, 1.741, 1.738 and 1.579 s for stock, single400,
o3vals and PGO. PGO was about 34% smaller than stock.
Bullet's first stock launch exited zero, but the byte
comparison used the source-control reference verbatim.
Its CRLF endings and final exit-status record differ
from native stdout. No Bullet arm has a usable median.

Batch 58 is VERIFIED from card-58-out and answers-batch58.md.
All 24 pinned Bullet launches passed exact frame output.
Medians were 65.974, 64.962, 64.706 and 64.884 s for stock,
single400, o3vals and PGO. PGO had 638,580 text bytes versus
1,032,548 stock and 1,197,108 o3vals.

Batch 59 is VERIFIED from card-59-out and answers-batch59.md.
The host model decoded all 13 rows and no resource budget
exceeded its measurement. PolyBench bounds cover selected
bulk loops. They omit the remaining paths. The tested
ranking used measured improvement from the archived
alternative arms as its headroom proxy and reversed GEMM
and Jacobi.

Batch 60 is VERIFIED from card-60-out and answers-batch60.md.
Four host wrappers passed, including lint. Five native launches
per arm gave minima of 9.881, 9.995 and 1.239 s for stock,
extracted serial and extracted parallel. Stock special-value
class output matched. Both planted arms exited 1 at case 8
with identical preceding output.

Batch 61 is VERIFIED from card-61-out/host.txt and
answers-batch61.md. STREAM O2 compiled. The first
PolyBench compilation failed to open the capture header
passed to the cross driver as a backslash path. The run
ended before the disassembly census.

Batch 62 is VERIFIED from card-62-out/host.txt and
answers-batch62.md. The first PolyBench build failed on
the same forced include with forward slashes. No census
report was produced. A preprocessing check passed with
the packaged GEMM source, a relative utilities include
path and the capture header omitted. A separate archive
smoke check decoded profiled loops in GEMM, CG and MG.
The archived HPCG build resolved function symbols but
provided no line matches in its hot functions.

Batch 63 is VERIFIED from both host reports and
answers-batch63.md. Both wrappers passed. Profile source
lines matched the S15-83 O3 STREAM, six PolyBench, CG and MG
anchors. HPCG and the archived phinix binaries had function
coverage. Current phinix STREAM lacked source-line matches.
Fixed-slot recurrence flags cover %rsp. Wider stack counts
include %rbp as a proxy and nested intervals can duplicate
setup or bridge instructions. The three verdicts apply to
eligible sites substantiated by the census.

Batch 64 is VERIFIED from card-64-out and answers-batch64.md.
Build, lint and the three jobs passed. The producer, consumer
and fused loops all used 64-byte vectors. All 27 arm medians
had exact outputs. The 240-worker 24 KiB and 384 KiB medians
were already 8.58–9.32 million ticks, comparable to 8.89–9.14
million at 64 MiB. All arms synchronized the team on every
pass. The retry batches work between synchronizations.

Batch 65 is VERIFIED from card-65-out and answers-batch65.md.
Build and lint passed, and the three loops vectorized again.
All nine 240-worker medians were exact. At 64 MiB the wall
medians were 841,145, 519,728 and 493,910 ticks per pass.
The longest-worker median occupied 96.6–98.4% of the wall
median across arms. Both transformed arms cleared 1.25× on
64 MiB in every repetition.

SCREEN DONE

## Reviewer corrections (Codex round-4 reviewer, FYI reply 2026-11-24)

- **I104 — CG timing scope.** The 7.3× result is for the full S15-91 launch, 31.14 → 4.28 s. The cited 26.19 → 0.87 s pair measures the solve alone, about 30×. [S15-91](s15-91-outer-parallel.md#L145)
- **I107 — Marker coverage.** Marker overhead and repeatability pass. The coverage comparison is unresolved. The new values divide the marked region by its own launch wall time, while the 85.8% and 80.9% references came from a separate profile and region experiment. The 12.0- and 16.9-point gaps do not establish that the markers miscounted coverage. [Screen batch 5](codex-ideas-screening-2026-11-24.md#L251) · [S15-10](s15-10-loop-nests.md#L79)
- **I53 — Team selector.** Keep the NO-GO for the measured implementation. Attribute the two small-key misses separately. Spectral-100 chose four workers, while rows-small already chose serial and still went through the preload constructor and libgomp place query. The latter result measures the cost of reaching that serial path in this harness. It leaves the original proposal's cheap serial check before runtime initialization untested. [Screen batches 20–21](codex-ideas-screening-2026-11-24.md#L380) · [Selector replay](../../.work/_shared/screen-codex/screens/I53/replay.c) · [Round 1 proposal](external-review-2026-11-22.md#L104)
- **I34/I43 — Stencil diagnosis.** Keep the measured no-go results. Describe L2-to-L1 latency as the leading explanation for S15-98's loss, inferred from the worker-count comparisons. The experiment did not isolate L2-to-L1 service. [Lead answer on S15-98](../../.work/_shared/review-codex/answers-5.md#q2)

