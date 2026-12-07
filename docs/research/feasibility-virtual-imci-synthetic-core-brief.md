# Rapid feasibility investigation: Virtual IMCI and Synthetic Big Core (owner brief, 2026-11-30)

The owner forwarded this external-consultant brief on 2026-11-30 at about 23:20 EST. It is kept word for word below the line. Owner's conditions:
- "I promise it would not be added in current s19-s21 sprint or derail gcc-knc release scope."
- Run as two GPT-6.2 Astra Codex agents at the default reasoning level.
- Tickets: S16-105 (Agent A, Virtual IMCI) and S16-106 (Agent B, Synthetic Big Core), sprint `research`.
- These are feasibility prototypes only. No production compiler, kernel or libgomp change, and no GCC slot.

---

GCC-KNC — Rapid Feasibility Investigation: Virtual IMCI and Synthetic Big Core

1. Instruction to the project lead

Assign two independent subagents to investigate the following architectural concepts proposed by the external consultant:

* Agent A: Software-defined narrow-vector execution using IMCI as an alternative to x87 and conventional scalar execution.
* Agent B: Software-defined synthetic big core using cooperating KNC hardware contexts and physical cores to accelerate one logical sequential computation.

These are bounded feasibility investigations, not authorization to implement new production compiler passes or expand the current sprint.

The principal question is:

Can either mechanism deliver meaningful acceleration for computations that conventional vectorization and automatic loop parallelization currently fail to accelerate?

2. Investigation constraints

* Preserve ADR-0003 and existing GCC option semantics.
* Use the current installed GCC-KNC compiler wherever possible.
* Hand-written C, IMCI intrinsics and assembly are permitted for feasibility prototypes.
* Do not modify the production compiler, Linux kernel or libgomp.
* Do not occupy an active GCC development slot unnecessarily.
* Inspect existing tickets, research documents and rejected experiments before starting.
* Reuse existing card calibration and runtime measurements.
* Conduct host-side preparation concurrently.
* Submit native experiments through the existing card queue.
* Use exclusive card access for decisive performance measurements.
* Proposed initial budget: no more than 30 card-minutes per agent, excluding queue waiting.
* Request approval before extending the investigation.
* Do not interrupt committed S17 or S18 work.
* Exact correctness checks must precede timing, subject to existing approved numerical exception procedures.

Report negative results as readily as positive ones.

3. Agent A — Virtual IMCI and elastic vector execution

Mission

Determine whether GCC-KNC could provide a profitable alternative to x87 by representing scalar floating-point values and narrow logical vectors inside IMCI registers.

Do not attempt to emulate the entire SSE2 instruction set.

Investigate an internal execution representation supporting:

* One active FP32 or FP64 lane.
* Logical 128-bit vectors.
* Logical 256-bit vectors.
* Full 512-bit IMCI vectors.
* Partially occupied vectors containing independent computations.

The physical instruction width remains 512 bits. Do not assume that narrower logical vectors execute faster merely because fewer lanes are active.

Hypothesis A1 — Register-resident scalar IMCI

Keeping floating-point intermediate values resident in IMCI registers could outperform x87 by reducing stack manipulation, spills, conversions and unnecessary memory round trips.

Construct equivalent implementations of:

1. Long dependent arithmetic chains.
2. Multiple independent arithmetic chains.
3. Short floating-point expressions.
4. Register-pressure-heavy expressions.
5. Ordered numerical accumulations.
6. At least one real hot scalar region extracted from an existing application.

Compare:

* GCC-KNC-generated x87.
* Carefully scheduled x87 reference.
* Single-lane masked IMCI.
* IMCI using replicated or otherwise safely initialized lanes where legal.
* Narrow-vector IMCI packing independent calculations.
* Full-width IMCI where applicable.

Include all necessary loads, stores, masks, broadcasts, permutations, conversions and register-management operations.

Measure both register-resident execution and complete computation including input/output preparation.

Hypothesis A2 — Virtual SSE-width execution

Determine whether computations containing two or four independent floating-point operations can profitably use IMCI without requiring conventional full-width loop vectorization.

Test logical vector widths of 1, 2, 4, 8 and 16 elements where appropriate for the operand type.

Determine:

* Minimum profitable number of independent calculations.
* Cost of constructing and maintaining partial vector packs.
* Cost of extracting results.
* Whether masked merge dependencies reduce throughput.
* Whether narrow logical vector representations can transition efficiently into full-width SIMD.
* Whether existing SLP and backend infrastructure already supports portions of this approach.

Hypothesis A3 — Alternative scalar integer execution

Perform a limited feasibility check of IMCI as an alternative to conventional scalar integer arithmetic.

Consider only cases where specialized vector instructions, masks, permutations or packed arithmetic could replace multiple scalar operations.

Do not assume ordinary integer arithmetic benefits from migration to IMCI.

Correctness requirements

Explicitly account for:

* x87 excess precision.
* Source-precision IMCI arithmetic.
* FMA contraction.
* Floating-point rounding modes.
* Exceptional values.
* Signed zero.
* Subnormal handling.
* Floating-point status and exception behavior.
* Masked memory-access semantics.
* ABI and calling conventions.

Compare arithmetic implementations under equivalent numerical contracts.

A result that is faster only because it changes unauthorized numerical semantics must be reported separately.

Required measurements

For each implementation, report:

* Cycles per correct result.
* Dynamic instruction count where measurable.
* Dependency-chain latency.
* Independent-operation throughput.
* Masking and conversion overhead.
* Spill and reload costs.
* Performance with one hardware context.
* Performance with two or more contexts for representative successful cases.
* Remaining architectural bottleneck.

Required conclusion

Answer:

1. Can IMCI provide a genuinely useful alternative scalar floating-point execution path?
2. What is the minimum profitable logical vector width?
3. Which computational patterns benefit most?
4. Which patterns should remain x87?
5. Does this require a new compiler representation, or can existing GCC-KNC infrastructure express it?
6. What would be the smallest production implementation?

4. Agent B — Software-defined synthetic big core

Mission

Determine whether multiple KNC execution contexts can cooperate to accelerate one logical sequential computation without relying exclusively on independent-loop automatic parallelization.

Investigate three mechanisms in increasing order of complexity.

Hypothesis B1 — Same-core helper context

A sibling hardware context may perform useful preparatory work while the main context executes the original computation.

Test a persistent helper responsible for one or more of:

* Future address calculation.
* Software prefetch.
* Read-only pointer traversal.
* Independent metadata preparation.
* Independent arithmetic preparation.

Compare:

A. Main context alone.

B. Main context with an ordinary optimized inline-prefetch implementation.

C. Main context with a pinned sibling helper.

D. Main context with a helper on a different physical core.

E. Main context with a matched inactive or waiting sibling, to identify interference caused by the helper itself.

Use representative memory-latency-bound workloads and at least one real application-derived region.

Do not use artificial delays to manufacture acceleration.

Determine whether the helper actually removes more stalls than it introduces through contention, communication and additional instructions.

Hypothesis B2 — Two-core decoupled software pipelining

Investigate Decoupled Software Pipelining (DSWP), where a sequential computation is separated into communicating stages rather than independent iterations.

Construct a small prototype using a workload such as:

* Pointer traversal followed by substantial processing.
* Sequential address discovery followed by independent arithmetic.
* A dependency-constrained computational loop with separable stages.

Compare the original implementation against:

* Optimized serial execution.
* Same-context software pipelining.
* Two-context pipeline on one physical core.
* Two-core pipeline with persistent workers.
* Batched producer-consumer execution.

Preserve all required data dependencies and observable execution semantics.

Use single-producer, single-consumer queues or another appropriately lightweight communication mechanism.

Measure both pipeline steady-state throughput and complete execution latency, including startup and draining.

Do not report pipeline throughput as single-task latency.

Hypothesis B3 — Synthetic multicore execution unit

Only proceed if B1 or B2 demonstrates a meaningful gain.

Investigate whether additional cooperating contexts or physical cores can improve performance further.

Possible configurations:

* Main execution plus address preparation.
* Main execution plus independent computation.
* Traversal stage plus multiple processing workers.
* Computation stage plus ordered result commitment.

Do not implement general thread-level speculation, rollback or a software instruction-level reorder buffer during this investigation.

Communication characterization

Measure:

* Same-core context-to-context handoff latency.
* Cross-core handoff latency.
* One-way queue throughput.
* Communication batch-size effects.
* Shared cache and execution-resource interference.
* Cache-line address sensitivity where relevant.
* Persistent-worker dispatch overhead.

Use correct atomics and synchronization semantics.

Prevent false sharing between communication records where practical.

Determine the minimum useful computational granularity required to amortize communication.

For two independent tasks, a simplified profitability condition is:

T_communication < min(T_task_A, T_task_B)

For a producer-consumer pipeline, evaluate actual stage costs, communication, startup, draining, load imbalance and achievable steady-state throughput.

Do not assume direct register communication between physical cores.

Required measurements

Report:

* Serial reference execution time.
* Optimized serial reference execution time.
* Cooperative execution time.
* Speedup for one logical application.
* Number of physical cores and hardware contexts consumed.
* Aggregate core-time consumption.
* Communication overhead.
* Memory-stall reduction.
* Useful work performed by each worker.
* Performance across different work granularities.

Distinguish latency improvement from aggregate throughput improvement.

A synthetic core that doubles single-application speed while consuming four times the resources may still be useful, but the trade-off must be explicit.

Required conclusion

Answer:

1. Can cooperating KNC contexts accelerate a sequential computation beyond conventional scalar optimization?
2. Is same-core cooperation or cross-core cooperation preferable?
3. What minimum computational granularity makes cooperation profitable?
4. Which categories of rejected automatic-parallelization workloads could benefit?
5. Can GCC automatically discover the required decomposition?
6. Would implementation belong in the compiler, runtime or both?

5. Common performance methodology

For both agents:

* Freeze compiler, runtime and hardware configurations.
* Record ECC, Turbo, frequency, affinity and library versions.
* Validate the actual generated assembly.
* Use repeated, interleaved measurements.
* Report timing variability.
* Include preparation, communication and extraction overhead.
* Distinguish theoretical bounds, microbenchmark results and real computational-region results.
* Do not compare against an intentionally weak serial implementation.
* Include deliberately unsupported or unprofitable cases.
* Do not infer general-purpose applicability from one synthetic kernel.

For each meaningful opportunity, estimate its potential application-level impact using the measured original execution-time share:

Projected speedup = 1 / ((1 - P) + P / K)

Where P is the affected fraction of original execution time and K is the demonstrated regional speedup.

Clearly label this as a conditional projection.

6. Proposed GO / NO-GO criteria

GO

Recommend further compiler or runtime development if:

* The mechanism produces correct results.
* At least one representative real computational region improves by 1.25x or more, including relevant overhead.
* The improvement is reproducible and exceeds measurement uncertainty.
* There is a plausible route to at least 5% whole-application improvement, or meaningful applicability across multiple applications.
* A general implementation mechanism can be identified.

CONDITIONAL GO

Retain as research if:

* Synthetic experiments demonstrate substantial potential, but real application coverage remains unknown.
* A specific removable overhead prevents the mechanism from reaching profitability.
* Further investigation can answer the outstanding question within a bounded budget.

NO-GO

Close or defer if:

* Supporting instructions consume the theoretical arithmetic advantage.
* Communication exceeds the useful computation saved.
* Numerical or ABI restrictions prevent meaningful applicability.
* The optimized serial reference already performs equally well.
* The mechanism requires disproportionate infrastructure changes relative to demonstrated benefit.

These thresholds are initial research screening criteria, not production acceptance gates.

7. Required deliverables

Each agent must provide:

1. A concise technical feasibility report.
2. Reproducible prototype source and build commands.
3. Correctness-test results.
4. Raw native performance measurements.
5. Relevant assembly and instruction analysis.
6. Mathematical explanation of the measured result.
7. Identified remaining performance headroom.
8. Estimated production implementation effort.
9. Recommended compiler/runtime integration point.
10. GO, CONDITIONAL GO or NO-GO verdict.

The project lead shall consolidate the results and independently verify the most consequential claims.

Do not automatically create implementation tickets.

Recommend placement in S19, S20, S21 or the research backlog only after reviewing the evidence.

8. Starting research references

ICC scalar floating-point execution through IMCI:
https://link.springer.com/chapter/10.1007/978-1-4302-5927-5_4

Intel Knights Corner Instruction Set Reference:
https://kib.kiev.ua/x86docs/Intel/Knights/327364-001-jul24.pdf

SuperVectorization:
https://doi.org/10.1145/3519939.3523701

Core Fusion:
https://bpb-us-w2.wpmucdn.com/sites.coecis.cornell.edu/dist/7/587/files/2023/06/Retrospective__Core_Fusion.pdf

Decoupled Software Pipelining:
https://liberty.princeton.edu/Research/DSWP/

HELIX automatic parallelization:
https://vlsiarch.eecs.harvard.edu/publications/helix-automatic-parallelization-irregular-programs-chip-multiprocessing

Ghost Threading:
https://doi.org/10.1145/3725843.3756106

Address Selection for Efficient Barriers on Intel Xeon Phi:
https://www.researchgate.net/publication/326423099_Address_Selection_for_Efficient_Barriers_on_the_Intel_Xeon_Phi

Final instruction

Approach both investigations with an open mind, but let quantitative evidence determine their future.

We are investigating alternatives to conventional scalar optimization and ordinary automatic loop parallelization.

The objective is not to demonstrate that these architectural ideas can be implemented in software.

The objective is to determine whether they can make ordinary sequential applications meaningfully faster on Knights Corner.
