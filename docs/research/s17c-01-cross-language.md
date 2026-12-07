# S17C-01: cross-language reach audit (C++ and Fortran against the C T1 positives)

Compile only, no card, no GCC change. Compiler for every row: S16-253's final build (`.work/_shared/S16-253/gcc-build/gcc`: `xgcc`, `xg++`, `gfortran`), with libstdc++ headers from the `gcc-knc-16.2.0-ce1f78844d1` prefix. The installed prefixes `-ce1f78844d1`, `-bd2f2d7d6f9` and `-6` have no `__knc_scan` (checked), so they were not used for the scan row. Flags per mechanism are those of the T1 positive. Driver and all probes: `tests/lang/run_probe.py`, `tests/lang/mNN.{c,cc,f90}` (data, not T1); last run `tests/lang/probe-run.txt`, `probe-results.json`. The original lead probes are `fsm-probe.{c,cc,f90}`.

## 1. Mechanisms and probe rows

Source: `git log main` (S16, S17B) and the T1 list. Fires = the T1 observable (instruction, call or opt-info line) appears in that function.

| Id | Mechanism (T1 positive) | C | C++ forms that miss | Fortran forms that miss |
|---|---|---|---|---|
| m01 | scan lowering `__knc_scan` (knc-scan-fsm) | 1/1 | 7 of 9: iterator pair, `vector` iterators, range-for, `Str` member size/index, `std::string` index, `string_view`, `for_each` lambda. Raw pointer and `vector` index fire | 6 of 6: explicit shape, assumed shape, `character s(i:i)`, int4 index, contiguous pointer, 0-based bounds |
| m02 | phinix autopar (phinix-autopar) | 1/1 | none (5/5: pointer, vector index, range-for, generate, iota) | none (4/4 incl. `do concurrent`) |
| m03 | O2 vectorizer (o2-vect, vec-autovec) | 1/1 | none | none |
| m04 | fast-math reduction (reduce-fast) | 1/1 | none (accumulate, reduce fire) | contiguous pointer |
| m05 | gather (gather16) | 1/1 | `vector` index, `transform` lambda (no `restrict`; same in C) | none (incl. `y = x(idx)`) |
| m06 | scatter (scatter8) | 1/1 | `vector` index (no `restrict`; same in C) | none |
| m07 | masked tail (mask-tail) | 1/1 | none | contiguous pointer |
| m08 | prefetch (prefetch-O3) | 1/1 | none | none |
| m09 | vmath sinf (vmath-v1a) | 1/1 | none | assumed shape, array syntax `y = sin(x)` |
| m10 | fp max (fp-minmax) | 1/1 | none (`std::max`, `fmax`) | none |
| m11 | copy stays vector, no memcpy (ldist-copy-loop; regex now includes `vpackstore`) | 1/1 | `std::copy`, `std::array` assign, `vector` assign (`vector` index now fires) | array assign `c = a`, section `c(1:n) = a(1:n)` |
| m12 | parloops histogram | 1/1 | `std::array` histogram | explicit and assumed shape |
| m13 | parloops integer sum | 1/1 | none (accumulate fires) | assumed shape, intrinsic `sum` |
| m14 | parloops rows (parloops-flat-rows) | 1/1 | none (flat, `vector<vector>`, range-for) | none |
| m15 | byte convert (convert-byte-positive) | 2/2 | none | none |
| m16 | NGO store (storent) | 2/3 (`m16_c_plain` misses) | none for static arrays and `assume_aligned`; `vector` index no | module arrays fire; dummy args no |
| m17 | permute loops (perm-loops) | 1/1 | none (`reverse_copy`, `reverse` fire) | none |
| m18 | column walk (colwalk) | 1/1 | `vector<vector>` | assumed shape (`matmul(transpose)` dropped: a libgfortran call, not a pass) |
| m19 | small products (small-products) | 1/1 | `std::array`, `float[4][4]` references (no `restrict`; same in C) | none |

Not probed, because they are RTL or ABI changes keyed off machine code and not source shape: unroll/tight-loop/align tuning, integer divmod and multiply, no-cmov, no-fcomi, scheduler, dead-x87 stores, switch-index-once, short-remainder, spin hint, TLS. `declare-simd` already has a T1 `.f90`. `symgs-levels` (`GOMP_knc_sweep`) and `indexed-reduction` need sparse or OpenMP shapes: left to the fix tickets' own C++ and Fortran positives.

Not language misses (same result in C, so they need an alignment fact, not a language fix): m16 `vecidx` and Fortran dummy arguments. C `m16_c_plain` (no `assume_aligned`) also does not fire.

## 2. Counts

Rerun of `run_probe.py` (`probe-run.txt`): 37 rows do not fire, 29 of them in C++ or Fortran while the C T1 positive fires. The other 8 are not language gaps: 3 m16 rows (they need an alignment fact; `m16_c_plain` misses in C too) and 5 no-`restrict` rows (m05 x2, m06, m19 x2) that the same C loops without `restrict` also miss. The 29 are scan (13), m04/m07 pointers (2), m09 (2), m11 library copies (5), m12 (3), m13 (2), m18 (2). The reviewer's 32 is the 29 plus the 3 m16 rows.

## 3. Causes, first blocker, mechanisms blocked

First differences are from GIMPLE (`-fdump-tree-parloops2-details`) or `-fopt-info-vec-missed`, corrected by the lead review (LEAD-ANSWER-1).

| Cause | First blocker | Blocks |
|---|---|---|
| A. Fortran DO/ARRAY_REF loop shape in the scan matcher | `expl`: `(*data)[i-1]` ARRAY_REF with exit `n < i+1`; `chr`: `(*s)[i]{lb: 1}`; `assum`: `stride*(i-1)` plus a stride-1 version. 0-based `zero` misses too, so it is the shape, not the 1-based index alone | m01 (6 of 6) |
| B. Pointer induction variable | iterator, range-for, `string_view`, `for_each`: `b_9 = b_16 + 1`, exit `e != b_9`, no integer counter | m01 (5 forms) |
| C. Invariant member load kept in the loop | `Str::p`, `std::string::_M_p` loaded in the conditional body while the size is hoisted | m01 (2 forms) |
| D. No-`restrict` alias versioning (language-neutral) | gather/scatter: "possible alias involving gather/scatter"; small nest: pack cost 0, "runtime alias check not supported for outer loop". Plain-pointer C without `restrict` misses the same way; C++ with `__restrict` fires | m05, m06, m19 |
| E1. CONTIGUOUS pointer span | the front end scales by descriptor `span` (`data + (offset+i)*span`), so the step is unknown; gfortran already treats CONTIGUOUS dummies as stride 1 (`m07_cdum` vectorizes). S16-284's S2 hits it | m04_ptr, m07_ptr |
| E2. lversion refuses a call | "expensive statement prevents versioning: __builtin_sinf" (gimple-loop-versioning.cc:1369) | m09 assum/arr |
| E3. Reduction detection after lversion | stride versions reach parloops, then "it is not a part of reduction" | m13 assum/sum |
| E4. Runtime leading dimension | colwalk needs a constant walk step (`colwalk_refs_ok` INTEGER_CST); a C VLA misses the same way | m18 assum |
| F. Library-copy policy | `std::copy`, `std::array`/`vector` assign and Fortran `c = a` become `memcpy`/`memmove` in GIMPLE, as in C; S15-66 only stops loop distribution | m11 (both languages) |
| G. Histogram array base | `hist_address` fails `!VAR_P(array)` on a dereferenced pointer base (Fortran) and on `std::array::_M_elems`; the +1 cancels the lower bound. `m12_assum` also needs hist_def to look through `(sizetype)(k*4)` | m12 (3 rows) |
| H. Nested containers | `vector<vector<double>>` row pointers reloaded per row | m18 vecvec |

Stride-1 versioning already runs at O2 for KNC (S8-09), so "unknown stride" is not one cause: E1-E4 are separate small blockers.

## 4. Ranking

By mechanisms blocked: A+B+C (scan, the flagship, all 13 non-C forms), D (3 mechanisms, every language), E1-E4 (4 mechanisms, Fortran only), G, F, H. By corpus language (`devcorpus-build-report.md`; not profiled per loop): Fortran N2-fortran, N3, N4, S2, S3, S10 meet A and E; C++ N2-cpp, N5, N7, S1, S6, H2, C5, C6, B7 meet B, D and F. D ranks first because it is language-neutral, then E1/E2 (cheap), then A+B+C.

## 5. Proposed fix tickets (size = lines of GCC change, estimate)

1. **S17C-02a (E1):** CONTIGUOUS pointer: element-size scaling in the front end, or lversion on `span == elem_size`. Size S, 30-80. Acceptance: m04/m07 ptr rows, S2 `col_MC`.
2. **S17C-02b (E2):** lversion exempts calls that have a KNC vector variant (vmath or simd clone). Size S. Acceptance: m09 assum/arr.
3. **S17C-02c (E3):** root-cause "not a part of reduction" on versioned loops. Size S-M, unknown until read. Acceptance: m13 assum/sum.
4. **S17C-02d (E4):** colwalk with a run-time leading dimension (guard on the stride). Size M. Acceptance: m18 assum and a C VLA row. `m18_vecvec` (cause H) is folded in here.
5. **S17C-03 (D):** general no-`restrict` alias versioning, plain-pointer C row in the acceptance. Small nest: constant 64-byte ranges, size S. Gather/scatter: the indexed range depends on data, so an idx min/max pre-pass and a card prediction, size M-L. Acceptance rows: `m05_vecidx`, `m05_transform`, `m06_vecidx`, `m19_stdarray`, `m19_2d` and a plain-pointer C row.
6. **S17C-04 (A+B+C+G):** scan matcher takes the Fortran DO/ARRAY_REF shape, pointer IVs with `!=`, and hoists invariant member loads first (M, 300-500 lines, `tree-parloops.cc`); histogram accepts an ARRAY_REF on a non-VAR base bounded by the range query, and hist_def looks through `(sizetype)(k*4)` (S, 80-150). Acceptance: all m01 rows, m12.
7. **S17C-05 (F):** library-copy policy: expand large `memcpy`/`memmove` from library or front-end copies into the vector loop on KNC (extends S15-66). Size S, 100-200; needs a card check at the sizes involved. Acceptance rows: `m11_copy`, `m11_arraycopy`, `m11_assign`, `m11_arr`, `m11_sect`.
8. **S17C-06 (H):** folded into S17C-02d (`m18_vecvec`); no separate ticket.

From now on every transformation ticket's acceptance includes one C++ and one Fortran positive; `tests/lang/mNN.cc` and `.f90` are starting points.
