# S15-25: how much alias precision is worth on KNC's in-order core

**Conclusion (host census and knc-twin, 2026-11-19; no card run).** More alias precision is not a KNC
lever at -O2 on the development units. Neither tightened arm makes any profiled hot loop better:

- **TU arm.** `-fipa-pta` per translation unit leaves every hot function's code byte-identical except
  SQLite's `sqlite3VdbeExec`. There, 16 interpreter control-flow spans change by 2 instructions fewer
  to 3 more (block layout and spill choice). No loop is vectorized differently and no alias check
  changes.
- **LTO arm.** `-fipa-pta` under LTO changes no hot loop in PolyBench, HPCG, zlib, SQLite or MilkyWay.
  - Where it does change code, the code gets worse. NPB-MG's `rprj3` and `interp` each lose one
    vectorized loop.
  - NPB-CG's setup code (`sparse_`) gains a store of the loop counter in several loops.

The tickets this research was meant to justify are not worth writing on this corpus:

- **Restrict propagation through LTO.** No hot loop waits for an alias fact that IPA points-to could
  supply.
- **Cheaper runtime alias checks.** The check costs at most 1.3% of the hottest short-trip loop, on
  heat-3d.

Losing the alias facts GCC already has does cost on KNC. With strict aliasing and points-to off,
NPB-CG's vector updates turn into scalar x87 loops that reload Fortran array descriptors on every
element. The twin puts that at 1.4% of CG at one thread for the two main loops alone. The PLDI 2025 and
CC 2026 "alias information barely matters" result therefore does not transfer as is: on KNC, the alias
information GCC already has keeps loops vectorized. Extra precision buys nothing here, because the hot
loops already have every fact they need.

**No card job is staged.** The decision rests on the tightened arms, and their hot loops are identical
to the default. No measurement can show a gain where the code did not change. A relaxed A/B would only
price a configuration nobody proposes.

## Arms and method

- **Compiler.** Installed `.work/_shared/gcc-knc-16.2.0-4`, unchanged. Each TU arm uses the S15-09 unit flags
  (`tools/s15_09_flags.py units()`); the LTO arms use the S14-07 serial corpus build.
- **Arms:**
  - **default:** `-O2`;
  - **relaxed:** `-O2 -fno-strict-aliasing -fno-tree-pta`;
  - **tightened:** `-O2 -fipa-pta`, per TU;
  - **LTO+ipa-pta:** `-O2 -flto=4 -fipa-pta`, compared against `-O2 -flto=4`, so the difference is
    alias analysis and not LTO's inlining (S14-07 covers LTO itself).
- **MilkyWay exception.** MilkyWay's own build already passes `-fno-strict-aliasing`, so for MilkyWay
  "default" has no type-based alias analysis and "relaxed" only adds `-fno-tree-pta`.
- **Units.** The ticket's development units: PolyBench gemm, atax, cholesky, ludcmp, jacobi-2d and heat-3d,
  NPB-CG, NPB-MG, HPCG, zlib, SQLite and MilkyWay. Held-out programs were never extracted or compiled.
- **Hot functions and shares.**
  - S11-15 SIGPROF profiles ([m4-baseline.md](m4-baseline.md)) [R].
  - NPB-MG shares come from that note's OpenMP profile, so they are E for the serial build.
  - HPCG shares are from the S11-28 serial timers: SymGS (MG) 209 s and SpMV 33 s of 244 s
    ([s12-31-hpcg.md](s12-31-hpcg.md)).
  - MilkyWay's corpus case is setup only (S15-09 M1). The hot set is the two mixed-dwarf TUs, with
    no split.
  - `n/m` means the function is in the profiled hot set but its share was not measured.
- **What the census records** (`tools/s15_25_alias.py`):
  - **v:** loops reported `loop vectorized` (epilogues included);
  - **c:** loops reported `versioned for vectorization because of possible aliasing`, both counted
    from `-fopt-info-optimized` inside the function's own source lines;
  - **innermost loops whose code differs from the default arm.** Loops are keyed by first source
    line. Register names, displacements and immediates are ignored, so a listed loop differs in
    instructions or their order. LTO arms are compared the same way on `objdump -d` of the linked
    program.
- **Outputs.**
  - Census: `.work/_shared/S15-25/tu/`, `lto/` and `census.json`.
  - Twin kernels and results: `.work/_shared/S15-25/twin/` (`tools/s15_25_twin.py`, cases in
    `tools/s15_25_twin_cases.json`).
  - Logs: `.work/_state/logs/s15_25_*`.

## Census

| Unit | Hot function | Share % | Default | Relaxed | Tightened | LTO+ipa-pta vs LTO |
| --- | --- | ---: | --- | --- | --- | --- |
| PB-gemm | `main` | 85.8 | v4 c1, 7 inner loops | v4 c1, same code | v4 c1, same code | same code |
| PB-atax | `main` | 98.9 | v4 c1, 7 inner loops | v4 c1, same code | v4 c1, same code | same code |
| PB-cholesky | `main` | 99.5 | v1 c1, 8 inner loops | v1 c1, same code | v1 c1, same code | same code |
| PB-ludcmp | `main` | 99.9 | v4 c2, 18 inner loops | v4 c2, same code | v4 c2, same code | same code |
| PB-jacobi-2d | `main` | 82.4 | v5 c3, 7 inner loops | v5 c3, same code | v5 c3, same code | same code |
| PB-heat-3d | `main` | 73.5 | v5 c3, 7 inner loops | v5 c3, same code | v5 c3, same code | same code |
| NPB-CG | `conj_grad_` | 89.0 | v8 c2, 26 inner loops | v4 c0, loops changed at L473 L523 L524 L585 L607 L608 L624 L625 L637 LNone | v8 c2, same code | loops same shape |
| NPB-CG | `sparse_` | 10.6 | v6 c0, 22 inner loops | v8 c1, loops changed at L815 L827 L828 L836 L865 L866 L880 L904 L939 L947 L952 L959 L967 L974 L975 | v6 c0, same code | sparse_.constprop.0: 5 of 24 loops differ |
| NPB-MG | `resid_` | 23.1 | v2 c0, 4 inner loops | v2 c1, loops changed at L611 L625 L629 L634 L645 | v2 c0, same code | loops same shape |
| NPB-MG | `rprj3_` | 11.5 | v3 c0, 7 inner loops | v2 c1, loops changed at L696 L700 L703 L705 L711 L718 | v3 c0, same code | rprj3_: 4 of 34 loops differ |
| NPB-MG | `psinv_` | 9.0 | v2 c0, 4 inner loops | v2 c1, loops changed at L537 L540 L549 L563 L574 | v2 c0, same code | loops same shape |
| NPB-MG | `interp_` | n/m | v11 c0, 36 inner loops | v15 c8, loops changed at L777 L779 L780 L781 L787 L789 L807 L846 L848 L854 L855 L857 L859 L862 L870 L872 L874 L877 L882 L884 L887 L889 L894 L902 LNone | v11 c0, same code | interp_: 9 of 61 loops differ |
| HPCG | `ComputeSYMGS_ref` | 85.6 | v0 c0, 2 inner loops | v0 c0, loops same shape (registers or code outside loops) | v0 c0, same code | same code |
| HPCG | `ComputeSPMV_ref` | 13.5 | v0 c0, 2 inner loops | v0 c0, loops changed at L72 | v0 c0, same code | same code |
| zlib | `deflate_slow` | 33.9 | v0 c0, 7 inner loops | v0 c0, loops changed at L1921 L1934 L1967 L1984 L1985 L2005 L2027 | v0 c0, same code | same code |
| zlib | `slide_hash` | 17.4 | v0 c0, 2 inner loops | v0 c0, same code | v0 c0, same code | no symbol (inlined) |
| zlib | `inflate_fast` | 11.6 | v0 c0, 8 inner loops | v0 c0, loops same shape (registers or code outside loops) | v0 c0, same code | no symbol (inlined) |
| zlib | `longest_match` | n/m | v0 c0, 4 inner loops | v0 c0, same code | v0 c0, same code | same code |
| zlib | `fill_window` | n/m | v0 c0, 4 inner loops | v0 c0, loops changed at L288 L303 L315 L330 | v0 c0, same code | same code |
| zlib | `compress_block` | n/m | v0 c0, 4 inner loops | v0 c0, loops changed at L911 L946 | v0 c0, same code | same code |
| SQLite | `sqlite3VdbeExec` | 29.5 | v2 c0, 90 inner loops | v2 c0, loops changed at L34156 L94196 L94253 L94643 L94693 L95617 L96189 L96192 L96212 L98018 L98543 L98692 L98711 L100829 L101022 L101050 L101192 L101778 L102020 L102203 L102210 L102247 L103915 L103920 L103959 L180011 | v2 c0, loops changed at L64770 L94253 L95617 L96189 L96192 L96212 L98018 L98035 L98543 L98692 L98711 L101022 L101050 L101192 L102203 L180011 | sqlite3VdbeExec: 1 of 56 loops differ |
| SQLite | `vdbeSorterCompareInt` | 6.4 | v0 c0, 3 inner loops | v0 c0, same code | v0 c0, same code | same code |
| SQLite | `sqlite3BtreeIndexMoveto` | n/m | v0 c0, 10 inner loops | v0 c0, loops changed at L76686 L76708 | v0 c0, same code | same code |
| SQLite | `sqlite3VdbeRecordCompareWithSkip` | n/m | v0 c0, 9 inner loops | v0 c0, loops same shape (registers or code outside loops) | v0 c0, same code | same code |
| SQLite | `vdbeRecordCompareInt` | n/m | v0 c0, 1 inner loops | v0 c0, same code | v0 c0, same code | same code |
| SQLite | `sqlite3BtreeTableMoveto` | n/m | v0 c0, 6 inner loops | v0 c0, loops changed at L76337 L76345 L76384 L76389 L76392 | v0 c0, same code | same code |
| MilkyWay-Nbody | `nbody_mixeddwarf.c:*` | n/m | v0 c0, 44 inner loops | v0 c0, same code | v0 c0, same code | loops same shape |
| MilkyWay-Nbody | `nbody_dwarf_potential.c:*` | n/m | v0 c0, 7 inner loops | v0 c0, same code | v0 c0, same code | same code |

How to read it:

- **Same shape** means the function's text differs only in register names or outside its innermost
  loops. This covers the HPCG sweeps under relaxed, and CG `conj_grad_` and MG `resid_`/`psinv_` under
  LTO+ipa-pta.
- **HPCG `ComputeSPMV_ref` L72** under relaxed is a backward branch around the function epilogue
  (`pop` instead of `movq` restores), not a loop. HPCG's two sweep loops are the same in all arms
  apart from register names.
- **`sqlite3VdbeExec` "loops"** are back-edges of the interpreter's control flow; it has no hot
  computational loop.
- **LTO "no symbol"** means LTO inlined the function into its caller (zlib `slide_hash`, `inflate_fast`).
- **MilkyWay under LTO.** 7 of the 11 mixed-dwarf functions differ, but in straight-line and call code
  only; no loop changes.
- **CG remainders.** CG lines 523/524 and 624/625 appear in the relaxed column because a scalar
  remainder loop moved between two source lines. The 93-instruction body of the 84% indexed reduction
  is the same in all arms.

**Loops whose code differs and the profiled time they touch:**

| Unit / loop | Arm | What changed | Profiled time it touches |
| --- | --- | --- | --- |
| CG `conj_grad_` cg.f90:584 (z, r, rho) and :607 (p) | relaxed | Vector loops with a runtime alias check become scalar x87 loops. They reload the Fortran descriptors of `z`, `p`, `q`, `r` every element. | within the 4.8% of CG outside the indexed reduction |
| CG `sparse_` :815, :865, :880, :904, :959-975 | relaxed | Loop counters `i` and `nza` live in memory, with a store and a reload every iteration; the compaction loops at :959-975 are restructured and the :974 vector loop gets a runtime alias check. | setup, 10.6% of CG in total |
| MG `resid_`, `psinv_`, `rprj3_`, `interp_` | relaxed | Runtime alias checks added per row (`resid_`/`psinv_` :615/:544); `rprj3_` and `interp_` lose vector loops. | 43.6% of MG (OpenMP profile, E) |
| zlib `deflate_slow`, `fill_window`, `compress_block` | relaxed | Plus or minus 1-22 instructions in branchy loops; no vectorization involved. | 34% plus n/m |
| SQLite three `*Moveto`/compare functions | relaxed | Two fewer straight-line (SLP) vector blocks; plus or minus 1-3 instructions in loops. | n/m (index search 4%) |
| MG `rprj3_` mg.f90:700 (x1, y1) | LTO+ipa-pta | 100-instruction vector loop (8 elements) becomes a 15-instruction scalar x87 loop. | part of 11.5% (E) |
| MG `interp_` | LTO+ipa-pta | A 63-instruction vector loop becomes a 15-instruction scalar loop. | n/m |
| CG `sparse_` | LTO+ipa-pta | The rowstr count and compaction loops store the loop counter every iteration; the insertion search loop is unchanged. | setup, run once over the nonzeros |
| SQLite `sqlite3VdbeExec` | relaxed | 26 back-edge spans of the interpreter change by a few instructions (spills, block order). | 29.5% |
| SQLite `sqlite3VdbeExec` | tightened (TU) | 16 back-edge spans change by -2 to +3 instructions. For example, the OP_Column header path drops one reload (24 to 22) and an OP_TableLock path grows from 14 to 17. These are interpreter control paths, not computational loops. | 29.5% |
| SQLite `sqlite3VdbeExec` | LTO+ipa-pta | One loop: padding and one compare moved. | 29.5%, no cost change |

## Model

Model-first, standard tier. The profile is knc-twin 0.4 `card-7120-measured`: the 7120, the clock
`nominal_core_clock` 1.238 GHz [V], and in-order issue (`thread_issue_interval` 2, `core_bundle_rate` 1
[V]).

- **Scenario.** Arrays are L2-resident between sweeps (`line_tracking`, cold level L2), as for CG's
  112 KB vectors.
- **Contexts.** 1 and 4 contexts per core. Contexts split one index range, as one core's OpenMP
  threads would.
- **Unit.** Core cycles per element.
- **Expected outputs.** None are given, so the twin checks only that it can execute the emitted
  code; the timing is the result.
- **Result class.** Every result is `unvalidated_scenario_estimate`: none of these shapes is a
  validated one.
- **What the twin reports.**
  - Every case ran with status ok, except two 4-context runs reported unsupported (below).
  - Limiting constraints, in the order reported: x87 serialization, issue spacing, L2 miss stalls,
    store interlock and the outstanding-miss limit. The four-context relaxed CG cases report
    `core_issue_slots` (utilization 0.93-0.95).

| Case (loop, arm) | 1 context | 4 contexts | Binding (twin) |
| --- | ---: | ---: | --- |
| CG :584, default (vector, alias-checked) | 12.1 | 4.8 | x87 rho chain, spacing |
| CG :584, relaxed (scalar, descriptor reloads) | 79.1 | 26.7 | spacing, x87, store interlock |
| CG :607, default (vector) | 3.8 | 2.1 | spacing, L2 misses |
| CG :607, relaxed | 30.9 | 10.6 | spacing, x87 |
| CG :815, default | 15.9 | unsupported | spacing, L2 misses |
| CG :815, relaxed (counter in memory) | 46.3 | unsupported | spacing, dependency, store interlock |
| MG :700 `rprj3_`, LTO | 95.8 | 28.8 | L2 misses (no software prefetch) |
| MG :700 `rprj3_`, LTO+ipa-pta | 98.9 | 49.7 | x87 memory-operand serialization, L2 misses |

The two `unsupported` runs are four contexts updating one shared `rowstr` array. The twin's sequential
functional model refuses contexts that communicate through memory. CG's setup is serial in the corpus run.

**Per-program effect** (twin cycles times executed work, divided by the profiled CPU time):

- **CG, relaxed.**
  - The :584 and :607 loops run over 14,000 elements, 25 times per `conj_grad` call, in 16 calls:
    5.6M elements each.
  - Default to relaxed adds 94.1 cycles per element at one context, so 5.3e8 cycles, or 0.43 s.
  - CG's serial CPU time is 26.45 s / 0.890 = 29.7 s (m4-baseline). That makes **+1.4%**.
  - The :815 count loop runs about 168,000 times (14,000 rows of about 12 entries, E), adding
    5e6 cycles, under 0.02%.
  - The other changed `sparse_` loops (insertion and compaction) were not modeled. They run in setup,
    which is 10.6% of CG.
- **MG, LTO+ipa-pta.**
  - The :700 loop is about 30% of `rprj3_`'s loads (8 of 27 per element; E), so about 3.4% of MG.
  - At one context it costs 3% more, which is **about 0.1% of MG**.
  - At four contexts per core it costs 73% more: about 2.5% of an OpenMP MG run, if the shares held
    (E; `interp_`'s lost vector loop is not modeled).
  - This is a slowdown in a configuration that is not the default and is not proposed.
- **SQLite, tightened (TU).**
  - The changed `sqlite3VdbeExec` spans move by -2 to +3 instructions, with mixed sign, on paths of
    tens to hundreds of instructions per opcode.
  - Even if every executed opcode took the worst of these changes, that is about 1-2% of the
    function: about 0.3-0.6% of SQLite, and more likely near zero (E, static; branchy interpreter
    code with calls, not twinned).
- **Runtime alias checks at default (the "cheaper checks" question).**
  - Heat-3d has the shortest-trip hot vector loop: 62 elements per row, 7 vector trips and a masked
    gather/scatter tail.
  - Its check is 4 instructions per row (`movq`, `subq`, `cmpq $65584`, `jbe`), against at least
    7 x 29 + about 95 instructions of loop and tail.
  - So the check is at most 1.3% of the stencil rows by issue count, and at most 0.9% of heat-3d (the
    stencils are 63% of it).
  - Jacobi-2d rows are 510 elements, and CG's checks run once per call per loop, so both are smaller.

**Gate.**

- **Tightened arms.** No program's modeled difference reaches 2%. Both TU and LTO show 0% in every
  hot loop except two:
  - MG under LTO+ipa-pta: 0.1% slower serially;
  - SQLite `sqlite3VdbeExec` under TU `-fipa-pta`: at most 0.6% either way.
- **Relaxed arm.** It reaches 1.4% on CG from the modeled loops. The unmodeled setup loops could add
  more.

Per the ticket rule, this records "alias precision is not a KNC lever at -O2".

**What would reject this.** A tightened build of a development unit with a hot loop that becomes
faster in the twin by more than its share times 2%. None exists in this census.

## Limits

- **Shares.** NPB-MG shares are from an OpenMP profile, and MilkyWay's split across its setup TUs is
  unknown. The CG count of 168,000 for :815 is an estimate.
- **Not modeled:**
  - relaxed MG and zlib (stride-versioned nests and branchy code with calls);
  - the relaxed `sparse_` insertion and compaction loops;
  - LTO+ipa-pta in `interp_`.
  These only make the relaxed and LTO+ipa-pta arms slower, never faster, so they cannot change the
  decision.
- **Twin numbers are predictions, not measurements.** On loop shapes outside its HPCG validation set,
  knc-twin is an estimate (AGENTS.md: 12-32% error in the 0.3 trial). The decision does not depend on
  their size: the tightened arms leave the hot loops unchanged.
- **Possible cause of the LTO+ipa-pta losses.** The losses in MG and CG `sparse_` look like IPA
  points-to replacing the Fortran no-overlap facts for dummy arguments that point into one big array.
  MG passes slices of `u` and `r` at different offsets. That is inference from the code, not checked
  in GCC's dumps.

## Corrections to earlier statements

- **S15-09's `-fipa-pta` row** ([s15-09-o3-flags.md](s15-09-o3-flags.md)) needs one amendment.
  `sqlite3VdbeExec`, which S15-09 never compared, does change: by a few instructions in control paths,
  well under 2% of SQLite. Every other profiled hot function is unchanged, as S15-09 said.
- **S15-09's census has a parser gap.** Its parser (`tools/s15_09_flags.py functions()`) records only
  `X.cold` for a function `X` that has a cold partition, and never records `X` itself.
  - In SQLite's amalgamation that hides 29 functions, including `sqlite3VdbeExec` (29.5% of SQLite).
  - S15-09's "functions changed" counts and hot-loop checks therefore never compared those functions.
  - `tools/s15_25_alias.py raw_functions()` handles the case.
