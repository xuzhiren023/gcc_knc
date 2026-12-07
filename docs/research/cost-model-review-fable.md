# Review of the cost-model plan draft: Claude Fable

A read-only review of `docs/research/cost-model-plan-draft.md`, written 2026-12-04 by a Claude Fable subagent. Nothing was edited or run. The text below is the subagent's report, condensed by the lead; the substance and the numbers are unchanged.

**Verdict.** The layering is right, but a single "platform-neutral" workload description will not work as drafted, and the acceptance bar and phase order need to change. Start with a Tier-0 evaluator that retrodicts S14-09.

## 1. Architecture

Keep the machine schema, the tiered engine and the result classes. Change three things:

1. **Split the workload description.**
   - W-source (neutral): regions, trip counts, block execution counts, access patterns and footprint, dependence and parallel structure, call and I/O events.
   - W-lowered (per platform, compiler and flags): instruction mix, the width actually vectorized, bytes per level, runtime calls.
   - T_now uses the real W-lowered. T_LB, T_AB and the what-ifs apply a lowering model to W-source. KNC code is x87/IMCI from GCC-KNC; the host is AVX2 from GCC 14.4.0 on Cygwin.
2. **Separate bound from prediction.** Σ max(compute, memory, latency) is a bound. In-order KNC prediction is an ECM-style sum per thread, and out-of-order cores overlap. The overlap rule is a property of the machine description, and the tool reports both numbers.
3. **Add an operating-state block to the machine schema:** turbo and frequency licence, page backing, placement, thread density, ECC, OS and runtime. knc-machine.yaml already mixes Turbo-on rows (1.330 ticks/ns) with 1.238 GHz rows.

What-ifs become explicit deltas on W-lowered, each with a declared legality precondition. GCC cost tables are checked against the machine description, never generated from it.

## 2. Missing for cross-platform accuracy

- **Runtime libraries and the FP path.** Large NPB-EP takes 0.645 s on x64 against 101.4 s on the card, about 157x, far beyond any issue-rate or bandwidth ratio. Each platform needs a per-call cost table for libm, libgomp, malloc and memcpy.
- **Process and I/O floor.** Small host runs sit at a 76-92 ms launch floor with 15.6 ms timer steps. Model startup and output explicitly, and validate on in-process region timers.
- **Memory.**
  - Loaded latency is null in knc-machine.yaml.
  - Prefetcher coverage differs per access pattern: KNC has no L1 prefetcher, and Haswell has four.
  - TLB reach and page size, RFO against non-temporal stores, and conflict misses (the twin's open S12-30 miss) are missing.
- **SMT.** KNC needs two or more contexts to fill its issue slots; Haswell hyper-threading gains little. Use a per-resource sharing table.
- **NUMA.** Z840 placement is unmeasured. Pin to one socket and record it.
- **Parallel runtime.** The host needs the same fork/join suite as KNC, plus load imbalance, false sharing and growth of the serial fraction.
- **Data-dependent behaviour.** Tag such regions "dynamic counts required, estimate only".
- **FP semantics.** Carry a contract field per comparison: x87 extended, FMA contraction, reduction order. Comparisons with different contracts are labelled, not ranked.
- **Offload.** Count transfer, launch and staging-boundary symmetry.

## 3. Extend knc-twin or build new

Build a new project and use knc-twin as its KNC Tier-1/2 backend.
- The twin is a K1OM interpreter with a frozen profile hash and validated shapes of its own.
- It is stdlib-only and ships as a skill to PhiChat and PhiWeather.
- The new tool calls AGPL analyzers and must keep them in a separate process.
- Reuse the twin's result classes, provenance fields, `rollup` and the `validate_heldout` pattern.

## 4. Validation

- A 15% median on whole programs is not credible yet. The twin misses multi-context rows by 17-48%.
- The ranking criterion is too easy across platforms: "host wins" is right in 24 of 25 large cases, so a constant guess meets 90%.
- Replace them with:
  - **null models to beat:** always-host; a serial-time-ratio scaler; for autotune, the last program's top-k;
  - **decision metrics:** the right platform winner on pairs within 3x of each other, log-ratio error, error-bar coverage (80% intervals contain 80% of measurements), and pruning recall on held-out programs;
  - **pre-registration** of predictions before measurement;
  - **calibration hygiene:** parameters from microbenchmarks only, leave-one-program-out per stratum, capped free parameters, population V opened once.

## 5. First deliverable (2-3 weeks)

- A Tier-0 evaluator in the class of the method note's `bound.py`, plus a Haswell machine file, run over existing captures only.
- Output 1: the S19 table (T_host, T_now, T_LB, dominant term, class) for population B.
- Output 2: a pre-registered retrodiction of the four large card wins: Q6, spectral-norm, PB-heat-3d and STREAM.

## 6. Reuse

| Tool or method | Supplies | Concern |
| --- | --- | --- |
| ECM (Stengel 2015; Hofmann 2016, KNC extension) | Composition rules for both core types | None; papers |
| Kerncraft and pycachesim | Layer conditions; precedent for a YAML machine file | AGPL-3.0; run in a separate process |
| OSACA, uiCA | Haswell in-core throughput | AGPL-3.0; the uops.info data licence is unchecked |
| llvm-mca | Haswell throughput | Apache-2.0 with LLVM exception; easiest licence |
| gcov / `-fprofile-arcs` | Block counts on both targets | Confirm it works in GCC-KNC |
| DynamoRIO drcachesim | Reuse distance on the host | BSD; Cygwin builds unverified |
| StatStack; MICA; XAPP; Aspen; Extra-P | Methods and precedents | Papers or availability unverified |
| LIKWID, Intel MLC | Calibration microbenchmarks and PMU | Linux-only or proprietary; the host is Windows/Cygwin |

## 7. Top risks

1. **A neutral description is not neutral.** A one-week, three-program two-layer spike retires this.
2. **Parallel and multi-context error dominates.** Validate the team-size model alone first.
3. **Host measurement quality:** no PMU on Cygwin, 15.6 ms timers, NUMA unmeasured. Whether to boot the host into Linux is the owner's decision.
4. **Overfitting on 25 programs.** Freeze the held-out split and the null models first.
5. **The GPU tier is circular:** estimates validated against estimates. Label it bound-only.

## Revised plan (Fable)

| Phase | Content | Exit |
| --- | --- | --- |
| R0 | Spike, and freeze the held-out split, null models and metrics | T_now within 25% on the three spike programs |
| R1 | Tier-0 evaluator and Haswell v0 | S19 gap table for population B; the retrodiction beats both null models |
| R2 | Parallel and runtime-library terms | Region-level parallel-efficiency error at most 20%; the NPB-EP gap explained by named terms |
| R3 | Tier 1 for hot loops | Hot-loop median at most 10% per platform, held out |
| R4 | What-if and S16-94 pruning | At least 50% of candidates skipped with no lost winner on held-out programs |
| R5 | Freeze schema v1 | A second, untuned platform meets the R1 and R3 bars without parameter changes |
| R6 | Offload and GPU | Gated on real measurements |
