# S15-09: which -O3 transformations KNC's -O2 should enable

**Conclusion (host census, model and one card window, 2026-11-19).** The KNC -O2 set stays unchanged:
no -O3 transformation, and none of the flags that stay off even at -O3, passes the ticket's rule. The rule
is B/A at most 0.95 on two programs, with exact results.

**How the candidates were chosen.** The census found that every flag changes code somewhere, but the
static model and one knc-twin run put most changes in setup or cold code. Eleven flags modeled at least 2%
on some unit and got a card A/B: 29 jobs across 11 units, B = -O2 plus one flag, serial, ABBA pairs.

**What the card showed.**

- **Gains.** The only gain at or below 0.95 is `-fpeel-loops` on PolyBench heat-3d (B/A 0.777). That is one
  program. Every other job is within 2%, except the four slowdowns below.
- **Slowdowns that -O3 carries:**
  - vect cost model on SQLite, 1.032;
  - `-ftree-partial-pre` on NPB-EP, 1.029, as modeled;
  - the inlining params on zlib, 1.029.
- **Slowdown off even at -O3:** `-finline-stringops` makes zlib 10.3% slower (1.103).
- **MilkyWay.** The corpus case is setup-dominated: mixed-dwarf generation, with the force map under 1%.
  On it the inlining params measure 1.000. knc-boinc's -19.4% -O3 force-map gain stays their evidence
  from their step-heavy 40k-steps case; it does not appear in this unit.

**Exactness.** 27 of the 29 jobs printed `exact no`. This was the A/B checker, not the compiled code. A
launch was compared even against an earlier launch of the same A binary, and those comparisons mismatched
too. The cause is two per-process records in stdout, which `tools/s15_09/ab.c` did not filter:

- the corpus environment block (`tools/corpus/environment.c` prints `/proc/self/maps` addresses and
  `smaps` page counts);
- MilkyWay's wall-clock checkpoint lines.

What is and is not established:

- **MilkyWay (5 jobs):** results are exact. Its results are on stderr, and stderr matched in all 30
  launches.
- **Q1 and Q4:** exact (`exact yes`).
- **The other 22 jobs:** result equality is not established, because `ab` kept no outputs. `ab` now drops
  those records (host-tested).
- **Before acting on heat-3d's 0.777:** rerun the one 1-minute job, `peel-loops/PB-heat-3d`, with the
  fixed `ab` to check its results are exact.

**Proposed KNC -O2 set:** unchanged (`-O2 -march=knc`, [gcc-knc-flags.md](../gcc-knc-flags.md)). No
follow-up code ticket follows, because no flag passes on two programs.

**Peel note.** heat-3d's 22% comes from complete peeling of its 6-trip inner vector loop. The model
predicted 0.98-1.02, so it missed this. A KNC-specific complete-peeling rule for short constant-trip
vector loops is a research candidate for the lead to weigh. It is not proposed as a default here: the
other four peel jobs gain 0-1.4%, and heat-3d's exactness is not yet confirmed.

**Corrections to earlier statements.**

- `-fpredictive-commoning` is off at KNC -O2 and on at -O3; it is one of 13 optimizer differences.
- [gcc-knc-flags.md](../gcc-knc-flags.md) says -O3 adds "the dynamic vectorizer cost model and
  predictive commoning". In fact -O3 also differs in 11 more optimizer flags and five inlining params
  (table below).
- Early-break vectorization and alignment versioning are not separate flags. Both come with
  `-fvect-cost-model=dynamic`.

## Scope and method

- **Compiler.** Installed `.work/_shared/gcc-knc-16.2.0-4` (GCC 16.2.0, knc `04233740366`), KNC as the
  default target, no GCC change.
- **Differences.** `-Q --help=optimizers` and `--help=params` at `-O2` and `-O3`
  (`tests/tools/test_s15_09.py` re-derives the optimizer list): 13 optimizer flags and 5 params. Not
  differences: `-funroll-loops` and `-fversion-loops-for-strides`, which are already on at KNC -O2 (S8-09).
- **Units.** The M5 development units:
  - PolyBench gemm, atax, cholesky, ludcmp, jacobi-2d and heat-3d
  - STREAM
  - NPB CG, EP, MG and IS (class A, serial)
  - HPCG (serial)
  - zlib
  - SQLite
  - Q1/Q2, Q4 and Q6
  - MilkyWay N-body (all 124 TUs of the corpus build)
  - WRF, partial: 8 hot modules only. These are Thompson MP, MYNN-EDMF, advection, the small step,
    the big-step utilities, module_em, RRTMG LW and RRTMG SW, compiled from the S15-02 build tree's
    preprocessed sources with its flags plus `-fopenmp`.

  Held-out units were never extracted or compiled: bzip2, Q3, Q5, PolyBench adi and durbin.
- **Census.** `tools/s15_09_flags.py run` compiles every TU at -O2 and at -O2 plus one change, giving
  5,852 TU records at 7 host jobs. `tools/s15_09_flags.py rows` prints the totals in the table below. For each unit it records:
  - **functions changed:** functions whose normalized assembly differs, plus functions that are new;
  - **loop reports:** `-fopt-info-optimized` loop and vectorizer lines that are new;
  - **early-exit loops:** loops the vect dump shows with `transform early-exit`;
  - **compile CPU:** the compiler's user+sys time from `wait4` (wall time on this shared host varied
    by up to 50% with other jobs);
  - **.text bytes:** after `as --march=k1om`.
- **Hot-loop check.** `tools/s15_09/loopdiff.py` compares the innermost loops (instruction,
  memory-operand, zmm, x87 and branch counts, keyed by source line) of every hot function a flag
  changed. Hot functions come from the S11-15 profiles ([m4-baseline.md](m4-baseline.md)), with
  ludcmp, CG, EP, IS, zlib, SQLite and STREAM shares from there. HPCG, MG, Q and MilkyWay hot sets are
  by inspection and marked E.
- Census results: `.work/_shared/S15-09/results.jsonl`. Hot-loop diffs:
  `.work/_shared/S15-09/probe/loopdiff-{1,2,off}.txt`, from the case lists `probe/cases*.txt`. Logs: `.work/_state/logs/s15_09_*`.

## Per-flag table

"Units" is units with a changed function, out of 19. "Funcs" is functions changed or added, summed over
all units. "Loops" is new loop or vectorizer reports. Compile CPU and .text are the change over all 18
units together (SQLite, MilkyWay and WRF dominate both sums). "Hot-loop model" is the modeled regional
effect on the profiled hot loops; ranges are static (see Model). "Card A/B" is the measured median B/A
(B = -O2 plus the flag; window 2026-11-19 01:12-03:00 EST). The last column is the proposal for KNC -O2.

| Flag | KNC -O2 / -O3 | Units | Funcs | Loops | Compile CPU | .text | Hot-loop model | Card A/B | Proposed for KNC -O2 |
| --- | --- | ---: | ---: | ---: | ---: | ---: | --- | --- | --- |
| `-fvect-cost-model` | cheap / dynamic | 6 | 35 | 129 | +4.5% | +0.52% | 28 early-break and 42 alignment-versioned loops (sub-table); only zlib `inflate_fast` copies are hot; CG gets only its init loop and setup search | zlib 0.998, SQLite 1.032, MilkyWay 1.000 | no: SQLite 3.2% slower; nothing at or below 0.95 |
| `-fgcse-after-reload` | off / on | 9 | 170 | 0 | +4.9% | -0.05% | hot loops of CG, zlib, Q4, ludcmp unchanged; MG `rprj3`/`interp` +1 insn | none | no: under 0.5% |
| `-fipa-cp-clone` | off / on | 7 | 280 | 75 | +6.5% | +1.01% | IS `randlc` cloned for `create_seq` (randlc 43% of IS): 0-6% of IS; Q1 `hit` clone | NPB-IS 1.000 | no: no gain |
| `-floop-interchange` | off / on | 1 | 1 | 1 | +3.4% | 0.00% | STREAM timing-summary loop only | none | no: no hot change |
| `-floop-unroll-and-jam` | off / on | 2 | 2 | 3 | +5.1% | +0.01% | STREAM summary loop, Q1 cold path | none | no: no hot change |
| `-fpeel-loops` | off / on | 12 | 195 | 546 | +2.7% | +4.89% | short constant-trip loops completely peeled: heat-3d stencil rows (6 trips), MG `interp`/`rprj3` (7-8), zlib `trees.c`/`crc32.c`, MilkyWay tree (7); IS only verify loops (M3) | PB-heat-3d 0.777, MilkyWay 0.986, zlib 0.996, MG 0.998, IS 1.000 | no: passes on one program only (heat-3d); see the peel note |
| `-fpredictive-commoning` | off / on | 4 | 25 | 9 | +2.3% | +0.63% | MG `interp` x87 loops 18 to 11, 17 to 11, 26 to 15 insns | NPB-MG 0.999 | no: no gain |
| `-fsplit-loops` | off / on | 9 | 43 | 98 | +7.3% | +4.05% | IS `rank` key-population loop split; ludcmp one x87 loop | PB-ludcmp 0.991, NPB-IS 1.001 | no: no gain |
| `-fsplit-paths` | off / on | 15 | 148 | 1 | +2.5% | +0.05% | zlib `slide_hash` 10 to 8 insns per entry: twin 0.3% of the region (M2); elsewhere control reshaping only | none | no: twin under 0.1% of zlib |
| `-ftree-loop-distribution` | off / on | 2 | 14 | 37 | +7.6% | +0.16% | STREAM setup, WRF | none | no: no hot change |
| `-ftree-partial-pre` | off / on | 13 | 490 | 0 | +3.0% | +0.13% | EP hot loop grows 80 to 92 insns (a slowdown risk that -O3 carries); zlib `deflate_slow` literal path 57 to 38 | NPB-EP 1.029, zlib 0.999 | no: EP 2.9% slower (as modeled) |
| `-funroll-completely-grow-size` | off / on | 0 | 0 | 0 | +5.8% (no code change: noise control) | 0.00% | no code change on any unit | none | no: no effect |
| `-funswitch-loops` | off / on | 7 | 252 | 293 | +2.7% | +2.43% | MG: invariant guards hoisted out of `interp`, `rprj3` and `comm3` loops (12 "Guard hoisted", no new vectorization); dgemm control only | NPB-MG 1.001, Q4 1.005, MilkyWay 1.001 | no: no gain |
| `--param` inlining group (5 params) | 6/14, 200/600, 30/15, 15/30, 70/200 | 10 | 1244 | 120 | +4.3% | +6.09% | MilkyWay `nbGravity` inlined at 3 sites; force code equals -O3's, and `max-inline-insns-single=200` alone reproduces it (M1); zlib, SQLite, Q1, HPCG bodies change | MilkyWay 1.000, zlib 1.029, SQLite 1.014, Q1 1.006 | no: zlib 2.9% slower; no gain |
| `-fipa-pta` | off / off | 7 | 254 | 64 | +4.3% | -2.79% | no profiled hot function changes | none | no: no hot change |
| `-finline-stringops` | off / off | 13 | 367 | 0 | +2.3% | +2.27% | STREAM Copy (`memcpy`, 36% of STREAM PCs) becomes an inline scalar 8-byte loop with no prefetch; elsewhere setup copies | STREAM 0.994, zlib 1.103, NPB-IS 1.000 | no: zlib 10.3% slower |
| `-favoid-store-forwarding` | off / off | 5 | 224 | 0 | +6.7% | +0.02% | MilkyWay 211 functions, all setup or Lua except `hackCofM` reshaped | none | no: no hot change |
| `-fipa-reorder-for-locality` | off / off | 0 | 0 | 0 | +8.1% (no code change: noise control) | 0.00% | acts on LTO partitions only; no LTO here | none | no: no effect without LTO |
| `-fweb` | off / off | 14 | 255 | 0 | +7.5% | +0.08% | plus or minus 1 insn in MG, jacobi-2d, Q4 and MilkyWay tree loops | none | no: under 0.5% |
| `-frename-registers` | off / off | 19 | 2149 | 0 | +5.4% | +0.78% | register names only; hot loops plus or minus 1 insn | none | no: under 0.5% |
| `-ftracer` | off / off | 11 | 1517 | 0 | +7.3% | +2.60% | tail duplication in the MilkyWay walk (`nbGravity`), zlib `deflate_slow`/`compress_block` and the EP hot loop | zlib 0.982, NPB-EP 0.996, MilkyWay 0.999 | no: under 2% |
| `-fira-loop-pressure` | off / off | 18 | 368 | 0 | +7.1% | -0.41% | EP hot loop 80 to 75 insns (60 to 55 x87); MG `psinv` 158 to 152 | NPB-EP 0.985, NPB-MG 1.003 | no: under 2% |
| `-flive-range-shrinkage` | off / off | 17 | 613 | 0 | +9.2% | +0.25% | hot loops grow 1-3 insns (MilkyWay walk 137 to 139, zlib `longest_match`) | none | no: slower or neutral |
| `-fvariable-expansion-in-unroller` | off / off | 4 | 4 | 0 | +5.1% | 0.00% | IS and CG plus or minus 1 insn | none | no: no hot change |
| `-fgcse-sm` | off / off | 7 | 95 | 1 | +4.9% | +0.03% | zlib `deflate_slow` +1-2 insns | none | no: neutral |
| `-fgcse-las` | off / off | 5 | 34 | 0 | +6.0% | 0.00% | MilkyWay `nbMakeTree` one loop 3 insns shorter | none | no: under 0.5% |
| -O3 (all of the above that -O3 turns on) | | 18 | 1681 | 1485 | +10.8% | +24.02% | | | reference |

- Compile CPU is the user+sys CPU of all compiles of the 19 units, relative to -O2. The two variants
  that change no code at all still measured +5.8% and +8.1%, so the noise band is about +/-5 points
  around +7%. Only -O3 (+10.8%) is clearly above it.
- .text is summed over the 19 units. -O3's +24% comes mainly from SQLite (+40%), Q1/Q2 (+184%) and
  PB-heat-3d (+130%, from peeling).

### Vect cost model lines (`-fvect-cost-model=dynamic`)

| Sub-feature | Loops (units) | Hot? | Model |
| --- | --- | --- | --- |
| Early-break vectorization (`transform early-exit`) | 28: SQLite 9, WRF 12, MilkyWay 4, HPCG 2, NPB-CG 1 | CG `sprnvc` duplicate search (setup); MilkyWay, HPCG, SQLite and WRF loops are outside the profiled hot functions | below 0.5% on every unit |
| Versioning for alignment (`versioned ... to enhance alignment`), incl. the free `{uint8}` load conversion | 42: the 28 early-break loops plus 14 others (zlib 8, SQLite 6) | zlib `inflate_fast` short copies (12% of zlib) are the only hot ones; copies are mostly shorter than one vector, so the version checks can cost as much as they save | -2% to +1% of zlib |

The ticket's two probe shapes (search loop with `return`, `uint8 -> float`) do vectorize at -O2 with the
dynamic model alone (`.work/_shared/S15-09/probe/p.c`), both through versioning for alignment. The
cheap model at -O2 refuses that versioning.

### Not re-measured

`-fschedule-insns` and `-fsched-pressure` (off at -O2 and -O3) are covered by S9-20
([s9-20-sched.md](s9-20-sched.md)).

## Model

Model-first, standard tier. Machine values come from the knc-twin profile `card-7120-measured`
(v0.3.0). It inherits `core-x100-measured`, which holds this project's S6-03, S8-01 and S12-31 card
measurements. Hardware: 7120, one context, serial M5 primary panel. Accounting
unit: one launch of the unit's frozen input. Twin cycles are predictions, not measurements.

### M1: MilkyWay, inlining params (-O2 vs `max-inline-insns-single=200`)

**Workload correction (after the first card window, 2026-11-19).** The serial corpus case (core-small:
4,000 bodies, 32 steps) is far longer than the 70 s first assumed. The first inline-params job hit its
750 s deadline (exit 124, 12.5 card minutes, no SUMMARY), and the S13-02 OpenMP pilot ran past 1,200 s.
Host runs of the native corpus build (`.work/_shared/S15-09/mw/`) show where the time goes:

| Bodies | Steps | Host time |
| --- | --- | --- |
| 4,000 | 1 | 149 s |
| 4,000 | 32 (core-small) | 155 s (S14-56 host check) |
| 1,000 | 1 | 37.4 s |
| 1,000 | 32 | 37.6 s |
| 1,000 | 320 | 39.0 s |
| 400 | 32 | 15.2 s |

Setup (mixed-dwarf generation, about 37 ms per body on the host) is the whole case; each step of 1,000
bodies costs about 5 ms.

- **A/B case:** core-small's parameters with 400 bodies (36 light) instead of 4,000 (364). Steps, seed
  and histogram are unchanged, and the host likelihood is finite (-2456.554).
- **Card estimate:** about 3 min a launch (E, assuming the card is 5-15x slower than the host).
- **Force map:** the knc-boinc force-map prior applies to their step-heavy 240-thread cases, not to this
  one, where the force map is under 1%.

| Term | Formula | Inputs | Source | Value |
| --- | --- | --- | --- | --- |
| Region share p | force map / launch | step-time share in the host runs above | host timing, `.work/_shared/S15-09/mw/` [R, host] | under 0.01 in core-small and the 400-body case (setup p above 0.99) |
| Setup code change | functions changed in `nbody_mixeddwarf.c` and `nbody_dwarf_potential.c` | `dist_fun`, `fun`, `nbGenerateMixedDwarfCore`, `set_model_params`, `get_density`, `get_potential` inlined or reshaped | census | not modeled statically (x87-heavy integrals) |
| Code identity | -O3 vs -O2 + params | `nbGravMap` and `nbMapForceBody` identical; `max-inline-insns-single=200` alone reproduces them, the other four params leave -O2 code | `tools/s15_09/identity.py MilkyWay-Nbody src/nbody_grav.c nbGravMap,nbMapForceBody` | at -O2 `nbGravity` is a call at 3 sites; inlined at all 3 |
| Walk loop work | insns per visited node | 28 (descend) and 137 (body) per node, identical in both arms | `loopdiff`: `nbGravity` at -O2 vs inlined copies in `nbMapForceBody` | unchanged |
| Call overhead removed | bodies x steps x call cost | 4,000 x 32 x ~40 cycles | counted calls; cost per call estimated [E] | ~5e6 cycles, under 0.1% of a ~70 s launch |
| Measured prior | -O3 / -O2 force map | -19.4%, exact, 240 threads | knc-boinc, 2026-11-18 [R] | different build (OpenMP, their patches) |

- **Prediction for the 400-body case:** B/A from 0.90 to 1.02. This is a wide range: the setup
  integrals change with inlining, and they are not modeled statically.
- **Force map:** predicted about 0% in any case.
- **knc-boinc's -19.4%:** it remains their evidence, from their step-heavy 40k-steps case. The corpus
  case is setup-dominated, so no step-heavy MilkyWay case is staged here (lead, 2026-11-19).

### M2: zlib `slide_hash`, `-fsplit-paths` (knc-twin run)

`slide_hash` is 17.36% of zlib PCs (S11-15). split-paths removes 2 of 10 instructions on the
`m >= wsize` path. knc-twin 0.4, `card-7120-measured`, one context, both `slide_hash` functions from
GCC `.s`:

- input: 8,192 entries with random positions in [0, 2*w_size), so the branch is 50/50;
- functional check exact;
- result class `unvalidated_scenario_estimate`.

Predictions:

| Arm | Cycles per entry | Instructions per entry | Binding constraint |
| --- | --- | --- | --- |
| -O2 | 13.95 | 9.0 | same-context issue spacing, then store interlock |
| split-paths | 13.91 | 8.0 | same-context issue spacing, then store interlock |

- **Ratio:** 0.997.
- **Whole zlib:** under 0.1%, so no A/B. Branch misses would add the same penalty to both arms.
- **Twin assumptions:** fixed L1 level, all branches predicted, and no code layout (from `.s`).
- **Run:** `.work/_shared/S15-09/twin/slide/`.

### M3: the other staged candidates (static ranges, prediction before measurement)

| Flag / unit | Hot change (loopdiff) | p | Modeled B/A |
| --- | --- | --- | --- |
| peel-loops / PB-heat-3d | stencil row loop fully peeled (29 to 319 insns, 1 to 10 branches per row body) | main 0.73 | 0.98-1.02 (issue vs L2/memory; peel removes 3 of 29 insns per 8 points) |
| peel-loops / NPB-MG | 7- and 8-trip loops in `rprj3`, `interp` and `psinv`/`resid` setup completely peeled (headers 11-41 million executions); `norm2u3` reshaped | MG profile unknown (E: rprj3+interp 20%) | 0.95-1.01 |
| peel-loops / NPB-IS | only the partial-verify loops in `rank` (4 trips, about 0.1 million headers) and one `full_verify` loop are peeled; the bucket loops are unchanged | rank 0.47 | 0.99-1.00 (control) |
| peel-loops / MilkyWay | 7-trip child loops in the tree code peeled (under 1% of the 400-body case); setup `dist_fun` reshaped | setup above 0.99 | 0.98-1.02 |
| peel-loops / zlib | 8 functions, 27 loop reports: short loops in `trees.c` (`build_tree`, `send_tree`; up to 271 million headers), `crc32_z`, `inflate`, `inflate_table`, `adler32_z` completely peeled | compress/huffman part of 0.34+ (E) | 0.98-1.01 |
| inline-params / zlib, SQLite, Q1, HPCG (HPCG not on the card list) | `deflate_slow`/`deflate_fast`/`fill_window` loop bodies change (57 to 66, 36 to 59 insns); SQLite btree/record compare; Q1 `hittable_list::hit` restructured | 0.34 / 0.2 / ~0.6 (E) / small | 0.95-1.03 each |
| vect-cost-model / zlib, SQLite, MilkyWay, HPCG (HPCG not on the card list) | see the cost-model table | small | 0.98-1.02 |
| unswitch-loops / NPB-MG | guards hoisted out of `interp`/`rprj3`/`comm3` loops (one compare and branch less per iteration; no new vectorization in `-fopt-info`) | interp+rprj3 0.2 (E) | 0.97-1.00 |
| unswitch-loops / Q4, MilkyWay | dgemm 135 to 134 insns; MilkyWay `gauss_quad` and `nbGenerateMixedDwarfCore` (setup) unswitched | setup above 0.99 | Q4 0.99-1.01, MilkyWay 0.97-1.02 |
| split-loops / NPB-IS | `rank` key-population loop split (`-fopt-info`: is.c:722, plus 548 and 804) | 0.47 | 0.97-1.02 |
| split-loops / PB-ludcmp | one 56-insn x87 loop restructured | 0.99 | 0.97-1.03 |
| tree-partial-pre / NPB-EP | hot Gaussian-pair loop grows 80 to 92 insns (60 to 72 x87) | MAIN__ 0.53 | 1.00-1.08 (slower) |
| tree-partial-pre / zlib | `deflate_slow` literal path 57 to 38 insns, 9 to 4 branches | 0.34 | 0.94-1.00 |
| predictive-commoning / NPB-MG | `interp` x87 loops 18 to 11, 17 to 11, 26 to 15 insns | interp 0.10-0.15 (E) | 0.95-1.00 |
| ipa-cp-clone / NPB-IS | `randlc` clone with constant multiplier for `create_seq` | randlc 0.43 | 0.94-1.00 |
| inline-stringops / STREAM | Copy kernel: glibc `memcpy` (PhiWeather measured single-thread glibc memcpy at 0.57 GB/s, reported in wrf-input-2026-11-06.md) becomes an inline 8 x 8-byte loop, 19 insns per 64 B, no prefetch | memcpy 0.36 | 0.80-1.05 |
| inline-stringops / zlib, NPB-IS, HPCG (HPCG not on the card list) | setup and window copies inlined (`fill_window`, `rank`, `ComputeMG_ref`) | small | 0.98-1.02 |
| ira-loop-pressure / NPB-EP | hot Gaussian-pair loop 80 to 75 insns (60 to 55 x87) | MAIN__ 0.53 | 0.96-1.00 |
| ira-loop-pressure / NPB-MG | `psinv` 158 to 152 insns, `resid` 193 to 192 | psinv+resid 0.6 (E) | 0.98-1.01 |
| tracer / MilkyWay | setup `dist_fun`, `fun`, `gauss_quad` and the walk restructured (tail duplication) | setup above 0.99 | 0.95-1.03 |
| tracer / zlib, NPB-EP | `deflate_slow`/`compress_block` and EP hot loop restructured | 0.34 / 0.53 | 0.97-1.03 |

Not staged, with the reason:

- **WRF:** Amdahl cap. The hot modules are about 13% of the step: Thompson 5.8, MYNN 2.3, advection 2.5,
  scalar update 2.0 (s12-26). Radiation is unshared. 2% would need a 1.18x speedup of all of them from
  one flag, while no flag changes their inner loops by more than a few instructions.
- **SQLite:** `sqlite3VdbeExec` (29%) is unchanged by every flag. Only its `.cold` part changes, under the
  inlining params and `-frename-registers`.
- **NPB-CG:** `conj_grad_` (89%) innermost loops are identical under every flag. The vect cost model
  vectorizes only the line-472 init loop and the `sprnvc` setup search.
- **STREAM:** changes are in the 4 x 19 timing-summary loop (line 356) and the array setup (line 268),
  outside the four kernels.
- **Q4 split-paths:** the dgemm vector loop is kept (178 zmm lines in both arms), and only its control is
  reshaped.

## Card results (window 2026-11-19 01:12-03:00 EST)

- **Run:** the lead ran `card/lead.sh`, exit 0, log `.work/_state/logs/s15-09-card2.log`. Each job's
  output is in `.work/_shared/S15-09/card/out/<flag>__<unit>.txt`.
- **Hardware:** 7120, one core, serial builds.
- **Reported figure:** median wall time per launch for A and for B; B/A is the ratio of the medians.
- **Spread:** within an arm it is at most 0.3% on the long jobs (MG, IS, EP, MilkyWay). It reaches 6% on
  PB-ludcmp (minimum 16.9 s against median 18.0 s), so ludcmp's 0.991 is noise.
- **"Exact":** A-against-A mismatches void the `exact` column for the corpus jobs (see the conclusion).
  Only MilkyWay (stderr) and Q1/Q4 are established exact.
- **Outside prediction:** the rows marked with `*`.

| Job (flag / unit) | Pairs | Median A, s | Median B, s | B/A | Predicted B/A |
| --- | ---: | ---: | ---: | ---: | --- |
| peel-loops / PB-heat-3d | 5 | 0.511 | 0.397 | **0.777** * | 0.98-1.02 |
| tracer / zlib | 5 | 1.272 | 1.249 | 0.982 | 0.97-1.02 |
| ira-loop-pressure / NPB-EP | 3 | 97.50 | 96.06 | 0.985 | 0.96-1.00 |
| peel-loops / MilkyWay | 3 | 159.32 | 157.05 | 0.986 | 0.98-1.02 |
| split-loops / PB-ludcmp | 5 | 18.01 | 17.84 | 0.991 | 0.97-1.03 |
| inline-stringops / STREAM | 5 | 9.439 | 9.379 | 0.994 | 0.80-1.05 |
| peel-loops / zlib | 5 | 1.277 | 1.272 | 0.996 | 0.98-1.01 |
| tracer / NPB-EP | 3 | 97.94 | 97.55 | 0.996 | 0.97-1.03 |
| vect-cost-model / zlib | 5 | 1.273 | 1.270 | 0.998 | 0.99-1.02 |
| peel-loops / NPB-MG | 5 | 21.435 | 21.397 | 0.998 | 0.95-1.01 |
| tree-partial-pre / zlib | 5 | 1.267 | 1.266 | 0.999 | 0.94-1.00 |
| predictive-commoning / NPB-MG | 5 | 21.456 | 21.435 | 0.999 | 0.95-1.00 |
| tracer / MilkyWay | 3 | 159.33 | 159.21 | 0.999 | 0.95-1.03 |
| inline-stringops / NPB-IS | 5 | 11.564 | 11.564 | 1.000 | 0.98-1.02 |
| vect-cost-model / MilkyWay | 3 | 159.35 | 159.35 | 1.000 | 0.99-1.01 |
| ipa-cp-clone / NPB-IS | 5 | 11.552 | 11.553 | 1.000 | 0.94-1.00 |
| peel-loops / NPB-IS | 5 | 11.557 | 11.560 | 1.000 | 0.99-1.00 |
| inline-params / MilkyWay | 3 | 159.32 | 159.35 | 1.000 | 0.90-1.02 |
| unswitch-loops / MilkyWay | 3 | 159.34 | 159.44 | 1.001 | 0.97-1.02 |
| split-loops / NPB-IS | 5 | 11.556 | 11.566 | 1.001 | 0.97-1.02 |
| unswitch-loops / NPB-MG | 5 | 21.438 | 21.467 | 1.001 | 0.97-1.00 (edge) |
| ira-loop-pressure / NPB-MG | 5 | 21.436 | 21.489 | 1.002 | 0.98-1.01 |
| unswitch-loops / Q4 | 5 | 0.0461 | 0.0463 | 1.005 | 0.99-1.01 |
| inline-params / Q1 | 5 | 0.0228 | 0.0229 | 1.006 | 0.95-1.03 |
| inline-params / SQLite | 5 | 1.742 | 1.766 | 1.014 | 0.95-1.03 |
| tree-partial-pre / NPB-EP | 3 | 97.46 | 100.26 | **1.029** | 1.00-1.08 (slower) |
| inline-params / zlib | 5 | 1.270 | 1.307 | **1.029** | 0.95-1.03 |
| vect-cost-model / SQLite | 5 | 1.750 | 1.805 | **1.032** * | 0.98-1.02 |
| inline-stringops / zlib | 5 | 1.285 | 1.418 | **1.103** * | 0.98-1.01 |

**Model check.** 26 of the 29 measurements fall inside their predicted range, counting MG unswitch,
which sits 0.1% above its edge, within the run spread.

The model missed three. The causes below are inferences, not measured:

- **heat-3d peeling.** Likely cause: the model counted only loop-control instructions removed per row. Complete
  peeling also removes the masked epilogue and the per-row loop entry of a 6-trip vector loop, which on
  in-order KNC cost far more than counted.
- **SQLite with the dynamic cost model.** Likely cause: it adds versioned loops (6 alignment-versioned and 9 early-break
  in SQLite), whose checks probably cost more than they save on SQLite's short operands.
- **zlib with `-finline-stringops`.** Likely cause: it replaces glibc `memcpy`/`memset` in `fill_window` and window
  setup with inline 8-byte loops, slower than the library for zlib's 32 KB window slides.

The census predicted no hot-loop change worth 2% for the other flags, and the card agrees: nothing else
is beyond 2%.

## Card A/B jobs

There are 29 jobs, listed in `.work/_shared/S15-09/card/README.md`. Each section of that README
gives the job's `card_run` line, its prediction and its expected card time. The jobs are:

| Flag | Units |
| --- | --- |
| inline-params | MilkyWay, zlib, SQLite, Q1 |
| peel-loops | PB-heat-3d, NPB-MG, NPB-IS, MilkyWay, zlib |
| vect-cost-model | zlib, SQLite, MilkyWay |
| unswitch-loops | NPB-MG, Q4, MilkyWay |
| split-loops | NPB-IS, PB-ludcmp |
| tree-partial-pre | NPB-EP, zlib |
| predictive-commoning | NPB-MG |
| ipa-cp-clone | NPB-IS |
| inline-stringops | STREAM, zlib, NPB-IS |
| ira-loop-pressure | NPB-EP, NPB-MG |
| tracer | MilkyWay, zlib, NPB-EP |

How a job runs:

- **Arms.** A is `-O2 -march=knc`; B is A plus the flag. Both are built serial with
  `gcc-knc-16.2.0-4`, using the M5 build recipes (`tools/s15_09/stage.py`), and linted.
- **Runs.** `ab` (`tools/s15_09/ab.c`) runs 5 ABBA pairs, on the one core that
  `card_run --benchmark --threads 1` grants. NPB-EP and MilkyWay get 3 pairs.
- **MilkyWay input.** The MilkyWay jobs use the 400-body `params.lua` (M1).
- **Output.** `ab` prints `SUMMARY ... B/A ... exact yes|no`. Every launch's stdout and stderr must equal
  the first A launch once timing lines are dropped. Since window 2 it also drops `CORPUS_ENV` records and
  `HH:MM:SS:` lines; window 2 ran without that change. MilkyWay's likelihood can be on either stream (tools/corpus_milkyway.py reads both).
- **Card time, about 2.5 h in all:**
  - 56 min for the 22 short jobs, which run first;
  - then the 5 MilkyWay jobs, about 90 min at about 3 min a launch (E);
  - then Q1 and Q4, a few seconds a launch (E).
- **Decision rule.** Exact `no` takes the flag out for that unit. B/A at most 0.95 counts toward the
  ticket bar (5% on two programs). B/A at least 1.02 is a slowdown, which -O3 also carries for the -O3 flags.
- **All jobs:** `bash .work/_shared/S15-09/card/lead.sh`. It makes plain `card_run` calls in the order
  above and captures each job's output to `card/out/<flag>__<unit>.txt`.
  - It prints one `JOB ... SUMMARY` line per job.
  - It is resumable: a job whose capture already has a SUMMARY line is skipped.
  - The first window's MilkyWay timeout is kept as
    `out/inline-params__MilkyWay-Nbody.window1-timeout.txt`.
- **Rebuild:** `python3 tools/s15_09/stage.py` (shared Cygwin Python).

## Limits

- Static loop shapes are not dynamic counts, and the twin ran only on `slide_hash`. Every range in M3 is
  a prediction to be checked against the card A/B, not a result.
- MG, HPCG, Q and MilkyWay hot shares are estimates (E). No serial profile exists for them.
- WRF is covered only through 8 hot modules.
- MilkyWay is the corpus build (serial, no OpenMP), not knc-boinc's packaged build. The A/B uses
  400 bodies instead of core-small's 4,000. Setup time is linear in bodies on the host, so the case keeps
  core-small's profile but not its absolute time.
- Compile CPU was measured while other engineers' builds ran (a slot-1 GCC build at -j12 and an x86
  check). Use the per-flag ratios only to within about 5 percentage points.
- `-fipa-reorder-for-locality` acts only on LTO partitioning, and the census does not use LTO.
