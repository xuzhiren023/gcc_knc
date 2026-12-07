# ADR-0024: Single-core work is driven by application bottlenecks, not by a technique backlog

**Status:** Accepted 2026-11-29. Owner: "I asked gpt consultant to review our single core optimization road trip ...
Please review it and adopt it for what you see fits, also cleanup the backlog with updated project principles."
**Source:** the consultant's advice (`docs/research/single-core-policy-consultant-2026-11-29.md`) and the lead's
single-core history (S0-S16), built from records on 2026-11-29 (CURRENT_STATE.md, "Single-core record check").
**Read with:** ADR-0020 (decisions 2 and 6), ADR-0017 (headline metric), ADR-0022, ADR-0023.
**Partly supersedes:** ADR-0019 for new work. Its acceptance protocol still applies to in-flight S16 tickets
(S15-54, S16-61, S16-70).

## Why

- **S4-S13:** new architectural capabilities (IMCI vectorization, masked tails, prefetch, vector math) brought large
  gains (M2; Sprint 8 1.3x-5.8x on kernels; M4 2.19x median on a kernel-heavy set).
- **S14-S15:** single-core work moved to fixing individual application losses.
- **S16:** 11 single-core stories gave 2 proven default gains of about 1% each (S16-42, S16-44). The 2 opt-in kernel
  gains (S16-49, S16-59) showed no application benefit.
- **Representative breadth:** about 1.09x at `-O2` and 1.15x with `-mphinix` against GCC 5.1.1, each suite counted
  once (S15-57). This is the representative figure, not the M4 headline.

This shows that the current way of finding single-core optimizations yields diminishing returns. It does not show
that single-core performance is near the hardware limit.

## Decision

1. **No dedicated general single-core sprints.** Single-core work is driven by demonstrated application bottlenecks.
   The question for an agent is "why is this automatically parallelized application still slow?", not "make the KNC
   core faster in general".

2. **Treatment by category.**

   | Work | Treatment |
   |---|---|
   | Compiler correctness, ABI and scheduling defects | Mandatory maintenance, exempt from the performance gate |
   | Automatic parallelization | Principal priority (ADR-0020; S17) |
   | Single-core work that improves whole-card execution | Folded into the parallelization work and its candidate inventory (S16-83) |
   | Scalar performance regressions against GCC 5.1.1 | Targeted investigation and correction |
   | Large isolated kernel gains | Stay opt-in until real application benefit is shown (as ADR-0020 decision 2 already says for S16-49) |
   | Unexplored single-core ideas | Research pool, never an automatic sprint commitment |
   | Profile-guided optimization | A standard user-authorized option (`-fprofile-generate`/`-fprofile-use`, ADR-0023); the reported 19-21% gains on branchy kernels (S9-18) are investigated selectively (S16-16) |

3. **Entry gate for every new performance ticket.** The ticket shows at least one of:
   - a plausible 5% or greater end-to-end improvement on an important application;
   - a smaller improvement across a substantial workload population;
   - correction of a reproducible regression against GCC 5.1.1;
   - removal of a measured bottleneck in automatically parallelized code.

   Before implementation it states the affected execution-time share, the headroom, and the smallest decisive
   experiment (ADR-0020 decision 6). Correctness fixes are exempt.

4. **Capacity.** Single-core research gets at most 10-20% of development capacity until profiling shows it deserves
   more. This is a provisional allocation, not a derived optimum.

5. **Backlog states.** The backlog is sorted by this ADR:
   - `sprint: backlog` holds four kinds: maintenance; regressions against GCC 5.1.1; autopar candidates (lane
     `autopar-candidate`, input to S16-83); investigation candidates (lane `investigate`).
   - `sprint: research` is the research pool. A ticket returns only by passing the entry gate.
   - `sprint: closed` holds tickets superseded, done elsewhere, obsolete, or in conflict with ADR-0022/0023. Each
     gets a dated reason line. Git history keeps them.
   - The investigation list (consultant, adopted): S16-39 measured vector share, S16-38 density-specific
     scheduling, S16-01 and S16-02 interleaving independent outputs and x87 rows, S16-03 compare/branch pairing,
     S16-16 targeted PGO and inlining, plus S16-70 (x87 rounding cost, in S16). The triage added three whose records
     already meet the gate: S15-45 (LTO, MilkyWay 0.913 time), S16-04 (zlib link-offset spread 1.21x) and S16-50
     (zlib narrow loops, 17.4% of samples). These are investigations, not instructions to implement.
   - **Triage result (2026-11-29, 86 tickets):** 33 stay in the backlog (6 maintenance, 1 regression, 17 autopar
     candidates, 9 investigation candidates), 39 moved to the research pool, 14 closed. Each ticket has a dated
     reason line. An independent second check reviewed every uncertain, investigate and close verdict and changed 8.

6. **Close the measurement gap.** M5 and M6 have no accepted whole-program score. Before M7, the integrated compiler
   gets one consolidated result against GCC 5.1.1 (ADR-0017 amendment 1a denominator), reported in three
   configurations kept apart:
   - scalar only (no SIMD, one worker);
   - one worker with SIMD;
   - automatic whole-card.

   Each figure keeps its benchmark set and limitations. The suite-weighted figures (1.09x `-O2`, 1.15x `-mphinix`)
   are the representative broad figures; the M4 2.19x is quoted only with its kernel-heavy program set. Ticket
   S16-85 does this measurement and replaces S16-40.

7. **Sprint sequence (owner, 2026-11-29: "Use consultant's order").** There is no general backlog-picks sprint.
   - S17: profitable automatic parallelization and broader parallelism discovery (ADR-0020 Milestones B and C).
   - S18: the LLM edition (ADR-0018; tickets keep S17-nn ids).
   - S19: competitive performance recovery (owner and consultant, 2026-11-29; `docs/sprints/SPRINT-19.md`):
     integrated application profiling plus a competitive gap analysis against the 8-core/16-thread hobbyist x64 arm
     (S14-09) and the same-era GPU estimate (S16-91), starting with S16-85's consolidated score and S16-92's
     attribution. The competitive gap ranks bottlenecks; every implementation ticket still passes the entry gate
     (decision 3), and the per-thread term is treated as mostly hardware-limited. S19 is also the advanced
     automatic-parallelization sprint (the S16-83 candidates S17 does not take) and carries advanced auto-tuning
     (owner, 2026-11-29: "S19 should also be advanced auto par, dont forget advanced auto tune as well").
   - Owner's whole-program roadmap (2026-11-30, `docs/research/whole-program-roadmap-2026-11-30.md`): S19 also
     carries interprocedural parallelism discovery (stories 19-A to 19-E, entered through S16-97's caller-side
     attribution; S16-98 absorbs S16-11).
   - S20: advanced SIMD and Scalar Escape (`docs/sprints/SPRINT-20.md`), the owner's dedicated vector sprint. Each
     story opens only for an escape class that S16-39's full run shows at its stopping-rule share on two important
     programs, so decision 1's rule (work driven by demonstrated bottlenecks) holds inside it.
   - S21: conditional adaptive execution and library integration (`docs/sprints/SPRINT-21.md`), authorized only by
     the post-S20 census.
   - The release (M7) follows the last development sprint; its exact slot is pending the owner's decision
     (2026-11-30 inbox).
   - Long-term research: software-driven out-of-order execution, advanced speculation and remaining scalar
     opportunities (the research pool).

8. **Scalar Escape lens (2026-11-29, owner-forwarded consultant proposal, reviewed by the lead and a Fable 5.2
   agent; `docs/research/scalar-escape-consultant-2026-11-29.md`).** The thesis "move apparently scalar work onto the
   vector unit wherever profitable" is adopted as the classification lens for S19 and the research pool, not as a
   ranked list of seven mechanisms. Owner, 2026-11-30: S20 is the vector sprint built on this lens; S16-39's full
   run in S19 is its entry, and each S20 story opens only for a class at its stopping-rule share (decision 7).
   - First experiment: S16-39, rewritten as the scalar-residue inventory (phase 0 host-only on retained S16-64
     samples; full run in S19). Each class must reach the share its speedup needs on two important programs or it
     closes.
   - Scalar FP on the vector unit: dependent arithmetic is slower on IMCI (4.02 against 3.02 ticks), so only a card
     battery (S16-52, after S16-70) can reopen it. In ISO C modes with x87 math, FP stays 80-bit and cannot move; in
     `fast` modes the move changes results against x87 builds, so it follows ADR-0020 decision 8 (opt-in until the
     owner decides). S16-70 is the gate for every floating-point escape.
   - Independent outputs: already the best exact mechanism (S15-117) and S17 US2 at thread level; the one-context
     family is merged into S16-01.
   - LLM code (S18) is where scalar escape has a measured share (Qwen: vector 0.5%, x87 8.2%, scalar integer 90%);
     S18 carries it without new tickets.
   - Masked irregular lanes, IMCI synthesis and data-layout transformation have no corpus share yet; they stay in the
     research pool with this note as their reopen condition. Instruction synthesis may not take semantics from the
     Intrinsics Guide XML (ADR-0013).

## Consequences

- S16's remaining single-core tickets (S15-54, S16-61, S16-70) finish under ADR-0019. No new general single-core
  ticket starts without passing decision 3.
- ADR-0019 decision 4 (acceptance protocol) stays for those tickets. Its goal of general single-thread speed under
  `-O3` is replaced by decision 1 here.
- The S17 candidate inventory (S16-83) takes the autopar candidates from the backlog as input.
