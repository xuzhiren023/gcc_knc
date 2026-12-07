# S15-04 phase 1: x87 census and model for scalar double loops

Compiler: slot 4 build at knc head 04233740366, read-only, `-O2 -march=knc -ffp-contract=off` (units built with their
own `-std` flags where the corpus driver sets them). Census tool: `tools/s15_04_census.py` (innermost backward-jump
loops of `-S` output: x87 ops, fxch, stack-slot round trips, indexed stack arrays, rounding store/reload pairs).
Model: knc-twin 0.4.0, profile card-7120-measured, L1-warm data, 1 and 4 contexts, every number an
`unvalidated_scenario_estimate` (this shape, a pointer walk with fsqrt/fdiv, is not a validated shape).
Scratch (kernels, results): `.work/_state/s15-04/e1/`. No held-out program (bzip2, Q3, Q5, PB-adi, PB-durbin) was compiled
or used. WRF was not recompiled (S14-52 covers it).

## Result in one paragraph

Of the four mechanisms in the ticket only MilkyWay nbGravity shows the patterns, and none of them clears the gate.
(1) Accumulators and invariants are spilled by IRA because the x87 file is 8 deep and the accepted-interaction path
already peaks at depth 8 with them in memory; keeping them in registers needs depth about 14, so it is an ISA limit, not
a missed optimization. (2) The 3-element `local_eps` array is not scalarized because SRA rejects the variable index;
fixing it is worth 1.6% of the compute of one interaction. (3) fsqrt/fdiv overlap: the list scheduler gains 2.2% at
4 contexts because the x87 unit (4 fdiv + 1 fsqrt) is the binding resource, not code order. (4) All PolyBench dev
units, NPB CG/MG/EP, HPCG and BLAS have no accumulator, invariant or array round trips in their hot loops. Whole-program
ceiling on MilkyWay is about 1.3% for the legal subset (2.2% with `-fno-math-errno`), on any other unit below 1%.
Verdict: no-go for all four against "at least 5% on at least two corpus programs". A different, larger pattern was
found in the ISO-mode Q units (rounding store/reload pairs) and is recorded as a lead for another ticket.

## 1. What each loop does (static counts)

Rows are the hot innermost loops. `fxch`, `drop` (fstp %st(0)), `inv` (loads of stack slots not stored in the loop),
`rt` (stack slots stored and loaded in the loop: slots / loads / stores), `idx` (indexed stack array access),
`rnd` (adjacent `fstp X; fld X`, a rounding spill).

| Unit | Hot loop (source of weight) | x87 ops | fxch | inv | rt | idx | rnd | Note |
|---|---|---:|---:|---:|---|---:|---:|---|
| knc-boinc repro `s10_walk` | accepted interaction, quad path | 116 | 6 | 4 | 5 / 10 / 8 | 1 | 0 | 14 drops, 1 fsqrt, 4 fdiv |
| MilkyWay `nbGravity` (corpus build) | same loop, real code | 112 | 6 | 4 | 5 / 10 / 8 | 1 | 0 | matches the repro |
| MilkyWay `nbStepSystemPlain` .L13 | leapfrog update | 88 | 6 | 14 | 6 / 12 / 10 | 0 | 0 | body arrays, small share |
| PB-ludcmp init, reductions A and B (M4: 60.7%, 19.5%, 18.3% of PCs) | scalar init, ordered vector-product fold | 24 to 56 | 0 | 0 | 0 | 0 | 0 | only `fildl` and ordered-fold temp reads |
| PB-cholesky init (M4: 96.4%) | scalar init | 32 | 0 | 0 | 0 | 0 | 0 | |
| PB-gemm, atax, jacobi-2d, heat-3d | scalar remnants | 3 to 73 | 0 to 1 | 0 | 0 | 0 | 0 | M4 profile: no stack access in hot loops |
| NPB-CG `conj_grad` (M4: 84% indexed reduction) | indexed sum | 8 to 32 | 0 | 0 | 0 | 0 | 0 | vector product, then ordered x87 fold from a stack temp |
| NPB-MG resid, psinv, rprj3 | stencil remnants | 18 to 29 | 4 to 7 | 0 | 0 | 0 to 1 | 0 | fxch only |
| NPB-EP `MAIN__._omp_fn.1` .L51 (M4: 52.6%) | pair loop with `call log` | 57 | 11 | 1 | 6 / 6 / 6 | 2 | 0 | 3 sums and 3 values kept across the call: x87 is caller-saved (ABI). Also `fnstcw/fldcw` x2 per `(int)` |
| HPCG SpMV/SymGS (twin fixture, S12-30 shapes) | row loop | 24 | 0 | 0 | 0 | 0 | 0 | |
| Q4 dgemm (Fortran) | k loop | 32 to 44 | 0 to 1 | 0 | 0 | 0 | 0 | ordered fold bridge |
| Q4 driver `bad_order` (`-std=c++11`) | C++ kernel | 40 | 0 | 0 | 1 / 8 / 8 | 0 | 8 | rounding spills |
| Q2 `batch` (`-std=c++11`) | `out = 0.5*out + in` on vec3 | 38 | 2 | 0 | 1 / 6 / 6 | 0 | 6 | rounding spills, 3 per element |
| Q1 `trace`, `lambertian::scatter` (`-std=c++11`) | ray code | 46 to 86 | 3 to 11 | 1 to 9 | 1 to 4 | 0 | many | rounding spills in vec3 temporaries |
| Q6 (re2c), SQLite, zlib, STREAM, NPB-IS | integer or vector | none | | | | | | no scalar double loop |

The only scalar double loop with accumulators, invariants and an array all in memory is nbGravity, as the ticket says.
Everything else in the development corpus that is scalar x87 either keeps its working set in registers (PolyBench,
HPCG, NPB-CG/MG) or is forced through memory by the ABI (EP across `call log`) or by ISO rounding (Q units).

## 2. Which pass loses each pattern (nbGravity repro)

Dumps: `-fdump-tree-esra/sra/lim2/lim4/pre/fre1`, `-fdump-rtl-ira/sched2/stack`, in `.work/_state/s15-04/e1/dump/`.

| Pattern | Where it is lost | Why |
|---|---|---|
| `a.x/y/z` accumulators in stack slots | GIMPLE has them as SSA PHIs in registers. IRA (`.ira`, Disposition) assigns `mem` to 10 pseudos: the 3 accumulators, the 3 `p->pos` invariants and 4 others | Pressure. Peak x87 depth on the hot path is 8 (counted over the straight-line quad path, `final 0`). Holding 3 accumulators and 3 invariants in registers would need about 14. IRA spills whole live ranges (no intra-loop split on the conditional quad path). `-fira-region=all`, `-O3`, `-fsched-pressure` do not change it (census identical, or 12 fxch with `-fsched-pressure`) |
| `p->pos` invariants reloaded (3 `fldl` per visit) | Same spill | A reload from the frame is the cheapest rematerialization (one load that the consumer needs anyway); the opening-test path (about 18% of visits: 1087M visits, 893M interactions) pays 3 loads |
| `local_eps[3]` copied every interaction, indexed load | `sra`: `Disqualifying local_eps - No scalar replacements`; the access `local_eps[iftmp]` has an index from `t==-2?2:t==2?0:1` | SRA requires constant indices. LIM cannot hoist because the array is rebuilt from `eps` inside the branch and ends in a CLOBBER. A select chain (`t==-2?e2:t==2?e0:e1`) removes it (variant v1) |
| fsqrt, then two fdiv as one chain | `sched2` runs, but the x87 unit is the binding resource (section 3); `sched1` is off at -O2 | Overlap exists only with independent work, and the quad multiplies depend on `r` and `d` |
| `fucomp`+branch before every `sqrt` and a cold `call sqrt` block with 9 spills | `-fmath-errno` default | Strict mode keeps it. `-fno-math-errno` (not legal here) removes 4 instructions per interaction |
| Rounding spills `fstpl X; fldl X` | `-fexcess-precision=standard` (default for `-std=c99`, `-std=c++11`; the Q units, not MilkyWay built `-std=gnu`) | Required by ISO 5.2.4.2.2 on assignment to double with PC 64 |

## 3. Model (model-first, standard tier)

Region: one accepted cell interaction with quadrupole (78% of accepted interactions: C 697M of I 893M, S10 model table),
L1-warm, 48-node chain, one fresh list per context. Unit: one interaction. Twin results (core cycles per interaction):

| Variant | 1 context | 4 contexts | vs base (4 ctx) |
|---|---:|---:|---:|
| base (compiler output above) | 563.6 | 363.4 | |
| `local_eps` scalarized (v1, source variant) | | 357.5 | -1.6% |
| list-scheduled order (twin `schedule --method list`) | 559.8 | 355.3 | -2.2% |
| `-fsched-pressure -fschedule-insns` | | 365.8 | +0.7% |
| `-fira-region=all` | | 363.4 | 0 |
| `-fno-math-errno` (not legal in strict mode) | | 351.7 | -3.2% |
| v1 + list schedule (legal combination, estimate from the two parts) | | about 350 | about -3.7% |
| v1 + `-fno-math-errno` + list schedule (twin run) | | 340.9 | -6.2% |
| lower bound, x87 unit occupancy (twin `bounds`), same dynamic trace | | 247.0 | -32% |

The 4-context run is limited by `resource` (x87 unit) 131,881 context cycles, then dependency 40,694 (twin summary). The
bound is conditional (it assumes perfect packing of 4 fdiv, 1 fsqrt and about 112 x87 ops, which no code order reaches),
so -32% is a ceiling and the reachable gain from code changes is the -3.7% to -6.2% above.

Whole-program ceiling (Amdahl, model-first step 1): p is the walk share, at most 59.5% of the step phase on the card
(knc-boinc S13-10; the M5 core-small unit may be lower, it is not measured); c is the part of walk time that is core
compute rather than miss stalls, at most 0.6 (knc-boinc S13-11 twin replay of the real tree: resource plus dependency
stalls about 60% of context cycles); g is the gain on that compute.

| Case | g | p x c x g (whole program) |
|---|---:|---:|
| Legal subset (eps scalarized + scheduling) | 3.7% | 1.3% |
| plus `-fno-math-errno` | 6.2% | 2.2% |
| Unreachable ceiling (x87 unit floor) | 32% | 11.4% |

Memory round trips of accumulators are not on the critical path: the store-to-load pair (12 ticks,
`spill_reload_dependency`) sits between iterations of several hundred cycles. They cost issue slots only, and issue
(20,216 events) is far from binding (47,428 x87 unit cycles).

Other units: PolyBench, CG, MG, HPCG and BLAS have nothing to remove. NPB-EP's spills are forced by the call, and
the same loop's `fldcw` pair per `(int)` conversion is a separate x87 control-word cost (about 14 cycles of control
traffic per pair, not modeled by the twin here). Q2's rounding pairs: scalar Q2 `batch` costs 30.3 core cycles per
element at 4 contexts when L1-resident versus 23.3 with `-fexcess-precision=fast -fno-tree-vectorize` (-23%), but the
rounding is required in ISO mode, the large cases are memory-bound, and Q2's vectorization failure ("SLP build failed",
3-wide AoS and aliasing) is the real lever. That is not a mechanism of this ticket.

## 4. Go / no-go against the gate (at least 5% whole-program on at least two corpus programs)

| Mechanism | Programs affected | Whole-program gain | Verdict |
|---|---|---|---|
| A. Accumulators and invariants kept in x87 registers (store motion, IRA split) | MilkyWay only | not achievable in the quad path (depth 14 vs 8); at most the opening-test path and no-quad bodies, under 1% | No-go |
| B. Scalarize small indexed local arrays (variable index from a constant select) | MilkyWay only (1.6% of compute) | about 0.6% | No-go |
| C. Overlap fsqrt/fdiv with independent work (schedule) | MilkyWay (x87-unit bound) | about 0.9% (2.2% of compute x 0.6 x 0.595) | No-go |
| D. Everything combined, legal | MilkyWay only | about 1.3%, ceiling 2.2% with `-fno-math-errno`, 11.4% theoretical | No-go (one program, and below 5%) |

Gate arithmetic: no development unit reaches 5%; only one unit shows any of the patterns. Phase 2 is not justified.

## 5. Leads for other tickets (not this ticket's scope)

1. ISO-mode rounding spills (`-std=c99/c++11`, `-fexcess-precision=standard`): 3 store/reload pairs per vec3 operation in
   Q1/Q2/Q4. The pair is required for correctness; the avoidable cost is that the same code under `fast` vectorizes
   (Q2). Candidate: allow the vectorizer through the rounding casts for V8DF (rounding is then exact by construction).
2. Vector products folded in order through a stack temporary (`vmulpd` then 8 `fsubl/faddl mem` per vector): PB-ludcmp,
   CG, MG, dgemm. This is the S12-30 ordered-fold shape; a 3-cycle x87 add chain per lane bounds it.
3. `fnstcw/fldcw` around each `(int)` truncation in NPB-EP (no SSE3 `fisttp` on KNC): replace with a shared control
   word set around the loop when the loop has no other x87 control change. Needs its own model.
4. S14-48 keeps prefetch and layout. knc-boinc measured both null or negative on the card.

## 6. Reproduce

```
export PATH=<.work/_shared/toolchain/cygwin/bin>:$PATH
xgcc -B<slot4>/gcc/ -O2 -march=knc -ffp-contract=off -S walk.c
python tools/s15_04_census.py walk.s
python <knc-twin>/scripts/from_gcc_s.py walk.s --function s10_walk --init init_cell.json --out k.json   # 48 nodes, L1 warm
python <knc-twin>/scripts/knc_twin.py simulate k4.json     # 4 streams; bounds, schedule --method list likewise
```
Inputs: 48-node chain of cells (type 0, quad on, all accepted), L1-warm ranges, branch `all_predicted`.
Limits: single synthetic input, not the real tree; no card measurement; twin shape unvalidated; the walk share p and compute
share c come from knc-boinc's card study, not from a corpus run of the M5 MilkyWay unit.

## 7. Independent cross-check (second run, same slot 4 build, same conclusion)

A second census was run without seeing the section above; scratch `.work/_state/s15-04/` (asm of 146 translation units:
all MilkyWay `nbody` and library files, PB gemm/cholesky/ludcmp/jacobi-2d/heat-3d/atax, NPB EP/CG/MG, HPCG reference kernels,
Q1/Q2, Q4 dgemm). It agrees on every verdict and adds four facts.

1. Body-interaction variant of the model (type != 0, no quad path; knc-twin, L1-warm, 64-node chain, unvalidated): base 291.1
   (1 ctx) / 207.2 (4 ctx) core cycles per interaction; `local_eps` as a select chain 277.9 / 202.1 (-4.5% / -2.5%); select chain plus
   quad part outlined (GCC then keeps 1 of 3 accumulators in a register) 272.3 / 200.2 (-6.5% / -3.4%); 4-context x87 occupancy
   floor 109. The chain fsqrt(70, assumed) + 2 fdiv(39) = 148 cycles is the whole `dependency` term. Same no-go.
2. `-fpeel-loops` is not a remedy for fixed-trip local arrays: on the dev units it grows code (MilkyWay nbody +3.1%, NPB-MG +23%,
   PB-heat-3d +90%, Q2 +50%) and does not lower x87 stack-slot sites anywhere (MilkyWay 11926 to 12118, EP 65 to 73). A `for (k<3)`
   copy of a 3-element array is left as a stack array at -O2 (not completely peeled), and is scalarized at -O3/-fpeel-loops
   in a synthetic case only. No corpus unit has the shape in a hot loop.
3. `knc.md` gives x87 `fsqrt` (type `fpspc`) the generic `knc_fp` reservation (latency 3, one unit cycle) while `fdiv` is 38
   cycles with 37 cycles of unit occupancy. The twin's fsqrt latency of 70 is a P5 prior, not measured on KNC. Until a card
   microbenchmark measures it, the scheduler under-models fsqrt; this does not matter for nbGravity (the divides depend on it) but
   would for independent work after an fsqrt.
4. Q2 `batch`, with the rounding store/reload pairs deleted from the assembly (a what-if, not a legal transformation under
   PC 64): 80.3 to 55.3 core cycles per vec3 at 1 context (-31%). Same lead as section 5 item 1; only Q1/Q2 are affected
   among development units (Q3/Q5 share the flags but are held out).
