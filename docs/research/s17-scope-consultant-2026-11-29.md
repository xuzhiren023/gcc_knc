# S17 scope and later priorities (GPT 6.2 consultant), forwarded by the owner 2026-11-29

Owner, with it: "My business case for this project depends on against running program on x64, but I will keep the
current sprint plans for now so we can have a clear scope."

Recorded as received, condensed. The lead's adoption is in `docs/sprints/SPRINT-17.md` (checkpoint 3 and exit) and
CURRENT_STATE.

- **Decision.** Keep S17 as planned: Milestone B, the committed SpMV and scratch-array mechanisms, the Gauss-Seidel
  decision at checkpoint 3. Do not extend S17 to every remaining population B program.
- **Numerics.** S16-70 (about 0.1%, at most 0.7%) weakens numerical relaxation as a general strategy. Keep ADR-0003;
  honour standard GCC options when users authorize reassociation.
- **Checkpoint 3 evaluates:** integrated Milestone B results; actual automatic acceleration from the two committed
  mechanisms; Gauss-Seidel feasibility and remaining effort; population B against the 1.5x indicator; generality and
  time coverage per transformation; remaining correctness and release blockers. Forecasts are conditional, not
  guarantees or ceilings. Gauss-Seidel is prioritized only if a general dependency-preserving mechanism fits a bounded
  budget; if it needs a major new framework, keep the prototype and defer.
- **Remaining candidates, provisional order (S16-83 decides):** IS histogram privatization; tramp3d alias/accessor
  analysis; EP exact ordered map-and-fold; MilkyWay attribution; Bullet irregular dependences. Judge each on
  whole-application saving, population B contribution, cross-program applicability, correctness risk, complexity and
  card time. A fixed-tree FP reduction under relaxed options and an exact ordered reduction are separate numerical
  contracts and separate comparisons.
- **Scope.** At checkpoint 3 at most one additional mechanism may join S17: feasibility already shown, meaningful
  application gain, no delay to Milestone B, bounded implementation and validation, no material delay to S18.
  Otherwise the rest goes to a dedicated later advanced-autopar sprint. Reaching 1.5x is not a reason to stop at once;
  missing it is not a reason to continue indefinitely.
- **Counting.** Keep the owner's generality rule. Define the required corpus-time coverage before evaluating a
  candidate. Report the unfiltered frozen population B geomean separately from the qualified indicator. Never drop
  programs or change the population.
- **S17 ends when:** Milestone B passes its activation gate; committed Milestone C mechanisms are implemented and
  validated or formally dispositioned; the integrated compiler has a full performance assessment; remaining
  opportunities are ranked by evidence; further work needs a new approved objective.
- No additional tickets before S16-83 and checkpoint 3. Based on reports only.
