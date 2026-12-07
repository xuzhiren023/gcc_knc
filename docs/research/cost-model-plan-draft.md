# Generalized cost estimation: plan draft for review

Lead draft, 2026-12-04, at the owner's request: "have a generalized cost estimate tool... so it would not only benefit gcc-knc but also can be use on analyze any program from one platform to another". It goes to an independent review by a Codex GPT-6.2 Astra agent and a Claude Fable subagent before any ticket is written.

## Goal

One tool that, for a given program and input class, estimates run time and its breakdown on several platforms, and the effect of transformations, without running every variant. It serves:
- GCC-KNC: cost-model parameters, the S19 gap decomposition (T_host, T_now, T_LB, T_AB), and pruning for autotune (S16-94);
- cross-platform questions: will this program win on KNC against an 8-core x64 host, or against a same-era GPU? What would offloading region R cost (the owner's next-project idea)?
- any other program and platform, through a platform-neutral program description and pluggable machine descriptions.

It is a decision tool. It reports bounds, estimates with error bars, and rankings. Measurement decides.

## What exists

| Asset | What it does | Limits |
| --- | --- | --- |
| `docs/research/knc-machine.yaml` (825 lines) | KNC 7120 parameters with sources | KNC only. Not a general schema. GCC's KNC cost tables are maintained separately. |
| `../knc-twin` (engine 0.4) | Functional and timing twin of one KNC core. Analytic card scenarios, bounds, adapters from binary and GCC .s, held-out validation with a decision bar (median error <= 10%, right winner in >= 90% of pairs more than 5% apart, >= 50 compiled loops) | One platform. Per-kernel input. No whole-program composition, no x64 or GPU model. |
| `model-first` skill and method note | Roofline/ECM-style bounds from the machine file; choose by the dominant term | Manual, per region. No tool. |
| S16-64/S16-149 collectors | Per-region seconds from SIGPROF and the ledger join | KNC only. No operation counts. |
| S14-09, S16-91 | Measured x64 host times (8c/16t Haswell) and the Kepler estimate | Point measurements, no model |
| `knc-autotune` | Greedy per-program search on the card | No model; every candidate needs a card run |

## Architecture

1. **Workload description, platform neutral.** Per region (loop nest or function) and input class:
   - operation counts by class: FP add/mul/FMA/div/sqrt/transcendental, integer, branches, loads, stores, gathers and scatters;
   - bytes moved per memory level, from reuse distance or working set;
   - critical dependency path;
   - parallel structure: independent iterations, reductions, scans;
   - vectorizability, call structure, and sequential fraction.

   Sources, cheapest first:
   - static: GCC GIMPLE and opt-info for the same GCC version on each target; objdump for the binary;
   - dynamic counts: instrumented host runs, our SIGPROF samplers, PMU where available;
   - time shares: the attribution census.

2. **Machine description, one schema for every platform**, with provenance per value (measured, documented, inferred):
   - cores, SMT contexts and issue model (in-order dual-issue, or out-of-order with ports);
   - vector widths, latency and throughput tables;
   - caches: size, latency, per-core and shared bandwidth; memory bandwidth and latency; NUMA;
   - interconnect, such as PCIe for offload;
   - runtime costs: fork/join and team creation;
   - FP semantics notes, for example x87.

   First instances:
   - KNC 7120, from knc-machine.yaml and the knc-twin profile;
   - Haswell E5-2690 v3 at 8c/16t, the S14-09 host, calibrated on the Z840;
   - Kepler K40/K20X, documented values only (S16-91), roofline tier only.

   One calibration microbenchmark suite runs on every platform: stream, latency chase, issue rates, gather/scatter, fork/join and transfer.

3. **Engine with tiered fidelity**, each result labeled with its class:
   - Tier 0: roofline/ECM bounds per region, Amdahl for parallel fractions, transfer cost for offload.
   - Tier 1: loop throughput. On x64, reuse existing open analyzers (uiCA, OSACA, llvm-mca), downloaded only with the owner's approval. On KNC, use knc-twin's in-order model.
   - Tier 2: cycle simulation (knc-twin) for KNC hot loops only.

   Composition: program time = Σ over regions of max(compute, memory, latency terms) + serial and runtime overheads + I/O and startup. Parallel efficiency comes from a team-size model, calibrated from the S16-69/S16-145 captures.

4. **What-if transformations.** Apply vectorize at width w, parallelize with team t, prefetch, privatize or offload by editing the workload description, not by recompiling. This is what makes autotune pruning and cross-platform comparison cheap.

5. **Validation discipline**, as in knc-twin:
   - every number carries a class (bound, estimate, calibrated forecast) and error bars;
   - acceptance per platform: median error <= 15% on whole programs and <= 10% on hot loops, ranking right in >= 90% of pairs more than 5% apart;
   - calibrate on the development corpus only, and check held-out units and population V once;
   - report per stratum (the six strata).

6. **Interfaces.**
   - CLI and JSON schemas.
   - The machine description becomes the single source of truth: GCC-KNC's cost tables are generated from it or checked against it.
   - Autotune (S16-94) calls the what-if layer for pruning, S19 calls it for T_LB and T_AB, and the offload study calls it for transfer against compute.

## Phases

| Phase | Content | Exit |
| --- | --- | --- |
| P0 | Schemas: machine description v1 (generalizing knc-machine.yaml), workload description v1, result v1 with classes. Decide the repository (see Questions). | Reviewed schemas; KNC and Haswell instances load |
| P1 | Workload extraction: GCC dumps plus binary for KNC and x86-64 from the same source; dynamic counts on the host | 25 census programs described; counts checked against measured instruction counts |
| P2 | Haswell calibration suite on the Z840; KNC from the existing rows | Microbenchmarks within 5% of the model on both |
| P3 | Tier 0/1 engine and composition; validation on KNC (S16-145/C2 captures) and x64 (S14-09) | Acceptance bar met, or a written gap per stratum |
| P4 | What-if layer; integration with S16-94 pruning and the S19 gap decomposition | Autotune skips >= 50% of card candidates with no lost winner on the dev corpus |
| P5 | GPU tier 0 (Kepler) and the offload model | Reproduces S16-91's verdicts within their stated ranges |

## Risks

- Data-dependent control flow and memory behaviour defeat static counts, so dynamic counts are needed for those regions.
- Out-of-order x64 accuracy: reuse the existing analyzers instead of writing our own. Their licenses must be checked, and downloads need the owner's approval.
- Vendor material: Intel manuals fall under ADR-0013, with page references only.
- Scope creep: it stays a ranking and bound tool, not an exact-time oracle.
- Calibration drift across compiler versions: workload descriptions are keyed to the compiler version.

## Questions for the reviewers

1. Is the layering (workload description against machine description, tiered engine) right, or is a simpler design enough for the decisions we need?
2. What is missing for cross-platform use (memory-level modeling, SMT, NUMA, I/O, runtime libraries, precision differences)?
3. Should this extend knc-twin into a multi-platform "perf twin", or be a new standalone project that uses knc-twin as its KNC backend?
4. Is the validation bar right, and is the phase order right? What is the smallest first deliverable that pays for itself in S17B/S19?
5. Which existing open tools or methods should we reuse rather than build (Kerncraft, OSACA, uiCA, llvm-mca, Roofline toolkits, ECM papers, PMU-based approaches)?
