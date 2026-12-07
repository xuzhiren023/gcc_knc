# S16-267: pipeline prototype on S3 dens.F90:646, round 1 (outer loop and stage-profile harness)

Date 2026-12-05. No compiler change, no held-out unit. The card job is staged, not run (`LEAD-REQUEST-1.md`).

## 1. The outer loop around dens.F90:646 is refused, so the pipeline is still needed

- Nest: `loop_over_neigh` (646, in `get_density_sums`) is called per particle i from `compute_cell`, which is called per cell from `over_cells: do icell=1,int(ncells)` (`dens.F90:299`, `densityiterate`). That 299 loop is the one Phantom runs under `!$omp do schedule(runtime)`.
- S16-148 ledger (`.work/_shared/S16-148/wave0/ledger.tsv`, S3 rows): line 299 is serial in both arms, `missed: couldn't vectorize loop` and no `parallelizing` note. Line 646 is `unsupported control flow in loop`.
- Parloops dump (installed `gcc-knc-16.2.0-5`, `-O2 -march=knc -mphinix -ftree-parallelize-loops=2 --param=parloops-min-per-thread=2 -fdefault-real-8 -DPERIODIC -DIND_TIMESTEPS -fdump-tree-parloops2-details`, Phantom module dir from the S16-148 L build): in `densityiterate`, loop 2 (the `icell` loop) is "not innermost", then `FAILED: number of iterations not known`. The trip count is `ncells`-1 under the assumption `ncells != 2147483647` (`int(ncells)` and a 32-bit do index), and parloops accepts only an unconditional count. That is the first refusal, and it is shallow (a Fortran DO index cannot overflow).
- It is not the only one. The body calls `get_neighbour_list`, `start_cell`, `compute_cell`, `finish_cell`, `compute_hmax`, `write_cell` and loops `do while (.not. converged)`. They write `listneigh`, `xyzcache` and the `cell` record, which are per-thread scratch only because the OpenMP clauses say so. Without S16-111 (call effects) and the aggregate-privatization ticket, autopar cannot prove those iterations independent, and the `do while` with re-entry into `get_neighbour_list` is a second exit structure. So fixing the trip count alone would not make the loop legal.
- Conclusion: autopar cannot take the outer loop of S3 today, and not by a one-line fix. The pipeline is not made unnecessary by form (a) for the serial S3 build. Site stays S3 `dens.F90:646`. `force.F90:1223` has the same outer shape (`over_cells`, calls, per-thread scratch), so it would be refused for the same reasons and is not a better fallback; N1 `force.c:657` with the cross-loop cut stays the next site.

## 2. Hot-loop facts that change S16-266's description

- `isizeneighcache = 0` (`dens.F90:100`): the neighbour cache `dxcache` is never used, so there is no stage-1-private cache and no second-pass path. Every list entry recomputes dx, dy, dz and rij2 from the cell cache `xyzcache` (`isizecellcache = 1000`).
- Most list entries fail `q2i < radkern2` (cell-level lists hold roughly 2 to 8 times the number inside 2h). Rejects need only dx, dy, dz, wrap, rij2, q2i. This makes stage 1 hold the filter for every entry, and stage 2 only the accepted ones. A 50/50 split is therefore not obvious; the profile decides.
- get_kernel is the cubic M4 with branches (`kernel_cubic.f90:34`), no table.

## 3. Harness (`.work/_shared/S16-267/dens_stage.c`)

- Transcribes `get_density_sums` (hydro, no gravity, no MHD, no radiation, no APR, `getdv` and `maxdvdx` on) in C double, plus two staged versions that write a record array in stage 1 and fold in stage 2, same iteration order. Reference and both cuts run on every particle; `rhosum` (19 sums) is compared bytewise and the accepted counts are compared.
- Cut 1 (late): stage 1 = positions, wrap, filter, sqrt, kernel, type and mass lookups, run vector, velocity difference; stage 2 = the adds and the 15 products. Record 88 B.
- Cut 2 (early, S16-266's payload): stage 1 = positions, filter, sqrt, kernel; stage 2 = type and mass gathers (`iphase(j)`, `vxyzu(:,j)`), run vector, adds. Record 56 B.
- Input: generated, not the real neighbour list. 28^3 jittered lattice particles (21,952), h = 1.2 dx within 5%, cells of 2x2x2 in cell-major order, list = the lattice points within the cell sphere grown by 2 hmax (`sphere=1`, about 159 entries per particle, about 62 inside 2h) or the grown box (`sphere=0`, 511 entries). Real Phantom lists come from the kd-tree and leaf size is larger; these two bracket the reject share but are not measured Phantom data.
- Timing: `rdtsc` around each stage per particle, rdtsc overhead subtracted, best of 5 sweeps, pinned to cpu 1.
- Host check only (x86 `gcc -O2`, nx=16): bytes identical for both cuts, in all three configs. The host split is not a prediction for KNC; it shows the stage 1 filter share depends strongly on the list shape (sphere 78% / 51% for cut 1 / cut 2 stage 1; box 86% / 68%; density-only above 90%). If the card agrees, stage 1 exceeds 70% for cut 1 and the ticket's stop rule applies; cut 2 is the one to watch.

## 4. Next

- Lead runs `LEAD-REQUEST-1.md` (one core, `.work/_shared/S16-267/card.stdout`). If `longer_share` is 70% or less for either cut in the main block (sphere list, getdv=1), round 2 adds the queue arms (spin queue from S16-251: one thread, two cores, two contexts of one core) with that cut. If both cuts exceed 70%, S3 `dens.F90:646` is killed at the profile stage and the next site is N1 `force.c:657`.
- Not proven: all real-list counts and every KNC number.

## 5. Round 2: card profile result and the real-list measurement

- Card profile (LEAD-ANSWER-2, `.work/_shared/S16-267/card.stdout`), bytes identical everywhere. Main block (sphere list, 62 of 159 accepted, getdv on): original 47,232 ticks per particle (about 35 us); cut1 longer stage 72.6% (over the 70% gate), cut2 57.0%, staging overhead 1.04x. Box list (62 of 511): cut2 76.8%. Density only (getdv off): cut2 82.4%. So cut2 passes only if the real accepted fraction is above about 0.2 (linear read between the two lists).
- Real list shape: not measured. No host Fortran compiler exists in this environment, so the instrumented S3 is a card build: `dens.F90` with counters in `get_density_sums` (list length, entries inside 2h, accepted), relinked into `phantom_instr`, run on sedov with tmax 0.01 as `compare.sh` does. Staged as `LEAD-REQUEST-2.md` (one core, short). The pipeline arms are not built yet: they depend on this number (pass: accepted fraction at least about 0.2 and getdv on in the real run; fail: stop at S3, next site N1 `force.c:657`).
- Not proven: the real list shape; all pipeline timings.

## 6. Pipeline arms prebuilt (owner's wider-pipeline addition)

`.work/_shared/S16-267/dens_pipe.c` (staged as job B of `LEAD-REQUEST-2.md`): original, cut2 on two cores and on two contexts of one core through a spin ring with depth 4 (and 2), plus a cut1 pair and two wide arms. Wide arms: 2 producers + 2 consumers and 3 + 2. Each particle's list is split into contiguous slices (stage 1 has no carried state); each consumer owns a fixed subset of the 19 rhosum components (10 and 9) and adds in original list order, so FP order is unchanged. Wide arms use cut1 records (producers carry everything but the adds) because with cut2 every consumer would repeat the gathers. Handoffs per particle: one publish per producer, and every consumer reads every producer's slot (2p2c: 2 publishes, 4 polls; 3p2c: 3 and 6). The list shape is dialed by four generated shapes (accepted fraction about 0.39, 0.25, 0.16, 0.12), so the arms do not wait for job A. One-way publish latency by ping-pong is printed too. Host check only: bytes identical in all arms. Card timings pending.

## 7. Round 4: job B result and the real-shape arms

- Real list (job A, 120,000 calls): 545 entries per particle, 6,870,229 accepted of 65,458,245, fraction 0.103. cut2 would be about 78% in stage 1: fails the 70% gate as predicted; the two-stage arms (c2-core 1.04 to 1.07x, c2-sib 1.04 to 1.20x, c1-1p1c 0.77 to 0.88x) are settled and dropped.
- Job B (all 25 arms byte-identical): wide arms pay, and more as the list loosens: c1-3p2c 1.57x (0.39), 1.74x (0.205), 1.88x (0.152), 1.87x (0.121). Consumers spun far more than producers, so producers are the limit. One-way publish: 267 to 544 ns to another core, 17 to 21 ns to a sibling. Ring depth 2 versus 4: no difference.
- Round 3 harness: `dens_pipe.c` now takes `hfac`, `extra`, `mextra` and a list capacity of 640, so a list of about 545 with 56 accepted is generated (`hfac=1.175 extra=1.75 mextra=2`). Arms are k producers with 1 or 2 consumers for k = 3, 4, 5, plus the sibling-context variants (k producers on k contexts of one core) for k = 3, 4; speed-up per core used is printed. Host check at nx=16 (list 551, 0.103): all arms bytes identical; host numbers are not predictions. Staged as `LEAD-REQUEST-3.md`; card timings pending.

## 8. Round 5: results of all three jobs, whole-program estimate, conclusion

**Jobs.** A: real S3 list, 545 entries per particle, 0.103 accepted (120,000 calls). Profile (one core, bytes identical): cut2 longer stage 57% on a 159-entry list, 76.8% on 511, about 78% on the real shape: the plain two-stage cut fails the 70% gate. B (generated shapes, spin ring): two stages 1.04 to 1.20x (c2-core, c2-sib), cut1 pair 0.77 to 0.88x, c1-3p2c 1.57x (0.39 accepted) rising to 1.87x (0.121). C (real shape 551 / 0.102, then 511 / 0.121; all 20 arms bytes identical):

| Arm | Speed-up real | 511 | Cores | Per core (real) |
|---|---:|---:|---:|---:|
| 3p1c | 2.12 | 1.95 | 4 | 0.53 |
| 3p2c | 2.04 | 1.88 | 5 | 0.41 |
| 4p1c | 2.71 | 2.61 | 5 | 0.54 |
| 4p2c | 2.60 | 2.52 | 6 | 0.43 |
| 5p1c | 2.86 | 2.60 | 6 | 0.48 |
| 5p2c | 2.71 | 2.49 | 7 | 0.39 |
| 3p1c-sib | 1.14 | 1.09 | 2 | 0.57 |
| 4p1c-sib | 1.13 | 1.10 | 2 | 0.57 |

Publish one way: 16 to 21 ns to a sibling context, 269 to 476 ns to another core. Ring depth 2 or 4 makes no difference. Handoffs per particle: k publishes and k x C consumer polls (3p1c: 3 and 3).

**Why.**
- Sibling producers lose (about 1.1x on 2 cores): stage 1 is compute-bound (sqrt, divide, kernel branches, x87-style scalar double on KNC), and the contexts of one core share one issue pipeline, so more contexts do not add throughput; the 0.57 per core is one core's worth of two-context overlap.
- The second consumer loses in every case: the consumer stage is only the adds (cut1 stage 2 is about 14 to 27% of the original), so splitting it by accumulator adds a second poll of every producer slot and a core, and the producers stay the limit.
- Plateau: the producers' wall time falls as 1/k, but the single consumer must read k slots per particle and fold every accepted record; at k = 5 it is the limit (spins 20M in the consumer, producers wait on a full ring). 4p1c is the best value per core (0.54), 5p1c the peak (2.86x).

**Whole-program estimate.** S16-149 `programs.tsv`, S3: target CPU 34.28 s (confirm run; 34.45 s screen). The loop `dens.F90:646` is 13.18 s of it (38.4%, S16-266). Saved time = 13.18 x (1 - 1/s): 4p1c (s = 2.71): 8.3 s, program 34.28 / 25.96 = **1.32x**; 5p1c (s = 2.86): 8.6 s, program **1.33x**; on the 511 shape 4p1c 2.61x gives 1.31x. Pass gates: loop at least 1.25x met by 2.1 to 2.9x; program at least 1.05x met by a wide margin (even the weakest wide arm, 3p1c at 2.12x, gives 1.25x).

**What this does not show.**
- Cost in cores: 4p1c uses 5 cores for 2.71x on the loop (0.54 per core). Phantom's own parallel arm already runs the outer loop (`over_cells`) across cores, so this pipeline is for a serial run or spare cores: if all cores are busy with the outer doall, the pipeline is a worse use of cores (per-core efficiency about 0.5 against about 1 for the doall).
- The harness is a generated list in cell-major order (8 particles per cell, lattice jitter), a transcription of the loop in C double, whole-sweep wall time with the ring; Phantom's real neighbour memory pattern and the other loops in the program are not included. The program number assumes the 13.18 s is entirely this loop at the same per-particle cost as the harness's original arm (one particle is about 75 us at 100k ticks in the harness, consistent with the profile). Not run on the real Phantom.

**What a compiler form (S16-184 form d) would need.** k-way round-robin producers and one ordered consumer, selected from the loop's structure:
1. Split the iteration range of the inner (neighbour) loop into k contiguous slices per outer iteration (stage 1 has no carried state across neighbours: filter, kernel, gathers are pure reads).
2. Stage 1 per slice emits the accepted records (values the folds use) into a per-producer ring slot; stage 2 is the ordered fold over all records in slice order, preserving the FP order and the output bytes (verified here on 19 accumulators).
3. A legality test: no store in stage 1 that stage 2 reads, no call with effects, the fold is the only loop-carried part (S16-111 call effects for any calls in the body).
4. A profitability test: stage 1 share at least about 70%, per-particle work of tens of microseconds so that a ring publish (0.27 to 0.48 us across cores) is small, and k chosen near 4, with one consumer.
5. Runtime: a pinned worker team with a spin ring (S16-251 spin queue), depth 2 to 4. These are research conclusions, not an implementation plan.

Status: the prototype passes (loop 2.7x and program 1.3x estimated, serial S3 on 5 cores); card evidence is on the harness, not on Phantom.
