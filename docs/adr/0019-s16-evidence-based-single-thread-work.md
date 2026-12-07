# ADR-0019: S16 evidence-based single-thread optimization (published ICC and KNC research)

> **2026-11-29:** for new work, ADR-0024 replaces this ADR's general single-thread goal: single-core work is driven
> by application bottlenecks and passes ADR-0024's entry gate. The acceptance protocol here still applies to the
> in-flight S16 tickets (S15-54, S16-61, S16-70).

> **Review 2026-11-28 (see [README](README.md)):** partly superseded. Decision 5 (the P1-P4 priority list) is replaced by ADR-0020 decision 2: a single-thread draft starts only with a measured share, and free GCC slots go to Milestone B first. The 14-point acceptance protocol stays in force for tickets in flight.

**Status:** Accepted 2026-11-27 (owner: references on single-thread optimization "add these to s16 as new work item
for codex agent").
**Does not change:** ADR-0013 (clean room), ADR-0015 (M4 scorer), ADR-0017 (whole-card metric).
**Source:** the owner's brief "GCC-KNC: evidence-based ICC optimization implementation" (2026-11-27), sections A-D,
priority list and 14 acceptance requirements; summarized here, sources in `docs/research/icc-knc-inventory.md` (S16-54).

## Why

GCC-KNC one-worker -O3 is at parity with GCC 5.1.1 -O3 (S15-90 medians 0.970x small, 1.015x large); the M4
vectorizable corpus is 2.19x at -O2. ICC binaries are not available, so the published Intel compiler research
(Rahman 2013 ch. 4; Tian et al. 2013/2015; Krishnaiyer et al. 2013) and independent KNC studies (Fang et al.
2014/2015; Mehta et al. 2014; Ainsworth and Jones 2019) are the reference for what an IMCI compiler can do for
one hardware thread under ordinary -O3.

## Decision

1. **Goal.** Automatic single-thread speed under ordinary `-O3`: no source changes, no extra threads, no relaxed
   FP semantics, no PGO.
2. **Inventory first.** S16-54 records each technique's published mechanism and numbers with page/figure
   references, the conditions (compiler version, threads, card), what GCC-KNC already does (pass, param, ticket),
   the gap, and the card microbenchmark that reproduces it. Facts and page references only (ADR-0013); no
   copied code or text. Implementation tickets read the inventory, not the papers' code.
3. **Baselines.** The frozen pre-S16 compiler (knc `7fabe5e308c`, installed by S16-55 as
   `gcc-knc-16.2.0-s16base`) and the onboard GCC 5.1.1 `-O3`. A ticket never takes credit for what the frozen
   baseline already does.
4. **Acceptance for every ticket under this ADR.**
   1. Reproduce the relevant published benchmark shape where possible (own source, same shape and sizes).
   2. Exact outputs before any timing.
   3. One hardware thread on the card, the core's other contexts idle: `card_run --benchmark --cores C
      --threads 4`, program pins one worker to the first granted CPU.
   4. Optimization on vs off (its flag or param) on the same build, plus the frozen baseline and GCC 5.1.1 -O3.
   5. Inspect the final assembly of the measured region and quote the relevant lines.
   6. Repeatable: at least 5 runs per arm, report median and spread.
   7. Validate on unrelated programs of the same shape (development corpus, S15-57 suites; held-out units excluded).
   8. List every regression above 2% with its cause.
   9. Turn on in ordinary `-O3` only when profitable on that evidence; otherwise leave it behind a param.
   10. Whole-card results (ADR-0017 panel rows that use the code) must not regress.
   11-14. No fast-math; manually rewritten source does not count; never multiply published speedups; no credit
   for optimizations that already existed.
5. **Priority (owner).** P1: C1 masked short loops and remainders (S16-56), C2 alignment (S15-54, S16-57),
   C4 multidimensional small-matrix vectorization (S16-59), D2 coordinated two-stage prefetch (S16-62),
   D4 indirect prefetch (S16-49). P2: B occupancy-aware scheduling (S16-61, S16-38), D5 prefetch suppression
   (S16-45). P3: C3 proven-safe padding (S16-58), C5 masked control flow (S16-60). P4: A scalar IMCI vs x87,
   experimental (S16-52).
6. **Status labels.** A published number is a HYPOTHESIS for GCC-KNC until our own card measurement confirms it.
