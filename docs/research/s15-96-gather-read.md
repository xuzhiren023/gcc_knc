# S15-96: row loops whose only indirect accesses are reads (host, slot 4; findings at GCC 3d4b27771ae, before code)

Question: why does parloops refuse NPB-CG's sparse row loop and HPCG's `ComputeSPMV_ref`, and what change accepts
them with exact results? Dumps: `-O3 -march=knc -ftree-parallelize-loops=60 -fdump-tree-parloops2-details-alias`;
probes `r1.c`..`r4.c` and the CG dumps are in `.work/_shared/S15-96/probe/`. Nothing here ran on the card.

## The refusal is not the indirect read

`evolution of offset is not affine` (cg.f90:524:46, `p(colidx(k))`) is printed while the reference is recorded and
decides nothing. `initialize_data_dependence_relation` (tree-data-ref.cc) asks `dr_may_alias_p` first; when two
references cannot overlap the relation is "no dependence" whatever their subscripts. Probe `r1.c`: the same loop
over `restrict` parameters or over distinct global arrays is already "parallelizing outer loop" today, and the
variant that stores through the index is "FAILED: data dependencies exist across iterations". Three other causes:

1. **NPB-CG: points-to information is lost on the loads PRE moves** (all of `conj_grad`'s loops, affine ones too).
   gfortran gives each module allocatable a descriptor with a `restrict` data pointer, and points-to analysis gives
   each its own target: `# PT = null { D.5641 }` on `_39 = a.data`. `q.data` and `p.data` are loaded in several
   loops, PRE inserts `pretmp_490 = MEM[&q].data` and `pretmp_496 = MEM[&p].data` in block 2, and
   `maybe_duplicate_ssa_info_at_copy` (tree-ssanames.cc, called from `eliminate_stmt`) copies points-to information
   only inside one block. The new names have none, so `ptr_derefs_may_alias_p` answers "may alias" for `q(j)`
   against `rowstr`, `a`, `colidx` and `p`:
   `ref_a: ...[_31][_34] ... ref_b: ...[pretmp_490][_56] = suml_245; ) -> dependence analysis failed`, then
   `lambda_transform_legal_p` returns false on the first unknown relation with a write. C reproducer: probe `r3.c`.
2. **HPCG's shape: an unknown relation between two reads refuses the loop.** `lambda_transform_legal_p`
   (tree-parloops.cc) tests `dependence_relations[0]` for "don't know" before its loop, which skips read-read
   pairs. That test is for the single relation pushed when there are too many references; here relation 0 is
   `nonzerosInRow[i]` against `matrixValues[i]`, two reads that may overlap:
   `ref_a: *_12, stmt_a: _13 = *_12; ref_b: *_8, stmt_b: cur_vals_39 = *_8; ) -> dependence analysis failed`.
   Probe `r4.c`: `q[i] = a[i] + b[i]` with only `q` restrict is refused for this reason alone.
3. **HPCG itself also lacks the proof for the write.** `yv`, `xv`, the row pointers and `nonzerosInRow` (a `char`
   array) all come from structure fields with no `restrict`; `yv[i]` against each read is "may alias". That is a
   run-time disjoint-range check (S15-93, not landed), so `ComputeSPMV_ref` stays refused after this ticket.

## Exactness: an x87 value live across the fork (measured on the host in assembly, probe `r2.c`)

Today's parloops already breaks the rule: for `rho += w[i]*w[i]` followed by a parallelized loop and `rho / w[0]`
it emits `fstpl 16(%rsp); call GOMP_parallel; fldl 16(%rsp)`, rounding the 80-bit sum that the serial program
divides unrounded. A value used inside the loop is rounded the same way when it is stored into the region's data.
GIMPLE has no way to say "this double still has 80 bits", and a `long double` copy is narrowed through memory
(`truncxfdf2` rounds unless unsafe math is on), so plain conversions cannot carry it: the pass refuses (C), or
carries the value with a narrowing the target promises not to round (D).

## What was built (GCC slot 4; the card binaries are from e864b0aea97, before the rebase; host only, nothing ran on the card)

All of it acts only under `-ftree-parallelize-loops`; the excess-precision parts only where the target's
`excess_precision` hook reports implicit wider evaluation (never x86-64 with SSE math).

- A. `eliminate_stmt` (tree-ssa-sccvn.cc): a replacement that loads the same reference as the name it replaces
  gets that name's points-to solution across blocks, without the non-null and alignment facts.
- B. `lambda_transform_legal_p`: an unknown relation 0 between two reads no longer refuses the loop.
- C. Refusal: a value of an excess-precision type, defined before the loop and not known exact (not loaded from
  memory, a parameter, an exact integer conversion, or a copy, negation or PHI of those), that is used in the loop
  or live after it. Opt-info: "missed: not parallelized: a value held in excess precision is ...". Off under unsafe
  math and `-fexcess-precision=standard`.
- D. Carry (lead's decision after red): a value that is only live after the loop is widened in the preheader and
  narrowed back after the exit by internal function `KEEP_EXCESS` (conversion optab `keep_excess`; i386 pattern
  `keep_excessxf{sf,df}2`, the existing no-rounding x87 move), and `update_ssa` gives every later use the narrowed
  copy. The fork then saves the XFmode value: `fstpt 0x110(%rsp); call GOMP_parallel; fldt 0x110(%rsp)` in
  `conj_grad`. A value used inside the loop is still refused: it reaches the workers through the region's data,
  and narrowing it there would add an x87 register to every row. `-fdbg-cnt=parloops_excess_carry:0` gives C alone.
- T1 (`check.py t1 --parloops-reads`, both pass): `knc-parloops-gather-read.c` (HPCG's shape with a restrict
  output, descriptor arrays, and the carried sum crossing the fork by `fstpt`/`fldt`); `knc-parloops-refused.c`
  (indexed write, HPCG without proof, the carried sum with the carry off, a sum used inside the loop).
- Limits: the carry assumes the value was still in a register in the serial program (a value the serial code had
  already spilled was rounded there); only the card comparison shows it.

**Why x86 output cannot change.** Without `-ftree-parallelize-loops` none of this is reached: A tests
`flag_tree_parallelize_loops > 1` before it copies anything, and B, C and D are inside the parloops pass, which
does not run. With the flag on x86-64, C and D ask the `excess_precision` hook first, and with SSE math it answers
"evaluate in the type itself", so no value qualifies, nothing is refused and `KEEP_EXCESS` is never created; the
i386 pattern is reached only from that internal function and is also disabled for a mode computed with SSE. What
can change x86 code under the flag is A and B, which let parloops take more loops; that is the ticket's purpose.
The new optab, internal function and debug counter add table entries to the compiler, not code to its output.
GCC branch rebased on `knc` 3d0bca6f96c (head c161484e02e); documented in `doc/md.texi` (`keep_excess`).

Loops taken, from the builds' opt-info (`.work/_shared/S15-96/build/*/build.log`):

| program | before | C alone | with the carry |
|---|---|---|---|
| NPB-CG | 11 source loops, none in `conj_grad` | +472 (init), +622 (`r = A.z`); 521 (`q = A.p`) refused "live across"; 332 and 253 (in `cg`: `x = norm_temp2*z`) and 607 (`p = r + beta*p`) refused "used in the loop" (332 was taken before, rounding `norm_temp2`) | as C alone, and 521 taken |
| HPCG | 5 | +SparseMatrix.hpp:130; some instances of Vector.hpp:60 and stl_algobase.h:922 refused "live across" | those carried; `ComputeSPMV_ref` still refused (cause 3) |

## Model (deep tier; inputs are S15-83 and S15-91 card results, no new measurement)

| Term | Value | Source |
|---|---|---|
| NPB-CG A: share of the row loops | 97% of run, 26 row loops per `conj_grad` (25 `q = A.p`, 1 `r = A.z`) | S15-83, cg.f90 |
| serial solve / hand team of 60 | 26.19 s / 0.87 s, whole run 31.14 / 4.28 s (7.3x) | S15-91 card |
| value live across the 25 `q = A.p` loops | `rho0` (x87 sum of `r(j)*r(j)`, used by `alpha = rho0 / d`) | cg.f90:502-577 |
| HPCG SpMV share | 28% | S15-83 |

Prediction, C alone: in `conj_grad` only `r = A.z` is taken, 1/26 of the row work: solve about 26.2 - 1.0 =
25.2 s, whole run about 1.03x, inside CG's launch-to-launch spread (S15-91: 29.7 to 50.1 s). With the carry: the 26
row loops run in a team of 60 as in S15-91's hand arm, one region per loop (S15-91: no measurable cost), so solve
about 0.9 to 1.5 s and the whole run 5 to 7x, exact if `rho0` is the only value the fork touches (the assembly
shows no other x87 store before a fork in `conj_grad`). Rejected if the carry arm's output differs from serial or
its whole run is under 3x. HPCG: within noise of before (SpMV untouched until S15-93).
Card job (lead): `.work/_shared/S15-96/card/lead.sh`, arms serial, before60, rule3-60 and carry60, NPB-CG 3 launches
each and HPCG 1; then `python tools/s15_96.py collect .work/_shared/S15-96/card/out/*.txt` (BUG lines first).

## Results (card 2026-11-23 04:54-05:48 EST, lead's run; captures `.work/_shared/S15-96/card/out/`)

`python tools/s15_96.py collect`; 60 threads on 240 CPUs; the capture records governor performance and a maximum
of 1238094 kHz. Binaries are from GCC e864b0aea97 (before the rebase on `knc`; the rebased compiler was not rerun).

| NPB-CG class A | launches, s | median s | against the fastest serial launch | NPB "Time in seconds" (shown launch) | initialization s |
|---|---|---:|---:|---:|---:|
| serial | 63.21, 30.23, 68.09 | 63.21 | 1.00 (30.23 s) | 56.19 | 6.98 |
| before60 (knc tip) | 28.38, 28.60, 29.92 | 28.60 | 1.06 | 23.41 | 4.91 |
| rule3-60 (A, B, C) | 27.58, 27.93, 27.28 | 27.58 | 1.10 | 22.69 | 4.83 |
| carry60 (A, B, C, D) | 4.29, 4.30, 4.31 | 4.30 | 7.03 | 0.86 | 3.37 |

- **Exactness, NPB-CG: every arm equals serial** on the 17 result lines of the shown launch: the 15 iterations'
  `||r||` (14 digits, values near 1e-15) and zeta (13 digits), the final zeta 0.1713023505403E+02 and the error
  line; all three verify. This is the printed output, not a dump of the vectors as in S15-91.
- **Serial was bimodal again** (S15-91 saw 29.7 to 61.7 s): two of three serial launches took over 60 s. Speedups
  are therefore against the fastest serial launch; against the serial median the carry arm would read 14.7x, which
  is the slow mode and not the compiler. The shown serial launch was a slow one, so its 56.19 s solve is not the
  reference; S15-91's serial solve was 26.19 s.
- **Predictions.** C alone: predicted about 1.03x whole run, solve 1.0 s shorter; measured 1.04x against before60
  (28.60 to 27.58 s), solve 23.41 to 22.69 s. With the carry: predicted solve 0.9 to 1.5 s and 5 to 7x; measured
  solve 0.86 s, whole run 4.30 s, 7.03x, the hand team's result (S15-91 h60: 0.87 s, 4.28 s). 78% of the carry
  arm's run is now initialization.
- **HPCG: no change in time, exactness UNVERIFIED.** One launch per arm: serial 710.8 s, before60 712.1, rule3-60
  715.6, carry60 709.7 (within 0.8%), as predicted with `ComputeSPMV_ref` still refused. The capture holds only
  the environment record: HPCG writes its residuals and rating to files the driver does not show, so no result
  line was compared for any arm. All four launches exited 0. `collect` first printed "exact" for them; it now
  prints UNVERIFIED when the serial arm shows no result line. S15-83 used the same driver for HPCG.
- Not measured: the rebased compiler (c161484e02e), any other program (C may turn off loops that were taken
  before, as cg.f90:332), thread counts other than 60, and x86 identity (lead).
