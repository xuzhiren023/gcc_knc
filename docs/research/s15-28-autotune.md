# S15-28 phase 1: what one tuning flag could gain, and how to build it

Status 2026-11-19: complete. The card batch ran (lead; all 38 jobs have a result after one rerun of a job
lost to an SSH upload deadline; log `.work/_state/logs/s15-28-card.log`, captures
`.work/_shared/S15-28/card/out/`). `-mphinix` output equals `-O2` output on all 18 development units
(section "Exactness of the batch").

## What the owner decided (2026-11-19 11:05 EST, recorded on S15-43 to S15-50)

`-mphinix=train` is added. The four questions this note raised, and the answers:

| # | Question | Owner's decision |
| --- | --- | --- |
| 1 | Is a training run acceptable, as with PGO? | Yes. |
| 2 | May a tuned build link 2 MiB pages (`-mknc-huge-alloc`, which replaces `malloc`)? | Yes, automatically, unless shown to slow the program down. |
| 3 | May a tuned program carry a thread-density hint that libgomp follows when the user sets nothing? | Only if it does not affect results; otherwise behind a separate flag. |
| 4 | Should the measuring tool (`knc-autotune`) ship to users? | Yes. |

The phase 2 texts at the end of this note became S15-43 (contents of `-mphinix`), S15-44 (the density
parameter), S15-45 (LTO), S15-46 (tuning note), S15-47 (`-mphinix=train`), S15-48 (`-mphinix` with a
record), S15-49 (`knc-autotune`) and S15-50 (2 MiB pages on the remaining units).

The ADR draft is [s15-28-adr-draft.md](s15-28-adr-draft.md).

## Conclusion

1. **The oracle gain is small on most programs and large on a few.** Over the 18 development units,
   serial, geometric mean: `-mphinix` is 0.974 of `-O2`; the best measured combination is 0.951 of `-O2`
   and 0.976 of `-mphinix`.
   On 14 units nothing beats the
   better of `-O2` and `-mphinix` by more than 2.5%; the exceptions are atax, cholesky, ludcmp and
   MilkyWay.
2. **Where a per-program choice wins, it is a whole-program choice, not a per-function flag:**
   - LTO: MilkyWay 0.913 of `-mphinix` (three pairs, spread under 0.2%), results identical. On zlib, Q1,
     Q2 and SQLite it is within 1%.
   - `--param=knc-threads-per-core=1`: PolyBench ludcmp 0.876 (0.940 by the fastest runs), atax 0.962,
     gemm 0.975. The same setting costs cholesky 4%, STREAM 8%, NPB-MG 9% and NPB-CG 3%.
   - 2 MiB pages: cholesky 0.933 and ludcmp 0.912 of `-O2` (S15-14).
   - Leaving `-O3` out: SQLite, NPB-EP and STREAM are 2-3% faster at `-O2`.
3. **The run-time lever is larger than all of these:** threads per core, 0.56-0.83 of the default on
   short OpenMP runs (S13-02).
4. **No rule that reads only the source picks these.** The density setting helps three units and hurts
   four with no visible pattern, and prefetch off, modeled as a possible gain on short rows, made heat-3d
   32% slower.
5. **Recommendation:** `-mphinix` stays a fixed expansion. Per-program tuning uses a training run (design
   (c)) for the run-time and link settings, and the measuring tool (design (b)) for the few whole-program
   build choices, because only measurement finds them. No per-function flag selection is built.

## Oracle table (serial, 7120, one core, gcc-knc-16.2.0-4)

Medians of 5 ABBA pairs (3 for NPB-CG, NPB-EP and MilkyWay; 1 for HPCG). `-O2` and `-mphinix` come
from one paired job. A candidate measured against `-mphinix` is placed by multiplying the two paired
ratios. An arm counts as best only if its results were shown identical to `-O2`'s. Data and sources:
`s15-28-oracle.json` (`python tools/s15_28/oracle.py` rewrites it from the captures).

| Unit | -O2, s | -mphinix, s | -mphinix / -O2 | Best / -O2 | Best / -mphinix | Best settings |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| PB-gemm | 0.8974 | 0.8987 | 1.002 | 0.976 | 0.975 | `-mphinix --param=knc-threads-per-core=1` |
| PB-atax | 0.4807 | 0.4806 | 1.000 | 0.962 | 0.962 | `-mphinix --param=knc-threads-per-core=1` |
| PB-cholesky | 11.16 | 10.87 | 0.974 (1.003 by fastest runs) | 0.933 | 0.957 | `-O2`, linked `-mknc-huge-alloc` (S15-14) |
| PB-ludcmp | 17.55 | 16.82 | 0.958 (0.999 by fastest runs) | 0.839 | 0.876 (0.940 by fastest runs) | `-mphinix --param=knc-threads-per-core=1` |
| PB-jacobi-2d | 0.7091 | 0.7033 | 0.992 | 0.992 | 1.000 | `-mphinix` |
| PB-heat-3d | 0.5183 | 0.3951 | 0.762 | 0.762 | 1.000 | `-mphinix` |
| STREAM | 9.452 | 9.622 | 1.018 | 1.000 | 0.982 | `-O2 -march=knc` |
| NPB-CG | 27.95 | 28.25 | 1.011 | 1.000 | 0.989 | `-O2 -march=knc` |
| NPB-EP | 97.52 | 100.3 | 1.028 | 1.000 | 0.973 | `-O2 -march=knc` |
| NPB-MG | 21.44 | 21.38 | 0.997 | 0.997 | 1.000 | `-mphinix` |
| NPB-IS | 11.56 | 11.55 | 1.000 | 1.000 | 1.000 | `-mphinix` |
| HPCG | 712.8 | 705.2 | 0.989 (one pair) | 0.989 | 1.000 | `-mphinix` |
| zlib | 1.267 | 1.242 | 0.981 | 0.977 | 0.996 | `-mphinix -flto` |
| SQLite | 1.748 | 1.786 | 1.022 | 1.000 | 0.979 | `-O2 -march=knc` |
| Q1/Q2 | 10.97 | 9.86 | 0.899 | 0.897 | 0.998 | `-mphinix -flto` |
| Q4 | 0.04657 | 0.04643 | 0.997 | 0.983 | 0.986 (0.997 by fastest runs) | `-mphinix --param=knc-threads-per-core=1` |
| Q6 | 0.004624 | 0.004511 | 0.976 (1.029 by fastest runs) | 0.976 | 1.000 | `-mphinix` |
| MilkyWay-Nbody | 159.3 | 153.3 | 0.962 | 0.879 | 0.913 | `-mphinix -flto` |
| WRF | not measured | not measured | | | | no merged M5 unit (S15-02); accepted by the lead |
| **Geometric mean, 18 units** | | | **0.974** | **0.951** | **0.976** | |

Reading the table:

- **Noise.** PolyBench cholesky and ludcmp vary by 7-10% between runs of one binary on 4 KiB pages
  (S15-14 saw the same), so their median ratios near 0.96-0.97 are not gains: by the fastest runs
  `-mphinix` equals `-O2` on both. Q4 and Q6 run for 5-50 ms and are process start; their ratios mean
  nothing. Q1/Q2 is Q2 (10 s) plus Q1 (23 ms).
- **Combinations not measured.** 2 MiB pages were measured only on `-O2` builds of cholesky and ludcmp,
  and not together with `-mphinix` or the density setting. The installed compilers predate
  `-mknc-huge-alloc`; the other units with large blocks (gemm, atax, jacobi-2d, heat-3d, HPCG, zlib) wait
  for a new install (lead, 2026-11-19).
- **PGO is not in the table.** The existing evidence is zlib 0.992 of `-O2` as a whole program, WRF near
  zero, and 2-39% on single-pattern control kernels (s9-18-pgo.md). No new training ran (lead,
  2026-11-19).
- **Candidate arms, B/A against `-mphinix`:**

| Arm | Faster | Within 1% | Slower |
| --- | --- | --- | --- |
| `--param=knc-threads-per-core=1` | ludcmp 0.876, atax 0.962, gemm 0.975 | jacobi-2d 1.002, heat-3d 1.009; Q4 0.986 (46 ms, noise) | NPB-CG 1.027, cholesky 1.044, STREAM 1.082, NPB-MG 1.086 |
| `-fno-prefetch-loop-arrays` | none | jacobi-2d 1.000, Q4 0.997 | NPB-MG 1.025, heat-3d 1.315 |
| `-flto=4` | MilkyWay 0.913 | zlib 0.996, Q1 0.995, Q2 0.998, SQLite 1.009 | none |

OpenMP runs (labelled side panel, whole run, 7120, S13-02 confirming batch; not rerun here):

| Unit | Default (4 per core), s | Best density | Best / default |
| --- | ---: | --- | ---: |
| NPB-CG class A | 0.776 | 2 per core, 0.645 | 0.83 |
| NPB-EP class A | 2.323 | 2 per core, 1.867 | 0.80 |
| NPB-IS class A | 0.660 | 1 per core, 0.369 | 0.56 |
| NPB-MG class A | 0.973 | 1 per core, 0.753 | 0.77 |
| STREAM | 0.799 | 1 per core, 0.622 | 0.78 |
| NPB-EP class B | 6.090 | 4 per core | 1.00 (2 per core is 1.026) |
| HPCG 104^3 | 484.9 | 4 per core | 1.00 (2 per core is 1.112, single runs) |

## Exactness of the batch

**`-mphinix` output equals `-O2` output on all 18 units**, so the contract "results stay what `-O2
-march=knc` gives" holds for today's `-mphinix` on the development corpus. Every LTO job is also
identical, and so is every density and prefetch job that was checked with a working filter (the PolyBench
units, Q4).

`ab` compares each launch's output with the first `-O2` launch after dropping lines that are not results.
Its filter had four gaps, found in this order; none was a difference in a result:

| Units | What differed | How it was settled |
| --- | --- | --- |
| NPB-CG, EP, IS, MG | the printed build flags (`FFLAGS = ...`), different by construction | dropped; first rerun: NPB-IS `exact yes` |
| STREAM | a timer estimate in microseconds and the four rate lines | dropped, and `arrays.bin` compared by content (`-k`); second rerun: `exact yes`, so the three arrays are identical |
| NPB-CG, NPB-MG | one corpus-environment record (a `/proc/self/maps` line with the load address), which Fortran output shows without its first letter | second rerun printed every differing line: this one only |
| NPB-EP | the program's own path (`workload.A` against `workload.B`) on a wrapped line | second rerun printed every differing line: this one only |

- For CG, MG and EP the second rerun's captures still say `exact no`, because that `ab` did not yet drop
  the last two kinds of line. `tools/s15_28/oracle.py` re-checks such a capture offline: it counts as exact
  only when `ab` showed every differing line (fewer than its limit of six pairs) and each one is an
  environment record or the program path. Any other line, a mismatch with no lines shown, or an unexplained
  file keeps it inexact (host-tested). `ab` now drops both kinds as well (host-tested).
- Not settled, and not needed for the table: the density jobs on NPB-CG, NPB-MG and STREAM and the
  prefetch job on NPB-MG printed `exact no` in the first batch for the same reasons and were not rerun.
  All four are slower than `-mphinix`, so none can be a best arm.
- S15-09's 22 jobs with `exact no` very likely have the same causes; they were not rerun.
- **HPCG** writes its result to files, so its `exact yes` covers only what it prints.

## Model against measurement

Predictions were written before the run (`.work/_shared/S15-28/card/README.md`).

| Quantity | Predicted | Measured |
| --- | --- | --- |
| `-mphinix` / `-O2`, geometric mean | about 0.99 | 0.974 |
| best / `-O2`, geometric mean | about 0.97 | 0.951 |
| best / `-mphinix`, geometric mean | about 0.98 | 0.976 |
| `-mphinix` on heat-3d | 0.76-0.82 | 0.762 |
| `-mphinix` on SQLite, NPB-EP | 1.02-1.06, 1.01-1.05 | 1.022, 1.028 |
| `-mphinix` on Q1/Q2 | 0.97-1.02 | **0.899**: outside. Q2 was never in S15-09's card jobs, so no single-flag ratio existed for it |
| `-mphinix` on zlib | 1.00-1.05 | **0.981**: outside, on the good side |
| density 1 | 0.95-1.05, sign not modeled | ludcmp 0.876, STREAM 1.082 and NPB-MG 1.086 outside |
| prefetch off on heat-3d | 0.90-1.05 | **1.315**: outside. The short rows gain from prefetch; S8-03's loss on 5- and 13-element loops does not carry to 64-element rows |
| LTO on MilkyWay | 0.90-1.05 | 0.913 |

The note's own rejection test ("`-mphinix` more than 5% from `-O2` on any unit other than heat-3d")
fires on Q1/Q2: products of single-flag ratios do not predict a unit that was never measured flag by
flag. The causes of the Q2 and ludcmp gains are not diagnosed here.

**Decision rule, as written before the run:** "if the geometric mean of best / `-mphinix` is above 0.97
and no unit other than those already known gains 5%, the compile-flag part of the tuner is not worth
building." The mean is 0.976, so the first half holds. The second half does not: MilkyWay gains 8.7%
from LTO and ludcmp 6-12% from the density setting. So the rule does not close the compile side. What it
leaves open is narrow: a choice among a handful of whole-program builds (`-O2`, `-mphinix`, each with
or without LTO and with density 1 or 4). Nothing measured supports choosing flags per function.

## The three designs

| | (a) Static | (b) Empirical: measuring tool | (c) Hybrid: one training run plus the model |
| --- | --- | --- | --- |
| What it does | The compiler classifies hot loops from its own analysis and sets per-function options; the driver links 2 MiB pages; a density hint is stored in the program | Builds a few whole-program variants, runs the user's command on the card for each, checks outputs, keeps the fastest, caches the choice | `-mphinix=train` builds an instrumented program (edge counts, plus region counts and times and large-allocation sizes from the runtimes); one run on the card; `-mphinix` then reads the record |
| What it can see | Loop shape, constant trip counts, constant array sizes | Everything, for the training input | Trip counts, hot and cold code, run length, region entries, allocation sizes |
| Share of the serial oracle (best is 0.976 of `-mphinix`) | none shown: the measured winners (LTO on one unit, density 1 on three, `-O2` on three) follow no rule visible in the source | all of it, minus choices inside the noise (cholesky and ludcmp need many repeats) | 2 MiB pages; LTO if it is simply always on in tuned builds; not the density setting or the `-O2` cases |
| Share of the OpenMP oracle (0.56-0.83 on short runs) | small: it comes from run length and region count; a fixed two-per-core hint would have cost HPCG 11% | all of it for the trained input | most of it, if the S13-02 rule holds beyond its seven programs |
| User cost | none | (variants x build) plus (variants x repeats x run); the card must be reachable from the build | two builds and one run, as PGO |
| Tuning noise | none | a 2% effect needs paired repeats | none: counts and totals only |
| Exactness | fixed list of IEEE-preserving options | same list, and every candidate's output is compared with the baseline's | same list as (a) |
| Fails safe by | being today's `-mphinix` | falling back to plain `-mphinix` when a run fails, outputs differ, or nothing wins beyond the spread | falling back to plain `-mphinix` when the record is missing or does not match the source |
| Main risk | rules justified by one unit each | it is a build wrapper, not a compiler flag: the compiler compiles one file and does not know the build or the run command | the density rule is a model; where it is wrong the program is slower than the default |

- **Not static alone.** S15-09 measured 26 flags one at a time and found one unit where a flag helps;
  this batch found gains only from whole-program settings whose sign changes from unit to unit. What the
  compiler can decide from the source belongs in its heuristics, where `-O2` users get it too.
- **Not empirical alone.** It reaches the whole oracle but is not "one flag", and it needs the card at
  build time.
- **Hybrid for the user, empirical as the judge.** The training run chooses the run-time and link
  settings by rule. The measuring tool covers the whole-program build choices and tells us how much of
  the oracle the rule reaches.

## What may be chosen automatically

| Choice | Results | Automatic? |
| --- | --- | --- |
| `-O2` or `-O3` parts, peeling, unrolling, prefetch, cost model, `--param knc-threads-per-core` | identical | yes |
| `-fno-math-errno` (already in `-mphinix`) | values identical; `errno` not set by math calls | yes, as today |
| PGO (`-fprofile-use`) | identical | yes |
| LTO | identical on the five units run here; a `-ffp-contract=off` function inlined into a default-flag caller gets FMA (S14-07 section 6) | only after S15-16's guard |
| 2 MiB pages (`-mknc-huge-alloc`) | identical; memory use rounds up to 2 MiB per large block, and the program's `malloc` family is replaced | owner decision 2 |
| Threads per core at run time | **not always identical**: a different thread count changes the order of an OpenMP `reduction` over floating point | owner decision 3 |
| `-ffast-math`, `-fassociative-math`, auto-parallelized FP reductions, approximate division | changed | never |

## Phase 2 ticket texts as proposed (now filed as S15-43 to S15-50, which carry the owner's decisions)

**P2-1: `-mphinix` contents by corpus measurement (BACKLOG E7-14). Standard, gcc lane.** S15-28 measured
today's expansion at 0.974 of `-O2` (geometric mean, 18 units), with no unit more than 5% slower, so it
passes the owner's rule of 2026-11-10 as it is. Three units are 2-3% slower than `-O2`: NPB-EP 1.028
(S15-09: `-ftree-partial-pre`), SQLite 1.022 (S15-09: the dynamic cost model) and STREAM 1.018 (cause
unknown). Try `-mphinix` without `-ftree-partial-pre`, and with the cheap cost model, on the S15-28
`phinix` job list; change the expansion only if the median improves and Q1/Q2 (0.899), heat-3d (0.762)
and MilkyWay (0.962) keep their gains. Red: a driver test of the new `-###` expansion. The lead runs the
held-out units.

**P2-2: why `--param=knc-threads-per-core=1` helps some serial programs and hurts others. Standard,
research, model-first.** Measured against `-mphinix`: ludcmp 0.876, atax 0.962, gemm 0.975; cholesky
1.044, STREAM 1.082, NPB-MG 1.086 (S12-21 saw the same on MG). Find which of the parameter's effects
(unroll factor, reduction chains, L1 prefetch distance) causes each, from the assembly and one knc-twin
run per kind, and propose a rule that keeps the gains without the losses, or state that there is none.
Acceptance: a reviewed conclusion and, if a rule exists, its card A/B on these seven units.

**P2-3: LTO in tuned builds. Standard, gcc lane; after S15-16.** `-mphinix -flto` measured 0.913 on
MilkyWay, within 1% on zlib, Q1, Q2 and SQLite, results identical on all five. Run S14-07's staged A/B on
the remaining units, then decide whether the training-run mode turns LTO on. Not for plain `-mphinix`:
archives need fat objects and plain `ar` (S14-07 section 1).

**P2-4: a tuning note in the program that the runtimes read. Deep, gcc lane (driver, libgcc, libgomp).**
`-mknc-tune=tpc=N,huge-alloc` at link stores a small ELF note; libgomp uses the density when
`OMP_NUM_THREADS`, `OMP_PLACES`, `GOMP_CPU_AFFINITY` and `GOMP_KNC_THREADS_PER_CORE` are all unset, and
`OMP_DISPLAY_ENV=verbose` shows where the value came from. Explicit settings always win. Red: T2 test that
the note is present and readable; T3 probe of the thread count under each override, as S13-02 step 1.
Needs decisions 2 and 3.

**P2-5: `-mphinix=train`. Deep, gcc lane.** Expands to `-mphinix -fprofile-generate
-fprofile-update=atomic` and links a recorder: at exit it writes, beside the `.gcda` files, the number of
parallel region entries, total and first-entry region time, the process run time and the count and sizes
of allocations of 2 MiB or more. Red: host test of the record format; T3: the record of a known probe.
Needs decision 1.

**P2-6: `-mphinix` with a training record. Deep, gcc lane.** When the record is present, `-mphinix`
adds `-fprofile-use` and chooses the tuning note of P2-4 by a written rule: 2 MiB pages when large
allocations were seen (cholesky 0.933, ludcmp 0.912); density from the S13-02 terms (thread start
0.3-0.4 ms per thread, region entry 0.16/0.24/0.40 ms at 60/120/240 threads, against the measured region
time), four per core unless the predicted saving exceeds 5%. Missing or mismatched record: plain
`-mphinix` and one warning. Acceptance: on the development units the chosen settings are within 3% of
P2-7's measured best and never more than 3% slower than plain `-mphinix`; the lead checks the held-out
units at the gate.

**P2-7: `knc-autotune` (BACKLOG E7-18). Standard, tools.** A host tool, not a compiler flag: given a
build command and a run command, it tries the run-time settings first (1-4 threads per core, 2 MiB pages;
no rebuild), then the whole-program builds that S15-28 found to matter (`-O2`, `-mphinix`, each with
`--param=knc-threads-per-core=1` and, once S15-16 is in, with LTO), with paired repeats through
`card_run`. It compares every output with the baseline's and writes the winner as the P2-4 option when
it wins by more than the measured spread. S15-28's serial oracle (0.976 of `-mphinix`) is what it should
reach on the development units. Needs decision 4 only for shipping it to users.

**P2-8: 2 MiB pages on the remaining units. Light, research; after a compiler install with
`-mknc-huge-alloc`.** A/B on gemm, atax, jacobi-2d, heat-3d, HPCG and zlib, and on cholesky and ludcmp
together with `-mphinix`, to complete the oracle's link column.

**P2-8 result (S15-50, card job ended 2026-11-20 16:25 EST; ECC off, Turbo off, base 1.238 GHz; compare only inside a row).**
A = without `-mknc-huge-alloc`, B = linked with it, same compiler (16.2.0-5). Median of 5 ABBA pairs (1 for HPCG);
outputs identical (`exact yes`) in all eight. Verify line (gemm B): `blocks=3 verified_2048kB=3 fallbacks=0`.
Captures: `.work/_shared/S15-50/card/out/`. Predictions were written before the run (stage.py).

| Unit | Base flags | A, s | B, s | B / A | Predicted | Decision (owner rule 2) |
| --- | --- | ---: | ---: | ---: | --- | --- |
| PB-atax | `-O2` | 0.4779 | 0.4098 | 0.858 | 0.95-1.00 | on |
| PB-gemm | `-O2` | 0.9002 | 0.8810 | 0.979 | 0.97-1.00 | on |
| PB-jacobi-2d | `-O2` | 0.6977 | 0.6835 | 0.980 | 0.97-1.01 | on |
| PB-heat-3d | `-O2` | 0.5068 | 0.4962 | 0.979 | 0.95-1.01 | on |
| HPCG (one pair) | `-O2` | 707.2 | 686.6 | 0.971 | 0.95-1.00 | on |
| zlib | `-O2` | 1.2593 | 1.2579 | 0.999 | 0.99-1.01 | no change; on |
| PB-cholesky | `-mphinix` | 11.01 | 10.23 | 0.929 | 0.90-0.97 | on |
| PB-ludcmp | `-mphinix` | 17.14 | 15.77 | 0.920 | 0.88-0.96 | on |

No unit is slower. atax's 0.858 is well outside its prediction (a streamed matrix gains more than modeled);
the others fall inside. cholesky and ludcmp with `-mphinix` match S15-14's `-O2` ratios (0.933, 0.912), so the
link column is complete: 2 MiB pages help or are neutral on all eight units, and the default stays on.

**P2-7 result (S15-49; the search tool `tools/knc_autotune.py` lands with S15-78; card run ended 2026-11-20 18:37 EST; ECC off, Turbo off, base clock).**
Serial, `card_run --benchmark --threads 1`, 5 ABBA pairs plus one untimed launch of each arm per comparison;
a change is kept when it is exact and its median pair ratio beats both the pairs' spread and 1% (2 MiB pages:
unless slower). Binaries prebuilt with gcc-knc-16.2.0-5 (`.work/_shared/S15-49/stage.py`, kept out of git). Log
`.work/_state/s15-49-card.log`; records `.work/_shared/S15-49/tune/<unit>/knc-autotune.json`. 26 card jobs.

| Unit | Kept, in order (pair median against the best so far) | Tool's best / `-mphinix` | Predicted | Oracle (S15-28 x S15-50) |
| --- | --- | ---: | --- | ---: |
| PB-atax | huge-alloc 0.856; `-mphinix --param=knc-threads-per-core=1` 0.956 | 0.818 | 0.80-0.86 | 0.858 x 0.962 = 0.825 |
| PB-gemm | huge-alloc 0.981; `-O2 -march=knc --param=knc-threads-per-core=1` 0.970 | 0.952 | 0.94-0.97 | 0.979 x 0.975 = 0.955 |
| PB-ludcmp | huge-alloc 0.879; `-O2 -march=knc --param=knc-threads-per-core=1` 0.893 | 0.785 | 0.80-0.94 | 0.920 x 0.876 = 0.806 |

- Every comparison was exact; no change was kept without identical output. LTO was within 1% everywhere (rejected).
- atax and gemm fall inside their predictions; ludcmp is 1.5% below its range, on the good side. Its 2 MiB-page
  pair (0.879, spread 1.5%) gains more than S15-50's 0.920, within the 7-10% run-to-run spread of ludcmp on
  4 KiB pages (S15-14). The tool reaches the oracle product on all three units.
- The spread rule did its job once: on atax, `-O2 -march=knc --param=knc-threads-per-core=1` had median 0.956 but
  one outlier pair (spread 7.1%), so it was rejected; the same gain from `-mphinix --param=...=1` (spread 0.13%)
  was kept two comparisons later.
- `-O2` and `-mphinix` with the density parameter are equal within noise on gemm and ludcmp (0.998, 1.001 against
  the kept `-O2` form); the first one tried is kept. On ludcmp, plain `-mphinix` is 1.119 of the tuned build.
- Not covered by this run: the OpenMP density phase (host tests only) and programs with input files.

**OpenMP density phase (S15-80; card run ended 2026-11-21 00:21 EST; ECC off, Turbo off, base clock).** NPB-IS
class A, OpenMP, `-mphinix` gcc-knc-16.2.0-5; only that build was prebuilt (`.work/_shared/S15-80/stage.py`, out of
git), so the run was the density phase alone: 3 `card_run --benchmark --threads 240` jobs, A and B in one job,
5 ABBA pairs plus one untimed launch each. Log `.work/_state/s15-80-card.log`; record `.work/_shared/S15-80/tune/`.

| Trial | Against | Pair median (spread) | Exact | Verdict | Predicted (from S13-02's sweep) |
| --- | --- | ---: | --- | --- | --- |
| tpc=1 | 4 per core | 0.577 (2.8%) | yes | kept | 0.55-0.65, kept |
| tpc=2 | tpc=1 | 1.295 (7.1%) | yes | slower | 1.10-1.20, slower |
| tpc=3 | tpc=1 | 1.637 (8.7%) | yes | slower | 1.35-1.50, slower |

- Result: `-mknc-tune=tpc=1` (`GOMP_KNC_THREADS_PER_CORE=1` today), 0.577 of `-mphinix`. Every verdict matches the
  prediction and every output was exact after dropping NPB's thread-count lines (`--ignore '[Tt]hreads'`).
- tpc=2 and tpc=3 are slower than predicted (1.30 and 1.64 against 1.15 and 1.44). The A arm ran at 1 per core
  (median 0.37 s per launch in both jobs), so the prediction's 1-per-core time held; the 2 and 3 per core arms
  were slower than in S13-02 (0.49 s and 0.59 s against 0.44 s and 0.54 s), on a different compiler and at base clock.
- The record's `against` field names the flags of the best so far (`-mphinix`), not its density; the log shows
  that the A arm carried `tpc=1`. Reading aid only; the decision used the right environment.

Dropped from the earlier draft: a KNC rule for complete peeling at `-O2` as a tuner ticket. heat-3d's
0.762 is now shown exact and stays S15-09's research candidate for the `-O2` defaults.

## Reproduce

- Stage: `python3 tools/s15_28/stage.py build`, then `layout` (shared Cygwin Python, toolchain
  `cygwin/bin` and `cross/bin` first on `PATH`; about 10 minutes at six jobs). The build trees were
  deleted after staging.
- Run (lead): `bash .work/_shared/S15-28/card/lead.sh`; `lead-exact.sh` (`stage.py exact`) was the exactness rerun.
- Table: `python tools/s15_28/oracle.py`.
