# Sprint 21 (conditional): adaptive execution and library integration

Adopted 2026-11-30 from the owner's whole-program roadmap (`docs/research/whole-program-roadmap-2026-11-30.md`) as a
conditional sprint, with the lead's amendments (review summary in `SPRINT-19.md`).

Moves one sprint later in time: S17B was inserted before S18 (owner, 2026-12-01).

## Authorization

S21 runs only if the post-S20 census (S16-97's collector rerun on the S20 final build, fixed start-revision
attribution) shows substantial recoverable execution time in these workstreams: at least one passes the ADR-0024
decision 3 entry gate on measured share. Otherwise the plan moves on without it.

## Workstreams (start from existing libraries, runtimes and tickets)

- **A, runtime inspector-executor scheduling** for data-dependent access patterns: S15-111 (per-tile inspection, commit
  in source order, serial fallback) and general S16-23 reuse. The HPCG SYMGS follow-on (S16-79) is not here: it stays
  at S17 checkpoint 3, otherwise S19 US3a.
- **B, reuse of validated dependency schedules**, only when the conditions they depend on are proven unchanged.
- **C, worker reuse and team persistence** beyond S19's measured dispatch amortization (S15-23 stays S19 US3):
  S15-21 (tree wake, queue lock) and the runtime side of the training-record path (S15-46, S15-48) if S16-94 placed it
  here.
- **D, computational-library integration** through S16-20 (contract-matched library substitution): own or
  permissively licensed libraries only (ADR-0013), an exact contract-matched substitution is ADR-0022 category A,
  anything else category B under upstream options or category C under application authorization. Optimizing
  application source and optimizing a separately compiled library are reported apart.
- **E, dynamic strategies for irregular independent work**: S16-22 (interleaved resumable walks with prefetch). EP's
  exact ordered map-and-fold (S16-14) stays S19 US3a.

## Rules

- FFTW stays a held-out unit unless the owner redesignates it as a development target and supplies a replacement
  validation workload.
- Running several application instances is deployment-level throughput, reported separately (S16-85 reporting rule),
  never counted as automatic compiler parallelization.
- Same gates as S19 and S20: entry gate, ADR-0020 generality gate, results independent of the worker count, finite
  scope with an explicit completion checkpoint.

## Definition of done

The authorized workstreams' mechanisms validated with whole-program gains on their frozen opportunity population and
independent validation, or a report that they did not pay.

## Consultant literature review (2026-12-01, owner: after Milestone C)

- Workstream D: Elafrou input-adaptive SpMV and LIBXSMM as references for contract-matched library substitution (S16-20). Format and summation changes need category B or C authorization.
- Workstream C: KNC barrier papers (Rodchenko, Dolbeau), only if S19 US3 data shows barriers matter.
- Both are gated by the post-S20 census authorization.

## Consultant review (2026-12-01 14:52 EST)

- **Workstream A:** generalize inspector/executor (Rauchwerger 1995, the non-speculative half of LRPD) on top of the delivered S16-73/101/107 runtimes.
  - Gate: the existing post-S20 census authorization.
  - Speculative runtimes (Privateer, Perspective) are not adopted.
