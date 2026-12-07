# S16-105 · Scalar and narrow IMCI on Knights Corner

## Question and scope

Can an ordered scalar computation keep its intermediates in a ZMM register or pack independent results cheaply enough to beat the installed compiler? The comparisons use GCC-KNC 16.2.0-5, knc `975d3a900ea69f86d6c6487a86a7841215d642e4`, at `-O3 -march=knc -std=gnu11 -ffp-contract=off`. Two independent synthetic FP chains beat the measured non-unrolled x87 loop. An unrolled x87 baseline would likely move the crossover to about four lanes. Neither HPCG region met the 1.25× exact end-to-end gate under the ordinary contract.

S8-08/19 identified loop alignment as a confounder. S8-20 changed the winner with context density. S8-23's safe masked tail lost 1.9–2.7× on short cases. S16-02's independent x87 rows won 1.442× in a screen and 1.20× in an input build. S16-19's sibling result depended on worker persistence. S16-95 found a changed NPB-MG cell at an x87/packed chunk boundary despite a passing benchmark verification. These results motivate a scheduled scalar control, exact comparisons and separate sibling measurements.

## Experiments and assembly

- Synthetic add uses distinct starting values and one common increment. It returns 1, 2, 4, 8 or 16 complete outputs after 1 or 65 ordered steps. FP64 width 16 uses two physical vectors. The short case charges input, result and call overhead. Subtract the one-step per-call cost from the 65-step cost, then divide by 64 and the width, for a marginal resident update including loop control. Two physical packs expose independent instruction issue. The 16-output scalar case also exposes register pressure.
- `gcc` generates scalar x87. `scheduled` interleaves up to seven outputs with one increment on the x87 stack. `auto` enables ordinary GCC vectorization. At width four FP64 GCC emits four register adds, decrement and branch. At width 16 forced scalar FP64 spills, starting at `.scratch/scalar.s:.L86`. Ordinary GCC uses two packed chains there, and one full chain at FP32 width 16, with unpack, permutation and packstore on the input/output path. An IMCI gain against forced scalar alone can therefore overstate the opportunity.
- `mask` uses a register mask on each add and on the aligned store. `plain` broadcasts one input at width one and loads initialized padded blocks otherwise. All arms broadcast the increment once per call except x87. The direct IMCI arms require accessible aligned storage including unused lanes, and the plain arm can write padding. `pack_in`, `extract` and `compact` charge scalar copies into, out of, or both ways through aligned storage. Only the compact arm supports arbitrary compact storage at both boundaries. `join` updates disjoint halves in separate registers and merges before a final full-width add. See generated `.scratch/micro.s`. Masked arithmetic incurs an old-destination dependency. An aligned allocated block makes all memory touches valid independently of fault suppression (R13 §§III–V pp.1151–1154, reported, board status unspecified).
- Real ordered region uses both HPCG 3.1 SYMGS sweeps, including the diagonal correction, x87 divide, output store and zero-start reset. The single-rank 8³ stencil retains boundary rows, column order, row dependencies and ordinary right-hand sides. It is an extraction with fixed-stride local sparse storage. The GCC term has seven instructions at `.scratch/region.s:.L48`. The replicated arm uses an index load, two scalar broadcasts, multiply, subtract and three loop-control instructions. It stores a vector and reloads lane zero on re-entry to x87. The source-format x87 reference forces each product and subtraction through a volatile double temporary, so its timing includes those stores.
- A second extraction from HPCG 3.1 `ComputeSPMV_ref.cpp` packs four adjacent equal-length rows. It leaves shorter runs scalar and counts all row grouping, scalar indexed reads, packing, and result extraction. Each four-row interior term uses 20 scalar packing instructions, three vector instructions and four loop instructions. The scalar loop uses seven instructions per row term. Compare a bounded exact dyadic input and the vector produced by a zero-start ordinary SYMGS sweep. Each input has its own eligibility gate. Neither extraction includes distributed halo exchange.
- The integer control clamps 16 unsigned values. Ordinary GCC emits a vector load, unsigned min and max with memory constants, vector store and return. The scalar control uses two comparisons and conditional branches per item. This is an existing packed integer mechanism. It entails no scalar integer ABI migration.

## Numerical contract

For the synthetic timed inputs, every intermediate is a small multiple of 1/4 and exactly representable in both formats. Each width and trip count is compared to a closed-form oracle. Width-one probes inspect signed zero, the least subnormal, infinity, a quiet NaN and an excess-precision discriminator in all four rounding directions. They record x87 status and MXCSR. Three additions of 1 at 2^53 in binary64 distinguish per-operation rounding from a final store. No contraction or reassociation is used. No conversion of extended intermediates across calls is assumed. Pointer arguments isolate the prototype's calling boundary. A compiler would still have to price scalar arguments, returns and spills at mixed-domain calls under ADR-0003.

The ordinary exception-masked environment and gradual underflow bound the timing claims. Arithmetic on unused initialized lanes also needs an exception proof for their actual operands. Replicating the one active operand is one way to avoid new exception classes. Existing S7-07/S12-23 probes and R27 §2.4 p.39, §4.1 pp.55–56 (reported early ISA specification, production status unspecified) distinguish MXCSR state from x87 status and trap behavior. A matching numerical value alone cannot justify migration in code observing flags, trapping exceptions or using extended precision. S16-95 and ADR-0022 also rule out treating independent-row packing as permission to change any row's operation order.

## Model

One production 7120 core, one active context for these predictions. Every row of the table uses the complete generated callee. For the add cases one call returns W results after 65 updates each. The dot-product row is one group of four interior rows with 27 nonzeros each. Cache-hot add buffers occupy a few lines. The complete HPCG fixture occupies approximately 172 KiB of matrix/vector storage and does not all fit the model's asserted L1. No DRAM roof is assigned to these hot add chains.

| Callee | Dynamic instructions | Issue-spacing bound, core cycles | Trace bound printed by twin | Predicted cycles/call |
| --- | ---: | ---: | ---: | ---: |
| GCC x87 FP64 ×1 | 176 | 175 | 199 | 283 |
| Scheduled x87 FP64 ×4 | 403 | 539 | 539 | 810 |
| Replicated IMCI FP64 ×1 | 200 | 199 | 265 | 272 |
| Plain IMCI FP64 ×4 | 200 | 199 | 265 | 272 |
| Masked IMCI FP64 ×4 | 202 | 201 | 265 | 274 |
| Four packed SpMV interior rows | 748 | 747 | 747 | 2,297 |

knc-twin 0.4.0, profile `card-7120-measured`, reported functional checks and both model actions `ok`, with no unsupported instructions for these callees. Bound status is `conditional_bound`; prediction status is `unvalidated_scenario_estimate`. Use the spacing column as a conditional floor. The dependency-bound trace numbers include cold start. The dot-product L1 port term alone is 607 cycles. Predicted times assume hot instruction cache, asserted L1 accesses, predicted branches and model pairing. The assembly adapter omits code layout and prefix stalls. x87 moves have assumed latency, memory-operand x87 operations serialize the requesting context, and sign-extension pairing in the sparse loop is inferred. No such timings are hardware counter readings.

The machine file reports register x87 add dependency at 3.02 ticks, vector add latency around 4 cycles, independent vector add at 2.08 ticks per single-context operation and 2.07 per context at density two. Its specific dependent spill/reload costs 12.11 ticks at density one. These are S6-03 production measurements; R01 pp.19,23–24 and R02 pp.32–34,56 describe issue and pairing (reported architecture, stepping unspecified). Spill counts and store-forwarding exposure vary by arm. The twin predicts 1.04× for one output and 2.98× against scheduled x87 for four prepacked outputs. First-order expectations are a tie at width one within uncertainty, substantial resident gains from packing, and erosion when staging each operand. The sparse four-pack's predicted 574 cycles per interior row includes its packing. The SYMGS candidate adds a broadcast and domain bridge while preserving the serial recurrence; a real 1.25× exact gain there would contradict the working hypothesis.

S16-64 measured the two SYMGS sweeps at 483.157 / 711.065 seconds of HPCG-large. If the entire large sweep improved 1.25× including costs, the conditional application projection would be 1.157×, with an unlimited cap of 3.12×. An 8³ fixture does not establish that regional speedup on the large solve. The extracted SpMV share and synthetic whole-program shares are unknown.

## Reproduction and decision rule

From the ticket worktree, prepend the bundled Cygwin and cross bin directories to PATH, set KNC_RUN_STATE to ../_shared/S16-105/run-state and use the bundled Cygwin Python. Run the host check before the cross build because generated assembly uses the same scratch directory.

```sh
python3.12 tools/run.py --name s16-105-host --inputs research/s16-105 -- python3.12 research/s16-105/build.py host
python3.12 tools/run.py --name s16-105-build --inputs research/s16-105 -- python3.12 research/s16-105/build.py
python3.12 tools/run.py --name s16-105-lint --inputs research/s16-105 -- python3.12 tools/knc_lint ../_shared/S16-105/virtual
python3.12 tools/run.py --name s16-105-model --inputs research/s16-105 -- python3.12 research/s16-105/model.py
```

Host checks passed for all ten generated scalar cases at both trips, clamp outputs, and both 512-row extractions. Both host SpMV inputs agreed on all 512 rows. The final KNC ELF passed instruction lint. Host results use portable reference implementations.

The card emits one raw T record per trial and worker: replicate, worker, CPU, arm, element bytes, results per call, chain steps, calls and elapsed TSC ticks. Use ticks/(calls × results) for complete results. At two siblings the slower worker sets the elapsed-time estimate for their combined output; count two workers' useful work. Report medians and ranges across seven rotating forward/reverse trials and compare with the fastest eligible scalar or ordinary GCC arm. Convert ticks to estimated core cycles only with a defensible clock ratio; report TSC units directly if frequency varies. Rejection thresholds are 15% for a material timing difference, 1.25× for the real-region gate and a plausible 5% whole-program route.

## Native results

Both exclusive jobs exited zero on the production 7120, core 0, CPU 1 alone or CPUs 1 and 2 together. glibc 2.21, ECC off, Turbo off, sampled core clock 1.238094 GHz. Measured TSC frequencies were 1.235000 and 1.234973 GHz respectively. The sampled core/TSC ratios give estimated core cycles by multiplying ticks by 1.00250 or 1.00253. Frequency was sampled before timing. The board stayed on the same boot and neither runner recorded an overlapping job. Runner-accounted time was 0.03463 + 0.04740 = 0.08203 card-minutes; the lead charged about 2 of 30 minutes including occupancy.

**Raw observations.** From the main project root the unedited native stdout files are `.work/_shared/S16-105/one.out` and `.work/_shared/S16-105/two.out`. From the worktree run `python3.12 research/s16-105/results.py ../_shared/S16-105/{one,two}.out` in Bash for all median/min/max TSC ticks per correct result and paired marginal ticks per update. The saved summary is `../_shared/S16-105/run-state/logs/s16_105_results-20261130-234403.log`. It covers all seven replicates at each density for 172 eligible cases. No PMU was sampled. The instruction counts are executed model traces or counts from the loops identified above.

**Exactness.** Both runs passed 82 microbenchmark arms at both trip counts with zero failures. All four rounding-direction checks passed on signed zero, subnormals, infinity, quiet NaN and the excess-precision discriminator in its respective contract. In nearest mode the x87 discriminator returned 2^53 + 4, SW 0x220 and MXCSR 0x200000. Masked IMCI returned 2^53, SW 0 and MXCSR 0x200020. The default SYMGS output first differed at index 2, ending in hexadecimal 1413 versus 1412. IMCI matched all 512 explicitly source-rounded rows. Four-row SpMV matched all 512 dyadic outputs. Solver-input SpMV first differed at index 1, ending in bfa8 versus bfa9, so its four-row timing was suppressed. These witnesses disqualify default substitution even though the discrepancies are one ULP.

**One context**. Estimated core cycles per useful result, including input and output. Each cell gives one step / 65 steps.

| Type | Implementation | W=1 | W=2 | W=4 | W=8 | W=16 |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| FP32 | gcc | 34.3 / 302.7 | 21.2 / 216.5 | 13.6 / 175.4 | 13.3 / 270.7 | 14.6 / 423.9 |
| FP32 | auto | 34.4 / 302.7 | 21.2 / 216.5 | 13.6 / 175.4 | 13.3 / 270.7 | 2.8 / 18.9 |
| FP32 | scheduled | 26.3 / 288.6 | 16.3 / 211.4 | 11.1 / 172.9 | 9.6 / 171.3 | 8.3 / 161.7 |
| FP32 | mask | 28.3 / 286.6 | 14.1 / 143.3 | 7.1 / 71.6 | 3.5 / 35.8 | 1.8 / 17.9 |
| FP32 | plain | 26.3 / 284.5 | 13.1 / 142.3 | 6.6 / 71.1 | 3.3 / 35.6 | 1.6 / 17.8 |
| FP32 | pack_in | 49.3 / 306.6 | 24.7 / 153.3 | 12.6 / 76.9 | 6.5 / 38.7 | 3.8 / 19.8 |
| FP32 | extract | 44.3 / 300.6 | 22.2 / 150.3 | 11.3 / 75.4 | 6.2 / 38.2 | 3.6 / 19.6 |
| FP32 | compact | 53.3 / 309.6 | 26.7 / 154.8 | 14.1 / 78.2 | 8.1 / 40.1 | 5.0 / 21.0 |
| FP32 | join | — | — | — | — | 1.9 / 26.5 |
| FP64 | gcc | 34.3 / 302.7 | 21.2 / 216.5 | 13.6 / 175.4 | 12.8 / 238.1 | 13.6 / 358.8 |
| FP64 | auto | 34.4 / 302.7 | 21.2 / 216.5 | 13.6 / 175.4 | 5.7 / 37.9 | 3.7 / 20.0 |
| FP64 | scheduled | 26.3 / 288.6 | 16.1 / 211.5 | 11.1 / 172.9 | 9.5 / 171.3 | 8.3 / 161.6 |
| FP64 | mask | 28.3 / 286.5 | 14.1 / 143.3 | 7.1 / 71.6 | 3.5 / 35.8 | 1.9 / 26.3 |
| FP64 | plain | 26.3 / 284.7 | 13.1 / 142.3 | 6.6 / 71.1 | 3.3 / 35.6 | 1.8 / 26.2 |
| FP64 | pack_in | 49.3 / 306.6 | 25.2 / 153.8 | 13.1 / 77.4 | 7.5 / 39.7 | 4.8 / 29.3 |
| FP64 | extract | 44.3 / 300.6 | 22.7 / 150.8 | 12.3 / 76.4 | 7.2 / 39.2 | 4.7 / 28.9 |
| FP64 | compact | 53.4 / 309.6 | 28.2 / 156.3 | 16.1 / 80.2 | 10.1 / 42.1 | 7.1 / 31.4 |
| FP64 | join | — | — | — | 3.8 / 53.0 | — |

**Two siblings, aggregate**. Estimated core cycles per useful result, including input and output. Each cell gives one step / 65 steps.

| Type | Implementation | W=1 | W=2 | W=4 | W=8 | W=16 |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| FP32 | gcc | 21.3 / 161.9 | 13.5 / 113.7 | 8.5 / 90.5 | 8.7 / 162.2 | 10.3 / 286.1 |
| FP32 | auto | 21.4 / 162.2 | 13.5 / 113.6 | 8.5 / 90.6 | 8.7 / 162.2 | 2.0 / 10.9 |
| FP32 | scheduled | 17.4 / 154.6 | 10.6 / 110.9 | 7.3 / 89.4 | 6.1 / 87.7 | 5.3 / 82.4 |
| FP32 | mask | 18.9 / 154.7 | 9.9 / 76.8 | 4.9 / 38.6 | 2.4 / 19.3 | 1.2 / 9.7 |
| FP32 | plain | 17.4 / 153.7 | 9.3 / 76.6 | 4.4 / 38.3 | 2.2 / 19.1 | 1.1 / 9.6 |
| FP32 | pack_in | 33.0 / 169.6 | 16.5 / 84.6 | 8.4 / 42.5 | 4.6 / 21.5 | 2.6 / 11.0 |
| FP32 | extract | 30.7 / 165.7 | 15.4 / 82.9 | 7.9 / 41.9 | 4.2 / 21.2 | 2.4 / 10.9 |
| FP32 | compact | 38.4 / 174.4 | 19.6 / 86.9 | 10.1 / 44.3 | 5.7 / 22.7 | 3.4 / 11.8 |
| FP32 | join | — | — | — | — | 1.4 / 14.2 |
| FP64 | gcc | 21.4 / 162.0 | 13.5 / 113.8 | 8.6 / 90.7 | 8.4 / 161.2 | 9.9 / 265.3 |
| FP64 | auto | 21.4 / 161.8 | 13.5 / 114.2 | 8.6 / 90.7 | 4.0 / 22.2 | 2.5 / 10.9 |
| FP64 | scheduled | 17.2 / 154.6 | 10.5 / 110.8 | 7.2 / 89.3 | 6.1 / 87.7 | 5.3 / 82.4 |
| FP64 | mask | 19.7 / 154.2 | 9.8 / 77.3 | 4.9 / 38.6 | 2.4 / 19.4 | 1.3 / 13.7 |
| FP64 | plain | 18.1 / 153.9 | 8.7 / 76.6 | 4.6 / 38.4 | 2.2 / 19.1 | 1.1 / 13.6 |
| FP64 | pack_in | 33.0 / 169.7 | 17.1 / 84.8 | 8.9 / 42.9 | 5.2 / 22.0 | 3.0 / 15.6 |
| FP64 | extract | 30.5 / 166.3 | 16.0 / 83.9 | 8.8 / 42.4 | 4.9 / 21.7 | 2.8 / 15.3 |
| FP64 | compact | 39.6 / 174.7 | 20.2 / 88.5 | 11.4 / 45.4 | 6.5 / 23.6 | 4.3 / 16.8 |
| FP64 | join | — | — | — | 2.8 / 28.4 | — |

**Crossover and overhead.** Against the fastest measured GCC-style x87 loop (scheduled, with a decrement and branch every iteration and no unrolling), two FP64 outputs at 65 steps gave 1.49× prepacked or 1.35× with both compact boundaries at one context. At two siblings the corresponding throughput gains were 1.45× and 1.25×. FP32 also crossed at two outputs against this baseline. With unrolled x87, about four lanes would likely be needed for a gain. That crossover is an inference. At one output the replicated FP64 median was only 1.014× scheduled x87, with a 283.8–365.0 tick range versus 287.8–289.2. At four prepacked FP64 outputs the gain was 2.43× (70.95–71.29 versus 172.44–172.47 ticks/result); even with compact boundaries it was 2.16×. For a single add on four FP64 values, input staging alone added 6.5 ticks/result, extraction alone 5.8, and both 9.5 versus 6.5 ticks/result direct. The compact expression lost to scheduled x87 at 11.0. There is no layout-independent minimum width.

**Resident cost and pressure.** The one-context FP64 marginal costs were 4.03 ticks/update for one replicated chain and 1.006 per useful update with four occupied lanes, versus 4.09 and 2.52 for scheduled x87 including loop control. Masking the four-lane recurrence also cost 1.006. It added about two ticks per complete call, with no discernible extra marginal dependency cost on this same-destination chain. Maintaining disjoint halves for 64 steps then joining cost 52.9 versus 35.5 ticks per FP64 output at full width. The one-step join bypasses the merge and measures setup only. At 16 FP64 outputs the spill-heavy forced scalar path took 357.9 ticks/result versus 161.2 for blocked scheduled x87; that difference includes loop and scheduling changes. Ordinary GCC already won at 19.9 against hand packing at 26.1. Two interleaved physical ZMM chains in the latter sustained 0.381 ticks per useful update (3.04 ticks/vector add including control). These add kernels perform no numeric type conversion. Compact boundary and sparse packing measurements price the applicable data moves; isolated spill/reload and conversion latencies are not inferable from their timings.

For the generated assembly, let W be useful lanes, R steps, P physical packs, G groups of up to seven x87 outputs and Q eight-byte copy units rounded up. Counting callee instructions including return, plain costs R(P+2)+2P+2 and mask adds two. Relative to plain, pack_in adds 9+2Q instructions, extract adds 7+2Q and compact adds 10+4Q. Scheduled x87 costs R(W+2G)+2W+3G+1. The full-width join costs 11 instructions at R=1 and 12+4(R−1) otherwise. These counts exclude the harness and the twin adapter's terminal record. Dynamic PMU counts for the compiler-generated and application binaries remain unmeasured.

**Real regions and integer control.** Medians and full seven-trial ranges below are TSC ticks/output. Two-sibling figures count both workers' outputs and describe throughput. For SYMGS an output is one row update in the forward/backward sweep pair.

| Region and implementation | One context | Two siblings |
| --- | ---: | ---: |
| symgs_default | 473.69 (472.75–478.24) | 313.84 (312.62–321.85) |
| symgs_resident | 535.53 (533.77–536.37) | 366.16 (365.53–366.74) |
| symgs_source | 787.15 (785.16–791.54) | 490.30 (489.73–509.46) |
| spmv_dyadic_serial | 436.00 (435.14–456.31) | 273.71 (273.47–274.87) |
| spmv_dyadic_four | 431.49 (431.46–435.84) | 284.01 (282.98–284.29) |
| spmv_solver_serial | 436.18 (435.24–437.86) | 274.02 (273.65–275.18) |
| clamp_scalar | 7.40 (7.38–7.41) | 3.88 (3.87–3.89) |
| clamp_pack | 1.45 (1.44–9.53) | 1.15 (0.97–1.16) |

Against a store-forced (volatile) x87 reference, resident IMCI ran 1.47× faster on SYMGS at one context and 1.34× faster at two. An x87 reference that sets 53-bit precision control once could avoid the forced stores. If it ran near the default’s 474 ticks/output, the resident arm at 535 ticks/output would achieve about 0.89× on one context. This is an inference; that reference was not timed. The default and resident outputs differ, so the data supply no regional gain for the hypothetical large-solve projection. In exact dyadic SpMV, 64 four-row groups covered 256 of 512 rows. The one-context median ratio of 1.010× was within trial noise (the ranges overlap). At two siblings the 0.964× ratio was a slowdown with disjoint ranges. Half the rows fell back, and each packed inner iteration still paid for scalar indexing and staging. The integer clamp gained 5.11× and 3.36× on median using ordinary GCC vectorization. One single-worker packed trial reached 9.53 ticks/output, exceeding the scalar range.

### Model reconciliation

The complete-call comparison includes harness loop and indirect-call overhead in the measurement. The model covers the callee. Ratios below divide each modeled cycle term by estimated measured core cycles per call for FP64, one context, 65 steps. The spacing term is the conservative conditional floor used here; the dependence term includes cold start.

| Callee | Measured cycles | Spacing / measured | Core issue / measured | L1 port / measured | Dependency / measured | Prediction / measured |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| GCC ×1 | 302.7 | .58 | .29 | .010 | .66 | .935 |
| Scheduled ×4 | 691.5 | .78 | .39 | .013 | .29 | 1.171 |
| Replicated ×1 | 284.7 | .70 | .35 | .011 | .93 | .956 |
| Plain ×4 | 284.5 | .70 | .35 | .011 | .93 | .956 |
| Masked ×4 | 286.5 | .70 | .35 | .010 | .92 | .956 |

The four-output speedup fell from the predicted 2.98× to 2.43× principally because the model overpredicted the scheduled x87 measurement by 17%. Its hot loop issues four independent adds plus decrement/branch. The generated instruction order and model's x87 issue restrictions are known; these measurements do not isolate the source of that residual. The direct IMCI recurrence already uses roughly four ticks per vector update. Further headroom comes chiefly from filling lanes or reusing a constructed pack. The dot-product model covers only four equal-length interior rows, while the native timer includes grouping, boundary rows and fallback. Their ratio would mix scopes. Both the modeled 607 L1-port cycles per group and the observed whole-region tie point toward reducing staging traffic before pursuing that layout.

### Compiler implications and placement

Retain x87 for default scalar FP, observable excess precision or exception state, and ordered reductions without independent outputs. A source-format scalar mode would need explicit numerical semantics and mixed-domain ABI costing. The best narrow opportunity here was a long recurrence across two or four already independent, naturally grouped outputs. Existing SLP and full physical vector modes can represent that pattern. The smallest plausible production experiment would admit partially occupied groups in SLP profitability and lowering only when legality, safe memory extent and boundary costs are established. It needs no virtual SSE register file, runtime change or public ABI. Engineering estimate, unvalidated: several engineer-weeks for one bounded pattern including FP legality, code generation and native regression review. A general scalar execution mode would also require register allocation and cross-call integration; the evidence does not justify estimating it as a release feature.

**A1 · Scalar migration — NO-GO for production.** The real ordered sweep changed a default result and ran slower than ordinary GCC. Retain x87 for this path.

**A2 · Narrow packing — CONDITIONAL GO, research backlog only.** Four independent FP64 chains demonstrated a 2.43× synthetic gain against scheduled x87. ADR-0003 already permits source precision for eligible vectorized code. The open question is whether real regions reuse packs long enough to cover their construction and extraction costs. The HPCG cases leave broader application coverage untested. Production consideration requires a real region with at least 1.25× including both boundaries and a measured share supporting 5% overall, or demonstrated breadth.

