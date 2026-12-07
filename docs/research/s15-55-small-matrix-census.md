# S15-55: fixed-shape small-matrix products on KNC, census and model (no-go)

Ticket S15-55, from S15-51 gap G3 (`s15-51-icc-inference.md` on branch `s15/S15-51`). Research only: no compiler was
built or changed, nothing ran on the card, no new knc-twin run. No held-out program (bzip2, Q3, Q5, PolyBench adi,
PolyBench durbin) was opened, compiled or scanned. Sources were read in the shared trees (corpus packages extracted to
`.work/_state/S15-55-census/`, deleted after the scan; `genset/src`, `corpus-build/milkyway-nbody`, `wrf-trial/WRF`) and
read-only in knc-boinc.

## Result

No development unit has a hot fixed-shape 4x4 or 8x8 product, transpose or matrix-vector product. The only fixed small
shape in any unit's hot code is MilkyWay's quadrupole term, a symmetric 3x3 FP64 matrix times a 3-vector inside the
scalar tree walk, and its share is far under 1% of the M5 case. The gate (at least 5% whole-program on at least two
programs) fails with zero programs. **No-go; no code ticket.** The 2-D technique itself stays plausible (twin 8-9x on an
aligned 4x4 FP32 product), so the BACKLOG row should stay parked with the reopen condition at the end.

## 1. Census

Method: (a) each unit's measured profile (M4 baseline `m4-baseline.md` "Hot functions", S15-09 for MilkyWay, knc-boinc
card timers, S12-26 for WRF) names the hot regions, which were read in the source; (b) `tools/s15_55_scan.py` over every
development unit's source, for nests of constant 2..8-trip loops around a multiply-add and for hand-unrolled blocks of
constant-subscript products. The scan cannot see a short product written with struct fields (MilkyWay's three lines);
the profile reading (a) covers that.

| Unit (M5 development) | Hot regions (profile share) | Fixed-shape small product in hot code | Scan hits |
|---|---|---|---|
| PB-gemm, atax, cholesky, ludcmp, jacobi-2d, heat-3d | init loops, ordered reductions, stencils (M4) | none; dimensions are run-time PolyBench sizes | none |
| STREAM | copy/scale/add/triad | none | none |
| NPB-CG | indexed sparse reduction 84% | none | none |
| NPB-EP | pair loop with `log` 53% | none | none |
| NPB-MG | stencils resid/psinv/rprj3 | none (`do ax=1,3` is a halo axis loop) | none |
| NPB-IS | rank, randlc | none (integer) | none |
| HPCG | SpMV/SymGS on a 27-point matrix | none; the 3x3x3 nests are problem generation and checks | 4 setup nests |
| zlib, SQLite | deflate, VDBE, sort compare | none (`trans[8][8]` in SQLite is a token state table) | none |
| Q1 ray tracer (InOneWeekend) | `sphere::hit`, `trace` | none; vec3 dot/cross, no matrices | none |
| Q2 vec3 batch | `out = 0.5*out + in` | none | driver loop only |
| Q4 reference dgemm + C orders | m,n,k = 17,31,9 at run time | none; small but not fixed-shape, odd sizes | none |
| Q6 re2c lexer | generated scanner | none (integer) | none |
| WRF Miami case | Thompson 5.8%, advection 2.5%, MYNN-EDMF 2.3%, RRTMG on radiation steps (S12-26) | none; `cgg(3,1)` products are gamma-table scalars | Thompson table scalars |
| LLM decode GEMV (S14-08, moved to M6) | quantized GEMV, K in the thousands | none | n/a (no unit source yet) |
| MilkyWay N-body (core-small) | setup-dominated; force map under 1% (S15-09) | `nbGravity` quadrupole: `Qdr = Q*dr`, symmetric 3x3 FP64 (6 values), 15 x87 ops per cell interaction; `hackQuad` 3x3 outer products in the tree build | below scan threshold (found by profile) |

knc-boinc workloads (the same MilkyWay code with knc-boinc's patches): real workunit 117676 on the card spends 292 s of
1,673 s in the force phase (17.5%), and the walk is under 2% of a real task (knc-boinc STATUS, S10-07 real-steps run,
2026-11-17); about 75% of the force phase is the external potential, not the walk (S10-02 walk profile). The host
screensaver (`knc_nbody_graphics.cpp`) may use view transforms but runs on the host, not the card. PhiChat-style decode
(GEMV, RMSNorm, softmax, RoPE as 2x2 rotations applied element-wise) has no fixed small product either.

Outside the corpus: NPB BT (`solve_subs.f90`: `matmul_sub`, `matvec_sub`, `binvcrhs`, 195 lines of hand-unrolled 5x5
FP64 block algebra) and NPB LU (`blts`/`buts`, 5x5 `tmat`) are the only public-benchmark code on disk with hot
fixed-shape blocks. They are not M5 units and were never profiled here, so their share is unknown. Common user code with
the shape (graphics 4x4 transforms of vertex streams, robotics 3x3/4x4 homogeneous transforms and 6x6 Jacobians, FEM
element matrices) is not represented by any unit.

## 2. Model (model-first, standard tier)

```text
Model
Region: fixed-shape small-matrix product per unit / profile share p (table) / plausible s per shape (table) / Amdahl cap.
Hardware: 7120 full profile (knc-twin card-7120-measured, from S15-51); compiler knc as used by S15-51; no new build.
Accounting unit: one output element; time unit: core cycles (twin); evidence date 2026-11-19; all twin numbers
unvalidated_scenario_estimate (shape outside knc-twin 0.4's validated HPCG/sparse set).
```

Per unit (p is whole-program):

| Unit | Shape | p | Regional s (best case) | Amdahl cap 1/(1-p+p/s) | Source |
|---|---|---|---|---|---|
| 17 development units other than MilkyWay | none | 0 | n/a | 1.000 | census table |
| MilkyWay M5 core-small | 3x3 sym FP64 matvec in the x87 walk | < 1% (whole force map); quad matvec part under 0.15% (15 of about 112 x87 ops on the cell path, S15-04 section 1, times under 1%) | about 1.0-1.05 (below) | < 1.0001; < 1.01 even if the whole force map were free | S15-09; S15-04 |
| knc-boinc real task 117676 (not an M5 unit) | same | walk < 2%; quad matvec part about 0.3% | about 1.0-1.05 | < 1.0002 | knc-boinc S10-07, S10-02 |

Per shape (regional, for a future unit that has the shape):

| Shape | Baseline GCC-KNC | 2-D form | Estimate | Source / class |
|---|---|---|---|---|
| 4x4 FP32, 64-byte aligned, contraction allowed | -O2: masked 4-lane gather per row of A, scatter per column of C | 2 loads, 4 vpermf32x4, 4 multiply/FMA with {aaaa}..{dddd} swizzled B, 1 store | 23.75 -> 2.82 cycles per element at 1 context (8.4x), 9.06 -> 1.00 at 4 (9.0x) | S15-51 twin, unvalidated estimate |
| 4x4 FP32, `-ffp-contract=off` | same | 4 vmulps + 4 vaddps (first add onto +0, section 3) instead of 4 FMA | about +4 vector ops per 16 outputs on 11; still several times faster | hand count, E |
| 4x4 FP32, unknown alignment | unaligned pairs or gathers | + 2 vloadunpack pairs, 1 vpackstore pair | 3-4 vector ops per matrix (S15-51) | hand count, E |
| 8x8 FP32 | not compiled here | 2 rows per zmm: 8 loads, 8 vpermf32x4 to duplicate B row pairs, 8 vpermf32x4 to place A(r,k)/A(r+1,k) per 256-bit half, 32 multiply/FMA with swizzled A, 4 stores | about 60 vector ops per 64 outputs (0.94 per output) | hand count, E; baseline not modeled (p = 0 makes it moot) |
| 3x3 FP32, packed rows | not compiled here | rows straddle 128-bit lanes: one vpermd per input to pad to 4x4, then the 4x4 form, masked store; 9 of 16 lanes useful | about the 4x4 count + 3 ops | hand count, E |
| 3x3 sym FP64 in an x87 scalar walk (MilkyWay) | 9 fmul + 6 fadd on x87 | 3 stores of dr, 1 unaligned load pair, 3 vpermd to form the columns, 3 vmulpd with {1to8} dr, 2 vaddpd, 1 store, 3 x87 reloads: about 17 ops for 15, plus two 12-cycle store-to-load round trips on the chain | gain only from x87-unit occupancy (binding at 4 contexts, S15-04 section 3): at most 15 of about 250 unit cycles per cell interaction (S15-04 x87-unit floor 247), so s <= 1.05, likely about 1.0 with the latency | hand count, E |
| 5x5 FP64 (NPB BT/LU, outside corpus) | not compiled | 25 doubles = 3.1 zmm; lanes across independent grid lines (practice V7's "another lane axis") fit better than one block per register | not modeled | n/a |

T_lb / T_pred / T_meas for the corpus: not computed. With p = 0 on every unit but one, and p under 1% there, no
regional bound or prediction can change the decision (model-first step 1 and "Stop before over-modeling"). Nothing was
measured.

Gate arithmetic: programs at or above 5% whole-program: 0 (MilkyWay < 0.01%, all others 0). Phase 2 is not justified.

## 3. Facts for whoever reopens this

1. **Signed zero.** The source sums from `s = 0.0f`. Starting the 2-D form with `vmulps` (as the S15-51 `g3_mat4_2d`
   kernel does) returns -0 where the source returns +0 when all four products of an element are -0. Legal forms: first
   term as an FMA onto a +0 register (`vfmadd132ps` with a zero addend, no extra op; legal where contraction is) or
   `vmulps` then `vaddps` onto +0; plain `vmulps` first only under `-fno-signed-zeros`. S15-51's check data (integers
   -4..4, seed 51) has 0 of 256 elements with that sign difference, so its "exact" check did not exercise the case.
2. **Contraction.** Under `-ffp-contract=off` (MilkyWay, every bit-identical build) each term is a separate multiply and
   add; the per-element order (i ascending) is kept by the 2-D form either way, since each lane sums its own element.
3. **Alignment.** The fast form wants one matrix per 64-byte line. Fixed-shape arrays in user code are often members of
   structs (MilkyWay's quad sits at node offset 80 of 160-byte cells), which costs unaligned pairs.
4. **What the measured card evidence says about the lane-axis alternative.** knc-boinc's S6-03 8-lane gravity walk
   (bodies across lanes, quadrupole included) gained about 2% of the force phase on the card (13.10 vs 13.39 s).
5. Practice V7 (R13 §V, printed pp.1153-1155; R15 §§III-IV pp.1616-1618) stays "local verdict untested": nothing here
   tested it, because no unit needs it. R13 §VI.F, printed p.1157 (PDF p.9 in the local text, where the ticket says
   p.8), reports conventional vectorization of 4x4 SP and DP products about 50% slower than scalar (verified in the
   source; configuration Table 6.1 p.1155, production status unspecified).

## 4. Follow-up text (for the lead; no code ticket)

BACKLOG parked row, replacement text: "Small-matrix 2-D vectorization (4x4/8x8 one matrix per zmm, vpermf32x4 and
swizzles). S15-55 census 2026-11-19: no M5 development unit has a hot fixed-shape product (MilkyWay's 3x3 FP64
quadrupole term < 0.01%). Reopen when two scored units have such a product at 5% or more of whole-program time (e.g. a
graphics/robotics transform unit or NPB BT/LU added and profiled); start from s15-55-small-matrix-census.md section 3
(signed zero, contraction, alignment)."

## 5. Reproduce

```
python tools/s15_55_scan.py <corpus dev sources> tools/genset/q1.cpp tools/genset/q2.cpp tools/genset/q4.cpp \
  tools/genset/q6.c <genset>/raytracing-v4.0.2/src/InOneWeekend <genset>/re2c-3.1/extract/re2c-3.1/examples/c/submatch \
  <genset>/lapack-3.12.0/BLAS/SRC/dgemm.f <milkyway>/nbody/src <WRF>/phys/module_mp_thompson.F <WRF>/phys/MYNN-EDMF \
  <WRF>/phys/module_ra_rrtmg_lw.F <WRF>/phys/module_ra_rrtmg_sw.F <WRF>/dyn_em
```
Corpus dev sources: PolyBench gemm/atax/cholesky/ludcmp/jacobi-2d/heat-3d, NPB-OMP CG/EP/MG/IS, HPCG `src`, zlib,
SQLite amalgamation, `stream.c`, extracted from `.work/_shared/corpus/` (bzip2 not extracted, adi/durbin not extracted).
Output as in section 1: four HPCG setup nests, the Q2 driver loop, Thompson table scalars; with NPB BT/LU/SP added,
BT `solve_subs.f90` (195 lines) and LU `blts.f90`/`buts.f90` (10 lines each).
