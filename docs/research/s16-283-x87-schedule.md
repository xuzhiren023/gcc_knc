# S16-283: the x87 pipe on KNC and the best schedule for x87 fallback code

Status: step 1 measured and confirmed (exclusive one-thread rerun t1x; packed t1 for screening;
exclusive 2 and 4 threads), step 2 audit done, step 3 search done (G2 partial); closed at step 3, see the verdict.

## Method

Family `x87` of the knc-char catalog (`tests/bench/knc-char/s16_283_x87.py`, 47 rows). Each row
is 32 units per loop round. The S6-03 protocol applies: 5 groups x 21 reps of 50-200 ms; the
median group's median worker is reported in TSC ticks per unit per thread. Card: production
7120, boot b5e1dacd (2026-12-06 about 00:10 EST), Turbo on. The TSC tracks the core clock at
Turbo, so ticks are core cycles (S15-67 vpmadd231d rows). Per-core cost at four threads is t4/4.

Rules come from R02 pp.32-34 and p.56 (verified, production stepping unspecified) and from the
ISA manual 327364-001 appendix B.1. Appendix B.1 lists FCOMI, FUCOMI and FCMOV as not supported,
so the compare rows use GCC's `fcom; fnstsw; testb; jne`. Numbers are from the card only. Model
and twin predictions were written in LEAD-REQUEST-2 before any run.

Runs:
- t1: `card_run --pack 30`, one row per slot (`.work/_shared/S16-283/out/t1.txt`).
- t2 and t4: exclusive, one core (`out/t2.txt`, `out/t4.txt`).

Anchors at one thread against S6-03:
- `fadd.rt` 2.07 against 2.08, and `fmul.lat` 3.01 against 3.02: pass.
- `fadd.lat` 3.31 against 3.02: fails the 3.5% rule. Its samples varied by about 5% inside each
  group. `pair.fadd_int` was noisy in the same way (4.61 against 4.09 at 2 and 4 threads).
- The same chain on zeros, `fadd_zero.lat`, measured 3.01. At 2 and 4 threads, `fadd.lat`
  measured 3.09 and 4.14 against S6-03's 3.08 and 4.13.

The exclusive one-thread rerun t1x (`out/t1x.txt`, same boot) settles it: `fadd.lat` 3.01 and
`pair.fadd_int` 4.09. The other 45 rows match the pack within 3.5% (median difference 0.24%). The pack
disturbed those two slots. The table below uses t1x for one thread: fmul 3.02, fdiv 39.26, fsqrt 70.5
(73.48 - 3.02).

## Measured x87 table

Values are TSC ticks, about core cycles. "Chain" is the cost per link of a dependent chain at one
thread. "Core" is the cost per operation on one core with four threads. One-thread values come from the
exclusive rerun t1x. Rows marked "per-sequence repeat cost" (the `.rt` rows) give the cost of one
repeated independent sequence, not a dependent-link latency.

| Operation | One thread | Core (4 threads) | Evidence rows |
|---|---|---|---|
| fadd/fsub st(i) latency | 3.01 | 1.03 per op | fadd_zero.lat, fadd.rt |
| fmul latency / multiplier occupancy | 3.02 | 2.01 | fmul.lat |
| memory-operand fadd/fmul m32/m64 | latency 3.02, same as the register form | 1.03 add, 2.01 mul | faddl/fadds/fmull.lat |
| fdiv latency / occupancy | 39.26 | 38.0 | fdiv.lat |
| fsqrt latency / occupancy | 70.47 (73.48 - 3.01) | about 69 | fsqrt_fadd.lat |
| fchs, fabs in a fadd chain | +1.08 per link (4.08-4.09 against 3.01) | one issue | fchs/fabs_fadd.lat |
| fld st(i), fstp st(i), fxch | no latency beyond the 2-cycle issue gap | one issue each | fld_fstp.lat = .indep 4.09; fxch.rt 2.08; fadd_fxch.dep = fadd_fxch |
| fldl/flds then use | no stall when adjacent (4 issues, 8.12) | one issue | ld_use.adjacent_l/s = hoisted 8.12 |
| fldt (m80) | hidden at 1 thread | about 3.0 per load | ld_use.adjacent_t (32.25/4 - 2 x 1.03)/2; spill80 6.05 = fstpt 3.03 + fldt 3.02 |
| fildl | hidden at 1 thread; 10.15 at 2 threads (open) | issue-bound | ld_use.adjacent_int |
| fst/fstp m32/m64 | one issue | 2.04 per store | fstl.rt, fld_fstpl/fstps |
| fstpt m80 | +1 over fstpl (5.06) | about 3 | fld_fstpt.rt |
| fistp m32, per-sequence repeat cost | about 6 (7.10 with the fld) | about 6, unpipelined | fld_fistpl.rt |
| `(int)x` sequence: fldcw, fistp, fldcw (one `fistp` insn in GCC), per-sequence repeat cost | 21.11; fldcw about 7 each | 11.1 per sequence | trunc_seq.rt |
| spill round trip, store then reload the same slot, m32/m64 | 8.04 | 3.05 | spill64/spill32.lat |
| spill round trip m80 | 9.06 | 6.06 | spill80.lat |
| store then reload another line | 4.09 (no interlock at 1 thread) | 3.05 | spill64.indep |
| x87 -> int -> x87 through memory | 19.13 chain; 12.13 without forwarding | 9.07 | int_roundtrip |
| fcom; fnstsw; testb; jne, per-sequence repeat cost | 10.12 | 8.46 | fcom_branch.rt |
| compare on a fadd result | +3.01 (full fadd latency; 13.13 against 10.12) | | fcom_branch.lat |
| pairing of x87 with int (either order), vaddps or fxch | never: each x87 instruction is its own issue | | pair.* = 4.09 per unit |
| imulq r64 | about 9 per imul, unpipelined | 9.06 | pair.imul.rt (three chains) |
| fadd next to imulq | 10.12 per pair: imul blocks x87 issue | 10.07 | pair.fadd_imul |
| integer work under fdiv | free: 16 addq beside one fdiv, 39.20 | | gap.fdiv_int16 |
| independent fadd under fdiv | +0.8 per fadd | +0.83 | gap.fdiv_fadd4 |
| int issue between dependent fadds | +1.07 per link (4.08 against 3.01) at 1 and 2 threads; issue-bound at 4 | | gap.fadd_int1/2, gap.faddl_int2 |

Open items:
- fild at 2 threads, and fld+fmulp at 2 and 4 threads (6.08 and 10.1 per thread; about 0.5 core
  cycles per pair above the issue count): measured, not explained.
- spill64.lat and spill32.lat at 2 threads have spread 14-15% (flagged).

## Scoring: model against twin

Full per-row table: `.work/_shared/S16-283/score.tsv`.

| | Median error | Within 10% | Rows decided |
|---|---|---|---|
| Hand model | 1.9% (111 points with a value) | 66 of 111 | won 30 |
| knc-twin 0.4.0 | 15.8% (141 points) | 64 of 141 | won 14, tied 67 |

Twin assumptions:
- Confirmed:
  - x87 issues alone, never paired (`pairing.x87_pairs_with_scalar` false); the same holds for
    vector ops and FXCH.
  - `latency.x87_sqrt` 70.
  - `latency.x87_control` 7 per fldcw at one thread.
- Rejected:
  - `latency.x87_move` 3: fld st(i), fstp st(i), fxch, fchs and fabs add at most 1. Twin error on
    those rows was +26% to +49%.
  - `x87.mem_operand_serializes`: a memory-operand fadd holds neither its context
    (gap.faddl_int2 = gap.fadd_int2) nor extra latency.
  - `latency.x87_load` 3 + `x87_mem_operand_load` 1: fldl to faddp adjacent shows no stall at one
    thread. This conflicts with S12-31's fldl+fmull = 7 in compiled row loops; the knc-twin owner
    should reconcile the two.
  - Store-to-load: 8 measured against 10 predicted. The 4-cycle post-store interlock does not
    appear at one thread (spill64.indep 4.08 against 7.12).
- Missing from the twin:
  - x87 store occupancy (2 per core for m32/m64, about 3 for m80, about 6 for fistp).
  - fldt occupancy (about 3.0).
  - fldcw occupancy (about 2 per core, not 7).
  - imulq is unpipelined at about 9 and blocks x87 issue (twin: 3.44 at one thread, 4.12 at four).

The twin under-predicts these by 44-89% at 2 and 4 threads.


### Twin calibration table (for the knc-twin owner; machine-readable copy `.work/_shared/S16-283/twin-calibration.yaml`)

Twin 0.4.0 median |error| on the 47 rows at 1/2/4 threads is 15.8%; the hand model's is 1.9%.

| Parameter | Twin | Card | Evidence row |
|---|---|---|---|
| latency.x87_move (assumed) | 3 | 1 (inside the issue gap) | fld_fstp.lat = .indep 4.09; pair.fxch.rt 2.08; fadd_fxch.dep = fadd_fxch |
| x87.mem_operand_serializes (derived) | true | false | gap.faddl_int2 = gap.fadd_int2 4.08 |
| latency.x87_mem_operand_load (derived) | 1 | 0 | faddl/fadds/fmull.lat 3.02 |
| latency.x87_load (derived) | 3 | at most 2 | ld_use.adjacent_l = hoisted_l 8.12 (conflicts with S12-31) |
| latency.x87_sqrt (assumed) | 70 | 70.47 (confirmed) | fsqrt_fadd.lat |
| occupancy.x87_sqrt | none | 69 | fsqrt_fadd.lat at 4 threads |
| latency.x87_control (assumed) | 7 | 7.0 (confirmed) | trunc_seq.rt - fld_fistpl.rt |
| occupancy.x87_control | 7 | 2 | trunc_seq.rt at 4 threads |
| occupancy x87 store m32/m64, m80, fistp | none | 2.04, 3, 6 | fstl.rt, fld_fstpt.rt, fld_fistpl.rt at 2/4 threads |
| occupancy x87 load m80 | none | 3.0 | ld_use.adjacent_t at 2/4 threads |
| store-to-load, x87 spill (derived) | 7 | 6 (+2 load) | spill64.lat 8.04; m80 9.06 |
| load_after_store_interlock (derived) | 4 | 0 at 1 thread | spill64.indep 4.08 |
| latency.x87_compare (assumed) | 3 | fcom->fnstsw 3, fnstsw->test 5 | fcom_branch.rt 10.12, .lat 13.13 |
| imulq r64 | pipelined (3.44 per op, 3 chains) | 9.06 per op per core, unpipelined, holds the x87 unit | pair.imul.rt, pair.fadd_imul |
| pairing.x87_pairs_with_scalar | false | false (confirmed; also vector, fxch) | pair.* 4.09 |

## Audit: knc.md against the measurements (step 2)

knc.md gives every i387 type that is not fmul or fdiv the reservation `knc_fp`: latency 3, one
issue with both pipes. `imul` falls to `knc_serial`: latency 4, one issue.

| i386 type (insns) | knc.md today | Measured | Verdict |
|---|---|---|---|
| fop (fadd/fsub reg and mem) | 3, 1 | 3, 1 per core | right |
| fmul | 3, fp x2 | 3, 2 | right |
| fdiv | 38, fp x38 | 39, 38 | right (1 short on latency) |
| fpspc (fsqrt; also fprem, fsin, f2xm1, unmeasured) | 3, 1 | sqrt 70, about 69 occupancy | wrong: about 67 cycles under |
| fsgn (fchs, fabs) | 3 | adds at most 1 | over by 2 |
| fmov register, fxch | 3 | at most 1 | over by 2 |
| fmov load m32/m64 | 3 | hidden by the issue gap | over |
| fmov load m80 | 3, 1 | occupancy about 3.0 | occupancy missing |
| fmov store m32/m64 | 3, 1 | occupancy 2 per core | missing (half rate) |
| fmov store m80 | 3, 1 | occupancy about 3 | missing |
| fistp (GCC's fix_trunc insn emits fldcw/fistp/fldcw) | 3, 1 | 21 latency, 11 occupancy per core | wrong: large |
| fcmp, then x86_fnstsw_1 (i387) | 3 + 3 | compare to branch 10 at one thread, 8.5 per core | about right |
| imul | 4, 1 (`knc_serial`) | about 9 latency and occupancy; holds the x87 unit | wrong: under by 5, and the shared x87 unit is not modeled |

Reg-stack and FXCH: an FXCH costs exactly one issue opportunity, has no latency and never pairs.
Where an FXCH sits does not matter, only how many there are. A KNC FXCH placement step after
reg-stack gains nothing; fewer FXCHs, or a pre-reg-stack order that needs fewer, can.

Sched2 under the measured model: the big errors are on long-latency x87 (sqrt, the fistp
sequence, imul). There, wrong latencies make sched2 leave independent work after the operation
instead of under it. For the common add/mul/load forms knc.md is right or slightly conservative.
At one thread every x87 instruction costs at least the 2-cycle issue gap. A dependent fadd/fmul
pair then costs 3, so the only gain left to scheduling on straight-line code is interleaving
independent chains (3 to 2 per op). That is the S16-02 L5 mechanism, and S16-273 already priced
its ceiling.

## Step 3: hot-block search (model only; card timing not done yet)

Tool: `tools/s16_283_x87sched.py census W...`. Inputs are the S16-149 PC screens and the
S16-273 disassembly. It takes the 12 hottest basic blocks of each workload, parses them into an
x87 stack dataflow graph, and searches orders with timing-aware randomized list scheduling. The
search keeps the stack depth at most 8 and recomputes the FXCH count for each order. It uses the
same operations and rounding points as GCC. The cost model is the table above. The output is in
`.work/_shared/S16-283/step3-census*.txt`.

These are the best orders found, not proven optima. LB is max(critical path, issue bound,
divider sum). Gain is share x (1 - best/gcc). The ceiling assumes every listed block gets its
best order.

Validation of the GCC-order model on compiled code: the S1 collide per-cell blocks sum to about
1337 cycles, which is 1003 ns at 1.333 GHz. S16-273 M1b measured 1027.5 ns per cell, so the model
is 2.4% low.

| workload | stratum | top block (insns, share) | gcc | best | LB | block gain | 12-block ceiling |
|---|---|---|---:|---:|---:|---:|---|
| S1 collide | S | 0x40cf83 (477, 64.0%) | 1220 | 1111 | 816 | 5.71% | 7.78%, 1.084x |
| H5 | H | 0x403728 (140, 75.9%) | 366 | 338 | 228 | 5.81% | 7.26%, 1.078x |
| S6-ex2 SpMV | S | 0x503610 (7, 29.3%) | 12 | 10 | 10 | 4.88% | 5.10%, 1.054x |
| N6 | N | 0x40390b (6, 28.1%) | 12 | 11 | 10 | 2.34% | 3.59%, 1.037x |
| H8 | H | 0x41d000 (12, 5.7%) | 24 | 23 | 20 | 0.24% | 1.67%, 1.017x |
| S10 | S | 0x46c230 (119, 7.8%) | 330 | 328 | 198 | 0.05% | 1.17%, 1.012x |
| G2 | G | 0x404198 (2981, 12.5%) | 7168 | 7152 | 5650 | 0.03% | 0.40% after 3 of 12 blocks (partial, run stopped) |

The geometric-mean ceiling over the six finished workloads (strata S, H and N) is 1.047x. That
covers only the x87-heavy programs; across the whole corpus the effect is smaller. G2 is partial:
its first three blocks (23% of G2 samples) gain 0.40% together, and the run was stopped.

- Where gains exist, they come from two sources. One is interleaving independent x87 chains
  inside long blocks (S1, H5). The other is filling the 2-cycle gap with integer work that pairs
  (the S6-ex2 SpMV loop: its four integer ops fit into two paired issues, so 7 instructions take
  10 cycles instead of 12).
- Huge blocks (G2, 3000-9000 instructions) are already at the issue bound in GCC order. Their LB
  gap is latency the search cannot hide.
- Separate finding (not scheduling): N6 0x4038a3 and S1 contain store-reload pairs
  (`fstpl`/`fldl`, `fstps`/`flds`) for ISO excess-precision rounding. Each costs 8 cycles on the
  chain. They are kept because the semantics require them.
- H5 0x403728 (complex float arithmetic) has 15 `fxch` and 23 m80 spill ops (`fstpt`/`fldt`). The
  search keeps the spills, because the register allocator owns them, so its gain is only the
  reordering part.
- The block LB used memory latencies when this census ran. It can exceed best by 1 cycle on
  blocks that end in a store (G2 0x41b798: LB 14, best 13); the tool is fixed.

## Verdict: closed at step 3 (LEAD-ANSWER-6)

The model's raw ceilings (d = 1, the whole best-found gain realized) for hand-scheduling the top
blocks are:
- S1 0x40cf83: 1220 -> 1111 cycles on a 64.0% block, 1/(1 - 0.0571) = 1.061x.
- H5 0x403728: 366 -> 338 cycles on a 75.9% block, 1.062x.
- S6-ex2 0x503610: 12 -> 10 cycles on a 29.3% block, 1.051x.

The 12-block raw ceilings are at most 1.084x (S1), and the raw geometric mean over six workloads is
1.047x.

The gate figures use d = 0.6, so 1/(1 - 0.6 x gain):
- the three top blocks give 1.036x, 1.036x and 1.030x;
- the 12-block ceilings give 1.049x (S1), 1.046x (H5), 1.032x (S6-ex2), 1.022x (N6), 1.010x (H8)
  and 1.007x (S10), a geometric mean of about 1.03x.

Every figure, raw or gated, is below the 1.10x admission gate (ADR-0024), so a search-based x87
scheduler pass in GCC is not admitted.

Such a pass would cost:
- a stack-aware list scheduler after reg-stack (or one that models the stack inside sched2), on the
  order of 1500-2500 GCC lines;
- a new legality surface: stack depth 8, FXCH count, and rounding points that must not move;
- compile time that grows with block size (this Python search spends minutes on G2's
  3000-instruction blocks).

The cheap part, correcting knc.md's x87 reservations (the audit above, about 30 lines), goes to a
lead follow-up ticket. One card arm there, S1 0x40cf83, checks the model's 1.061x prediction.

G2 is partial: 0.40% after 3 of 12 blocks. Its run was stopped on the 5825-instruction block,
0x40e926, and not waited for.
