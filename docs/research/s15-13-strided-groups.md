# S15-13: strided and grouped loads (odd-sized records) on KNC: census, model, go/no-go

**Conclusion: no-go.** A gather or elementwise fallback for rejected strided loads would pay in at most one
development program's real work, so the gate (5% on two programs) cannot be met. GCC-KNC 16.2 rejects a load
group of 5, 6, 7 or 9 elements (and larger ones) at -O2 and -O3, for doubles and floats. It vectorizes groups of
2, 3, 4 and 8 with permutes, and single strided elements with a gather (float) or elementwise x87 (double). The
census of the development units finds 42 rejected loops. 5 are initialization (PolyBench cholesky and ludcmp
input build, a Lua table), 4 are code the workloads do not run, 1 is output, 5 are SQLite statement setup over
two columns, and 2 are MilkyWay per-body updates far below 1%. 23 are WRF RRTMG g-point loops (trip 2-16) whose
share has no profile, and 2 are ludcmp's factorization. A gather here costs 7.9-11.5 cycles per
distinct cache line; at stride 5 or more a gather of 8 doubles touches 5-8 lines, which is 4-6x a scalar load
per element. The only real-work hit with a measured share is PolyBench ludcmp's factorization (37.8%). Its
column walk (stride 512 doubles, a new 4 KiB page per element) is bound by memory and translation; a gather still
serves those lines one at a time, so the modelled s is 0.9-1.1. S15-10's loop interchange already gives it 23x.
The motivating knc-boinc record loop (seven doubles, four used) is not in the corpus. In knc-twin its product loop
gains 1.2x with gathers and 4.5x with masked-broadcast elementwise loads, so a follow-up is described under
Decision for when a second program shows such a loop.

Compiler: installed `.work/_shared/gcc-knc-16.2.0-4` (GCC 16.2.0), `-O2`/`-O3 -march=knc`, compile only, the M5
serial build flags of each unit (as S15-09 compiles them). Census tool `tools/s15_13_census.py run` (Cygwin
toolchain first on PATH; 8 jobs, about 9 minutes). Output `.work/_shared/S15-13/census/summary.txt` and
`loops.jsonl` (outside git). Twin: knc-twin 0.4.0, profile card-7120-measured, kernels `tools/s15_13/forms.c`,
driver `tools/s15_13/twin_run.py`, results `.work/_shared/S15-13/twin/table.txt` and `r-*`. Profiles: S11-15
serial card PC samples (docs/research/m4-baseline.md, region and function tables, an older compiler at -O2) and
the S15-10 ludcmp timings. No held-out unit was extracted, compiled or read. No card job ran or is staged.

## What the compiler does (tree-vect-stmts.cc, GCC 16.2 as installed)

Read from `-fdump-tree-vect-details` of a stride sweep (records of S = 2..9 doubles or floats, all fields, one
field or two fields used; `.work/_shared/S15-13/explore/strides.c`), identical at -O2 and -O3:

| Group in one iteration | Doubles | Floats |
| --- | --- | --- |
| all or two fields of S = 2, 3, 4, 8 | vectorized (load and permute); two of 8: not profitable | vectorized |
| all or two fields of S = 5, 6, 7, 9 | **rejected**: "permutation not supported, using elementwise access", "not falling back to elementwise accesses" | **rejected**, same |
| one field | vectorized elementwise (8 x87 `fldl`/`fstpl` to a stack slot, then one vector load), except S = 8 (power-of-two single element: refused) | vectorized with `vgatherdps` (S = 9: not profitable) |

Mechanism. For a multi-element group whose permutation the target cannot do, `get_group_load_store_type` falls
back to VMAT_ELEMENTWISE and then refuses it (the "cost model underestimates elementwise" FIXME): only strided or
single-element non-power-of-two groups keep the elementwise form. The last-resort gather is tried only for a
single lane without a load permutation, or through `vect_use_grouped_gather`, which needs a power-of-two group.
For multi-element groups it also needs `TARGET_VECTORIZE_PREFER_GATHER_SCATTER`, which i386 does not define
(default false). So no gather is tried for a group of 7, as knc-boinc reported.

## Census

Rejected for a strided or grouped access: the loop is not vectorized at that level, and its analysis ends with
an access-type refusal ("not falling back to elementwise accesses", "complicated access pattern", gaps). The
access must be a group of two or more elements per iteration or one element at a non-unit constant stride. Every
`strided-reject` line of the summary is in a row below (78 lines: 42 source loops, some at one level only).
Outer-loop attempts are excluded because their inner loops are analysed on their own. Listed separately below the
table and not counted: 116 rejections of other access kinds (reversed unit stride, indexed gathers GCC cannot
emulate, no constant step).

Share is % of all PCs of the program's S11-15 serial profile. "Modelled s" is the regional speedup of the
cheapest legal vector form (gather or elementwise, Model section); whole-program is 1/(1-p+p/s).

| Unit | Loop | Share | Work | Stride | Access | GCC -O2 | GCC -O3 | Other blockers | Modelled s | Whole-program |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| PB-ludcmp | `ludcmp.c:108,115` kernel_ludcmp k loops `w -= A[i][k]*A[k][j]` | 37.81 (19.48 + 18.34; 6.65 s, S15-10) | real work | 512 x 8 B (column, 4 KiB) | one element per iteration (single-element interleaving, group 512) | rejected: not falling back to elementwise | same | in-order (strict FP) fold-left reduction: accepted by the analysis, stays x87 | 0.9-1.1 (gather serves 8 lines and 8 pages one line per execution; T_meas is 15x the issue bound) | 0.97-1.04x |
| PB-ludcmp | `ludcmp.c:60,61` init_array B[r][s] += A[r][t]*A[s][t] | 60.65 | initialization | 512 x 8 B | one element (A[s][t]) | rejected | same | none | n/a (init: no gate credit) | n/a |
| PB-cholesky | `cholesky.c:48,49` init_array, same nest | 96.38 | initialization | 512 x 8 B | one element | rejected | same | none | n/a (init) | n/a |
| WRF | `module_ra_rrtmg_lw.f90:5115,5143,5196,5217,5520,5776,6062,6135,7429` taumol/taugb* `do ig = 1, ng` | no profile (radiation: no numerical share, S12-26) | real work (radiation steps) | 4, 10, 19, 65, 95, 235, 1175 x 4 B (columns of ka, selfref, forref, ka_m*) | groups of 2-4 elements per array (ind and ind+1 rows) | rejected | rejected (6062 only at -O3) | trip count 2-16 g-points, below 16 lanes | gather 0.65-0.95; elementwise <= 1.7 (estimate) | <= 1.02x for p <= 6% (estimate) |
| WRF | `module_ra_rrtmg_lw.f90:3703` setcoef | no profile | real work (radiation steps) | 181 x 4 B | group | not rejected at this line | rejected | none | <= 1 | < 1.005x (estimate) |
| WRF | `module_ra_rrtmg_sw.f90:3465,3497,3560,3607,3683,3713,3779,3809,3863,3889,4169,4528,4567` taumol_sw/taumol16-28 | no profile | real work (radiation steps) | 3, 4, 10, 65, 235, 585, 1175 x 4 B | groups of 2-4 elements per array | rejected | rejected (3497, 3713, 3809, 4528, 4567; the others are unrolled or inlined at -O3) | trip count 2-16 g-points | as LW | with LW above |
| MilkyWay-Nbody | `nbody_plain.c:332` advanceVelocities (nbStepSystemPlain) | no profile; < 1% (estimate: about 200 cycles per body per step against at least 100 interactions x 291-564 cycles, S15-04) | real work (per step, O(N)) | 4, 12 x 8 B (Body 96 B, mwvector 32 B) | group of 3 of 12 (vel) and of 4 (acc) | rejected | same | none | gather < 1; elementwise <= 2 | < 1.005x |
| MilkyWay-Nbody | `nbody_tree.c:165` expandBox (nbMakeTree) | no profile; < 1% (estimate, as above) | real work (per step, O(N)) | 12 x 8 B | group of 3 of 12 (pos), fmax reductions | rejected | same | none | <= 2 | < 1.005x |
| MilkyWay-Nbody | `ltable.c:383` newkey (Lua) | no profile; setup only | initialization (parameter script) | -10 x 4 B | one element, downwards | rejected | same | none | n/a | n/a |
| SQLite | `sqlite3.c:122533,123583,134104,134121,109828` column/table helpers (sqlite3TableColumnToStorage and its inlined copies, sqlite3EndTable, sqlite3Insert, heightOfSelect) | not among the profile's leading functions (each < 6.36%) | real work (statement compile: 9 statements, a few columns each) | 8 x 2 B, 16 x 1 B, -8 x 2 B, 3 x 8 B | one element of a Column/Expr record | rejected | same | trip count = number of columns (2) | n/a (<= 2 iterations) | < 1.001x |
| SQLite | `sqlite3.c:34591,140576,209843,24187` sqlite3VdbeMemTranslate (UTF-16), sqlite3Pragma, jsonEachNext, sqlite3_db_status | 0 | not run (the workload has no UTF-16, PRAGMA, JSON or status call) | 2 x 1 B, 8 x 2 B, -6 x 4 B, 4 x 8 B | group of 2 bytes; one element | rejected (24187 only at -O3) | rejected | none | n/a | n/a |
| STREAM | `stream.c:354` avg/min/max summary | 0 (80 iterations after timing) | output | 20 x 8 B | group of 4 of 20 | not rejected at this line | rejected | none | n/a | n/a |

Other access rejections (not strided, not counted above; full list in the summary's `other-reject` lines):
zlib `slide_hash` (17.36% of zlib) and `fill_window`, deflate.c:197/207, reversed 16-bit loops: KNC has no
16-bit vector lanes (S5-16), so neither reversal nor elementwise would vectorize them. The 64 "no constant step"
loops are pointer-bump or search loops in SQLite, Lua, zlib and HPCG setup. The 9 "indexed" loops are SQLite
gathers of pointers or bytes. Units with no rejection of either kind: NPB-CG, -EP, -MG, -IS, PB-gemm, PB-jacobi-2d,
PB-heat-3d, Q1/Q2 (the vec3 batch loops of Q2 stay scalar for `long double` excess-precision temporaries, not for
the stride), Q4, Q6.

## Model

Region of the motivating shape: product loop over records of S doubles, four fields used, three products per
record (knc-boinc S13-07 `sum_distributed`, S = 7). Fixed work: 256 records, L1-resident (S13-07's records were
just written by other threads). Hardware: 7120, one context (the case runs serial). Unit: core cycles per record.
Uncertainty: twin results are `unvalidated_scenario_estimate` (no validated shape). Gather costs are R values from
the machine file (S6-03, 7120).

| Term | Formula | Inputs | Source | Value |
| --- | --- | --- | --- | --- |
| lines per gather, double | mean distinct 64 B lines of 8 lanes at stride S, element-aligned start | S = 3..9 | counted | 3.62, 4.50, 5.38, 6.25, 7.12, 8.00, 8.00 |
| lines per gather, float | same, 16 lanes | S = 3..9 | counted | 3.81, 4.75, 5.69, 6.62, 7.56, 8.50, 9.44 |
| gather cost per line | 126.70/16 (core, 4 contexts) to 183.58/16 (one context, dependent) | | `gather_core_reciprocal_throughput_endpoints`, `gather_dependency_endpoints` [R] | 7.92-11.47 cycles |
| gather, per element per field, double | lines x cost / 8 | S = 3..9 | above | 3.6-5.2, 4.5-6.5, 5.3-7.7, 6.2-9.0, 7.1-10.2, 7.9-11.5, 7.9-11.5 |
| gather, per element per field, float | lines x cost / 16 | S = 3..9 | above | 1.9-2.7, 2.4-3.4, 2.8-4.1, 3.3-4.8, 3.7-5.4, 4.2-6.1, 4.7-6.8 |
| elementwise (masked `vbroadcastsd`), per element per field | one load instruction, one bundle per 2 cycles at one context | | `thread_issue_interval` [V] | 2 cycles (double); floats need 15 lane masks and KNC has 7, so about 3 |
| scalar x87 load, per element per field | one `fldl` | | `thread_issue_interval` | 2 cycles |
| scalar loop, S = 5 / 7 / 9 | twin, GCC-KNC -O2 code (19 instructions per record) | `rec*_scalar` | r-rec*_scalar | 49.1 / 49.1 / 55.1 |
| gather form | twin, 4 `vgatherdpd` per 8 records | `rec*_gather` | r-rec*_gather | 28.5 / 39.5 / 45.0 (formula: 30.8 / 40.8 / 45.9) |
| elementwise, masked broadcast | twin, 32 masked `vbroadcastsd` per 8 records | `rec*_elem` | r-rec*_elem | 10.8 / 10.8 / 10.8 |
| elementwise as GCC lowers it today | twin, x87 `fldl`/`fstpl` per lane, then `vmovapd` | `rec*_x87elem` | r-rec*_x87elem | 32.0 / 32.0 / 32.0 (x87 serial and store interlock) |

All twin runs are functionally exact against host binary64 results (x87 control word 0x027f, as on the card).
Elementwise form at one context: 5.94 instructions per record (47 per 8 records). T_lb (issue, every pair
taken) is 5.94 cycles per record, against T_pred 10.8 (twin; issue spacing binds and few masked loads pair).
Scalar: T_lb 19 instructions = 19 cycles per record, T_pred 49.1 (spacing, x87 serialization). T_meas: none (no
card run, none staged).

Where a gather pays: only when the arithmetic saved by vector execution exceeds the gather's line cost. For four
fields at S = 7, 4 x 7.1-10.2 = 28-41 cycles of gather per record replaces 8 cycles of scalar loads. That is
repaid in this loop only because the scalar side also pays 6 x87 multiplies and 3 stores per record. The
elementwise form keeps the load cost at the scalar level (2 cycles per element per field). It wins for any S at
which the record still sits in L1 or L2, provided the vector initializer uses masked broadcasts rather than
GCC's present x87 stack round trip.

PB-ludcmp, the one real-work hit with a share (S15-10 model, reused): T_meas 6.65 s for 2 x 22.4 M iterations,
about 183 cycles per iteration, against an issue bound of 0.43 s (T_lb/T_meas 0.07). The column element of each
iteration lies in its own line and its own 4 KiB page (DTLB walk 28.7 cycles, `small_page_dtlb_entries` 64,
s15-11 C4 [R]). A gather completes lanes one cache line per execution, and its cost grows linearly in lines
(15.1 to 183.6 cycles for 1 to 16 lines, [R]). So it fetches the same 8 lines and pages in sequence and leaves
the memory/translation term unchanged. The fold-left reduction stays an ordered x87 chain (ADR-0003). Predicted
s 0.9-1.1, whole program 0.97-1.04x. The rejecting result: a card run of a gather column walk with 8 pages per
gather at or below 23 cycles per element (8x overlap of the misses) would put ludcmp at up to 1.29x (s up to
2.5). That would still be one program, so no probe is staged. Interchange (S15-10: 22.97x on this kernel,
+57% whole program) removes the column walk altogether.

WRF RRTMG g-point loops (estimate, no twin run): per g-point about 10 loads, 16 x87 operations and 2 stores
scalar (about 60 cycles). Gathers touch about 81 lines per 10 g-points (four 65-stride `absa`, two each of
`selfref`, `forref`, `ka_m*`): 640-930 cycles against about 600 scalar, s 0.65-0.95. Elementwise with masked
loads: about 17 instructions per g-point against 30, s <= 1.7, at 10-16 of 16 lanes. Radiation has no recorded
share. Even at p = 6% (taumol being a third of a 20% radiation share), whole program <= 1.025x.

## Decision

| Form | Verdict | Reason |
| --- | --- | --- |
| grouped gather | no-go | one gather per field (`prefer_gather_scatter` true for KNC): 7.9-11.5 cycles per distinct line; at S >= 5 doubles that is 4-6x the scalar load per element, so it pays only in arithmetic-heavy bodies (twin 1.2x on the S13-07 shape). No real-work development loop: ludcmp's column walk keeps its memory term (s 0.9-1.1); WRF's g-point loops lose (s < 1) |
| elementwise | no-go | VMAT_ELEMENTWISE kept for multi-element groups, vector built by masked broadcasts: the better form (twin 4.5x on the S13-07 shape, at most about 1.7 on WRF g-points), but the real-work loops it reaches are WRF radiation (no share; <= 1.025x even at 6%) and MilkyWay's O(N) updates (< 1%); today's x87 lowering would give only 1.5x on the S13-07 shape |
| contiguous loads and permutes | no-go | load-lanes emulation, a masked `vpermd` per source vector: S loads + G x S masked `vpermd` per 8 records (35 for S = 7, G = 4): no cheaper than elementwise, with 28 index vectors to keep live |

Programs reaching 5% (real work): 0. PB-ludcmp is the only candidate with a measured share; its predicted range
is 0.97-1.04x, and even its optimistic case would be one program. PB-cholesky's 96% and ludcmp's 61% are
input construction (no gate credit). WRF and MilkyWay have no qualified profile, and their estimates stay below
2.5% and 0.5%.

Follow-up: none now. A code ticket would be worth writing if a profiled real-work loop in a second program
shows an odd-sized record group with arithmetic per record. Its scope would be: (1) in `get_group_load_store_type`,
let KNC keep VMAT_ELEMENTWISE for multi-element groups when the target asks (a hook, so x86 output is
unchanged, ADR-0006); (2) a KNC `vec_init` that builds a vector with one masked `vbroadcastsd`/`vbroadcastss` per
lane instead of the x87 stack round trip; (3) costs from the per-line gather value above, so groups at S >= 5
prefer elementwise to gather.

## Findings for other owners

- knc-twin 0.4.0 `from_gcc_s.py` reads a data directive only when a space follows it. GCC writes `.long<TAB>N`,
  so rip-relative constants (`.LC0`) come out empty and read as zero. `twin_run.py` places them itself.
- knc-twin's 8-lane gather (`vgatherdpd`) clears only the completed bits 7:0 of the mask, not 15:8 as the manual
  requires (p.298; knc-gather-reduce.md 1.3). A `kxnor`-initialized mask therefore never reaches zero, and
  `jknzd` loops until the step budget runs out. The kernels here set the mask to 0xff.

## Reproduce

```
export PATH=<.work/_shared/toolchain/cygwin/bin>:$PATH
python3.12.exe tools/s15_13_census.py run --jobs 8      # census (summary: python3.12.exe tools/s15_13_census.py summary)
python3.12.exe tools/s15_13/twin_run.py ../_shared/S15-13/twin
python tools/run.py --name s15_13_test -- python -m unittest tests/tools/test_s15_13.py
```

Limits: the census sees what the vectorizer analyses (a loop removed by unrolling or inlining at one level is
not listed for that level). Shares are from S11-15 profiles of an older compiler; WRF and MilkyWay have none.
Twin shapes are unvalidated, and the WRF figures are hand estimates. No card measurement.
