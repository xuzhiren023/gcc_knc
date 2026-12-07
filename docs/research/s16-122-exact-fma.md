# Can one KNC FMA reproduce two SSE2 roundings?

**For the SSE2-identical path in S20B, fuse when a compile-time proof covers every active lane and the observable FP environment. Otherwise use separate multiply and add.** A single FMA cannot reproduce SSE2 for unrestricted inputs. On the production 7120, separate IMCI operations matched all 768 checked outputs. Fusing gave a 1.914× speedup on the dependent chain and 1.647× on dot. Separate AXPY finished 8.1% sooner. ADR-0025 permits a speed-oriented path that can produce different bits.

## Where the results diverge

Let `R` round to the SSE operation's format under its active rounding mode. For finite ordinary operands, the reference is `R(R(a*b)+c)`; the fused candidate is `R(a*b+c)`. In binary64, take `a=1+2^-27`, `b=1-2^-27`, `c=-1`, with nearest-even rounding. The exact product is `1-2^-54`, halfway between 1 and its predecessor. The separate multiply rounds to 1. The add produces positive zero. FMA returns the exactly representable `-2^-54` (bits `bc90000000000000`). The x64 SSE2 reference executable produced `0000000000000000`. Changing the FMA's final rounding mode cannot change that exact negative result. Cancellation can change a comparison or an algorithm's branch.

### Sufficient proofs

The following proofs concern active lanes. A conservative compiler rule accepts finite normal inputs and a normal intermediate product, with identical precision, rounding environment and evaluation masks. Where the FP environment is observable, it must also preserve exception behavior and ordering. An exact normal multiply of normal finite operands raises no exception. A separate proof is needed for NaN payload selection, signaling NaNs, infinities, signed zeros, flushed values and traps. Preserving a second use of the product also matters.

| Evidence available before contraction | What follows |
| --- | --- |
| Write each nonzero finite factor as an odd integer times a power of two. The two integers have at most `u` and `v` significant bits and `u+v <= p`, for precision `p=24` or `53`. | The product needs at most `p` bits. Prove exponent range as well. For a subnormal intermediate one also needs alignment to the minimum-subnormal grid and compatible treatment of that intermediate at both operations. A normal-range restriction is simpler. |
| Both inputs are exact conversions from bounded integers. | For example, two unsigned 12-bit inputs fit a binary32 product, and two signed 16-bit inputs fit binary64. Integer-valued doubles alone give no such proof. A bound `abs(a*b) <= 2^p` suffices for integer-valued factors. |
| Binary64 operands are exact widenings of finite binary32 values. | Even two full significands need only 48 bits. Every nonzero product, from `2^-298` up to less than `2^256`, lies in binary64's normal range. Handle zero and the semantics of the conversions themselves. This proof needs no per-vector test. |
| A factor is exactly a signed power of two. | Scaling moves the exponent without changing the significand. Check both ends of the resulting exponent range. A power of two can still overflow or round on underflow. |
| The addend is signed zero. | For a finite product rounding to a nonzero normal, adding zero leaves the rounded bits unchanged. Zero alone is insufficient. At RN with gradual underflow, `(-2^-1022)*2^-53 + (+0)` first rounds to negative zero, then adds to positive zero. Fusing gives negative zero. DAZ can also discard a subnormal intermediate on the separate add. |
| Only a predicate or quantization of the sum survives. | Bound both results and prove the whole interval maps to one observable output, including ties. For example, known strictly positive normal terms with finite positive sums make a sole `sum > 0` true either way. Every use must qualify, with FP flags unobserved or proved identical. A cast to float, sign test, or dropped mantissa bit alone gives no guarantee. This proves *consumer* identity only. |

GCC already has a place to apply a proof. In the slot-3 source, `gcc/tree-ssa-math-opts.cc:3384` (`convert_mult_to_fma`) checks contraction policy, target `IFN_FMA` support and SSA uses. The existing fast policy alone supplies no exactness proof. For S20B, inspect operand definitions before widening or packing hides their origin. Use conversion source types, constants and scalar integer ranges or known bits (`gcc/value-query.h:70`, `gcc/value-range.h:149`). Ordinary FP min/max bounds help with exponent range but do not bound significand width. Retain the caller's explicit contraction policy. The probe directly compares the two lowering choices and does not implement a compiler pass.

Versioning can pay when the guard is loop invariant. For an AXPY coefficient known to be a power of two, a single bit-pattern test plus **already known** input exponent bounds can select the loop. An arbitrary array still needs a proof for every active lane. Scanning it, constructing exponent and trailing-bit tests per vector, or computing a rounded product and its residual all consume instructions or bandwidth. If the exact and fused paths cost `E` and `F` per iteration, a once-per-loop guard costing `G` breaks even only when `q*N*(E-F) > G`, for success probability `q` and trip count `N` (before code-size and misprediction costs). The test for one factor alone cannot certify an entire dataset.

### Exact sequences and cost

R27, chapter 6 pp.114, 399 and 201–219, specifies separate binary64 add and multiply and the three operand-order FMA forms. Binary32 counterparts appear on pp.117, 402 and 220–223 for the 231 FMA. The rounding override selects the instruction's result rounding. It does not insert a rounding point between multiply and add. SAE can suppress flags. Match rounding, NaN operand order, signed-zero rules, DAZ/FZ and active lanes before treating split IMCI as SSE-compatible. R27 §§4.1–4.2, 4.6.1 pp.55–60, 63–65 and chapter 6 are verified architectural interface facts from the early specification, without production stepping qualification. The x64 inventory cites SDM ADDPD 2A §3.3 p.3-34 and MULPD 2B §4.3 p.4-150.

| Sequence | Vector arithmetic per update | Single-context arithmetic cost inferred from the model |
| --- | ---: | --- |
| FMA | 1 | At least 2 issue cycles per independent update; about 4 cycles on a register recurrence. |
| Rounded multiply, then rounded add | 2 | At least 4 issue cycles per independent update; about 8 cycles if both ops carry the recurrence. A dot carries only its accumulator, so products can be scheduled ahead. |
| Rounded product `p`, residual `fma(a,b,-p)`, then use residual | At least 2 before adding or repairing | Even when residual recovery is exact (finite inputs, adequate exponent range), computing it has already paid for `p`. Adding `c` directly to `p` gives the reference in two operations. Retaining a residual and doing that add takes three issues, at least 6 cycles of one context's issue capacity. |

A correction applied after final rounding can also be wrong. Use the same `a,b` above and `c=3*2^-54`. Then `p=1`, residual `e=-2^-54`, and the fused sum rounds a tie to 1. Subtracting `e` from that rounded 1 rounds back to 1. SSE2 returns `1+2^-52`. Even knowing the fused bits alone cannot suffice: the original negative witness and `1*(-2^-54)+0` have identical fused bits and different SSE2 bits. This rules out universal one-FMA contraction and postprocessing of its bits alone. It leaves room for input-specific proofs or more costly operand-dependent algorithms.

## Model

Fixed work is one warmed call on one pinned hardware context of one production project 7120 core. The original kernels apply packed SSE2 binary64 multiply and add in source order to four independent pairs. The KNC probe explicitly packs the equivalent eight lanes into one 512-bit vector. It measures the arithmetic after successful packing. Header translation, packing overhead in an application, tail masks and a release-corpus score lie outside that experiment. Application time share is unknown, so no whole-program speedup is predicted.

| Kernel | Work per call | Live input/output, excluding padding |
| --- | --- | ---: |
| AXPY | 16 independent vector updates `out[i]=w*x[i]+y[i]` | 49 cache lines |
| Dot | Eight independent length-16 dots, each accumulated in order from +0 | 33 lines |
| Stencil | 14 output vectors; three weighted adjacent rows plus a per-site source, accumulated in order | 47 lines |
| Matrix multiply | Eight independent 4×4 products, four ordered terms per output | 48 lines |
| Latency probe | 64 register updates `s=s*a+b`; one dependent chain per lane | 4 lines |

Original probe in the ticket worktree at `.scratch/kernels.c`. Cygwin GCC uses `-O2 -msse2 -mno-avx -ffp-contract=off` for the reference. The installed GCC-KNC 16.2.0-5 is revision `975d3a900ea6`. The KNC builds differ only in symbol suffix and `-ffp-contract=off/fast`, with `-O2 -march=knc -fno-tree-vectorize` and explicit vector types. Both use the same buffers. Disassembly shows packed `vmulpd; vaddpd` versus `vfmadd213pd` or `vfmadd231pd`, including folded loads. AXPY split is unrolled four ways while fused AXPY advances one vector per branch. Matrix multiply retains its inner loop in both versions. No scalar FP helper occurs in these kernels.

**Before card timing, 2026-12-01.** knc-twin 0.4.0, profile `card-7120-measured`. Counted from both versions of all five linked functions with `from_binary.py` and the actual timed input values. The final timing driver relinks the same kernel objects at 64-byte boundaries. Buffers remain disjoint and line-aligned; modeled fixed L1 hits are insensitive to their virtual addresses. Each pair below is **separate / fused**, in core cycles per complete call except the instruction count and speed ratio.

| Kernel | Dynamic instructions | Core issue | L1 port | Context spacing | Dependency estimate | Model floor¹ | Prediction | Separate/fused time |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| AXPY | 70/99 | 35/50 | 50/50 | 69/99 | 13/25 | 69/99 | 201/214 | 0.94× |
| Dot | 69/48 | 50/34 | 34/34 | 99/67 | 74/70 | 99/67 | 190/98 | 1.94× |
| Stencil | 145/117 | 117/89 | 48/48 | 233/177 | 30/30 | 233/177 | 347/297 | 1.17× |
| Matrix multiply | 637/573 | 319/287 | 149/149 | 637/573 | 326/322 | 637/573 | 952/824 | 1.16× |
| Dependent chain | 142/78 | 132/68 | 5/5 | 263/135 | 517/261 | 512/256 | 528/272 | 1.94× |

¹ Maximum of valid same-work constraints. Core issue is minimum issue events at one bundle/cycle. Context spacing uses `2*(minimum events-1)+1`; the L1 term counts accesses on one port. The twin labels its bounds `conditional_bound`. The dependency column is a cold-start trace estimate and is excluded from the floor. For the chain, the separate, explicit recurrence contributes `64*2*4` or `64*4` cycles under the register-latency assumption. Machine inputs are `thread_issue_interval` [V], `core_bundle_rate` [V], `vector_arithmetic_latency` [R] and `vpu_arithmetic_rate` [R]. R01 pp.19, 22–24 and R17 slides 10–14 are reported architectural descriptions; S6-03 supplies the production 7120 measurement behind the four-cycle arithmetic assumption. The counts in `l1_data_capacity` and `cache_line_bytes` give 32 KiB and 64 B. Page backing is unmeasured. L2/DRAM service and prefetch traffic are outside this fixed-L1 scenario.

All ten bounds and simulations report `ok`, `unsupported=[]`, calibration `imported_microbenchmarks_with_compiled_heldout_check`. Predictions are `unvalidated_scenario_estimate`; no functional oracle was supplied to the twin. Its assumptions are resident code, asserted L1 hits, predicted branches, prefix decode cost hidden for one prefix at this density, no boundary-crossing penalty, and operands ready at the modeled register latency. Derived inputs are a one-cycle core taken-branch bubble (zero latency term for loop branches), five-cycle vector L1 load latency, four-cycle same-context load-after-store interlock, seven-cycle same-line store forwarding, eligible load/store pairing, and a branch excluded from the U member of a pair. R02 pp.32–34, 56 supplies reported architectural pairing guidance; timings are model inputs for the production project card.

The simulator attributes most stalls to dependencies and issue spacing for AXPY, dot and the dependent chain, and to spacing followed by dependencies for stencil and matrix multiply. It also charges address generation and store interlocks where present. Full per-function assumptions and limiting constraints are in `.scratch/<kernel>_<exact|fused>-{bounds,simulate}/summary.md`. Predicted differences under 20% are unresolved. A large chain advantage and a smaller matrix advantage would support the recurrence-versus-independent-work explanation; close chain times or a large AXPY advantage would challenge it. No machine parameter change is proposed.

## Card comparison

Staged under `.work/_shared/S16-122/` in the main project are `exact-fma.mic` and the source, build, model and reduction scripts in `.scratch/`. The host build and reference log is `run-state/logs/s16_122_stage-20261201-125853.log`. The final driver link and whole-binary instruction lint passed in `run-state/logs/s16_122_card_driver-20261201-130434.log`.

**Correctness gate, 2026-12-01.** On the card, separate multiply/add matched the x64 SSE2 oracle on 384/384 full-significand outputs and 384/384 exact-product controls. FMA matched all 384 controls (±1 inputs, with even the 64-step recurrence remaining in exact integer range). On full-significand inputs, 162/384 fused outputs differed. For the AXPY cancellation witness the card returned `0000000000000000` with separate instructions and `bc90000000000000` with FMA. These counts describe the fixed finite dataset at nearest-even with gradual underflow, with no claim about NaNs, flags or the frequency of differences in applications. See `check.log` in the staging directory.

**Native timing.** All three exclusive launches exited 0 with one worker pinned to logical CPU 1, the performance governor and TSC clocksource unchanged, and no foreign or overlapping jobs reported. Each launch used five paired rounds in randomized order, with three warm-up and 21 timed batches per variant per round. Every launch/variant/kernel median batch was within 50–200 ms and none of the 30 five-group spreads reached 2%. Table times are `CLOCK_MONOTONIC_RAW` ns per complete call, summarized as the median of three launch medians with their range in brackets. Throughput counts eight useful lane multiply-adds per vector update. Speedup is the median of the 15 paired separate/fused time ratios; brackets in that column give the percentile 95% interval from 10,000 round resamples, rounded to three decimals.

| Kernel | Separate ns/call [range] | Fused ns/call [range] | Billion lane multiply-adds/s, separate / fused | FMA speedup [95% interval] | Fused outputs differing from SSE2, full-significand |
| --- | ---: | ---: | ---: | ---: | ---: |
| AXPY | 194.68 [194.52–194.79] | 211.69 [211.62–211.92] | 0.658 / 0.605 | 0.919× [0.919–0.920] | 46/128 |
| Dot | 136.87 [136.86–136.88] | 83.10 [83.10–83.11] | 0.935 / 1.540 | 1.647× [1.646–1.647] | 4/8 |
| Stencil | 274.21 [274.20–274.24] | 252.22 [252.18–252.24] | 1.225 / 1.332 | 1.087× [1.087–1.088] | 54/112 |
| Matrix multiply | 752.06 [752.02–752.13] | 686.85 [686.81–686.89] | 0.681 / 0.745 | 1.095× [1.095–1.095] | 56/128 |
| Dependent chain | 436.58 [436.57–436.59] | 228.05 [228.00–228.07] | 1.173 / 2.245 | 1.914× [1.914–1.915] | 2/8 |

The chain took **6.82 ns per dependent vector update** with separate operations and **3.56 ns** with FMA (8.42 and 4.40 same-worker TSC ticks). Each update depends on the previous result as a multiplier. These figures include the amortized call and loop overhead across 64 steps. The ≈2× effect is specific to that dependency. Matrix multiply's addresses, loop branches and loads remain under both lowerings. In AXPY, contraction saved one arithmetic operation but the compiler also changed unrolling: the fused function executed 99 instructions per call against 70 for separate operations. The measured AXPY result applies to those compiled loops.

### Comparison with the pre-timing model

Each entry is a modeled cycle term divided by the measured wall time expressed in approximate core cycles, shown as separate / fused. For this comparison only, the conversion assumes the machine file's previously measured 1.238 GHz performance-governor value (S6-03, production 7120). Actual core frequency was not recorded in these launches. These ratios quantify the model's fit and bounds; they are not PMU measurements. The dependency estimate is included for comparison with the frozen model.

| Kernel | Core issue | L1 port | Context spacing | Dependency estimate | Model floor | Predicted / measured |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| AXPY | 0.15/0.19 | 0.21/0.19 | 0.29/0.38 | 0.05/0.10 | 0.29/0.38 | 0.83/0.82 |
| Dot | 0.30/0.33 | 0.20/0.33 | 0.58/0.65 | 0.44/0.68 | 0.58/0.65 | 1.12/0.95 |
| Stencil | 0.34/0.29 | 0.14/0.15 | 0.69/0.57 | 0.09/0.10 | 0.69/0.57 | 1.02/0.95 |
| Matrix multiply | 0.34/0.34 | 0.16/0.18 | 0.68/0.67 | 0.35/0.38 | 0.68/0.67 | 1.02/0.97 |
| Dependent chain | 0.24/0.24 | 0.01/0.02 | 0.49/0.48 | 0.96/0.92 | 0.95/0.91 | 0.98/0.96 |

The chain approached its recurrence floor in both forms. The twin captured its speedup (1.94× predicted, 1.914× measured) and overstated dot's speedup (1.94× versus 1.647×). It underpredicted both AXPY times by about 17–18%. The native timer includes the caller's loop and indirect call, while the twin models the kernel body. The logs do not isolate how much of the gap that accounts for. Raw samples are in `timing-1.log`, `timing-2.log` and `timing-3.log` in the staging directory. Group medians, launch spread and the interval calculation are in `run-state/logs/s16_122_native_results-20261201-132622.log`.

### S20B decision

Start exact contraction with compile-time proofs such as finite binary32 operands widened to binary64 or bounded integer conversions. These proofs eliminate intermediate rounding at zero run-time cost and allow the same FMA instruction measured here. Keep the two-operation lowering for unrestricted operands when SSE2 bits are required. The card shows that this choice costs about 9% in the stencil and matrix kernels, costs more for dot and the dependent chain, and wins outright in this AXPY build. The timings cover full-significand inputs; the ±1 controls establish result identity.

Defer per-vector run-time checks and residual-based repair. Neither has demonstrated an advantage over the exact two-operation path. A loop-invariant guard is worth considering only where the data bounds are already available and a measured fused path saves enough time to pay for it. The speed exception in ADR-0025 can serve code that accepts contraction differences. Feature-macro approval still depends on the development-corpus comparison in that ADR.

Intel and Xeon Phi are trademarks of Intel Corporation or its subsidiaries.
