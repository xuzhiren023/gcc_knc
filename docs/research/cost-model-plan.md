# Generalized cost estimation: reviewed plan

Lead, 2026-12-04. The owner asked for "a generalized cost estimate tool... not only benefit gcc-knc but also can be use on analyze any program from one platform to another", with the plan reviewed by a Codex GPT-6.2 Astra agent and a Claude Fable subagent.
- Draft: `cost-model-plan-draft.md`.
- Reviews: `cost-model-review-codex.md` and `cost-model-review-fable.md`. Both were independent and read-only.

This plan replaces the draft.

## Decision in one paragraph

Build a standalone decision tool for cross-platform cost estimation, with knc-twin as its KNC engine. Start from a decision, not from schemas. The first deliverable is the S19 gap report, built from captures we already have and with predictions frozen before checking. The report tells S19 which program gaps are hardware-bound and which a compiler can close. Schemas, the what-if layer and autotune pruning grow from that working core and are frozen only after a second platform passes without retuning.

## What both reviewers changed, and why

| Draft | Change (both reviewers unless noted) | Reason |
| --- | --- | --- |
| One platform-neutral workload description | Split it. The neutral layer holds regions, trip and block counts, access patterns, footprint, dependence and parallel structure, call and I/O events, and the required precision. The per-build layer holds the compiler, flags, libraries, instruction mix, actual vector width, bytes per level and runtime calls. The execution context holds the machine, placement, residency and timing boundary. | Instruction counts are a property of a build, not of the program. KNC code is x87/IMCI from GCC-KNC; the host is AVX2 from GCC 14.4 on Cygwin. |
| Σ max(compute, memory, latency) as the prediction | Report two numbers: a conditional floor (max, valid only for mandatory work over defensible ceilings) and a forecast with an explicit overlap rule. The overlap rule is a machine property: an in-order core sums per thread, ECM-style, and an out-of-order core overlaps. | Without the split, bounds and forecasts get confused, and a loose floor produces false "hardware-limited" verdicts. |
| Extend knc-twin or not (open) | Standalone tool. It calls knc-twin's versioned CLI, including `batch` and `rollup`, and keeps the twin's classes, provenance, assumptions and unsupported forms. | The twin is a KNC-specific interpreter with a frozen profile and its own validated shapes, and it ships stdlib-only as a skill. AGPL analyzers must stay in a separate process. |
| GCC cost tables generated from the machine file | Check them against it only, with an explicit conversion to compiler cost units. | Compiler weights are tuned heuristics, and generating them needs a validated mapping. |
| P5: GPU reproduces S16-91 | Bound and scenario only, until a real port is timed. | Validating an estimate against an estimate is circular. |
| Machine schema | Add an operating-state block: frequency and turbo, page backing, placement and NUMA, thread density, OS and runtime. Also per-call costs for runtime libraries (libm, libgomp, malloc, memcpy, I/O), a process-start floor, prefetcher coverage per pattern, TLB reach, and a sharing table per resource for SMT. | These are the first-order errors. Large NPB-EP is about 157x slower on the card, far beyond any issue or bandwidth ratio. One host STREAM run spent 8.75 s writing output. Host launch has a floor of about 80 ms. |
| FP semantics implicit | Give each comparison a contract field: x87 extended, FMA contraction, reduction order, output tolerance. Comparisons under different contracts are labelled, not ranked. | Exactness is a project rule, and x87 class E exists. |

## Validation, reconciling the two reviewers

Codex keeps the draft's absolute bars as provisional gates. Fable says a constant guess already meets the 90% ranking bar across platforms, because the host wins 24 of 25 large cases. The plan uses both:

- **Beat the null models first.** A model passes a decision only if it beats every null model on held-out data:
  - always pick the host;
  - scale by the serial-time ratio;
  - for autotune, keep the last program's top-k.
- **Provisional accuracy bars, per platform and scored by held-out program family:**
  - hot loops: median error at most 10%;
  - whole programs: at most 15%, provisional;
  - ranking: right in at least 90% of pairs that differ by more than 5% and by more than measurement uncertainty;
  - also published: tail error, signed bias, interval coverage (80% intervals must contain about 80% of measurements) and the fraction of cases that received a verdict.
- **Decision metrics:**
  - the right platform winner on pairs within 3x of each other;
  - log-ratio error on T_A/T_B;
  - for pruning: card time saved, and the slowdown of the best kept candidate against the measured winner, from a blind replay.
- **Hygiene:**
  - machine parameters come from microbenchmarks only, never from program times;
  - forecasts are committed before the measurement is revealed;
  - related builds, padding variants and sizes stay in one family when splitting;
  - free parameters are capped;
  - the 25-program census is the development set, unseen families plus the sealed population V are acceptance, and V is opened once;
  - the set includes sparse HPCG, the NPB-EP recurrence, a stencil, a call-heavy interpreter and an output-dominated program.

## Phases

| Phase | Content | Exit |
| --- | --- | --- |
| **X0, now (S17B, about 1-2 weeks)** | **S19 pilot, a host-only Tier-0 evaluator.** It consists of three parts:<br>• a bound-and-forecast engine (`bound.py` class) in the new tool;<br>• a Haswell machine file v0 (documented values plus stream, latency-chase and fork/join probes on one pinned socket);<br>• hand-described regions from existing captures. | (a) Gap reports for HPCG, NPB-EP and STREAM that reconcile measured wall time, show T_host, T_now, T_LB and T_AB with residuals, and give a parity verdict or name the missing measurement. (b) The held-out split, null models and metrics frozen. (c) A pre-registered retrodiction of S14-09's large inputs (including the card wins Q6, spectral-norm, PB-heat-3d and STREAM) that beats both null models. |
| X1 | Two-layer workload spike plus runtime-library and parallel terms. Neutral counts come from gcov/`-fprofile-arcs` on both targets, and lowered counts from each binary. Per-call library costs on both platforms. Team-size model on both platforms. | T_now reproduced within 25% on three programs from strata H, N and B. Region-level parallel-efficiency error at most 20% on held-out S16-69/S16-145 captures. The NPB-EP gap explained by named terms. |
| X2 | S19 gap table for all of population B and the census large inputs, feeding S16-92 and the S19 checkpoint 1 decision rule | Every program gets T_LB/T_AB with classes, and every "hardware-limited" floor is audited for mandatory work. |
| X3 | Tier 1 for hot loops only: llvm-mca on Haswell (Apache-2.0, first choice), knc-twin on KNC. OSACA/uiCA (AGPL) only as optional separate-process cross-checks. | Hot-loop median at most 10% per platform on held-out families. |
| X4 | What-if layer: deltas on the per-build description, each with a declared legality precondition. Compiling a candidate without timing it checks the predicted code and traffic. Integrates with S16-94 (S19 US5). | A blind replay of timed autotune batches keeps the winner within noise and skips at least 50% of candidates, beating the top-k null. |
| X5 | Freeze schema v1 and prove a second platform, one machine the project did not tune on | The X0 and X3 bars are met without changing parameters. |
| X6 | Offload and GPU, gated on one real port timed end to end with cold and resident inputs | The predicted crossover is tested on both sides. Until then, results are labelled scenario only. |

## Risks and how each is retired early

1. **A false hardware-limit verdict.** Audit every T_LB term. Any run faster than its floor is investigated (X0).
2. **Unequal work across targets.** Replay plain and rewritten host builds separately under one input, output check and timer boundary (X0/X1).
3. **Error in the parallel and multi-context model.** Validate the team-size model alone before Tier 1 (X1).
4. **Host measurement quality.** Cygwin has no PMU, 15.6 ms timer steps and unmeasured NUMA. Use in-process region timers and large inputs, and pin to one socket (X0). A Linux boot for the PMU is the owner's call.
5. **Overfitting and pruning the winner.** Freeze the split and null models in X0. Blind-replay the pruning in X4.

## Owner decisions needed

1. **Where the tool lives.** Recommendation: a new standalone project folder beside `knc-twin`, for example `C:\Users\user\Documents\perf-xplat`, with its own repository, AGENTS.md and board. gcc_knc tickets consume it. The alternative is `tools/xcost/` inside gcc_knc until X5.
2. **Downloads.** llvm-mca (LLVM, Apache-2.0) for X3, and optionally OSACA and uiCA (AGPL, separate process). Needed from X3; X0-X2 need none.
3. **Linux boot of the Z840** for PMU counters and LIKWID. Optional; without it the host stays on wall-clock region timers.

## Owner decisions (2026-12-04)

- **Location:** the eventual home is a new project, `C:/Users/user/Documents/perf-xplat`, which is set up with its own repository and kit. Owner, later the same day: "for now I want the effort focus on cost analyze tooling in gcc-knc". So X0 onward runs as gcc_knc tickets, led by the gcc_knc lead. The code lives in `tools/xcost/`, self-contained, so that it can move to perf-xplat later. perf-xplat is parked and its lead session is not started.
- **Downloads:** llvm-mca only, from X3 on. No AGPL analyzers.
- **Card:** only through gcc_knc's lead queue, as batched requests. X0-X2 are host-only.

- **KNC-only (owner, 2026-12-04, later):** "Yes, switch to the KNC-only plan". xcost models the card only. T_host is a measured input. Validation uses the 45-program six-strata corpus with S16-149 region seconds; see ADR-0026 amendment 1. Cross-platform phases (Haswell, GPU, offload) belong to perf-xplat if it resumes.
