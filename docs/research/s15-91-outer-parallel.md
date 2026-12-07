# S15-91: outermost independent-output parallelism with a serial/team choice (card 2026-11-22 EST)

Question (external review 2026-11-22, moonshot 1; ADR-0017): how much of the whole-card gain on pragma-free programs
comes from taking the outermost loop whose iterations own their outputs, keeping one team across adjacent loops and
choosing serial or a team size from the work, and what does current parloops miss?
Tool `tools/s15_91.py` (build, stage, collect), test `tests/tools/test_s15_91.py`. Hand sources, launcher, driver,
builds and the card job are in `.work/_shared/S15-91/` (`src/`, `build/`, `card/lead.sh`).
Card results and the verdict are in the last two sections; the sections before them were written before the run.

## Programs, arms, exactness

- Compiler for every arm: slot-1 prefix `gcc-knc-16.2.0` (GCC 93ac3be0504; its libgomp has S15-20 and S15-86),
  `-O3 -march=knc`, no fast-math flag. No held-out unit; nothing from S15-57.
- spectral-norm (benchmarksgame C, pragma-free) at n = 100, 300, 1000, 3000; `rows` (written for this ticket:
  y = A x over m rows of n, x = B y, K times, in-order sum per row) at 200x50, 2000x500, 48x200000, 16000x1500 and
  one overlapped call (x and y overlap legally: the guard must fall back); NPB-CG class A (the M5 development unit,
  built without `-fopenmp`).
- Arms: `ser`; `par60/120/240` (`-ftree-parallelize-loops=N`); hand source with a fixed team `h1/4/15/60/120/240`
  (one `omp parallel` kept across all row loops, worksharing loops with barriers inside); `h0` (the hand binary's
  serial clone: never enters libgomp); `h0nb` (h0 with `OMP_PROC_BIND=false`); `r60` (spectral: one region per row
  loop, as parloops outlines it); `disp` (run-time choice).
- `ser` and `par*` are the unmodified sources plus one output hook after the last loop (final vectors to a file when
  `S91_DUMP` is set). Parloops takes the same 7 loops in spectral-norm with and without the hook.
- Exactness, per key: launch 0 of each arm dumps the final vectors (spectral u, v; rows x, y; CG x, z, p, q, r) and the
  card compares the bytes with `ser`'s; every launch's result lines must equal `ser`'s (NPB timing lines dropped).
  `collect` lists a difference as BUG and missing output, verdict, serial reference or staged arm as UNVERIFIED,
  first, and gives neither a speedup. Hand arms are also compared with `h0` (column "vectors against h0").
- Host check of the pipeline (Cygwin gcc, SSE, 12 threads; not a KNC result): the rows plan ran through the same
  driver and launcher; every hand arm's bytes equal serial's, the overlapped call reports `fallback=overlap`.

## What current parloops does (host, `-fdump-tree-parloops2-details`, N = 60)

| loop | verdict | dump line |
|---|---|---|
| spectral-norm row loops (inlined into `main`, 4 per iteration) | parallelized, outer | "SUCCESS: may be parallelized" |
| the same loops in the out-of-line functions | refused | "FAILED: data dependencies exist across iterations" (`u`, `Au` may overlap; no run-time check) |
| rows `mul` row loops | refused | "FAILED: cannot analyze data dependencies" / "data dependencies exist" (x, y may overlap) |
| rows `fill` | parallelized, outer | pure function of the indices |
| NPB-CG sparse row loops (q = A.p, r = A.z) | refused | "evolution of offset is not affine" on `p(colidx(k))`, a read |
| NPB-CG dot products, spectral final sums | refused | "FAILED: it is not a part of reduction" (in-order FP sum, kept) |
| NPB-CG vector updates | refused | "data dependencies exist" (allocatable module arrays) |

So parloops already picks the outermost independent loop when it can prove independence at compile time; it has no
disjoint-range guard, treats an indexed read as a dependence, makes one region per loop with a fixed N, and decides
serial or parallel from the iteration count alone (an outer loop runs parallel from 2 x N iterations,
`tree-parloops.cc`). In NPB-CG it takes 13 loops, none in `conj_grad` (S15-83: 27.9 s serial, 30-37 s parallel).

## Finding before the card run: x87 rounding points

Scalar `double` code on KNC is x87 (80-bit registers, FLT_EVAL_METHOD 2). The compiled serial programs round a value
to 53 bits only where it is stored, so "the same arithmetic" depends on code generation:

- spectral-norm and the CG sparse row sum: one scalar x87 sum per row, one store per row; the hand loops compile to
  the same sequence (`fldz` ... `faddp` ... `fstpl`), so rows are safe to compute on any worker.
- rows and CG's dot products: products come from a vector multiply (rounded to 53 bits), the in-order adds are x87;
  which elements take the vector path follows the loop bounds. These loops are left as serial code in the hand CG.
- NPB-CG `conj_grad`: serial keeps `rho0` on the x87 stack across the sparse row loop (80 bits). Any call there (a
  fork is a call) spills it as a double: `fstpl 128(%rsp); call`. A `real(10)` copy does not help, GCC narrows it
  back to the double; the hand arm therefore keeps it in a volatile `real(10)` (`fstpt` / `fldt`). `alpha` and `beta`
  are then rounded where serial rounds only the copy its vector loops broadcast; the scalar remainders that would
  see the difference run zero iterations for 14,000 rows.

Consequence for a compiler pass (S15-88): outlining a region in an x87 function moves rounding points for every FP
value live across the fork, and GIMPLE cannot express "this double still has 80 bits". Either such values are carried
in XFmode by the pass, or the shape is refused. The CG comparison on the card tests the hand version of that rule; if
its bytes differ from `ser` but equal `h0`, the fork's rounding is the cause, not the parallel rows.

## Model (deep tier; inputs from `knc-machine.yaml` and card captures; predictions, not measurements)

```text
Region / work / share p: the row loops. spectral: 40 loops of n rows x n iterations; p = 98.5% at n = 1000 (S15-83:
  2.138 s, launch about 6 ms, 53 ns per iteration measured). rows: 2K loops + 2 fills. CG: 26 row loops per
  conj_grad, 16 calls; solve 23.1 s, init 4.8 s of 27.9 s (S15-83); row loops about 95% of solve (estimate).
Hardware / profile / compiler: 7120, full (60 cores, 4 threads each), ECC off, Turbo off; gcc-knc-16.2.0 slot 1.
Accounting unit / time unit: one launch / ms. Uncertainty: factor 2 on per-iteration work and on thread creation.
```

| Term | Formula | Inputs | Source | Evidence |
|---|---|---|---|---|
| Serial work W | iterations x c | c: spectral 50 ns (x87 divide 39.25 ticks + multiply, add, index code at 1.232 GHz), rows 4 ns per multiply-add and 3 ns per fill, CG 13 ns per nonzero | x87_dependency, characterization_tsc_clock; S15-83 gives 53 ns for spectral | R / E |
| Team throughput s(T) | T up to 60; 60 + 0.7 (T - 60) up to 120; 102 + 0.15 (T - 120) | second thread of a core +0.7, third and fourth +0.15 | thread_issue_interval (one context issues every second cycle); x87 divider shared per core (37.94 ticks) caps spectral near 104 | E |
| Region entry or barrier r(T) | 5 + 0.55 T us | 13 / 46 / 131 us at 16 / 60 / 240 | S15-86 card table (S15-85 probe) | R |
| Thread creation | 0.44 ms x (T - 1), once | | S15-17 shrink-grow | R |
| libgomp start-up L | about 27 ms per launch of any binary linked to libgomp | S15-83 n = 100: 53.6 / 53.6 / 52.0 ms at N = 60 / 120 / 240 against 26.1; 100 rows is under 2 x N, so no team was created | S15-83 capture | inference; `h0` - `ser` measures it, `h0nb` splits it |

T_pred(T) = launch + L + W / s(T) + regions x r(T) + creation(T); no lower bound is claimed (runtime protocol).
The dispatch (`src/s91_team.h`) takes the T in {serial, 4, 15, 60, 120, 240} (not above the CPUs in the mask or the
shortest loop's rows) that minimizes the last three terms, from the work the region shows at entry (trip counts times
the static per-iteration estimate above; CG: the 26 loops of one `conj_grad`). Constants were fixed before any run.

| key | W (model) ms | predicted row-loop ms at serial / 4 / 15 / 60 / 120 / 240 | dispatch picks |
|---|---:|---|---|
| spectral-100 | 20 | 20 / 6.6 / 8.0 / 27.8 / - / - | 4 |
| spectral-300 | 180 | 180 / 47 / 19 / 31 / 57 / 112 | 15 |
| spectral-1000 | 2000 | 2000 / 502 / 140 / 61 / 75 / 127 | 60 |
| spectral-3000 | 18000 | 18000 / 4502 / 1207 / 328 / 232 / 261 | 120 |
| rows-small | 1.7 | 1.7 / 2.0 / 6.8 | serial |
| rows-mid | 166 | 166 / 43 / 18 / 30 / 57 / 112 | 15 |
| rows-wide (48 rows one way) | 826 | 826 / 208 / 62 | 15 |
| rows-large | 1680 | 1680 / 421 / 118 / 55 / 70 / 122 | 60 |
| cg-A (per conj_grad) | 626 | 626 / 158 / 48 / 37 / 60 / 114 | 60 |

Falsifiable predictions:

- spectral-1000: `h60` about 6 + 27 + 61 = 95 ms against 147 ms for `par60` (S15-83). `r60` - `h60` is 40 fork/joins
  against 40 barriers (about 2 ms); `par60` - `r60` is parloops' code or schedule; the rest of the gap is L and thread
  creation, which grow to 52 and 105 ms at 120 and 240 (S15-83: 217 and 229 ms). Rejected if `h60` is above 130 ms.
- spectral-100: `h0` is about 27 ms slower than `ser` although it never starts a thread. If so, the 5% rule for
  small inputs fails for any binary linked to today's libgomp whatever it chooses, and S15-88 needs a cheaper or
  lazy start-up first. Rejected if `h0` is within 2 ms of `ser`.
- Whole program over 2x: spectral from n = 300 up, rows-mid/wide/large, CG (init stays serial: at most 27.9 / (4.8 +
  1.5) = 4.4x). CG init is `makea` (a random sequence and per-row insertion, not an independent-output loop) plus one
  untimed `conj_grad`, whose row loops the hand arm does run in the team.
- memory traffic is not in the dispatch: rows-large streams 384 MB per sweep, so its `h120`/`h240` may not follow s(T).

## Card job (lead)

`.work/_shared/S15-91/card/lead.sh`: three `card_run --benchmark --threads 240` jobs (spectral, rows, cg), about 20
min each; launch 0 of each arm verifies, then 3 timed launches in rotated order. Then
`python tools/s15_91.py collect .work/_shared/S15-91/card/out/*.txt` prints bugs first and, per key and arm, median
seconds, speedup over `ser`, CPU seconds, chosen team, NPB init and solve seconds, and the dispatch against the best
fixed arm. Verdict rule (review): promote a pass if rows-large or CG (unseen by the constants) gains over 2x, the
small cases stay within 5% of `ser` and `disp` is within 5% of the best fixed arm; kill a shape whose hand team
misses 2x. Break-even work per call is read from the fixed arms across the four spectral sizes.

## Results (card 2026-11-22, 7120, ECC off, Turbo off; captures `.work/_shared/S15-91/card/out/`, table `report.md`)

**Exactness: 0 arms differ or are unverified.** Every arm's result lines and final vector bytes equal `ser`'s on all
10 keys, including the overlapped call (`fallback=overlap`, serial clone) and NPB-CG: all hand arms' x, z, p, q, r
(560,000 bytes) equal `ser` and `h0` with `rho0` carried in the volatile `real(10)`. The variant that lets the call
round `rho0` was not run, so the predicted difference is not measured.

Median of 3 timed launches, seconds (speedup over `ser`); CPU seconds in `report.md`:

| key | ser | par60 | h0 | h4 | h15 | h60 | h120 | h240 | r60 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| spectral-100 | 0.0250 | 0.0515 (0.48) | 0.0521 | 0.0383 (0.65) | 0.0392 | 0.0534 | 0.111 | 0.159 | 0.0539 |
| spectral-300 | 0.196 | 0.0673 (2.9) | 0.223 | 0.0849 | 0.0578 (3.4) | 0.0673 | 0.109 | 0.167 | 0.0680 |
| spectral-1000 | 2.130 | 0.149 (14.3) | 2.160 | 0.608 | 0.206 | 0.133 (16.0) | 0.158 | 0.188 | 0.143 |
| spectral-3000 | 18.23 | 0.424 (43.0) | 18.23 | 4.96 | 1.37 | 0.441 (41.3) | 0.457 | 0.429 | 0.387 (47.1) |
| rows-small | 0.0077 | 0.0515 (0.15) | 0.0346 (0.22) | 0.0357 | 0.0377 | 0.0566 | 0.143 | 0.181 | |
| rows-mid | 0.339 | 0.307 (1.1) | 0.368 | 0.123 | 0.0680 (5.0) | 0.0811 | 0.139 | 0.160 | |
| rows-wide | 2.057 | 1.699 (1.2) | 2.100 | 0.562 | 0.206 | 0.115 (17.9) | 0.156 | 0.225 | |
| rows-large | 3.695 | 2.092 (1.8) | 3.737 | 0.970 | 0.298 | 0.166 (22.3) | 0.177 | 0.204 | |
| cg-A whole | 31.14 | 28.15 (1.1) | 34.19 | 12.28 | 6.16 | 4.28 (7.3) | 4.08 | 3.99 (7.8) | |
| cg-A init / solve | 4.94 / 26.19 | 4.87 / 24.27 | 4.99 / 26.48 | 3.81 / 8.44 | 3.44 / 2.98 | 3.33 / 0.87 | 3.32 / 0.65 | 3.33 / 0.59 | |

- **Where parloops stands.** On spectral-norm it is within 11% of the hand team at the same N (n = 1000: 149 against
  133 ms; n = 3000: equal), so loop choice is not what it misses there. It misses: (1) legality: rows `mul` and CG's
  sparse rows are refused, 1.1-1.8x against 5-22x and 7.3x by hand, while its workers spin (CG par60 253 CPU s for a
  28 s run that is 1.1x; rows-mid 14 CPU s for 0.3 s); (2) team size: fixed N, serial under 2 x N rows (par240 at n = 300 runs
  serial, 0.88x; h15 beats par60 by 16% there); (3) start-up, next point.
- **libgomp start-up is 27 ms per launch.** `h0` never starts a thread and is 27.1 ms slower than `ser` at
  spectral-100 and 26.9 ms at rows-small; `par60/120/240` at n = 100 equal `h0` (51-52 ms); `OMP_PROC_BIND=false`
  does not remove it (51.8 ms). Prediction confirmed; cause is S15-94's.
- **One team across the loops buys nothing measurable**: `r60` (40 fork/joins) against `h60` (40 barriers) is 143 /
  133 ms at n = 1000, 68 / 67 at 300, and faster at 3000 (387 / 441). libgomp's pool already keeps the team.
- **One-time team cost** (spectral-100, hT - h0 plus the work saved): 0.5 / 4.8 / 20 / 78 / 126 ms for 4 / 15 / 60 /
  120 / 240 threads (model 1.3 / 6 / 26 / 52 / 105). Break-even total row-loop work against the serial clone: about
  0.6 / 5 / 20 / 78 / 126 ms; 60 passes 15 near 300 ms (n = 300, W = 171 ms: h15 wins; rows-mid, 330 ms: h15 still
  wins; n = 1000: h60). Against plain `ser` add the 27 ms: a team of 4 breaks even near 38 ms of work.
- **Above 60 threads there is no gain** on spectral (shared divider) or rows-large; CG's solve goes 0.87 to 0.59 s but
  the whole run gains 7% for 2.7x the CPU. This agrees with S15-83's N = 60.
- **Model misses.** `h60` at n = 1000 is 133 ms against 95 predicted (and my 130 ms rejection line): after start-up
  and creation the row loops take 80 ms against 35 ideal (44% efficient; 78% at n = 3000). Not fork/join (r60 is the
  same); unexplained. A team of 1 costs 7-8% on spectral (`h1` 2.32 against 2.16 s: the outlined loop is slower),
  0% on rows. CG's whole-run bound (4.4x) was wrong: init also drops (4.94 to 3.33 s), and is now 78% of the run.
- **Serial CG launches are bimodal** (`ser` 29.7-31.1 s and one 50.1; `h0` up to 61.7; par240 up to 73): medians used.
- **The `disp` arm is not a test of the rule.** It picked 4 on every key: `s91_team.h` read the calling thread's
  mask, and libgomp had already bound the initial thread to its core place (4 CPUs). A runtime must count the place
  list. `disp` equals `h4` within 3%, so the choice itself costs nothing. Replaying the rule with 240 CPUs on the
  measured fixed arms (not a run): best arm or within 1% on 6 of 9 keys; spectral-3000 picks 120 (+6%), CG 60
  (+7% against h240), rows-wide 15 (+79%: the cap by the shorter loop's 48 rows is wrong).

## Verdict (ticket gates)

1. Unseen large case over 2x whole program: **met** (rows-large 22.3x, rows-wide 17.9x, NPB-CG 7.3x at 60 threads,
   exact bytes).
2. Small case within 5% of serial: **not met**. spectral-100 is +53% at best (h4) and rows-small +350%, all of it the
   27 ms start-up; without it the serial clone equals `ser` (arithmetic, not a run).
3. Dispatch within 5% of the best fixed team: **not shown** (arm invalid; the replay misses on 3 of 9 keys).

No shape is killed: every hand team passes 2x from 170 ms of row-loop work up. The pass is **not promoted yet**. What
S15-88 can take from this: N = 60 as the ceiling; serial below a few ms of region work, 4-15 threads up to about
300 ms; region per loop is enough; a run-time disjoint-range guard and "indexed read is not a dependence" are what
unlock rows and CG; values live across the fork in x87 code must be carried at 80 bits; and gate 2 waits for S15-94.
A rule tuned on these numbers needs ADR-0017's sealed set before it is believed.
