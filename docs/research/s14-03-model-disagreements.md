# S14-03: knc.md against the knc-twin card-calibrated rules (2026-11-18)

Scope: every disagreement between `gcc/config/i386/knc.md` (plus the KNC branches of `x86-tune-sched.cc`
and the S12-31 pair hook in `i386-knc.cc`) and knc-twin 0.4 (`profiles/core-x100-measured.json`, card 7120).
Card blocked tonight (SSH host key changed), so no E02 probe was run and nothing was measured here.
Source column: M = measurement row on the card, D = derived from measured rows (a split or an
inference), A = assumed in the twin, Doc = manual page only (R02 = Intel SSDG 328207 on
`docs/research/knc-references.md`). Rule from the ticket: change `knc.md` only where the source is M.

## Disagreement list

| # | Rule | knc.md / hook today | knc-twin | Source | Change? |
|---|---|---|---|---|---|
| 1 | x87 issues alone | `knc_fp`/`knc_fmul`/`knc_fdiv` take `knc-u` (+`knc-fp`); `knc-v` stays free, so a scalar insn can pair with x87 | `pairing.x87_pairs_with_scalar` False | M: S12-31 microbench, card windows 3 and 5 (adj_0, mid_0: -44.8/-45.6 ns per 27-product row = one issue per iteration) | Yes, candidate: reserve `knc-u+knc-v+knc-fp`. Today only the cmp/jcc case is patched, by the pair hook |
| 2 | NOPs never pair (U or V) | `nop` has type `other` -> `serial` -> `knc-u+knc-v` | `u_nop_pairs`, `v_nop_pairs` False | M: S6-03 agi.gap1-4, S12-31 one_15 | Agrees, no change |
| 3 | Unconditional `jmp` cannot take the V slot | `ibr` -> `knc_scalar` -> `knc-u\|knc-v` | `v_jmp_pairs` False | M: S8-01 C10 fixed-direction row (6.22 ticks = three issues) | Candidate: separate `jmp` reservation on `knc-u`. Effect is the cost of the block-final jump only; it cannot change instruction order |
| 4 | Load after a store: 4 cycles | scalar store has latency 2; a later load that depends on it costs `CEIL(2,2)`=1 slot at 1-2 threads, 1 at 4. A vector store/load is 12 (whole spill path) | `load_after_store_interlock_cycles` 4, `store_to_load_same_line` 7, `spill_reload_chain` 12 | D: S6-03 spill_reload.rt (vector rows only; applied to scalar stores by assumption), C9 memory chains; the 1-thread row is 5, not 4 | No. Vector-store part is M but the interlock is not an arc property (an independent load also waits), so a bypass cannot express it; scalar part is A |
| 5 | Load + store pair | scalar load/store either pipe; vector load and vector store both U-only, so they never pair | `load_store_pair` True | D: S6-03 spill_reload.rt at 4 threads, 1.07 core cycles per vector store + reload = one issue | See 7 |
| 6 | Bypasses (define_bypass) | none; every consumer of a vector producer sees 4/6/7/12, scalar 2/3 | no per-pair bypass table; one latency per producer class | none measured per pair | None to copy. Producer-class latencies agree: vector 4 (M), long 6 (M), cvt_df 7 (M), x87 add/mul 3 (M), fdiv 38 (M), scalar load 3 (M: l1.load_lat 3.03) |
| 7 | V-pipe eligibility | all vector insns U-only | vector stores, packstores, masks, prefetch, scalar V-eligible | Doc: R02 p.34 Table 3-1 plus encoding limits p.56; the one measured pair is #5 | No for prefetch/mask/packstore (Doc only, E02 probe not run). Vector store (#5) is D and needs the encoding rules of p.56 first |
| 8 | Folded memory operand cost | any vector insn with a memory operand (load, store, folded `vaddps mem`) gets `knc_vector_mem` 12 as a producer | folded load adds nothing on an L1 hit (C9); plain vector load-to-use 5 (D, alt 3); x87 `fmull mem` serialises, memory operand 1 + op 3 = 4 (D) | D: the 12 is measured only as store -> reload chain (spill_reload.lat 12.11 = 7 + 5); the split is not isolated by a row | No: not M. Twin sensitivity below shows it does not change a loop that has stores or prefetches |
| 9 | AGI | +1 core cycle on top of producer latency (2 scalar, 3 load) | `agi_cycles` 3 (address usable 3 cycles after the write issues) | M: S6-03 agi.gap0 3.11 vs 2.08; l1.load_lat 3.03 (a load feeding a load is 3, knc.md gives 4) | ALU -> address agrees (2+1=3 -> 2 slots at 1 thread). Load -> address is 4 here, 3 measured, but `CEIL(4,t)` = `CEIL(3,t)` for t = 1, 2, 4, so no schedule changes. Leave |
| 10 | Taken forward branch bubble | none | `frontend.taken_branch_core_bubble_cycles` 1 | D: S8-01 C10 | No: layout and block frequency effect, not ordering |
| 11 | x87 compare, move, load | `knc_fp` 3 for all | compare 3 (A), move 3 (A), load 3 (D, only the sum with the memory operand is M) | A / D | No, unmeasured |
| 12 | Scalar store/load pairing encoding limits | none (B03) | `pairing.encoding_rules` max 8 bytes, no disp+imm, prefix rules | Doc: R02 p.56 | No (Doc only; needs insn-length information the DFA lacks) |
| 13 | Issue rate | 2; U then V | same | agrees | none |
| 14 | cmp/jcc dependent pair | S12-31 hook, active only in blocks that contain x87 and no vector | allowed always | M (S12-31) for x87 blocks; other blocks keep the S6-06 rule | Agrees where measured |

## Model table (knc-twin 0.4, `unvalidated_scenario_estimate`, one core, one thread)

Method: compile the three development kernels with the released compiler (`gcc-knc-16.2.0`, -O2, sched2 on),
convert the hot loop with `from_gcc_s.py --loop`, simulate, then let the twin search a dependency-preserving
order under its own measured rules (`schedule`, beam <= 60 insns, list otherwise). The gap between the
compiler's order and the twin's best order is an **upper bound** on what any change to the scheduler model
can gain on that loop under the twin's rules, because the best order obeys all of rows 1-9 at once.
Kernels: `ichain` (scalar integer, `tests/bench/sched/sched.c`), `x87poly` (x87), `m2_stencil1` (vector,
`tests/acceptance/m2_kernels`). Inputs and kernel JSON: `.work/_state/s14-03/` (not committed).

| Kernel (hot loop) | Compiler order | Twin-best order | Upper-bound gain | Twin lower bound |
|---|---:|---:|---:|---:|
| ichain .L5 (16 trips) | 130 cycles per iteration | 125 (beam) | 3.8% | 59 |
| x87poly .L23 (16 trips) | 271 | 267 (list) | 1.5% | 183 |
| m2_stencil1 .L71 (8 trips) | 383 | 361 (beam, list) | 5.7% | 103 |

Sensitivity of row 8: the twin's own overlay that sets plain vector load-to-use to 12 instead of 5
(`overlay-vector-load-12`) gives 383 cycles for stencil1 with and without it (same best order, 361). The loop
is bound by the no-read stores and prefetches, not by the load-use latency.

Caveats: the three loops are single-context and L2-resident in the twin's init, so they measure ordering only;
they say nothing about the memory behaviour of a whole program. The vector figure is the only one above 5%, on
the loop, and a program contains cold code, memory time and calls that dilute it.

## Decision

- Predicted effect on a whole program is below the 5%-on-two-corpus-programs gate: the bound is 1.5% to 5.7%
  on the hot loop of each kernel, and the one rule the twin both measures and disagrees with knc.md on (row 1)
  changes at most the x87 kernel's 1.5%.
- Changeable rules whose source is a measurement: row 1 (x87 alone, S12-31) and row 3 (`jmp` on U, S8-01 C10).
  Both are correctness-of-model fixes of one slot per x87 instruction or per block-final jump; neither can
  reorder code the in-order dependence chain already fixes. Row 5/7 (vector store on V) is the only one with
  scheduling headroom (it is why stencil1 has 5.7%), but its source is derived plus Doc, and the manual limits
  (encoding, p.56) are not expressible in the DFA. It needs the E02 card probe (<= 5 min), which is blocked.
- No GCC change, no red test, no build tonight. Proposed next step when the card is back: run E02 for
  {vector store on V, scalar load + vector store, jmp, x87 + scalar} at densities 1/2/4, then rows 1, 3 and 5
  become M and the red T1 is a sched2 dump check that an x87 insn is the only insn in its issue group.

## Resume 2026-11-18: E02 card rows make rows 1, 3, 5, 7 and 12 measured

Source: S15-03 E02, MPSS 3.8.6, lead run 2026-11-18, `.work/_state/s15-03-card/e02-*.out` (production card;
f = (pair - ctl_alu) / (ctl_vec - ctl_alu), 0 pairs, 1 does not). Controls valid (ctl_alu 2.06, ctl_vec 4.07 ticks per pair).

| Row | E02 result | Change in knc.md |
|---|---|---|
| 5, 7 vector store | c1 (vadd + vstore) f 0.00 at d1, d4; BA also 0.03 to 0.11; c2 (vload + vstore) AB 0.00, BA 0.03 | vstore may take U or V; a vadd or vload may pair with it in either order |
| 7 prefetch | c5 (vadd + vprefetch) f 0.00 AB, 0.03 BA | prefetch already `u\|v`; gains the same order-agnostic partner |
| 12 long encoding | c1, c2 forbid (disp32) f 1.00; c6 forbid (imm32 + disp32 store) f 1.00 | a memory insn with a disp32 (or a store with imm32) takes both slots; reg-imm32 forms are not measured, so unchanged |
| 1 x87 alone | c4 f 1.0 in every order, d1 to d4 | x87 reservations take `u+v+fp` |
| 3 jmp | c3: jmp as second 2.37 to 2.58 over, as first 0.03 | unconditional jmp reserves `u` only |

fsqrt (census S15-04 section 7): knc.md gives `fsqrt` (type `fpspc`) the `knc_fp` reservation (latency 3, one unit
cycle). knc-machine.yaml has no sqrt row (`x87_dependency`: add 3.02, multiply 3.02, divide 39.25, "not sqrt"), no
E02 row covers it, and the 70 in knc-optimization-sources and the twin is the donor/P5 prior. So there is no
measured value to encode: knc.md is left at 3 and a card microbenchmark (x87 fsqrt latency and unit occupancy) is
needed first. It matters only for independent work behind an fsqrt (nbGravity's divides depend on it).

Prediction, before the change (twin 0.4, upper bounds above, same three kernels): m2_stencil1 loop -2 to -5.7% cycles
(the vstore-on-V rows are its headroom); x87poly 0 to -1.5% (x87 alone removes the cmp/jcc special case only);
ichain about 0% (no x87, vector store, long-encoding or block-final jmp in the loop). The one-core A/B on the card is
staged after the build; the twin figure is a prediction, not a measurement.

## Result of the simple rules (slot 1 build at s14/S14-03)

Implemented (knc.md, `ix86_knc_long_encoding_p` in i386-knc.cc): x87 reservations take `u+v+fp`; an unconditional
`jmp` takes `u` only (`knc_jmp`); a memory operand with disp32, or a store of imm32, takes `u+v` (`knc_long`; the
scalar probe changed disp32 and imm32 together, so each alone is an extension); a vector store may be the second insn of a
pair behind a U op, and two vector stores do not pair (E02 c1 BB, unit `knc-vs`). Not done, by the lead's decision:
the order store-then-vector-op (E02 BA), which needs two more DFA units; bound it with knc-twin on PB-jacobi-2d,
PB-heat-3d, NPB-MG and the m2 stencil first, and only add it if two reach 5% whole-program. fsqrt stays at latency 3
(no measurement; a card fsqrt microbenchmark is needed).

Checks: T1 `--knc-scheduler` and the full gcc16 T1 pass; `tests/t1/knc-scheduler-pairing.c` was red on the old model and
is green. gcc.dg/vect compile-only sweep (2001 sources, vect_suite.py): ICE 0. The vstore_near case uses the AB order
(vector op, then store): in the BA order the store must precede the op (anti-dependence) and the simple rule cannot pair it.

Twin before/after on the hot loops (released gcc-knc-16.2.0 against slot 1, both -O2): ichain .L5 130 / 130 cycles
(identical order), m2 stencil1 .L71 383 / 383 (order differs, same cost), x87poly .L23: loop order differs, twin
simulation not rerun (adapter needs zmm init values). The two compilers differ in other merged work too (more stack
traffic in new affine_f32), so the card A/B (staged, `.work/_shared/S14-03/`) is released-compiler against slot-1, not the model alone.

## Review rerun 2026-11-18 (lead changes)

T0 passes with KNC_SKIP_VENDOR_RUN_CHECK=1 and no Cygwin bin first on PATH (the earlier failure was that PATH).
Card A/B restaged: base = slot 4 `gcc-build-4` (knc 04233740366), pre = slot 1; hot-loop spill counts are now identical
in both, so the difference is scheduling only (asm diff 106 lines m2, 40 lines scalar). Torture compile (-O2, -O3, 2003
files) and the vect suite (-O2, -O3, 2349 files) via tools/torture_compile.py, outputs `.work/_state/s14-03/tort/`: ICE 0,
hang 0, slow 0; compiler errors 32 / 32 (compile) and 181 / 182 (vect) are the corpus's unsupported cases, not compared with a baseline run.

## Final: card A/B and verdict (closed as a measured no-go)

Card A/B, MPSS 3.8.6, lead run 2026-11-18 (`.work/_state/s14-03-card-ab.out`, staged by `tools/s14_03_stage.py`):
base = slot 4 build (knc 04233740366), pre = slot 1 with the S14-03 model, same kernels, plain -O2, spill counts identical,
21 rounds. Ratio is pre / base median time in the same round (below 1 is faster).

| pass | kernel | ratio median | min to max |
|---|---|---|---|
| m2-1 | affine_f32 | 1.0197 | 0.9385 to 1.1169 |
| m2-1 | affine_f64 | 0.9906 | 0.9149 to 1.1244 |
| m2-1 | stencil1 | 0.9322 | 0.8378 to 1.0262 |
| m2-1 | stencil2 | 1.0134 | 0.8785 to 1.0724 |
| m2-1 | mat8 | 1.0270 | 0.9408 to 1.0651 |
| m2-1 | mat16 | 1.0021 | 0.8913 to 1.0733 |
| m2-4 | affine_f32 | 0.9892 | 0.9511 to 1.7951 |
| m2-4 | affine_f64 | 1.0032 | 0.2577 to 1.0887 |
| m2-4 | stencil1 | 1.0003 | 0.9671 to 1.0404 |
| m2-4 | stencil2 | 0.9990 | 0.9368 to 1.0137 |
| m2-4 | mat8 | 1.0007 | 0.9624 to 1.0471 |
| m2-4 | mat16 | 0.9993 | 0.5462 to 1.0135 |
| scalar-1 | ichain | 1.0001 | 0.9984 to 1.0048 |
| scalar-1 | x87poly | 0.9998 | 0.9967 to 1.0036 |
| scalar-4 | ichain | 1.0006 | 0.9965 to 1.0028 |
| scalar-4 | x87poly | 1.0051 | 0.9924 to 1.0261 |

All medians are 0.93 to 1.03, within the round-to-round range; the controls without vector stores (mat8, mat16) move
as much as the kernels (mat8 1T 1.027). The one apparent gain, stencil1 at 1 thread per core (0.932, range 0.84 to 1.03),
does not repeat at 4 threads per core (1.000) and its range includes 1. Verdict: encoding the measured pairing rules
changed post-RA schedules but no kernel ran measurably faster; the model change does not merge. The GCC work is kept for
reference on branch `s14/S14-03-model` in the fork (knc.md, i386-knc.cc/.h; the T1 test is dropped).

E02-measured rules for any future scheduler work (card rows in `.work/_state/s15-03-card/e02-*.out`): a vector store
and vprefetch pair with a scalar or vector partner, in both orders; two vector stores do not pair; a disp32 or imm32
(scalar probe measured them together) prevents pairing; x87 issues alone; an unconditional jmp must not be the second
of a pair (2.4 to 2.6 extra cycles); fsqrt latency is unmeasured (knc.md says 3, donor prior 70).
