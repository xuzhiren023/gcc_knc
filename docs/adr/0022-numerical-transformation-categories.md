# ADR-0022: Numerical transformation categories for parallelization

Status: accepted (owner, 2026-11-28, adopting consultant review 04).
Related: ADR-0003 (FP contract), ADR-0020 (decisions 7 and 8; amendment 4), ADR-0021 (`-mphinix` identity).

## Context

The S16-64 census leaves most serial time outside accepted regions. Its two largest refused families are:
- HPCG's in-place Gauss-Seidel smoother, SYMGS: about 483 s, a genuine dependence.
- Ordered floating-point folds: NPB-EP and MilkyWay.

The lead asked whether result-changing transformations should be available, and how. The consultant answered in review 04 and the owner adopted it.

For the record, the census's seconds-weighted 3.9% is **accepted** coverage (3.87%). Measurably accelerated coverage is 3.65%. The roughly 1.04x aggregate bound uses accepted coverage.

## Decision

1. **ADR-0003 remains the normal compiler contract.** Every parallelizing transformation falls into exactly one of three categories, and each category has its own legality rule, evidence and activation.

   | Category | What changes | Activation | Required evidence |
   |---|---|---|---|
   | **A. Semantics-preserving** (dependency-aware parallelization) | Nothing observable. Every RAW, WAR and WAW dependence, the arithmetic order within each operation, FMA and excess-precision behaviour, FP exceptions and other side effects are preserved. | Ordinary `-mphinix`, after its gate (ADR-0021 point 3). | A legality proof or a run-time check with serial fallback. Exact comparison wherever the contract requires it. Independent correctness evidence. Performance and regression measurements on the panel. |
   | **B. Authorized FP reassociation** (for example deterministic parallel reductions) | The grouping of FP operations. The original serial rounding order is not guaranteed. | Explicit numerical opt-in through existing GCC options: `-fassociative-math` with its prerequisites, or `-ffast-math`/`-Ofast`, as upstream (ADR-0023). A dedicated KNC option only if those cannot express a needed contract (ADR-0023 point 5). Never by `-mphinix` alone. | A documented reduction tree and assumptions. Analytical error bounds where they apply: gamma_k with k the real arithmetic depth, holding only under the stated model. An independent high-precision or exact reference. Adversarial tests: cancellation, mixed magnitudes, specials, overflow and underflow. Determinism across runs and worker counts. Application-level acceptance. A measured end-to-end gain. |
   | **C. Algorithm-changing** (for example multicolor Gauss-Seidel) | The numerical algorithm and its iteration: intermediate values, effective preconditioner, convergence. | Explicit application-specific authorization only: a documented solver interface, a function-level contract or a transformation manifest. `-ffast-math` and `-fassociative-math` are never permission. Where applicability is not established, the original algorithm stays. | Original and replacement algorithms identified. Applicability checked, including coloring validity, mapping, sweep direction and preconditioner symmetry or definiteness. Convergence, residual and solution-error evidence. Time to the required numerical objective, not time per sweep. Fallback correct. Testing across matrix structures and sizes. |

   No category is accepted because outputs differ by less than an empirically chosen tolerance on a small benchmark set.

2. **Exact opportunities first** (category A).
   - Before any category B work on a reduction, establish whether the compiler can do one of these exactly:
     - parallelize independent reductions across outputs;
     - parallelize contribution preparation while keeping the ordered accumulation;
     - prove a reduction exact over its permitted input domain;
     - guard a provably exact domain.
   - "Has a dependence" is not "inherently serial". The census refusal classes say only that the compiler cannot currently prove parallelism.

3. **Dependency-preserving level scheduling is category A** (S16-79).
   - An inspector builds the original computation's dependency graph from the actual sparse structure: RAW, WAR and WAW, with each row seeing exactly the neighbour values it saw serially. An executor runs mutually independent rows in levels and keeps dependent ones in order.
   - Under the same arithmetic environment it can be bitwise identical to serial. If proven, it is eligible for ordinary `-mphinix`.
   - Before any compiler pass, a feasibility measurement on the real HPCG matrices. It records:
     - work W, span D and the level count and widths;
     - average and peak parallelism;
     - synchronizations and useful work per synchronization (against S16-67's barrier costs);
     - inspector cost and reuse validity;
     - the work-span bound T_parallel >= max(W/P, D), plus memory and synchronization terms.
   - Published precedent: Park et al., 2015 (doi 10.1177/1094342015593157). They level-scheduled HPCG Gauss-Seidel at the finest level on 60 Xeon Phi cores. This is motivation, not proof that GCC-KNC can do it automatically.

4. **Deterministic parallel FP reductions are a separate category B experiment** (S16-80).
   - Measure first, then decide whether compiler work is worth it.
   - If reproducibility across worker counts is promised, the partition and tree shape must be fixed independently of the worker count, and the serial fallback must evaluate the same logical tree.
   - Reproducible-summation techniques (ReproBLAS) are candidates, measured on KNC before any performance claim.

5. **Multicolor Gauss-Seidel is category C:** an application-specific experiment, never a default compiler transformation. For HPCG it follows HPCG's own rules for reordering and scoring, and is measured as time to the required residual.

6. **Reporting.**
   - The frozen population B and its target (1.5x since 2026-11-29, ADR-0020 decision 4) keep their strict contract. They are not changed because the target becomes hard to reach.
   - Results are reported separately for: ordinary category A acceleration; category B (each authorized option set, for example `-fassociative-math` with prerequisites); and category C (application-specific).
   - Any new numerical-performance target declares its population, semantics and acceptance before tuning.
   - HPCG's seconds weight informs priorities and is reported as a sensitivity. It does not reweight population B.
7. **Prototypes are not compiler results.** A hand-written prototype (for example the phase 1 work of S16-72, S16-73 and S16-79) measures the opportunity. Its speedup is never reported as automatic compiler acceleration.
8. **Compile summary (S16-76).**
   - The numerical-semantics line names the policy in effect, for example:
     - "standard: dependency-preserving parallel regions enabled; ordered FP reductions preserved; FP reassociation disabled; algorithm substitutions disabled";
     - or each category B relaxation in effect (from upstream options) and each category C authorization.
   - It never claims a universal error bound where the bound depends on run-time magnitudes or conditioning.
   - It distinguishes compile-time eligibility from what actually ran (S16-77).

## Consequences

- ADR-0021 point 2's rule on parallel FP reductions is read with this ADR: category B needs an explicit opt-in, and `-mphinix` never enables it on its own.
- ADR-0020 amendment 4 point 3 (result-changing transformations wait for the owner) is resolved by this ADR.
- S16-14's fold is category B. Its independent map is category A and may proceed.
  - Amended 2026-12-01: S16-14 now commits the fold in source order on one thread, which is exact, so it is category A. The reassociated fold is S16-112.

## Amendment, 2026-12-01: fast-math options are the opt-in

Owner, 2026-12-01: "if user explicitly calls out fastmath, we assume he know what he's doing and give user what he asks."

- When the user passes the upstream options listed in category B (`-ffast-math`, `-Ofast`, or `-fassociative-math` with its prerequisites), GCC-KNC may apply category B transformations automatically: parallel FP reductions, conditional and histogram reductions with reassociation, and similar.
- Default builds stay category A, exact.
- Category B evidence still applies: determinism across runs and worker counts, adversarial tests, a stated error model, and a measured gain. Results are reported separately from category A.
- Category C stays out of scope: `-ffast-math` is never permission for an algorithm change.
- New tickets: S16-79 (Gauss-Seidel level-scheduling feasibility) and S16-80 (deterministic reduction experiment).
- The order stays: finish Milestones A and B under the current plan, Milestone C category A mechanisms first, and S16-79 and S16-80 as bounded investigations.

## Clarification, 2026-12-01 14:52 EST: three reduction contracts

(From the consultant review, `docs/research/consultant-general-autoacc-review-2026-12-01.md`.)

- **Serial-equivalent:** the original evaluation order and rounding. This is category A, the default, and what "exact" means here.
- **Reproducible-parallel:** a fixed logical tree, identical across runs and worker counts. This is category B, under the fast-math options only (S16-124).
- **Correctly rounded:** the rounded exact sum, for example ReproBLAS-class algorithms. These change results relative to serial and cost about 4x. They are never a default; they are an explicit opt-in only.
- A proof that a product is exact must also cover the rounding of the following addition before fusing is called exact (S16-122).
