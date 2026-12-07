# Review of the cost-model plan draft: Codex GPT-6.2 Astra

Read-only review, 2026-12-04, of docs/research/cost-model-plan-draft.md (codex exec, model gpt-6.2-astra, high effort). Verbatim output:

## 1. Architecture

**Build a standalone decision tool with knc-twin as its KNC backend. Start with an S19 report on existing measurements.** The draft’s main architectural weakness is that its “platform-neutral” description already contains target-dependent conclusions. An input determines the rows visited by a sparse multiply. Cache traffic, gather instructions, spills and elapsed cycles depend on how a particular build executes those visits. [Plan draft](C:/Users/user/Documents/gcc_knc/docs/research/cost-model-plan-draft.md:25)

Use three records: **workload** describes input, required outputs, precision, logical accesses and dependencies; **implementation** identifies the algorithm, compiler, flags, libraries, binary and mapping of regions to generated code; **execution** supplies machine, placement, residency and timing boundary. Give machine profiles a small common schema for units, scope, evidence and applicability, with backend-specific extensions. Preserve explicit unknowns. The existing KNC file already distinguishes idle latency, unknown loaded latency and empirical bandwidth at a particular thread density. [KNC machine file](C:/Users/user/Documents/gcc_knc/docs/research/knc-machine.yaml:309)

Compose exclusive phases by addition and concurrent work by its dependency schedule and shared-resource limits. Report unmodeled wall time. Within a region, `max(work / ceiling)` gives a conditional floor only when each numerator is mandatory work and each denominator is a defensible upper limit. Forecasts need an explicit overlap assumption. A what-if transformation should name its legality conditions and predict how code and traffic change. Compiling a candidate without timing it is a cheap way to check those predictions. [Model-first method](C:/Users/user/Documents/gcc_knc/docs/research/model-first-optimization-method.md:140)

## 2. What cross-platform accuracy requires

| Source of error | What to capture |
|---|---|
| Memory and placement | Derive cache-line traffic from reuse, stride, write allocation, prefetch, TLB behavior and concurrent misses. Condition rates on working set, active cores, SMT siblings, first-touch NUMA placement and local versus remote traffic. |
| Execution and code generation | Model KNC issue spacing and shared pipes, Haswell out-of-order ports, dependency windows and branch recovery, and GPU occupancy, divergence and coalescing. Inspect target code for masks, scalar tails, gather expansion, spills and library calls. |
| Semantics and input | Record FP contraction, reassociation, x87 precision, reduction order and output tolerance. Sample distributions of trip counts, sparse row lengths, branches and rejection iterations. Host profiles can supply logical counts after checking that both implementations take equivalent paths. |
| Runtime and offload | Charge library implementation, team startup, barriers, allocation, I/O and launch. For offload, compare the same host baseline against the full alternative schedule, including packing, directional copies, launch, synchronization, residency across calls and feasible overlap. Report the break-even size or reuse count. |

These distinctions change decisions. One clean host STREAM launch spent **8.75 s writing output**, versus 1.25–1.28 s in two others. Ten apparent small-input card wins against Kepler became unclear with a warm GPU context or symmetric staging. [Host measurements](C:/Users/user/Documents/gcc_knc/docs/research/card-vs-x64-host.md:229) · [GPU comparison](C:/Users/user/Documents/gcc_knc/docs/research/card-vs-same-era-gpu.md:5)

## 3. Reuse knc-twin as a backend

Its binary adapter, native comparisons, result classes and handling of unsupported instructions are expensive to reproduce. Its core timing and functional interpreter are deliberately KNC-specific. Call its versioned CLI and preserve the returned scale, assumptions, unsupported forms and calibration status through composition. A program containing one calibrated loop still needs independent validation at program scale. The twin already has `batch` and `rollup`; use those before creating another KNC ranking interface. [Twin README](C:/Users/user/Documents/knc-twin/README.md:9) · [Capability report](C:/Users/user/Documents/knc-twin/CAPABILITY_REPORT.md:146)

## 4. Validation

Keep the draft’s **10% loop median, 15% program median and 90% correct ordering** as provisional gates. Score by held-out program family, platform, input size and timing boundary. Require differences to exceed both 5% and measurement uncertainty. Publish tail error, signed bias, interval coverage and width, and the fraction of cases receiving a verdict. For pruning, report card time saved and slowdown of the best retained candidate versus the measured winner.

The twin’s 105 held-out rows achieved 3.1% median error and 39/39 reported rankings, yet missed its five-program breadth criterion. Later WRF/sixth-order cases had 3.9% median error at two contexts and 21–30% overprediction at one. Keep related builds, padding variants and sizes together when splitting families. Use STREAM/chase/issue probes for calibration, the 25-program census for development across six strata, and unseen families plus sealed population V for acceptance. Include sparse HPCG, NPB-EP recurrence, a stencil, a call-heavy interpreter and an output-dominated program. Freeze forecasts before revealing target times. [Twin validation](C:/Users/user/Documents/knc-twin/references/validation.md:17) · [Census and timing controls](C:/Users/user/Documents/gcc_knc/docs/research/card-vs-x64-host.md:25)

## 5. First deliverable within weeks

Produce an S19 CLI report for **HPCG, NPB-EP and STREAM**, using retained captures and hand-described regions. Show measured `T_host` for the named host build, frozen card `T_now`, a legal whole-card floor `T_LB`, and `T_AB` after capturing 80% of jointly recoverable class A/B savings. Identify demonstrated A items and prototype-bounded B items. Account for overlapping savings once. Break out per-thread execution, parallel coverage and efficiency, host rewrites, and setup/I/O. Mark missing evidence explicitly. [S19 decision rule](C:/Users/user/Documents/gcc_knc/docs/sprints/SPRINT-19.md:58)

The payoff is knowing which experiment could change a parity decision. `T_LB > T_host` can rule out parity under matched assumptions. A loose floor below host time leaves parity open. HPCG’s existing partial floor covers only **0.14%** of its measured serial card CG phase; measuring the ordered smoother is more informative than refining that SpMV floor. [Host/card phase comparison](C:/Users/user/Documents/gcc_knc/docs/research/card-vs-x64-host.md:229)

## 6. Prior work to reuse

- **Williams–Waterman–Patterson Roofline** supplies resource ceilings. **Hofmann et al.’s Kahan dot-product ECM paper** supplies a worked Haswell/KNC comparison with architecture-specific transfer overlap and saturation. **Kerncraft** implements layer-condition and ECM analysis for regular loops; review its AGPL-3.0 terms before redistribution. [Roofline](https://doi.org/10.1145/1498765.1498785) · [ECM paper](https://arxiv.org/abs/1604.01890) · [Kerncraft](https://github.com/RRZE-HPC/kerncraft)
- **llvm-mca** is a practical first Haswell backend for assembly throughput and resource pressure. It leaves cache-hit prediction to the caller. **OSACA** supplies loop-carried dependency analysis; **uiCA** supplies a detailed cache-hit basic-block cross-check. Both are AGPL-3.0. Integrate one backend first. [LLVM manual](https://llvm.org/docs/CommandGuide/llvm-mca.html) · [OSACA](https://github.com/RRZE-HPC/OSACA) · [uiCA](https://github.com/andreas-abel/uiCA)
- **LIKWID** supplies pinning, bandwidth probes and PMU counters on supported Linux hosts. Keep counter collection optional for the existing Windows/Cygwin baseline. [LIKWID](https://github.com/RRZE-HPC/likwid)

## 7. Top five risks and early tests

1. **False hardware-limit verdict.** Audit every `T_LB` term for mandatory work and peak capacity. Investigate any native run faster than its asserted floor.
2. **Unequal work across targets.** Replay a plain build and a rewritten host build separately under the same input, output check and timer boundary.
3. **Overfitting to related variants.** Blind one entire program family and one SMT density before adding parameters.
4. **Pruning the winner.** Replay fully timed batches with timings hidden. Retain close or unsupported candidates and audit a sample of proposed discards.
5. **Unpriced device or host work.** Time one real port end to end with cold and resident inputs. Compare observed crossover with the forecast.

## Revised plan

1. **S19 pilot.** Exit when three reports reconcile measured wall time, expose residuals and give a parity verdict or identify the missing measurement.
2. **KNC pruning and GCC costs.** Exit when blind replay retains the winner within timing noise, quantifies card time saved, and checks selected GCC costs through an explicit conversion to compiler cost units.
3. **Haswell and cross-platform placement.** Exit when frozen forecasts pass family-held-out gates on both machines and report accuracy and coverage for the actual A/B choice.
4. **Offload.** Exit when a verified port tests the predicted crossover on both sides under matched residency. Keep Kepler estimates labeled as scenarios until matched measurements exist.

## Disagreements with the draft

- Move the first decision ahead of universal schemas and extraction for 25 programs.
- Treat a 5% fit to calibration probes as a diagnostic. Gate release on unseen decisions.
- Start with GCC cost consistency checks. Generating heuristic weights requires a validated mapping from machine evidence to compiler decisions.
- Reproducing S16-91 demonstrates consistency with an earlier estimate. Its zero attempted CUDA ports leave GPU prediction accuracy untested. [Kepler comparison](C:/Users/user/Documents/gcc_knc/docs/research/card-vs-same-era-gpu.md:5)