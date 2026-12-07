# Single-core optimization policy advice (GPT 6.2 consultant), forwarded by the owner 2026-11-29

Owner: "I asked gpt consultant to review our single core optimization road trip. Here's its advice. Please review it
and adopt it for what you see fits, also cleanup the backlog with updated project principles."
Adopted as ADR-0024 (with the lead's notes there). Recorded here as received, lightly condensed.

---

Retire dedicated general single-core optimization sprints for now. Future single-core work should be driven by
demonstrated application bottlenecks rather than a backlog of theoretically promising techniques.

The lead's report shows a clear pattern. S4-S13 introduced major architectural capabilities with substantial gains.
S14-S15 increasingly corrected individual application regressions. In S16 diminishing returns became evident: only
two of eleven stories delivered proven default improvements, both around 1%. This does not prove single-core
performance is near the hardware limit. It shows the current approach to discovering and implementing single-core
optimizations yields diminishing returns.

## 1. Future development policy

| Work category | Future treatment |
|---|---|
| Compiler correctness, ABI and scheduling defects | Continue as mandatory maintenance |
| Automatic parallelization | Principal development priority in S17 |
| Single-core optimizations that improve whole-card execution | Integrate into parallelization work |
| Scalar performance regressions against GCC 5.1.1 | Targeted investigation and correction |
| Large isolated kernel gains | Retain as opt-in until real application benefits are demonstrated |
| Unexplored single-core optimization ideas | Research backlog, not automatic sprint commitments |
| Profile-guided optimization (PGO) | Retain as a standard user-authorized option; investigate the reported 19-21% gains selectively |

## 2. Backlog ideas worth retaining (candidates for investigation, not instructions to implement)

| Ticket | Mechanism | Reason |
|---|---|---|
| S16-39 | Measured vector share | Establishes where SIMD acceleration is actually missed |
| S16-38 | Thread-density-specific scheduling | Connects single-core efficiency with whole-card execution |
| S16-01/02 | Interleaving independent outputs and x87 rows | Instruction-level parallelism while preserving arithmetic order |
| S16-03 | Compare/branch pairing | Scalar and branch-heavy workloads, if pairing losses are demonstrated |
| S16-16 | Targeted PGO and inlining | Existing results suggest worthwhile user-authorized potential |
| S16-70 | Historical x87 rounding cost | Resolves an outstanding question about numerical restrictions |

## 3. Entry gate for future single-core tickets

Every new performance ticket demonstrates at least one of: a plausible 5% or greater end-to-end improvement on an
important application; a smaller improvement across a substantial workload population; correction of a reproducible
regression against legacy GCC; removal of a measured bottleneck in automatically parallelized code. Before
implementation, establish the affected execution-time share, available headroom and the smallest decisive
experiment. Correctness fixes are exempt.

## 4. Close the measurement gap

M5 and M6 lack accepted whole-program scores. Establish a consolidated benchmark result for the integrated compiler
rather than accumulating isolated results. Distinguish scalar-only, single-worker SIMD and automatic whole-card
performance. The suite-weighted 1.09x (-O2) and 1.15x (-mphinix) are more representative of broad performance than
the kernel-heavy M4 2.19x, but each keeps its configuration and limitations.

## 5. Sprint sequence

| Sprint | Principal objective |
|---|---|
| S17 | Profitable automatic parallelization and broader parallelism discovery |
| S18 | LLM acceleration, as previously planned |
| S19 or later | Integrated application profiling and bottleneck-driven optimization |
| Long-term research | Software-driven out-of-order execution, advanced speculation, remaining scalar opportunities |

Provisionally allocate no more than 10-20% of development capacity to single-core research until profiling shows it
deserves more. This is a proposed allocation, not a performance-derived optimum.

Overall: much of the readily accessible single-core benefit from the approaches investigated so far has been
harvested; single-core potential is not necessarily exhausted. Let whole-card execution reveal where the remaining
potential matters: ask an agent why a particular automatically parallelized application is still slow, then
optimize the responsible mechanism.
