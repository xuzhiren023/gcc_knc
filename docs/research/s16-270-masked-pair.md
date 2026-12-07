# S16-270: guarded masked pair against gather/scatter tails (killed by its card rule)

**Verdict (2026-12-05): no-go.** Pre-registered rule: the `vloadunpackl/h` + `vpackstorel/h` pair (guarded as in
S14-54) must beat the gather/scatter retry loops by more than 5% at both 1 and 4 threads per core. It loses at 1
thread, so no expanders were written and no GCC change was made.

Card run 2 (boot 36cc7bae, Turbo 1,333,332 kHz): 144 cases (families al, x, rot; n = 4..15; modes gather, pair; 1 and
4 threads), all rc=0. Raw output `.work/_shared/S16-270/run2.out`. Gain = gather ns per unit / pair ns per unit, mean
over workers; above 1 the pair is faster.

| Family | 1 thread (geomean, min-max) | 4 threads (geomean, min-max) |
|---|---|---|
| al (offset 0, no line crossing) | 0.845 (0.827-0.849) | 1.031 (1.025-1.032) |
| rot (rotating offsets) | 0.866 (0.850-0.875) | 1.139 (1.084-1.204) |
| x (every row crosses a line) | 0.877 | 1.223 (1.219-1.227) |

Guard page (`c270.mic`, run 1): `c270 PASS cases=272 bad=0`. n = 1..16 at a page end, at a page start and k = 0..15
floats before the end, with PROT_NONE neighbours and sentinels: no fault, no byte outside the object touched. The guard
is correct; it just does not pay at one thread.

Mechanism (inference from the two thread counts, not separately measured): with 4 threads per core the other threads
hide the gather/scatter retry latency, so the pair's fewer operations win; with 1 thread the guard branches and the
pair's own latency are exposed and the gather loops are faster.

Scope: serial code runs one thread per core, so the 1-thread result decides this ticket. A parallel region at 4 threads
per core could prefer the pair; that is a possible future selection rule, not part of S16-270.

Bench rows, guard program and binaries were removed from the branch; they and run2.out stay in `.work/_shared/S16-270/` (`knc-char.mic`, `c270.mic`, `run2.out`).
