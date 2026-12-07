# S15-12: vectorized indirect updates (histograms, scatter-add) on KNC: census, model, go/no-go

**Conclusion: no-go.** No vector form of `h[k[i]] op= v` pays on KNC for the loops the development units run.
The unit of cost is the gather/scatter unit's time per distinct cache line: 7 cycles per gathered line and 11.2 per
additional scattered line at one context (knc-machine.yaml `gather_core_reciprocal_throughput_endpoints`,
`scatter_completion_cost`, both R, 7120). A scalar indirect increment of an L1 table costs 7-10 cycles per key
(knc-twin 7.07, card 9.7 for NPB-IS). A 16-lane gather, add and scatter therefore loses whenever the 16 lanes touch
more than about 6 distinct lines, before any conflict handling; with conflict handling the break-even is about
3 lines. NPB-IS's tables (512 and 1024 bins, random keys) put 15.8 distinct lines in each vector. knc-twin predicts
3.3x (lane privatization) and 5.3x (scatter-then-gather check) slower than the scalar loop. NPB-IS's dominant loop,
the bucket scatter (35% of the program), is bound by TLB walks and memory, which a vector form does not remove.
Only one program, NPB-IS, has hot indirect updates in its real work. EP's tally sits in a loop that stays scalar
for other reasons (log call, control flow, strict sums). CG's are initialization, and zlib's are not loops. The
two-program 5% gate cannot be met even with a free vector form. No follow-up code ticket; the conditions under which
one would pay are in the Decision section.

Compiler: installed `.work/_shared/gcc-knc-16.2.0-4` (knc 04233740366), `-O2`/`-O3 -march=knc`, compile only.
Census tool `python tools/s15_12_census.py` (run with the Cygwin toolchain first on PATH), summary
`.work/_shared/S15-12/census/summary.txt` (outside git). Twin: knc-twin 0.4.0, profile card-7120-measured,
kernels `tools/s15_12/hist.c`, inputs `tools/s15_12/twin_inputs.py`, results `.work/_shared/S15-12/twin/r-*`.
Profiles: S11-15 serial card PC samples (docs/research/m4-baseline.md; an older compiler at -O2: knc b2ce6a9eebf),
with the S12-19 source mapping of the NPB-IS capture (docs/research/s12-19-vec-triage.md). No held-out unit was
compiled, read or used. No card job ran.

Twin runs (in `.work/_shared/S15-12/twin`): `k1om-mpss-linux-gcc -O2 -march=knc -S tools/s15_12/hist.c -o hist.s`;
`python tools/s15_12/twin_inputs.py .`; per form F and bins B: `from_gcc_s.py hist.s --function hist_F --init
init-F-B.json --out k-F-B.json`, then `knc_twin.py simulate k-F-B.json --profile card-7120-measured --out r-F-B`.
All six runs are functionally exact against host counts.

## Census

Indirect updates: a loop that reads, modifies and writes `a[f(...)]` where the index is loaded from memory or
computed from loaded data (histogram, scatter-add, store through a bumped cursor). Search: every NPB-IS
statement (also scanned independently by the test), the NPB-EP/CG/MG Fortran sources, zlib, HPCG `src/`,
MilkyWay `nbody/src` and the five WRF hot files of S15-10, by pattern and by reading the hot functions of each
profile. Units with none: STREAM, the six PolyBench development kernels, NPB-MG, SQLite's hot functions
(`sqlite3VdbeExec`, sorter compare), Q1/Q2, Q4 (reference dgemm), Q6 (generated lexer), WRF hot files.

Share is % of all PCs of the program's S11-15 serial profile (1201 PCs for IS, 9798 EP, 2976 CG, 121 zlib).
Modelled s is the regional speedup of the cheapest legal vector form; whole-program is 1/(1-p+p/s).

| Unit | Loop | Share | Work | Update | GCC -O2 | GCC -O3 | Vector form | Modelled s | Whole-program |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| NPB-IS | is.c:685-689 bucket scatter `key_buff2[bucket_ptrs[k >> shift]++] = k` | 35.22 (423 PCs) | real work (timed rank, 11 calls x 8.39 M keys) | int store through a bumped cursor: 1024 cursors (4 KiB), stores into 1024 streams over 32 MiB | not vectorized: bad data dependence; offset not affine | same | per-lane occurrence rank by scatter-then-gather check on the cursor table, then key scatter | 0.55-1.08 (TLB/RFO term unchanged) | 0.78-1.03x |
| NPB-IS | is.c:723-724 key population `key_buff_ptr[key_buff_ptr2[k]]++` | 6.08 (73 PCs) | real work | int histogram, 512 bins per bucket (2 KiB, L1) | not vectorized: bad data dependence; base not affine | same | lane privatization 23.2 / scatter-then-gather check 37.7 cycles per key vs scalar 7.07 (twin) | 0.30 / 0.19 | 0.88x / 0.79x |
| NPB-IS | is.c:665-666 bucket population `work_buff[key_array[i] >> shift]++` | 4.7-5.7 (57-69 PCs, derived) | real work | int histogram, 1024 bins (4 KiB, L1); keys streamed from memory | not vectorized: possible alias gather/scatter (self); bad data dependence | same | as above; privatized table 64 KiB leaves L1 | <= 0.30 | <= 0.89x |
| NPB-IS | is.c:549-552 full_verify `k = --key_buff_ptr_global[key_buff2[i]]; key_array[k] = ...` | 2.2-3.2 (27-39 PCs, derived) | verification (once, after the timed loop) | int cursor decrement, then store through it | not vectorized: possible alias gather/scatter | same | as the bucket scatter | <= 1 | <= 1.00x |
| NPB-IS | is.c:578-579 cursor scatter of the non-bucket path | 0 | not compiled (`USE_BUCKETS` is defined) | int cursor | n/a | n/a | n/a | n/a | n/a |
| NPB-IS | is.c:755 key population of the non-bucket path | 0 | not compiled (`USE_BUCKETS` is defined) | int histogram | n/a | n/a | n/a | n/a | n/a |
| NPB-EP | ep.f90:188-200 loop 140, `qq(l) = qq(l) + 1.d0` | 52.59 (whole region; the tally is about 8 of its ~70 instructions, estimate) | real work | double histogram, 10 bins (2 lines), strict IEEE order | not vectorized: unsupported control flow | same | blocked first by the log call, sqrt/divide (scalar until proven), strict `sx`/`sy` sums; privatized tally 12.4 vs scalar 7.07 cycles per key (twin, 10 int bins) | n/a (loop stays scalar) | n/a |
| NPB-CG | cg.f90:813-820 `rowstr(j) = rowstr(j) + arow(i)` (and the `nzloc` count at 917-919) | 3.53 (sparse_ 10.55 minus its search 7.02: an upper bound) | initialization (makea, before the timed iterations) | int histogram over rows | not vectorized: nest with two inner loops | same | not considered (initialization) | n/a | n/a |
| zlib | deflate.h:337-367 `_tr_tally_lit/_dist` in deflate_slow (deflate.c:1910-2040) | 33.88 (deflate_slow; the tally is a small part) | real work | int histograms `dyn_ltree` (286), `dyn_dtree` (30), one update per emitted symbol | not a loop of its own: the LZ77 loop has unsupported control flow and calls that clobber memory | same | none: one update per step of a sequential parser | n/a | n/a |
| zlib | inftrees.c:104-105 `count[lens[sym]]++` | not in the listed functions (modelled < 0.5) | real work (once per dynamic block, <= 320 symbols) | int histogram, 16 bins | not vectorized: possible alias gather/scatter (self) | same | compare-per-bin would fit (16 bins), but the loop is tiny | n/a | < 1.005x |
| zlib | inftrees.c:141-142 `work[offs[lens[sym]]++] = sym` | not in the listed functions (modelled < 0.5) | real work (as above) | int store through a bumped cursor | not vectorized: unsupported control flow | same | none | n/a | < 1.005x |
| HPCG | ComputeProlongation_ref.cpp:49 `xfv[f2c[i]] += xcv[i]` | no profile (modelled < 0.2: about n/7 updates per CG iteration against about 190 n element operations, estimate) | real work | double scatter-add; `f2c` is injective, so no conflicts, but GCC cannot prove it | not vectorized: possible alias gather/scatter (self) | same | plain gather-add-scatter after a run-time distinctness check (a scatter ticket, not this one) | n/a | < 1.002x |
| MilkyWay-Nbody | nbody_histogram.c:957-1011 `rawCount++`, `sum +=`, `sq_sum +=` over bodies | no profile (once per run, after the simulation) | output | int and double histograms, trig per body | not compiled here | not compiled here | none needed | n/a | < 1.001x |

The two derived NPB-IS ranges: the S12-19 per-line rows were lost with the workstation move, but its text gives
the candidate total (606 samples, 10.6691 s over is.c:549-552, 665-666, 685-689, 723-724) and the known rows
(serial 685: 423 / 4.2370 s, serial 723: 73 / 0.7312 s, OpenMP 685: 11 / 3.7237 s). The remainder, 99 samples /
1.9772 s, solves to 96 serial and 3 OpenMP samples for 549-552 plus 665-666. rank holds 565 PCs (47.04%), so
665-666 has at most 565-423-73 = 69; full_verify lies outside rank, randlc and create_seq (1201-565-521-76 = 39
PCs), so 549-552 has at most 39. Hence 665-666 = 57-69 and 549-552 = 27-39.

## Model

Region: NPB-IS rank (p = 0.47 of serial whole-program PCs; real work). Fixed work: 11 rank calls x 8,388,608 keys
= 92.27 M keys per program (class A: 2^23 keys, maximum key 2^19, 1024 buckets, shift 9). Hardware: 7120, one context (serial
primary); compiler of record for T_meas: the S11-15 build. Unit: TSC ticks per key (1.232 GHz, treated as core
cycles, as the machine file does). Uncertainty: S11-15 PCs are sampled (+-1/sqrt(n): 5% for 423, 12% for 73);
the twin is an unvalidated_scenario_estimate for these shapes (validated shapes are HPCG/sparse loops).

| Term | Formula | Inputs | Source | Value (ticks per key) |
| --- | --- | --- | --- | --- |
| scalar histogram, L1 table (723-724 shape) | twin, 2048 keys, 512 bins | `hist_scalar` as GCC-KNC compiles it (16x unrolled `movslq` + `addl $1,mem`) | r-scalar-512 | 7.07 (store interlock and issue spacing bind) |
| scalar histogram, measured | 73 PCs x 11.97 s / 1201 / 92.27 M | S11-15 | m4-baseline.md, s12-19 | 9.72 |
| bucket population, measured | 57-69 PCs, same | | derived above | 7.6-9.2 |
| bucket scatter, measured | 423 PCs, same | | m4-baseline.md region table | 56.3 |
| bucket scatter, TLB walk | one 4 KiB DTLB walk per store: 1024 live streams in 1024 pages vs 64 entries | 28.7 per walk | s15-11-huge-pages.md (C4), `small_page_dtlb_entries` [R] | 28.7 |
| bucket scatter, RFO | one line from memory per 16 stores | 356.5 / 16 | `memory_load_latency_idle` threads_1 [R] | 22.3 (if not overlapped) |
| gather, per distinct line | 7 cycles | | `gather_core_reciprocal_throughput_endpoints` one_line [R]; S6-03 | 7 per line |
| scatter, per additional line | 11.2 cycles, one context | | `scatter_completion_cost` [R]; window 11 | 11.2 per line |
| distinct lines per 16 lanes | B(1-(1-1/B)^16) | B = 512, 1024 lines (privatized), 32 lines (shared 512 ints), 64 lines (1024 ints) | counted | 15.77, 15.88, 12.75, 14.26 |
| privatized vector, bound | (7 x 15.77 + 7 + 11.2 x 14.77) / 16 | gather and scatter share the unit; nothing else counted | machine file | 17.7 |
| privatized vector, twin | gather loop, add, scatter loop per 16 keys | `hist_priv`, table [bin][16] | r-priv-512 | 23.2 |
| scatter-then-gather check, bound | 2 gathers + 2 scatters on 12.75 lines per round, 1.2 rounds | one round when no duplicate (P = 0.79 at 512 bins) | machine file | 28-34 |
| scatter-then-gather check, twin | rounds until no lane pending | `hist_sgc` | r-sgc-512 | 37.7 |
| 10-bin tally (EP shape), twin | scalar / privatized / check | 10 int bins | r-*-10 | 7.07 / 12.4 / 12.8 |

T_lb (scalar key histogram, issue at one bundle per 2 cycles, about 2.3 instructions per key): 2.3-4.6; T_pred 7.07
(twin); T_meas 9.72. T_lb/T_meas 0.24-0.47; T_pred/T_meas 0.73 (the twin omits the key stream from memory and
the S11-15 code differs). Bucket scatter: T_lb (TLB walk) 28.7, T_pred 28.7 + 22.3 + issue 8-16 = 59-67, T_meas
56.3: T_lb/T_meas 0.51, T_pred/T_meas 1.05-1.19. It is bound by translation and memory, not issue.

Diagnosis. The dominant term of every vector form is gather/scatter-unit occupancy per distinct line. Its lower bound
alone (17.7 ticks per key for the cheapest form) is 1.8x the measured scalar time (9.72), so no instruction
scheduling or conflict trick can rescue a form that still gathers and scatters 16 random lines. Break-even for
an L1 table: 7D + 7 + 11.2(D-1) <= 16 x 7.07, that is D <= 6.4 distinct lines per vector, with no conflict
handling; about 3 with a check round. The bucket scatter keeps its TLB and RFO terms under any vector form and adds
a conflict-ranked cursor update (about 40 ticks per key of gather/scatter work on the 64-line cursor table), so its
s is 0.55-1.08. The 4-context OpenMP panel is worse for vectors: scalar issue overlaps across contexts, while the
gather/scatter unit is shared (126.7 ticks per 16-line gather per core at four threads, machine file; about 8 cycles
per scatter line at 4 contexts, knc-twin's fitted `occupancy.scatter_cycles_per_line_by_contexts`).

Candidate (best case, IS, privatized form on 665-666 and 723-724, scalar elsewhere): T_pred 23.2 vs 7.07-9.72
ticks per key, s = 0.30, whole-program 1/(0.887+0.113/0.30) = 0.80x. Rejecting result: a card run of `hist_priv`
at or below 9.7 ticks per key with 512 random bins would falsify the per-line costs; none is staged because even
that would leave one program, not two.

## Legality notes for any future ticket

- Integer `+= c`: duplicates may be combined in any order (wrapping addition is associative), so privatization,
  conflict combining and highest-lane-wins scatter are exact. Signed overflow is undefined in C, so GCC may treat
  it as wrapping inside the vector form.
- Floating point under strict IEEE (ADR-0003): updates to the same element must stay in program order.
  Privatization and combining reassociate and are illegal unless value ranges prove every partial sum exact (EP's
  `qq(l) + 1.d0` from zero is exact below 2^53, but GCC has no such proof today). The ordered form applies one lane
  per element per round, lowest lane first: reverse the index and data vectors with `vpermd` so that the
  architectural "highest lane wins" on duplicate scatter addresses selects the lowest original lane
  (knc-gather-reduce.md 1.2: highest lane wins within one execution; across re-executions unproven, its risk 3).
- Cursor stores (`a[p[b]++] = x`) need each lane's occurrence rank among duplicates and the final cursor; with a
  scatter that is not proven ordered across re-executions, the check must gather back and compare.
- GCC-KNC today refuses even plain gathers on cost (`a[i] = b[idx[i]]` at -O3: "Loop costings may not be
  worthwhile"; emitted only with `-fvect-cost-model=unlimited`), consistent with this model.

## Decision

| Form | Verdict | Reason |
| --- | --- | --- |
| lane privatization | no-go | 16 random lines per vector: 23.2 vs 7.07 ticks per key (twin), bound 17.7 > T_meas 9.72; FP needs a value-range proof |
| scatter-then-gather check | no-go | at least two gathers and two scatters per round: 37.7 ticks per key (twin) |
| permute-compare conflict mask | no-go | 15 `vpermd` + compare steps (about 4 ticks per key) on top of one gather and one scatter of 12.75 lines (about 15 ticks per key); FP duplicates still need ordered rounds |
| sort or bucket pass | no-go | changes the algorithm; NPB-IS already is a bucket sort, and its bucket scatter is TLB/memory bound (huge pages, S15-11, are that lever) |
| compare-per-bin (small range) | no-go | exact for int and cheap below about 16 bins (one compare and masked add per bin, no gather), but no hot loop in real work has a small range except EP's tally, whose loop stays scalar |

Programs reaching 5% (real work): 0. NPB-IS is the only candidate and is predicted 0.80x; NPB-EP, NPB-CG, zlib,
HPCG and MilkyWay are below 1% reachable or blocked by other operations.

Follow-up: none now. A vectorizer ticket would be worth writing if a profiled real-work loop shows either a small
index range (at most about 6 lines per vector, e.g. 16-bin int tallies) or strongly clustered indices. It would
need a histogram pattern in tree-vect-patterns, a cost gate on expected distinct lines, integer legality as above,
and the ordered FP form behind a value-range proof, after E4-02's gather/scatter optabs.
