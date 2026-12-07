# S15-44: why `--param=knc-threads-per-core=1` helps some serial programs and hurts others

Status 2026-11-20: analysis complete from the assembly and knc-twin. The mechanism check ran (lead,
15:50-15:53 EST, section "Mechanism check: result"). It supports the attribution, with two corrections:
MG's timed region loses 0.39 s more than `norm2u3` explains, and STREAM's Add/Triad lose 2.2%. The rule's
own card A/B needs a GCC build: the follow-up ticket text is at the end.

## Conclusion

1. **The losses have one cause: the vectorizer's memory-bridge cost.** At density 1 the
   `vec_to_scalar`/`scalar_to_vec` cost doubles (`CEIL (12, MAX (2, tpc))`: 3 at 4 threads, 6 at 1;
   `i386-knc.cc` `ix86_knc_vector_cost`), while every other vector cost stays the same. That rejects
   in-order FP reductions (the vector loop adds its eight lanes through a stack slot) and strided stores.
   Two of these loops sit outside the hot kernels but cover whole arrays:
   - STREAM `checkSTREAMresults` (16.8M elements, once): twin 30.8 cycles/element vectorized, 72.7 scalar.
     That is 0.57 s of the measured 0.79 s loss (72%).
   - NPB-MG `norm2u3` (four calls on 256^3 points): twin 11.9 cycles/point vectorized, 39.3 scalar.
     That is 1.48 s of the measured 1.83 s loss (81%).
2. **The gains come from two other effects.**
   - Scheduling (latency divided by `MAX (2, tpc)`): in ludcmp's LU loop (x87, column stride 4096 B) the
     density-1 schedule issues the eight rows' prefetches before the x87 memory operands that need them;
     the 4-thread schedule interleaves them after. Twin: the loop takes 0.742 of the time (measured
     program 0.876, 0.940 by fastest runs).
   - Small-loop unroll of an FMA stream (2 at 1-2 threads, 1 at 3-4): gemm's and atax's hot loops. Twin
     gemm 0.966 (measured 0.975).
3. **The parameter's other effects do nothing measurable on these units.** The L1 prefetch distance
   changes only STREAM Add/Triad (512 to 1024 B ahead); the twin puts Add at the non-temporal store bound
   either way (0.994 with the unroll, 1.000 from the distance alone). Reduction chains change only
   integer set-up loops of CG (`sparse`/`makea`, vectorization factor 16 to 32). The x87 tail limit
   changes no hot loop here.
4. **cholesky (1.044) and NPB-CG (1.027) are noise.** cholesky's hot loops are the same instructions
   (one prefetch moved in the init loop, one copy loop unrolled); its runs spread 10.4-12.2 s on 4 KiB
   pages. CG's A runs spread 28.0-31.9 s; its only changed hot code is the same reduction kind (dot
   products at cg.f90:568 and :636, about 5.8M elements, estimated +0.13 s, +0.5%).
5. **Rule (proposed): cost the memory bridge at the 4-thread value whatever the density.** Every
   other density effect stays. It changes nothing at the default density 4. Predicted, density 1 with the
   rule against `-mphinix`: ludcmp 0.88-0.94, atax 0.96, gemm 0.975, cholesky 1.00 (noise), STREAM
   1.00-1.03, NPB-MG 1.00-1.02, NPB-CG 0.98-1.01. The STREAM and MG ranges carry the 28% and 19% of their
   losses that the twin does not explain.
6. **What this does not settle:** whether `-mphinix` should use density 1 for serial programs. The
   compiler cannot know a program is serial; that is the training run's choice (S15-47/S15-48).

## Method

S15-28's `tpc1` binaries (gcc-knc-16.2.0-4; A = `-mphinix`, B = A plus `--param=knc-threads-per-core=1`)
were disassembled and compared function by function and loop by loop (instructions, then order). The
hot sources were recompiled with `-S -fopt-info-vec-optimized` for both arms with gcc-knc-16.2.0-4 and
16.2.0-5; the vectorization differences are the same in both compilers. One knc-twin run pair per kind,
one context, cold memory with line tracking (L2 hardware prefetcher, DTLB and memory service sub-models
on), every branch predicted. Reproduce: `bash .work/_shared/S15-44/twin/inputs.sh <repo>` in an empty directory (generators kept outside git, lead 2026-11-20)
(`KNC_TWIN` names the knc-twin checkout if it is not beside the repository).

## What the parameter changes (gcc `i386-knc.cc`, `x86-tune-sched.cc`)

| Effect | 4 threads | 1 thread | Where it shows on the seven units |
| --- | --- | --- | --- |
| Memory bridge cost (vectorizer) | 3 | 6 | STREAM check, MG `norm2u3`, MG `rprj3`:700, CG :568 and :636, ludcmp :124 and :131: vectorized at 4, scalar at 1 |
| Scheduler latency | `CEIL (lat, 4)` | `CEIL (lat, 2)` | instruction order in nearly every loop |
| Small-loop unroll of a stream | 1 | 2 | gemm, atax, cholesky copy, STREAM kernels, MG `comm3`, CG set-up |
| L1 prefetch distance halving | above 32 lines / 4 | above 32 lines / 1 | STREAM Add/Triad: 512 B to 1024 B |
| Vector reduction chains, reduction unroll | 1 | 2 | CG integer set-up loops only |
| x87 tail limit (gather tail) | 3 | 2 | none hot |

## Per unit (measured: S15-28 `tpc1` job, 2026-11-19, 7120, ECC on, serial, 5 ABBA pairs; CG 3)

| Unit | B/A | Changed hot code | Kind | Twin B/A | Verdict |
| --- | ---: | --- | --- | ---: | --- |
| PB-ludcmp | 0.876 (0.940 fastest) | LU loop: same instructions, prefetches moved ahead of the x87 loads | scheduling | 0.742 (loop) | gain, real |
| PB-atax | 0.962 | `y += A*tmp` FMA stream unrolled | stream unroll | (as gemm) | gain, real (spread under 0.5%) |
| PB-gemm | 0.975 | `C += alpha*A*B` FMA stream unrolled 2 | stream unroll | 0.966 | gain, real |
| PB-cholesky | 1.044 | none of weight | none | not run | noise |
| STREAM | 1.082 | check loop scalar; kernels unrolled 2; Add/Triad L1 distance doubled | bridge cost | check 2.36; Add 0.994 | loss, 72% explained |
| NPB-MG | 1.086 | `norm2u3` scalar; `rprj3`:700 scalar; `comm3` copies unrolled; `psinv`/`interp` reordered | bridge cost | `norm2u3` 3.29 | loss, 81% explained |
| NPB-CG | 1.027 | dot products :568, :636 scalar | bridge cost | not run (same kind) | noise; +0.5% estimated |

## Model (model-first, standard)

Hardware 7120, one core, one thread (serial runs). Clock 1.238 GHz (`characterization_core_clock`, R).
Twin profile `card-7120-measured`, engine 0.4.0. Every twin figure is an `unvalidated_scenario_estimate`
(no validated shape applies); the comparisons below are mechanisms and large differences, not choices
between variants within 20%.

| Region (unit of work) | Term | A | B | Source |
| --- | --- | ---: | ---: | --- |
| STREAM check (one element of a, b, c) | twin cycles | 30.8 | 72.7 | `check.py`; limits A: misses, x87 serial; B: core busy, misses, spacing |
| | memory bound (3 x 8 B, 20 cycles per 64 B line) | 7.5 | 7.5 | twin memory-service assumption (measured stream rate) |
| | whole run: 16,777,216 elements | 0.42 s | 0.99 s | difference 0.57 s; measured 0.79 s |
| MG `norm2u3` (one point, rows of 256) | twin cycles | 11.9 | 39.3 | `norm.py`; limits A: misses, x87 serial; B: spacing, core busy |
| | memory bound (8 B, 20 cycles per line) | 2.5 | 2.5 | as above |
| | whole run: 4 calls x 16,777,216 points | 0.65 s | 2.13 s | difference 1.48 s; measured 1.83 s |
| ludcmp LU loop (one term, 8 columns x 512 rows) | twin cycles | 199.0 | 147.6 | `lu.py`; limits x87 serial, misses (B: outstanding-miss limit) |
| gemm (512 FMA elements, one k row) | twin cycles | 3661 | 3536 | `gemm.py`; limits misses, spacing |
| STREAM Add (one line) | twin cycles | 219.7 | 218.3 | `stream.py`; limit non-temporal store (156 cycles a line) |

- Profile share p: STREAM's check and MG's `norm2u3` are not in any profile (they are set-up and
  verification code). Their predicted share of the run is 4.3% (STREAM A) and 3.0% (MG A).
- ludcmp: share of the LU loop unknown (no serial profile). The program gains 6-12%, the loop model 26%,
  so the loop is at least about a quarter of the run; the model's misses are cold-start and DTLB, so its
  regional gain is an upper estimate.
- Twin assumptions that matter here: true LRU, 64-entry DTLB adding 29 cycles a miss, an L2 hardware
  prefetcher of 16 lines per 4 KiB page, one memory fill per 20 cycles; `.s` input, so no code layout
  (prefix decode, padding); x87 memory-operand instructions hold their thread until the data arrive.
  Kernel edits: array symbols became registers; the STREAM check and gemm set-up came from register init;
  `norm2u3`'s unexecuted timer calls became `ret`/`nop`.
- Unexplained: STREAM 0.22 s and MG 0.35 s. Candidates: the scalar check's misses without software
  prefetch (the twin's L2 prefetcher model is an assumption), MG `rprj3`:700 (S15-25's twin: +3% for
  that loop, about 0.1% of MG), and code layout.

## Mechanism check (staged, lead only)

`python3 tools/s15_44/stage.py` built `.work/_shared/S15-44/card/show` (gcc-knc-16.2.0-4, linted) and two
file lists over S15-28's unchanged `tpc1` binaries. `show` launches A and B in ABBA order and prints each
launch's wall time and its own timing lines, which `ab` drops: STREAM's per-kernel rates, NPB's
"Time in seconds". Card lines (about 4 card minutes; A and B in one job each):

```
python tools/card_run --benchmark --threads 1 --timeout 180 --file-list .work/_shared/S15-44/card/STREAM.files.txt .work/_shared/S15-44/card/show 2 ./workload.A ./workload.B
python tools/card_run --benchmark --threads 1 --timeout 258 --file-list .work/_shared/S15-44/card/NPB-MG.files.txt .work/_shared/S15-44/card/show 2 ./workload.A ./workload.B
```

Predictions, written before any run (the card is now ECC off, Turbo on: compare A with B inside each job;
any comparison with the S15-28 seconds is cross-boot):

- STREAM: the four best rates of B within 1% of A's; B's wall time 0.5-0.8 s longer. Rejected if a
  kernel rate of B is more than 3% lower, or the wall difference is under 0.3 s.
- NPB-MG: B's "Time in seconds" (contains two of the four `norm2u3` calls) 0.6-0.9 s longer; wall time
  1.3-1.9 s longer. Rejected if the timed difference is under 0.3 s or above 80% of the wall difference.

## The rule's card A/B (not done here)

It needs a compiler with the rule: in `ix86_knc_vector_cost`, cost `scalar_to_vec`/`vec_to_scalar` as
`COSTS_N_INSNS (CEIL (12, 4))` at every density. Test: at density 1, `-fopt-info-vec` reports
STREAM's check loops and MG's `norm2u3` loop vectorized, and the `-mphinix` code is unchanged. Then the
S15-28 `tpc1` job list (A = `-mphinix`, B = `-mphinix --param=knc-threads-per-core=1` with the rule) on
the seven units, with the predictions of Conclusion point 5.

## Mechanism check: result (card, 2026-11-20 15:50-15:53 EST, ECC off, Turbo on)

Lead run of the two staged jobs, rc 0, one boot. Captures: `.work/_state/s15-44-card/stream.out` and
`mg.out`. Two ABBA pairs per unit, so A and B come from the same job. The seconds are not comparable with
S15-28's, which ran with ECC on (cross-boot).

| Unit | Figure | A (2 runs) | B (2 runs) | B - A | Predicted | Verdict |
| --- | --- | --- | --- | ---: | --- | --- |
| STREAM | wall, s | 9.384, 9.560 | 10.343, 10.340 | +0.87 (pairs +0.96, +0.78) | +0.5 to +0.8 | slightly above the band; not rejected (rule: under 0.3) |
| STREAM | Copy / Scale best rate, MB/s | 1894.8 / 6058.3 | 1893.5 / 6044.7 | 1.000 / 0.998 | within 1% | as predicted |
| STREAM | Add / Triad best rate, MB/s | 4469.4 / 4470.7 | 4364.5 / 4370.3 | 0.977 / 0.978 | within 1% | missed: 2.2-2.3% lower (rejection was 3%) |
| NPB-MG | "Time in seconds" | 14.06, 14.07 | 15.20, 15.19 | +1.13 | +0.6 to +0.9 | above the band |
| NPB-MG | wall, s | 21.268, 21.289 | 23.180, 23.170 | +1.90 | +1.3 to +1.9 | top of the band |
| NPB-MG | timed share of the wall loss | | | 59% | at most 80% | not rejected |

Reading it:

- **STREAM.** The timed kernels account for 0.08 s per run: Add and Triad take 2 ms more per launch,
  times 20 repetitions. The other 0.79 s is outside them, where the scalar check is the only changed
  code that runs (twin: 0.57 s). Copy and Scale are unchanged, and Scale was unrolled too. So Add/Triad's
  2.2% comes from the one change only they have: the L1 prefetch distance, 8 to 16 lines (inference;
  the twin, which models these loops as non-temporal-store bound, predicted no change). The rule does not
  remove this 0.9% of STREAM.
- **NPB-MG.** Outside the timed region, B loses 0.77 s, and the two untimed `norm2u3` calls were modeled
  at 0.74 s. That matches. Inside it B loses 1.13 s, of which the two timed calls are 0.74 s. That
  leaves 0.39 s (2.8% of the timed region) in `mg3P`/`resid`. The changed code there is `rprj3`:700
  (also scalar because of the bridge cost: strided stores), `comm3`'s unrolled copies and reordered
  `psinv`/`interp` loops. The check cannot separate them; the rule's A/B will. If the rule leaves MG
  about 1.02, the 0.39 s is in the other effects.
- **Updated predictions for the rule** (density 1 with the rule, against `-mphinix`): STREAM 1.01-1.03
  (Add/Triad's L1 distance and the 0.22 s the twin does not cover in the check); NPB-MG 1.00-1.02; the
  other five as in Conclusion point 5.

## Follow-up ticket text (gcc lane, standard; proposed)

**Density-independent memory-bridge cost in the KNC vectorizer cost.** S15-44
(docs/research/s15-44-density-param.md) found that `--param=knc-threads-per-core=1` costs STREAM 8% and
NPB-MG 9%. The cause: `ix86_knc_vector_cost` costs `scalar_to_vec`/`vec_to_scalar` at
`CEIL (12, MAX (2, knc_threads_per_core))`, which is 6 at density 1 against 3 at 4, while no other vector
cost depends on density. Loops whose vector form passes values through the memory bridge then stay
scalar, although the twin finds them 2.4-3.3 times faster vectorized at one thread. These are in-order FP
reductions (STREAM's check, MG `norm2u3`, CG cg.f90:568/:636) and strided stores (MG `rprj3`:700). The
card confirmed the attribution (mechanism check, 2026-11-20).

- Change: cost the bridge at the 4-thread value, `COSTS_N_INSNS (3)`, at every density. Keep the
  density's other effects (scheduler latency, small-loop unroll, L1 prefetch distance, reduction chains,
  x87 tail limit). No change at the default density 4.
- Red test (1 file): a C source with `s += x[i] * x[i]` over `double` (no `-ffast-math`) and a stride-2
  store loop, compiled with `-mphinix --param=knc-threads-per-core=1 -fopt-info-vec-optimized`: both loops
  reported vectorized. It fails today (scalar at density 1).
- No-change check: `-mphinix` (density 4) objects of the S15-28 development units identical before and
  after (objdump).
- Card A/B (lead): S15-28's `tpc1` job list, A = `-mphinix`, B = `-mphinix --param=knc-threads-per-core=1`
  with the change, on PB-ludcmp, PB-atax, PB-gemm, PB-cholesky, STREAM, NPB-MG and NPB-CG. Predicted
  ludcmp 0.88-0.94, atax 0.96, gemm 0.975, cholesky 1.00 (noise), STREAM 1.01-1.03, NPB-MG 1.00-1.02,
  NPB-CG 0.98-1.01. Accept if no unit is above 1.03 and the three gains stay within 1% of S15-28's.
- Out of scope: whether `-mphinix` should use density 1 for serial programs (S15-47/S15-48), and the
  L1 prefetch distance at density 1 (STREAM Add/Triad 2.2%, one unit).

## The rule's card A/B: result (S15-75, card 2026-11-20 18:37-18:56 EST, ECC off, Turbo off)

GCC 682d2a20379 (slot 4) costs the bridge at `COSTS_N_INSNS (CEIL (12, 4))` at every density; `-mphinix`
code is identical to the previous compiler's on all 19 S15-28 units. A = `-mphinix`, B = A plus
`--param=knc-threads-per-core=1`, both from that compiler, ABBA in one job per unit
(`tools/s15_75/stage.py`; captures `.work/_shared/S15-75/card/out/`). Median B/A:

| Unit | B/A | Predicted | S15-28 (old cost) | Verdict |
| --- | ---: | --- | ---: | --- |
| PB-ludcmp | 0.884 | 0.88-0.94 | 0.876 | gain kept (within 1%) |
| PB-atax | 0.960 | 0.96 | 0.962 | gain kept |
| PB-gemm | 0.972 | 0.975 | 0.975 | gain kept |
| PB-cholesky | 0.993 | 1.00 (noise) | 1.044 | as predicted |
| STREAM | 1.013 | 1.01-1.03 | 1.082 | loss mostly removed |
| NPB-MG | 1.000 | 1.00-1.02 | 1.086 | loss removed |
| NPB-CG | 1.055 | 0.98-1.01 | 1.027 | above 1.03, inside the noise: rerun (2026-11-21 00:20 EST, 3 pairs) launches 64-86 s against 28-32 s in S15-28; pairs 0.915, 1.055, 1.053 (first run timed out at 36-107 s) |

All outputs exact. MG's whole 9% loss is gone, so the 0.39 s the mechanism check could not place was most likely the
bridge too (`rprj3`:700), not the unroll or the reordering (inference). STREAM keeps 1.3%, consistent with Add/Triad's L1 distance.

Acceptance: six units are at or below 1.03 and the three gains stay within 1% of S15-28's. NPB-CG's median (1.055) is above 1.03, but its launches spread 64-86 s within one job and its pair ratios run from 0.915 to 1.055, so the run cannot tell a 3% change. B's code differs from A's in `conj_grad_`, `sparse_`, `makea_` and `MAIN__` (objdump); which density effect moves CG is not separated here.

CG launch time (host check, 2026-11-21). Neither CG job ran in the 28-33 s that S15-28's `tpc1` job and S15-77's
same-evening job did, and the host shows no cause in the binary or the staging:
- Harness, plan and arguments are the same as S15-28's `tpc1` job: `ab 3 ./workload.A ./workload.B`, `card_run
  --threads 1` (240 logical CPUs, no pinning in `ab` or S15-77's `s15tool`), serial build (no `-fopenmp`, no
  OMP variables), the same `-mphinix` flags, the same corpus environment code. `-mknc-card=native` resolved
  to `generic` on the host, which sets the same prefetch distances as the 7100 (32/16). The runtimes are
  gcc-knc-16.2.0-5's, as in S15-77's job.
- A's timed kernel `conj_grad_` is the same instructions as S15-77's `-mphinix` CG (28.8-31.0 s, timed
  region 25.0 s). The only code differences are in set-up (`makea_`, `sparse_`, `MAIN__`): S15-66/S15-69 keep
  copy and fill loops as vector loops (cg.f90:207, :746, :809, :865, :966). These touch O(nnz), about 2M
  elements, so they cost tenths of a second, not 35-50 s.
- Launch times grow through each job whichever the arm (rerun A 69.8, 73.8, 81.7 s; B 63.9, 77.8, 86.0 s).
  A code cause would give steady times. The card ledger shows no overlapping job.
The staged rerun (`stage.py cg`, `.work/_shared/S15-75/card/NPB-CG-diag/`) settles it on the card. It
brackets the three A/B pairs with S15-77's binary R, and `show` prints NPB's timed region for every launch.

CG control rerun (card, ended 2026-11-21 04:09 EST; `.work/_state/s15-75-card/cg-diag.out`). Wall s (NPB timed s):

| Launch | R (S15-77 `-mphinix`) | A (`-mphinix`) | B (+ tpc=1) |
| --- | --- | --- | --- |
| first bracket | 31.34 (26.34) | 33.07 (27.95) | |
| pairs, ABBA | | 29.34 (24.45), 34.53 (29.31), 34.10 (28.90) | 46.05 (40.11), 32.64 (27.53), 32.18 (27.11) |
| last bracket | 30.39 (25.42) | 45.94 (40.01) | |

The 64-86 s launches do not recur. A and B now run at the control's 29-35 s, as S15-77 and S15-28 did, so the
earlier slowness was the card's state during those jobs (cause on the card not identified). Two launches, one
A and one B, took about 46 s, with all the extra time inside the timed region (40 s against 24-29 s). That is
noise inside `conj_grad_`, which is the same code in A and R. NPB-CG B/A on this run: median 32.64 / 34.10 =
0.957 (A over all five of its launches), timed region 27.53 / 28.90 = 0.953. Pairs 1.57, 0.945, 0.944, so the
first pair carries the B outlier. CG is not above 1.03, so all seven units meet the acceptance.
