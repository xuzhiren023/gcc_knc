# ADR-0026: Cost estimation (xcost) - records, result classes and validation

**Status:** accepted, 2026-12-04 (lead, from the owner's request and the reviewed plan `docs/research/cost-model-plan.md`).

## Context

The owner asked for a generalized cost-estimation tool: "for future auto tune and cross platform auto optimization, have a generalized cost estimate tool is key". Its eventual home is the `perf-xplat` project. For now (owner): "for now I want the effort focus on cost analyze tooling in gcc-knc". Two independent reviews, by Codex GPT-6.2 Astra and Claude Fable, agreed on the design rules below. This ADR fixes them before any model exists, so that no later result can bend them.

## Decision

1. **Location.** The code lives in `tools/xcost/` and is self-contained: no imports from other gcc_knc tools, and inputs passed in as files. It moves to perf-xplat without rework. It calls knc-twin only through its versioned CLI.
2. **Three records, never mixed.**
   - **Workload**, platform neutral: regions, trip and block counts, access patterns and footprint, dependence and parallel structure, call and I/O events, and the precision contract.
   - **Implementation:** compiler, flags, libraries, binary, and the per-build instruction mix, vector width, bytes per level and runtime calls.
   - **Execution:** the machine profile, the operating state (frequency and turbo, page backing, placement, thread density), and the timing boundary.
3. **Every number carries a class and its provenance:**
   - *conditional floor*: mandatory work over a defensible ceiling, with each term named;
   - *scenario estimate*: an explicit overlap rule and stated assumptions;
   - *calibrated forecast*: only for shapes validated under rule 6.

   A modeled number is never reported as measured. A run faster than its floor is a defect to investigate.
4. **Machine parameters come from microbenchmarks and documents only, never from program times.** The free parameters per machine profile are capped and listed.
5. **The held-out split is frozen as of this ADR, by family.** It comes from the 25-program census (`docs/research/card-vs-x64-host.md`):
   - Development, 16 programs:
     - NPB: CG, EP, MG, IS;
     - PolyBench: gemm, atax, cholesky, ludcmp, jacobi-2d, heat-3d;
     - HPCG, STREAM, MilkyWay-Nbody, tramp3d-v4, Bullet, SQLite.
   - Held out, 9 programs:
     - the language-benchmark trio: nbody, fannkuch-redux, spectral-norm;
     - the Q family: Q1, Q2, Q4, Q6;
     - zlib, clox.

   Population V and the sealed S16-145 units are never used, and are opened only by a later owner decision. The held-out captures are not secret: they are published in S14-09. Rule 4 is therefore what protects the split, and any model change made after a held-out score has been seen is recorded and re-scored as a new version.
6. **A result counts only if it beats the null models.** The nulls:
   - (a) always the host;
   - (b) a serial-time-ratio scaler, the median card/host ratio of the development set applied to each program;
   - (c) for pruning: keep the previous program's top-k.

   Metrics, reported per platform and per held-out family:
   - log-ratio error of T_A/T_B;
   - the right winner on pairs within 3x of each other;
   - interval coverage: 80% intervals contain 70-90% of measurements;
   - tail error and signed bias;
   - the fraction of cases that receive a verdict.

   Provisional accuracy bars:
   - hot-loop median error at most 10%;
   - whole-program median error at most 15%;
   - the right order in at least 90% of pairs that differ by more than 5% and by more than measurement uncertainty.

   A bar is met only if the null models are beaten too.
7. **Forecasts are committed before they are scored.** A forecast file is committed, with model version and parameter hash, before the scorer reads the measurement. Scores of uncommitted forecasts do not count.
8. **Contracts.** Each comparison names its FP contract: x87 extended, FMA contraction, reduction order and output tolerance, and its timing boundary. Comparisons under different contracts are labelled, not ranked.
9. **GCC cost tables are checked against the model, never generated from it**, until a validated mapping exists.
10. **GPU and offload output** is labelled scenario-only until one real port is timed end to end.

## Consequences

- X0 (S16-242 to S16-245) can start without waiting for a full schema; schemas grow from working code.
- S19's checkpoint 1 (S16-92) and autotune (S16-94) take their T_LB, T_AB and pruning numbers from xcost under these rules.
- A model that only fits the development set cannot claim success.

## Amendment 1 (2026-12-04, owner: "Yes, switch to the KNC-only plan")

**Scope.** xcost models the KNC card only. Host and GPU machine profiles and cross-platform forecasts are out of scope here; they belong to perf-xplat if it resumes. T_host in S19 gap reports is a measured input (S14-09), never modelled.

**Rule 5 replaced (split).** Validation uses the development corpus of 45 runnable programs across the six strata, the S16-148 ledger staged by S16-149 (G3 unavailable). It is split by a rule fixed before any model exists: **a program is held out when its ID number is divisible by 3**, with both workloads of N2, S6 and S7 held together.
- Held out (11): C6, G6, B6, B9, H3, H9, N3, N6, N12, S3, S6.
- Development (34): the rest.

The census-25 programs used by S16-244 (HPCG, NPB-EP, STREAM) remain development material. Population V and the sealed S16-145 units stay closed.

**Rule 6 nulls replaced.**
- (a) Instruction-count scaling: region time equals dynamic instructions divided by the development set's median IPC per stratum.
- (b) Persistence: the region's measured time on the previous compiler head.
- (c) For pruning: the previous program's top-k.

**Metrics.** Per stratum and per held-out program:
- region-time log error;
- the right order of the regions within a program by time;
- interval coverage;
- tail error and bias;
- the fraction of regions that receive a verdict.

The provisional bars of rule 6 stand, and must be met against these nulls.

## Amendment 2 (2026-12-04, owner: "I wouldn't worry about turbo clock... it will be negligent and won't create a tier level difference performance")

Turbo (1.333 GHz) against the fixed clock (1.238 GHz) is a known 7.7% scale, not a cause of "unknown".
- Rows in cycles or issue rules convert at the selected clock (S16-246).
- Time or bandwidth rows measured at the other clock state may be used. The forecast interval is widened by the clock ratio on the compute-bound share of the term, and the term is labelled "measured at the other clock".
- Floors never use a cross-state row.
- Timing comparisons that judge a change (the 2% and 5% gates) still require both arms in the same clock state, and the rule "never compare timings across a turbo switch" stands.
