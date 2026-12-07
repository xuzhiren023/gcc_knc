# S16-266: pipeline stage-split census of the 12 hottest control-flow-refused serial loops

Date 2026-12-05. Research only: no card, no build, no held-out unit. Step 1 of S16-184 form (d).

## Method

- Rows: `.scratch/s184-lines.tsv` regenerated with `small_loops_ledger.py --shared ../_shared --min-s 0.05`. Filter: serial (par=0), not vectorized, `ctl`=1 (unsupported control flow), seconds descending. N6 `pamscale.c` 1330 and 1427 are excluded (S16-14/S16-181), so the 12th row is the next site down, H8.
- Bodies read from `../_shared/S16-126/corpus/serial/<P>/build/...` and `../_shared/S16-126/src/...`.
- Classes: **P/C** one-way producer/consumer (stage 1 never reads stage 2 results); **fold** ordered fold (the FP accumulation order must stay, so the fold sits whole in the consumer); **carried** carried state (next iteration reads a value the current one writes, beyond the fold); **none** (iterations independent: a doall, not a pipeline case).
- **knc-twin not used.** It checks straight-line kernels; these bodies hold calls, indirect gathers and branches whose trip counts are unmeasured. Seconds per item below are **operation-count estimates** (instructions per item, 1 context per core issuing every second cycle, 1.238 GHz), good to about 2x. Stage splits are predictions from that count; line-level stage seconds are not in S16-149 (samples sit on the loop line).
- Speed-ups use the S16-184 model on a batch of T = 10 us: conservative = T / (longest stage + 1.1 us), steady = T / (longest stage + 0.2 us, enqueue assumed). Loops that cannot pipeline show 1.00.

## Table

| # | Site (s excl) | Class | Queue payload per item | Item, est. | Split P/C | Items per 10 us | Cons. | Steady |
|---|---|---|---|---|---|---:|---:|---:|
| 1 | S3 `force.F90:1223` (13.47) | fold | neighbour index j plus pair terms: rij1, q, kernel value and gradient, softening terms, dx/dy/dz, gas flags (~12 doubles) | 0.65 us | 55/45 | 15 | 1.52x | 1.75x |
| 2 | S3 `dens.F90:646` (13.18) | fold | j, rij, wabi, grkerni, dwdhi, dphidhi, runix/y/z (~9 values) | 0.40 us | 50/50 | 25 | 1.64x | 1.92x |
| 3 | N1 `force.c:657` (10.67) | P/C | site index and 3 PBC offsets (ri, rj, rk), 20 B | 0.03 us | 65/35 | 330 | 1.32x | 1.49x |
| 4 | N8 `renderer.c:207` (3.04) | none | none: pixels independent (RNG seeded per pixel) | 5 us+ | n/a | 2 | 1.00x | 1.00x |
| 5 | N1 `force.c:674` (2.12) | carried | inner chain of #3 (`cmol->next`, `nnab`); counted inside #3 | 0.02 us | n/a | n/a | 1.00x | 1.00x |
| 6 | S1 `operator.h:197` (2.07) | none | none: cells independent (the source already has an OMP loop) | 0.3 us | n/a | 33 | 1.00x | 1.00x |
| 7 | N2 `matrix.hpp:32` (1.83) | none | none: 5-point stencil; the refusal is the `assert` in `indx` | 0.01 us | n/a | 1000 | 1.00x | 1.00x |
| 8 | N6 `pamscale.c:1420` (1.19) | fold | tuple row pointer, xp, tap weight yw*xw (3 words) | 0.065 us | 45/55 | 150 | 1.52x | 1.75x |
| 9 | N4 `pcg7.f:513` (1.15) | carried | recurrence V(N) from V(N-1), V(N-NCOL), V(N-NRC) | 0.12 us | n/a | n/a | 1.00x | 1.00x |
| 10 | G7 `hb-array.hh:441` (1.06) | carried | binary-search lo/hi per call | 0.01 us | n/a | n/a | 1.00x | 1.00x |
| 11 | G7 `hb-ot-layout.cc:1986` (0.90) | carried | scan reads glyph infos that `accel.apply` rewrites | 0.1 us | n/a | n/a | 1.00x | 1.00x |
| 12 | H8 `analysis.c:570` (0.79) | none | none: per-bin phase analysis, state is per bin (A, dA, d2A) | 0.3 us | n/a | 33 | 1.00x | 1.00x |

Count: 3 pipeline-eligible folds or P/C with credit (rows 1, 2, 3; 37.3 s), 1 duplicate-overlap fold (row 8, 1.2 s, sits in the S16-14/S16-181 function), 4 carried (rows 5, 9, 10, 11; 5.2 s), 4 none (rows 4, 6, 7, 12; 7.7 s). The 12 rows total 51.5 s.

## Notes per row

1. **force.F90:1223** (Phantom SPH force). Loop over the neighbour list of particle i; about 20 scalar accumulators (fsum, poti, dt terms) are added in list order, so the fold is ordered and stays in the consumer. Stage 1 reads j's position, h, mass and velocity, tests the pair, computes rij, q and the kernel terms; stage 2 forms the force and accumulates. Side effect to watch: `shortsinktree(j-maxpsph,i-maxpsph) = 1` (a store, stage 1 owns it, harmless). `call` sites (kernel_softening, get_stress) sit in stage 1 or 2; they need S16-111 effects first. Big body, many branches: highest payload and highest legality risk of the three.
2. **dens.F90:646** (Phantom density). Same shape, smaller: the filter `q2i < radkern2` and `get_kernel` (table lookup and interpolation) are stage 1; stage 2 is about 30 `rhosum(...) = rhosum(...) + ...` accumulations on one local array. `dxcache` is written and read only by stage 1 (second-pass cache), so no back edge. The cache hit path skips the sqrt; the split moves from 55/45 to 45/55 on the first pass.
3. **force.c:657** (moldy neighbour-cell gather). Stage 1 walks `cell[jcell]` and `cmol->next` (pointer chase, cache-miss bound, about 65%); stage 2 appends `nab[nnab]` and `reloc[nnab]`. The counter `nnab` lives in stage 2; the overflow `message(FATAL)` check also moves to stage 2. The product is consumed by the pair-force loop that follows, so the better cut is **across** loops (gather for molecule i+1 while the pair loop of molecule i runs), not inside. That is a software pipeline over the outer loop and a larger change than a queue.
4. **renderer.c:207**: independent pixels, an early return on abort. Route to tile-level parallelism; no stage split exists.
5. Inner chain of row 3. Not an extra site.
6. **operator.h:197** (OpenLB collide). Cells independent. Route S20B SIMD or an outer doall.
7. **matrix.hpp:32**: stencil; the refusal comes from `assert`. A legality fix, not a pipeline.
8. **pamscale.c:1420**: inner tap loop of the same function as 1330/1427; `accum[plane]` is an ordered fold. Predicted numbers hold but this function is owned by the fold tickets.
9. **pcg7.f:513**: forward substitution in the Cholesky preconditioner. V(N) reads V of three earlier cells; `H*V(IC)/CD(IC)` cannot be factored into a coefficient stage without changing rounding (H/CD times V), which strict FP forbids.
10. **hb-array.hh:441**: binary search; each step depends on the last compare.
11. **hb-ot-layout.cc:1986**: the skip scan could run ahead, but `accel.apply` rewrites glyph infos and `buffer->len`, so a run-ahead stage is speculative.
12. **analysis.c:570**: 240 bins per frame, each independent. A two-stage split (atan2 70%, rest 30%) would give 1.23x conservative, but the loop is a doall: two halves on two cores beat it.

## What this says about form (d)

- Real pipeline candidates are the **SPH neighbour folds** (rows 1, 2) and the **gather** (row 3). Everything else is a doall (route to outer parallelism or SIMD), carried state, or already owned.
- The 127 s ceiling in S16-184 overcounts: of the 12 hottest sites (51.5 s) only 37.3 s have a legal split, and the predicted saving on rows 1 to 3 is 12.3 s conservative to 15.6 s steady (rows 1 and 2 alone: 9.7 to 12.1 s), against a 127 s ceiling for all strata.
- Estimates are **unmeasured**: neighbours per call, instruction counts, cache-miss share. Row 2 gives 25 items per 10 us; a list of about 60 neighbours puts one batch per particle near 24 us, so one queue handoff per particle is enough.

## Go/no-go for S16-267

**GO, narrow.** Site: **S3 `dens.F90:646`** (Phantom density, `loop_over_neigh`), 13.18 s, predicted 50/50 split, 1.64x conservative and 1.92x steady on the loop (5.1 to 6.3 s saved at that site).

- Why this site: a single accumulation array, no calls in the accumulation, the cache arrays are stage-1 private, and a 50/50 split makes the predicted result less sensitive to the estimate than row 1.
- Hand prototype: copy the loop body into a standalone harness (S16-251 spin queue), stage 1 on one core and stage 2 on a second core, one handoff per particle, output bytes identical (rhosum compare). Pass 1.25x on the loop; kill under 1.1x.
- Fallback site if the density kernel does not hold: S3 `force.F90:1223` (row 1) or N1 `force.c:657` via the cross-loop cut.
- Caution: the split is a prediction. The first job of S16-267 is to count instructions per stage on the card (one profile, no pipeline yet) and stop if the longer stage exceeds 70%.
