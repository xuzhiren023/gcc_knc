# S15-51: what ICC does for KNC, inferred from the guides, checked against GCC-KNC

Engineer research note, 2026-11-19. We have no KNC-capable ICC to run, so ICC's behaviour is inferred from what
the programming guides show: optimization-report remarks, assembly listings, flag and pragma effects, and speedups
they attribute to the compiler. Every row below paraphrases its source and cites it by page. No text, table or code
is copied (ADR-0013). Each kernel in `s15-51-kernels.c` was written independently from a one-line description of
the shape.

Pages are **PDF pages** of the local copies in `.work/_shared/knc-refs/` (R19 Colfax 2nd edition, R02 Rahman, R13
Tian et al., R18 PRACE BPG v2.0). Decks give the slide number: R16 is Klemm's 2013 optimization deck and R04 is
Cornea's 2013 deck. Two sources are not in `knc-references.md` yet: `prace-knc-sparse.txt` (PRACE whitepaper, CSR
SpMV on a 3120P) and `colfax-power.txt` (Colfax STREAM/power note). Both are in `.work/_shared/host-phi-refs/`, and
the lead is asked to index them. R19 is based on ICC 15.0 and MPSS 3.4 on a 7120P. R13 uses ICC 13. Rows that R19
measured on the host CPU say so.

GCC-KNC evidence comes from gcc-knc-16.2.0-4, `-march=knc`, at -O2, -O3 and -O2 -ffast-math (`-std=gnu11
-fopenmp-simd`). The kernels, the probe and the twin script are kept outside git to stay within the ticket's
line budget: `.work/_shared/S15-51/` holds `s15-51-kernels.c`, `s15-51-probe.py` (run
`PATH=.work/_shared/toolchain/cygwin/bin:$PATH python .work/_shared/S15-51/s15-51-probe.py <dir>`; its output is
`probe-table.md` there, with the opt-info events and instruction counts per kernel and configuration) and
`s15-51-twin-checks.py` (`python .work/_shared/S15-51/s15-51-twin-checks.py <dir>`, knc-twin 0.4, profile
card-7120-measured; output `twin-summary.txt`).

## Conclusion

The guides show **62 distinct ICC behaviours** for KNC. On their shapes, GCC-KNC does the same or an equivalent
thing in **27**. Of the other 35:

| Classification | Rows |
|---|---|
| Already ticketed | 7 |
| Measured no-go | 8 |
| Not done on purpose (policy: ADR-0003, ADR-0011, ADR-0014) | 7 |
| Out of scope | 9 |
| **New** | **4** |

The ICC defaults that GCC-KNC lacks *by policy* follow one pattern. Under ICC's default `-fp-model fast=1`,
reductions are reassociated and math calls vectorize without errno. FTZ is on, and SVML picks an accuracy class.
GCC-KNC keeps IEEE semantics and C errno unless the user opts in. With the opt-in flags (`-ffast-math`, or
`-fno-math-errno`, which `-mphinix` adds), GCC-KNC does what ICC does.

The four new gaps, in order of modeled value:

1. **G1: under -ffast-math, vector divide, sqrt and rsqrt still use the correctly rounded sequences.** ICC's
   `fast=2` uses short inline sequences: R19 reports a Coulomb loop going from 527 to 764 GFLOP/s, and R04 slide
   18 describes the mechanism. ADR-0003 point 5 already allows an approximate form behind -ffast-math, but none
   exists. Twin: 6.82 vs 1.69 cycles per element at one context, 2.32 vs 0.52 at four.
2. **G3: 4x4 small-matrix products** use masked 4-lane gathers and scatters. ICC does 2-D vectorization (R13
   §V). Twin: 23.75 vs 2.82 cycles per output element at one context, 9.06 vs 1.00 at four. Small matrices sit
   in parked research, and no profiled program uses them yet, so the ticket starts with a census.
3. **G2: no alignment peel.** ICC peels to alignment with a masked vector loop (R13 §IV, R19 pp.196,321).
   GCC-KNC runs the whole body on vloadunpack/vpackstore pairs, because S8-22 removed the x87 peel and nothing
   replaced it (BACKLOG E7-10, never ticketed). Twin, L1-resident: 1.50 vs 1.25 cycles per element (one stream
   aligned) or 0.88 (both aligned) at one context.
4. **G4: shifted stencil streams** are loaded as unaligned pairs, 8 vloadunpack per 8 outputs. R02 pp.177-179
   names the cost, and the register realignment that avoids it needs valignd. knc-twin 0.4 does not support
   valignd. Baseline 5.50 cycles per element at one context. A hand count of the candidate saves 3 of 19 vector
   issue slots. G4 builds on G2.

Two findings are not gaps but are worth recording:

- GCC-KNC vectorizes the 8-iteration int loop that ICC's cost model declined (R19 p.195).
- On short loops through pointers of unknown alignment, GCC-KNC emits exactly the code R13 p.8 shows for ICC:
  an unpack/pack body and a gather/scatter masked tail.

## Inventory

Verdict: same, equivalent, partial, nothing, or not applicable, with the kernel and the evidence (probe table).
Classification: match; ticketed (ticket); no-go (ticket that measured it); policy (ADR); out of scope (reason); new
(gap id).

| ID | Source | Page | ICC behaviour | Shape | GCC-KNC verdict | Classification |
|---|---|---|---|---|---|---|
| I01 | R19; R02; R18 | R19 PDF pp.193-194,206,294; R02 PDF p.23; R18 PDF p.17 | Auto-vectorizes countable unit-stride loops by default from -O2 | float a[i]+=b[i], n unknown, restrict (i01_add) | same: vectorized at -O2, masked epilogue | match |
| I02 | R19 | PDF p.195 | Cost model declines an 8-iteration int fill loop as inefficient (remark 15335) yet vectorizes the 8-element add | int x[8], y[8] filled then added (i02_short8) | equivalent: GCC vectorizes both with one masked 8-lane op and no scalar loop, more than ICC | match |
| I03 | R19; R02 | R19 PDF pp.194-195; R02 PDF p.63 | Loops calling functions without a vector variant (printf, rand) stay scalar | loop calling printf or rand | same: generic GCC behaviour, a call without a simd clone or vector-library binding blocks vectorization | match |
| I04 | R13; R19; R02 | R13 PDF pp.3-4; R19 PDF pp.196,321-322; R02 PDF p.163 | Runtime alignment check, then a masked vector peel loop so the main body uses aligned moves; peel and remainder both masked vector code | float p[i]=p[i]*s+1, unknown alignment and n (i04_scale, i01_add) | partial: masked vector remainder yes (S4-05, S8-02); no alignment peel, every access in the body is a vloadunpack/vpackstore pair | new G2 (BACKLOG E7-10, never ticketed) |
| I05 | R13 | PDF pp.3-4, p.8 Fig. 6.2 | Short constant-trip loops (31 int or float, 7 double) run entirely as masked vector code; 31-element adds 2.89-3.32x become 3.28-7.68x over scalar, 7-iteration DP loops 2-5x | 31-element and 7-element adds on globals (i05_short31f, i05_short31i, i05_short7d) | same: one full vector plus one masked vector, or one masked vector, no scalar code | match |
| I06 | R13 | PDF p.8 | With unknown alignment, a short loop's body uses vloadunpack/vpackstore and its masked remainder vgatherdps/vscatterdps | 31-float add through pointers (i05_short31p) | same: unpack/pack body, gather/scatter masked tail | match |
| I07 | R13 | PDF p.4 | A remainder mask is never empty, so masked accesses under it need no zero-mask test; other masked accesses share one test | masked remainder loop | equivalent: S8-02 tails are chosen by length, no mask test before the tail in i05_short31p | match |
| I08 | R13; R18 | R13 PDF p.4; R18 PDF pp.54-55 | Unmasked unaligned vector accesses use vloadunpack/vpackstore pairs, safe and faster than gather | unaligned unit-stride loop | same: unaligned pairs (S3-21, S4-14) in every unaligned kernel | match |
| I09 | R13; R02; R19 | R13 PDF pp.4-5; R02 PDF p.161; R19 PDF p.322 | -opt-assume-safe-padding: masked unaligned accesses become unmasked unpack plus blend and remainders are dropped; about 10% on BlackScholes and MD kernels | masked unaligned tail | nothing: no padding contract exists | out of scope: a user-visible memory-safety contract, parked in knc-optimization-sources.md section 3 pending an ADR; practice V5 not applicable; S14-54 found pair tails unsafe at a page end |
| I10 | R19 | PDF pp.324-330 | LU row update: peeled and alias-multiversioned vector loop; regular bounds, vector aligned and ivdep raise it 97 to 156 GFLOP/s on KNC | m[i*n+j] -= r*m[b*n+j], j from b+1 (i10_lu_row) | partial: alias-versioned and vectorized (unaligned pairs, masked tail); the alignment peel is row I04 | match |
| I11 | R19; R16 | R19 PDF pp.201-202; R16 slide 42 | Possible aliasing of two pointers gives a runtime overlap test with vector and scalar versions | a[i]=b[i] and a[i]+=s*b[i] through unqualified pointers (i11_copy, i11_axpy) | same: versioned for alias at -O2 (S8-09); the copy stays a vector loop, not a memmove call | match |
| I12 | R19; R02; R16 | R19 PDF pp.202-205,329; R02 PDF p.161; R16 slides 38,44 | ivdep or restrict removes the multiversioning | axpy with an ivdep pragma (i12_axpy_ivdep) | same: #pragma GCC ivdep drops the alias version (135 against 260 asm lines) | match |
| I13 | R19; R02; R18; R16 | R19 PDF pp.204,328,330; R02 PDF pp.59-60,160-161; R18 PDF p.55; R16 slide 46 | vector aligned or __assume_aligned removes the alignment test and peel and gives aligned moves; LU +13% | aligned float update, n a multiple of 16 (i13_aligned) | same: __builtin_assume_aligned gives a vmovaps body with no pairs | match |
| I14 | R19; R18 | R19 PDF pp.195,204; R18 PDF p.55 | vector always, vec-threshold0 and simd override the cost model | any loop | equivalent: -fvect-cost-model=unlimited and #pragma omp simd | match |
| I15 | R19; R16; R02 | R19 PDF p.206; R16 slide 45; R02 PDF p.160 | loop_count min/max/avg tells the vectorizer and prefetcher the trip count | variable-trip loop | nothing: GCC has no trip-count pragma | out of scope: ICC pragma spellings are BACKLOG E7-11, rated lower value in the 2026-11-18 review |
| I16 | R16; R18; R19 | R16 slide 39; R18 PDF pp.55,85-89; R19 PDF p.204 | simd pragma with a reduction clause vectorizes an FP reduction | float dot product with omp simd reduction (i16_simd_dot) | same: vectorized under -fopenmp-simd | match |
| I17 | R19; R02; R13; R18 | R19 PDF pp.199-200; R02 PDF p.166; R13 PDF p.2; R18 PDF p.17 | Vector variants of user functions (vector attribute, elemental) let calling loops vectorize | out[i]=f(a[i]) with f in another file | equivalent: OpenMP declare simd clones (S15-05, S15-19) | ticketed S15-05 |
| I18 | R19; R13 | R19 PDF pp.204,390; R13 PDF p.2 | simd pragma vectorizes an outer loop around a short constant inner loop | omp simd outer j, inner i<4 on b[j*4+i] (i18_outer_simd) | nothing: under strict FP the simd outer loop stays x87 (complicated access pattern); with -ffast-math it vectorizes with 36 gathers | out of scope: outer-loop vectorization deprioritized in knc-optimization-gaps.md section 3 (lane gathers, about 127 cycles per 16 lines) |
| I19 | R19; R02 | R19 PDF p.197; R02 PDF pp.60-63,165 | Cilk Plus array-notation statements vectorize | A[:] += B[:] | not applicable: GCC removed Cilk Plus in GCC 8 | out of scope: language extension, practice V16 |
| I20 | R13; R19; R04 | R13 PDF p.3; R19 PDF pp.295-297; R04 slide 14 | Default fp-model fast=1 reassociates, so FP reductions vectorize with two vector accumulators (main loop unrolled by 2) | x += sqrtf(y[k]) (i20_sqrt_sum) | nothing at -O2 or -O3 (in-order x87 sum, sqrtf call); vectorized under -ffast-math | policy ADR-0003 (no implicit fast-math) |
| I21 | R02; R19 | R02 PDF pp.77-80; R19 PDF pp.61,316-320 | A stride-4 field of an AoS array is gathered with vgatherdpd retry loops; SoA is 2.8x faster | t[j] += r[j].x over 4-double records (i21_aos_field) | same: vgatherdpd/jknzd body | match |
| I22 | R02; R19; R18 | R02 PDF pp.77-80,160; R19 PDF pp.45,411-412; R18 PDF pp.17,70-71 | Software prefetch on by default from -O2: vprefetch1 to L2 and vprefetch0 to L1 for each regular stream, distance in vector iterations (listing shows 2048 and 256/512 bytes ahead) | double triad (i22_triad) | same: two-level prefetch 2048/1024 bytes ahead (S8-03) | match |
| I23 | R02 | PDF p.79 | Exclusive prefetch vprefetche1 on the array that is written | tmp[j] += stream | nothing: no vprefetche in any kernel | no-go S11-06 (sweep 2: normal store plus exclusive prefetch 51.49 GB/s loses to NGO; practice M7 contradicted) |
| I24 | R19; R02 | R19 PDF pp.45,411-412; R02 PDF p.160 | Indirect x[idx[i]] gets no prefetch by default; prefetch pragma adds one | y[i] = x[idx[i]] (i24_indirect) | partial: loop stays scalar because the cost table keeps scattered gathers scalar (S6-05); bounds-safe indirect prefetch for CSR landed after this compiler build | ticketed S12-30 |
| I25 | R02; R19; R18; colfax-power.txt | R02 PDF pp.50-51,161; R19 PDF pp.42,204-205; R18 PDF pp.70-71; colfax-power.txt p.3 | Streaming NGO stores for unmasked aligned write-only output, by heuristic or forced | write-only stream of known 32 MiB (i25_write_only) | same: vmovnrngoapd (S8-13) | match |
| I26 | R16; colfax-power.txt | R16 slide 54; colfax-power.txt p.3 | clevict0/clevict1 emitted by default (level 3), with a streaming-cache-evict control | streaming loops | nothing: no clevict in any kernel | out of scope: eviction hints deferred as lower value by the lead (optimization-review-2026-11-18 Part 1); practice M8 untested |
| I27 | R02; R16; R19 | R02 PDF pp.162-163; R16 slides 16,41-44; R19 PDF p.310 (host run) | -O3 interchanges loops for unit stride, including a column-major matmul reported as a permuted loop that vectorized | 2-D clear in column order (i27_clear_colmajor); column-major ijk matmul with restrict (i27_mmul_colmajor) | partial: interchange fires at -O3 on the clear; the matmul stays scalar at -O2 and -O3 | no-go S15-10 |
| I28 | R16; R02; R19 | R16 slide 16; R02 PDF pp.164-165; R19 PDF p.294 | Unroll-and-jam by 4 at -O3 | 256x256 matrix-vector product (i28_matvec) | nothing: j loop vectorizes the multiplies with in-order x87 adds; no unroll-and-jam | no-go S15-10 |
| I29 | R02; R19 | R02 PDF p.163; R19 PDF pp.294,406-410 | Adjacent loops fused at -O3 (nofusion pragma to stop it) | producer loop then consumer loop (i29_two_loops) | nothing: two separate loops | no-go S15-10 |
| I30 | R02 | PDF p.163 | Loop fission to relieve register pressure or enable vectorization (distribute point pragma) | one vector statement plus one recurrence (i30_mixed) | nothing: whole loop stays x87 at -O3 | no-go S15-10 |
| I31 | R02 | PDF p.164 | Cache blocking at -O3 | large loop nests with reuse | nothing: no tiling, the installed compilers have no isl | ticketed S15-15 |
| I32 | R02; R19 | R02 PDF pp.79,164; R19 PDF p.294 | Unrolls simple loops by 4 with a remainder; unroll pragmas | copy loop | equivalent: small-loop unroll defaults (S8-15, S8-20) | match |
| I33 | R02 | PDF p.166 | Recognizes a matmul nest and calls an optimized library (opt-matmul) | triple loop C += A*B | nothing | out of scope: GCC-KNC ships no tuned BLAS; gfortran -fexternal-blas covers only the MATMUL intrinsic |
| I34 | R02 | PDF p.166 | memcpy, memset and memcmp replaced by Intel's fast versions at -O3 | memcpy and memset calls | partial: k1om libc calls | ticketed S15-08 |
| I35 | R02; R19 | R02 PDF pp.126,166,181; R19 PDF pp.209-210,298 | Math calls in loops vectorize through SVML by default | o[i] = expf(in[i]) (i35_expf) | partial: scalar expf calls at -O2 (C errno); __knc_vmath_expf_16 with -fno-math-errno, -mphinix or Fortran | policy ADR-0014 (errno kept for C by default) |
| I36 | R02; R19 | R02 PDF p.166; R19 PDF pp.209-210,305-306 | Low-accuracy SP exp, log and rsqrt map onto the hardware vexp223ps, vlog2ps and vrsqrt23ps | expf, exp2f, 1/sqrtf in loops | nothing: libknc_vmath keeps 1 ULP, no hardware-estimate variant | policy ADR-0011 (vmath accuracy contract, S12-20) |
| I37 | R19; R04 | R19 PDF pp.298-300; R04 slide 17 | -fimf-precision and -fimf-max-error choose SVML accuracy variants (high/low) | libm calls in loops | nothing | policy ADR-0011 |
| I38 | R04; R19 | R04 slides 14,19; R19 PDF pp.295-297 | Default allows FMA contraction | a*b+c | same: the GNU C default -ffp-contract=fast contracts to FMA (ADR-0003 point 3) | match |
| I39 | R04; R19 | R04 slide 18; R19 PDF p.320 | fp-model fast=2 selects short inline vector divide and sqrt; Coulomb loop 527 to 764 GFLOP/s on KNC | o[i] = a[i]/b[i]; o[i] = 1/sqrtf(a[i]) (i39_div, i43_rsqrt) | nothing: -ffast-math keeps the correctly rounded sequences (483 and 541 asm lines, same as without it) | new G1 |
| I40 | R04 | slide 15 | Flush-to-zero on by default from -O1 | any FP code | nothing: FTZ only with -ffast-math (crtfastmath, S2-15) | policy ADR-0003 |
| I41 | R04 | slide 18 | fp-model strict or except falls back to x87 code so FP exceptions can trap | any FP code | not applicable: scalar FP is x87 already, trapping unsupported | out of scope: IMCI cannot unmask FP exceptions (R04 slide 18) |
| I42 | R19; R16 | R19 PDF pp.305,309,330,334-336; R16 slide 47 | Division by an invariant becomes a reciprocal multiply only when the divisor is const (host run); the manual rewrite gave 86 to 97 GFLOP/s (LU) and +160% (histogram) on KNC | s += i/t; o[i] = a[i]/t (i42_div_invariant, i42_div_inv_vec) | partial: correctly rounded divide by default; reciprocal multiply with -ffast-math (449 against 120 asm lines) | policy ADR-0003 |
| I43 | R19 | PDF p.307 | Invariant math calls are CSEd and hoisted (sin(A[i]) out of the j loop) | sum of sin(a[i])*b[j] (i44_sin_hoist) | partial: sin hoisted to the outer loop with -fno-math-errno, inner loop vectorized; not at the -fmath-errno default | policy ADR-0014 |
| I44 | R19; R13 | R19 PDF p.205; R13 PDF p.8 Fig. 6.1 | Branches in vector loops run under masks; masked unaligned stores go through scatter | b[i] = 2a[i] if a[i] > 0 (i45_select) | same: masked compare and blend; the conditional unaligned store is a vscatterdps retry loop | match |
| I45 | R19 | PDF pp.358-363 | An inner OpenMP reduction loop is threaded and vectorized together; the store is sunk out of the loop (remark 25084) | int64 row sum (i46_isum) | same: V8DI vector sum, unrolled | match |
| I46 | R19 | PDF pp.360-363 | A collapse(2) loop accumulating into sum[i] is not vectorized; the strip-mined form is | collapsed i,j sum | not applicable: an ICC failure, nothing to match | out of scope: ICC limitation, not a GCC-KNC gap |
| I47 | R19 | PDF pp.334-336 | A histogram increment is refused (assumed flow dependence); a strip-mined split vectorizes only the index computation | h[(int)(v[i]*rw)]++ (i48_hist) | same: scalar | no-go S15-12 |
| I48 | R19; R02 | R19 PDF pp.199-200,406-410; R02 PDF p.166 | IPO inlines across files, which enables vectorization of calls and fusion | cross-file calls | equivalent: LTO for k1om | ticketed S14-07 |
| I49 | R02 | PDF pp.61-62,156 | With -no-vec, scalar DP arithmetic still runs on the VPU (broadcast, masked lane op), not x87 | scalar FMA on one element | nothing: scalar double stays x87 | no-go S14-44 |
| I50 | R02; R16 | R02 PDF pp.61,64-65; R16 slide 51 | Threads-per-core hint to the scheduler (opt-threads-per-core; an experimental switch credited with 5-35%) | any loop | equivalent: --param=knc-threads-per-core (S8-20, S12-21) | match |
| I51 | R02 | PDF p.126 | __m512 types are 64-byte aligned and intrinsics inline | intrinsic code | nothing yet: no intrinsics header | ticketed E6-05 (planned for S16) |
| I52 | R18; R16; R02 | R18 PDF p.55; R16 slide 46; R02 PDF p.161 | Fortran -align array64byte and 64-byte data alignment | static and global arrays | same: 64-byte default array alignment (S8-14) | match |
| I53 | R02 | PDF pp.177-179 | Stencil: once rows are padded and aligned, the shifted x+-1 and x+-2 streams still cost extra loads and cross-register shifts | 5-point 1-D double stencil on aligned rows (i54_stencil5) | partial: four unaligned load pairs (8 vloadunpack) per 8 outputs, no register realignment | new G4 |
| I54 | R02 | PDF pp.175-176 | Indirect neighbour loads and force updates in an MD loop become gathers and scatters | neighbour-list force loop | partial: gathers kept scalar by cost (S6-05); scatter-add not vectorized | no-go S15-12 |
| I55 | R02; R18; colfax-power.txt | R02 PDF pp.80-82; R18 PDF pp.70-71; colfax-power.txt p.3 | STREAM triad vectorized; prefetch distances 64/32 and streaming stores as tuning flags | triad and write-only loops (i22_triad, i25_write_only) | same: vectorized, two-level prefetch, NGO for known write-only | match |
| I56 | prace-knc-sparse.txt | PDF pp.10-12 | ICC 15 -O3 vectorizes CSR SpMV without the gather instruction and adds prefetches that only raise traffic; a no-vec, no-prefetch baseline is faster | CSR SpMV (i57_spmv) | partial: scalar inner loop with prefetch | ticketed S12-30 |
| I57 | R13 | PDF pp.5-7, p.8 Fig. 6.4 | 2-D vectorization of a 4x4 matrix product: both matrices in one register, shuffles and swizzles, about 15x fewer instructions; 5.42x on the paired kernel | 4x4 float product (i62_mat4) | partial: a masked 4-lane vector per column with gathers and a scatter (16 gathers at -O3) | new G3 |
| I58 | R19 | PDF p.301 | Mixing float with double literals or functions degrades vectorization | float loop using a 2.0 literal | same: C rules force the double conversion in both compilers | match |
| I59 | R16 | slide 47 | 32-bit ints let conversions and gather indices vectorize | float to int conversion (i72_ftoi) | same: vector conversion (S5-08) | match |
| I60 | R02 | PDF pp.88-90,124-129 | Offload builds: dual compilation, __MIC__, generated transfer code and DMA | offload pragmas | not applicable: GCC-KNC is native only | out of scope: no offload mode |
| I61 | R19; R02; R16; R18 | R19 PDF pp.193-194; R02 PDF pp.166-167; R16 slides 16-18; R18 PDF p.22 | Optimization reports: vectorized or not with reasons, HLO transformations, versions | any loop | equivalent: -fopt-info-vec/-loop with the KNC candidate lines (S6-04) | match |
| I62 | R16 | slides 55-56 | inline, forceinline and noinline pragmas, inline-factor limits | calls | equivalent: always_inline and noinline attributes, --param inline limits | match |

## New gaps

### Gap G1 (I39)

```yaml
title: Under -ffast-math, vector float divide, sqrt and rsqrt use a reciprocal or rsqrt estimate plus one Newton step instead of the correctly rounded sequences (ADR-0003 point 5), model-first
state: ready
depth: standard
type: code
sprint: s15
gcc: yes
new_test_files: 2
```

**Why.** ICC's `-fp-model fast=2` switches KNC vector divide and sqrt to short inline sequences (R04 slide 18).
R19 PDF p.320 credits that with a Coulomb-potential loop going from 527 to 764 GFLOP/s on a 7120P (sqrt and divide
per element). GCC-KNC emits the same correctly rounded sequences with and without -ffast-math. On i39_div that is
483 asm lines, about 30 vector operations per 16 quotients on the fast path, plus special-case fixups. i43_rsqrt
is 541 lines. ADR-0003 point 5 already allows an approximate form behind -ffast-math, provided it has a
documented error bound. x86 GCC does the analogous thing for SSE/AVX under -ffast-math (`-mrecip` default mask:
vector divide and sqrt); the ticket checks that this still holds in GCC 16.

**Do.** (1) Census: which corpus or user programs compile hot divide, sqrt or rsqrt loops with -ffast-math or
-freciprocal-math (MilkyWay N-body and knc-boinc first). Record the build flags and the loop's share. (2) Model,
using the table below. (3) If the gate passes, add a V16SF form under the same conditions x86 uses
(flag_finite_math_only, !flag_trapping_math, flag_unsafe_math_optimizations, plus a `-mrecip`-style switch to turn
it off):
- a/b as vrcp23ps(b), one Newton step and a multiply;
- 1/sqrt(x) as vrsqrt23ps and one Newton step;
- sqrt(x) as x times rsqrt with a fixup for 0 and inf.

(4) Prove and test an error bound per form (for example at most 2 ULP over all finite normal inputs, exhaustive
for FP32). Document it in gcc-knc-flags.md. (5) FP64 is optional, from an FP32 estimate and two steps, gated
separately.

**Concept check (knc-twin).** Kernels `g1_div_ieee_fastmath` (GCC-KNC's -ffast-math fast path for i39_div, with
loads and stores made aligned and prefetches dropped) and `g1_div_recip_nr` (vrcp23ps, one vfnmadd/vfmadd Newton
step, vmulps), 256 floats, L1-resident. One context: 6.82 cycles per element before, 1.69 after. Four contexts:
2.32 before, 0.52 after. Class `unvalidated_scenario_estimate`, functional `approximate` because the twin does not
model vrcp23ps bit patterns. The bound terms agree: 31 against 7 vector operations per 16 elements gives 3.9 against
0.88 cycles per element from issue alone at one thread (thread_issue_interval 2). The rest of the twin's figure is
the dependency chain through vrcp23ps (vector_long_latency 6).

**KNC rule (knc-optimize).** Practice V13, "Use FMA, reduced precision or approximate math only under the numerical
contract" (R04 slides 9,18; R19 pp.269-281; R27 pp.55-56). Local verdict untested. -ffast-math is the contract
here, and ADR-0003 point 5 requires the error bound.

**Model-first gate.** The Model table gives, per census program built with -ffast-math, the share p of its divide,
sqrt and rsqrt loops and the regional speedup from the twin pair. That is about 4x where the loop is issue-bound.
Where it is memory-bound, only the issue time above the memory roof can be saved (knc-machine.yaml bandwidth
keys). Proceed only if two programs, or one program plus a documented user case, reach 5%
whole-program. Write the prediction before the card A/B. Reject the mechanism if the card loop speedup is below
half the modeled one.

**Acceptance.** A T1 test shows the short form appears under -ffast-math and not without it, and that `-mrecip=none`
(or the chosen switch) restores the IEEE sequence. A T3 card test runs the error bound exhaustively for FP32,
including subnormal inputs under FTZ/DAZ and the domain exclusions -ffinite-math-only permits. A card A/B on the
census programs meets the gate, or the census is recorded as a no-go.

### Gap G2 (I04)

```yaml
title: Masked vector alignment peel for long loops on KNC (BACKLOG E7-10) - align the most-accessed stream so the body uses aligned moves instead of vloadunpack/vpackstore pairs, model-first
state: ready
depth: standard
type: code
sprint: s15
gcc: yes
new_test_files: 2
```

**Why.** ICC tests alignment at run time and peels with a masked vector loop. This makes one set of co-aligned
accesses aligned in the body, and it multiversions for a second set (R13 PDF pp.3-4; R19 PDF pp.196,321-322).
R13 Fig. 6.3 reports known alignment worth 1.32-1.45x on short loops. GCC-KNC does no alignment peeling: S8-22
turned off GCC's peel because it ran up to 15 iterations as x87 code. So every access to data of unknown alignment
in the body is a vloadunpack or vpackstore pair, as in i01_add, i04_scale and i10_lu_row. BACKLOG E7-10 asks for a
masked vector prologue instead, and was never ticketed. The peel itself is page-safe: an aligned masked load of the
line holding the first element touches only mapped memory.

**Do.** (1) Census: hot vector loops in the corpus whose body has unaligned pairs, with trip counts and whether
they are L1/L2-resident or memory-bound (S6-04 loop reports plus the existing profiles). (2) Model. (3) If the gate
passes, enable versioning or peeling for alignment for -march=knc with a masked vector peel. The trip-count
threshold comes from the model, the peel target is the access with the most bytes (a store first), and the cost
model counts the peel's mask setup. (4) Card A/B.

**Concept check (knc-twin).** `g2_add_unaligned_pairs` is GCC-KNC's main loop for i01_add (O2, .L5, prefetches as
emitted), run with both pointers 4 bytes off a line. `g2_add_peeled_one_aligned` has the stored stream aligned
after a peel. `g2_add_peeled_both_aligned` has both streams co-aligned. 256 floats, L1-resident, functional check
exact. One context: 1.50, 1.25 and 0.88 cycles per element. Four contexts: 0.69, 0.57 and 0.39. Class
`unvalidated_scenario_estimate`. These are per-element body costs. The peel adds a fixed cost per loop entry, so
short loops gain less. Memory-bound loops are limited by bytes, not issue, and should gain nothing.

**KNC rule (knc-optimize).** Practice V4, "Use safe masked tails or a guarded aligned version" (R13 pp.1151-1153;
R17 slide 37), with V3 for proven alignment. The local C6 tail table confirms the masked-access part.

**Model-first gate.** The Model table lists, per census loop, the unaligned pairs per vector iteration, the
bytes per element against the L2 and memory roofs (knc-machine.yaml), the predicted regional speedup (at most
1.2x one stream, 1.7x co-aligned, issue-bound only) and p. Proceed only if two programs reach 3% whole-program.
Reject the change if the card shows any memory-bound loop slowing by more than noise.

**Acceptance.** T1 tests cover the following:
- a peeled loop's body uses vmovaps for the peel target;
- no x87 prologue appears;
- loops below the threshold are unchanged;
- a page-end case is safe, with the array ending at a page boundary and the next page unmapped (T3 on the card).

A card A/B on the census programs meets the gate, or the census is recorded as a no-go.

### Gap G3 (I57)

```yaml
title: 4x4 and 8x8 fixed-shape small-matrix kernels on KNC - 2-D vectorization (one matrix per register, vpermf32x4 and swizzles) instead of masked 4-lane gathers, census and model first (BACKLOG parked row)
state: ready
depth: standard
type: research
sprint: s15
gcc: no
new_test_files: 1
```

**Why.** R13 §V (PDF pp.5-7) describes ICC holding a whole 4x4 float matrix in one register. It forms the product
with 128-bit-lane permutes, register swizzles and FMAs, about 15x fewer instructions than scalar. Fig. 6.4 (PDF
p.8) reports conventional vectorization slower than scalar and 2-D vectorization 5.42x on the paired kernel.
GCC-KNC -O2 vectorizes i62_mat4 one column at a time: a masked 4-lane vector, one gather per row of A, and a
scatter for each column of C. At -O3 it is 16 gathers. BACKLOG parks small-matrix 2-D vectorization "after M2"
(M2 is done), and S8-04 diagnosed mat8 and mat16 as an x87 detour, not this.

**Do.** (1) Census: fixed-shape 4x4, 3x3 and 8x8 products, transposes and matrix-vector products in the corpus and
in common user code (graphics, robotics, small-block solvers), with their profile shares. (2) Model per shape.
(3) If the gate passes, write a code ticket: an SLP or pattern path that keeps one matrix per zmm and uses
vpermf32x4 and swizzles, with legality for strict FP (the summation order must stay as in the source).

**Concept check (knc-twin).** `g3_mat4_gcc_o2` is GCC-KNC's -O2 code for i62_mat4 wrapped in a loop over 16
matrices. `g3_mat4_2d` is hand-written 2-D code: two aligned loads, four vpermf32x4, one vmulps and three
vfmadd231ps with {aaaa} to {dddd} swizzled B, one store. Both use the same summation order and the functional
check is exact. One context: 23.75 cycles per output element before, 2.82 after. Four contexts: 9.06 before, 1.00
after. Class `unvalidated_scenario_estimate`. The after kernel assumes 64-byte-aligned matrices. Unknown alignment
adds two unpack pairs and a pack pair, 3-4 vector operations per matrix.

**KNC rule (knc-optimize).** Practice V7, "Use shuffles/broadcasts or another lane axis for small matrices" (R13
pp.1153-1156; R15 pp.1617-1619). Local verdict untested.

**Model-first gate.** The Model table gives, per census program, the small-matrix share p and the twin's regional
speedup (8-9x on the 4x4 product). Write the code ticket only if two programs reach 5% whole-program. Otherwise
record a no-go with the census.

**Acceptance.** The census table, the Model table and a go/no-go note in docs/research. With a go, a ready code
ticket for sprint s16 with T1 shape tests and a card A/B plan.

### Gap G4 (I53)

```yaml
title: Shifted stencil streams on KNC loaded once and realigned in registers with valignd instead of one vloadunpack pair per shift, after G2, model-first
state: ready
depth: standard
type: code
sprint: s15
gcc: yes
new_test_files: 2
```

**Why.** R02 PDF pp.177-179 tunes a 13-point 3-D stencil with ICC. After the rows are padded and aligned, the
remaining cost is the x+-1 and x+-2 streams, which are misaligned to each other and cost extra loads and
cross-register shifts. GCC-KNC's i54_stencil5 (aligned input, five taps) issues four vloadunpack pairs and one
folded aligned load per 8 outputs. A realigned loop loads each aligned line once, keeps the previous line in a
register, and builds the four shifted vectors with valignd (two sources, dword shift; R27 pp.124-125). GCC's
vectorizer has the explicit-realignment scheme for targets with a two-input permute. KNC does not use it.

**Do.** (1) Ask the knc-twin owner for valignd support (permute class, latency vector_long_latency permute 6), or
stage a card microbenchmark. (2) Census of stencil loops in the corpus (PolyBench jacobi/heat/seidel, WRF advection,
NPB-MG): shifts per stream, residency. (3) Model. (4) If the gate passes, enable the realignment scheme for
-march=knc, building shifted vectors with valignd from aligned loads. This needs G2 or known alignment so that
there is an aligned base.

**Concept check (knc-twin).** `g4_stencil5_gcc_o2` is GCC-KNC's main loop for i54_stencil5 (O2, .L486),
L1-resident, 256 outputs. One context: 5.50 cycles per element. Four contexts: 2.32. Class
`unvalidated_scenario_estimate`. The candidate cannot run: knc-twin 0.4 rejects valignd as unsupported. A hand count
of vector issue per 8 outputs gives 19 before and 16 after:
- before: 8 vloadunpack, 5 arithmetic, 4 prefetches, 2 vpackstore;
- after: 1 load and 4 valignd replace the 8 vloadunpack.

That is at most about 16% at the issue bound, before the permute latency (6) is checked against the loop's
dependency chain.

**KNC rule (knc-optimize).** Practice V3, "Align the allocation and prove alignment at each hot access" (R02
pp.161-162; R08 slide 15; R13 pp.1152-1153; R19 pp.302-303). Its mechanism is removing avoidable unpack/pack paths.
Local verdict untested.

**Model-first gate.** The Model table gives, per census stencil, the vector issue per output before and after, the
bytes per output against the L2 roof, and p. Proceed only if the twin (with valignd) or a card microbenchmark
confirms at least 10% on an L1/L2-resident row, and two programs reach 3% whole-program.

**Acceptance.** A T1 test checks that the realigned loop contains valignd and no vloadunpack for the shifted
streams, and that a loop without an aligned base is unchanged. A T3 card test checks bit-identical stencil results.
A card A/B meets the gate, or the census and model are recorded as a no-go.

## knc-twin results

`s15-51-twin-checks.py`, knc-twin 0.4, profile card-7120-measured, L1-resident scenario, all branches predicted.
Cycles per unit as defined in each kernel's unit of work.

| kernel | contexts | status | class | cycles per unit | functional |
|---|---|---|---|---|---|
| g1_div_ieee_fastmath | 1 | ok | unvalidated_scenario_estimate | 6.816 | approximate: vrcp23ps are not bit-exact (stub or approximate instruction) |
| g1_div_ieee_fastmath | 4 | ok | unvalidated_scenario_estimate | 2.316 | approximate: vrcp23ps are not bit-exact (stub or approximate instruction) |
| g1_div_recip_nr | 1 | ok | unvalidated_scenario_estimate | 1.691 | approximate: vrcp23ps are not bit-exact (stub or approximate instruction) |
| g1_div_recip_nr | 4 | ok | unvalidated_scenario_estimate | 0.520 | approximate: vrcp23ps are not bit-exact (stub or approximate instruction) |
| g2_add_unaligned_pairs | 1 | ok | unvalidated_scenario_estimate | 1.504 | exact |
| g2_add_unaligned_pairs | 4 | ok | unvalidated_scenario_estimate | 0.691 | exact |
| g2_add_peeled_one_aligned | 1 | ok | unvalidated_scenario_estimate | 1.254 | exact |
| g2_add_peeled_one_aligned | 4 | ok | unvalidated_scenario_estimate | 0.566 | exact |
| g2_add_peeled_both_aligned | 1 | ok | unvalidated_scenario_estimate | 0.879 | exact |
| g2_add_peeled_both_aligned | 4 | ok | unvalidated_scenario_estimate | 0.390 | exact |
| g3_mat4_gcc_o2 | 1 | ok | unvalidated_scenario_estimate | 23.754 | exact |
| g3_mat4_gcc_o2 | 4 | ok | unvalidated_scenario_estimate | 9.059 | exact |
| g3_mat4_2d | 1 | ok | unvalidated_scenario_estimate | 2.816 | exact |
| g3_mat4_2d | 4 | ok | unvalidated_scenario_estimate | 1.004 | exact |
| g4_stencil5_gcc_o2 | 1 | ok | unvalidated_scenario_estimate | 5.504 | exact |
| g4_stencil5_gcc_o2 | 4 | ok | unvalidated_scenario_estimate | 2.318 | exact |

## Limits

- Inferences come from the guides' text, report excerpts and listings for ICC 13-15. Two R19 rows (I27 part, I42
  part) and its -fimf example were host runs, marked as such. What ICC does on shapes the guides do not show is
  unknown.
- The probe covers one representative kernel per shape. Rows without a kernel (I03, I14, I15, I17, I19, I26 and
  the policy and tooling rows) rest on GCC behaviour already recorded in the cited tickets and docs.
- Twin numbers are unvalidated scenario estimates on hand-reduced kernels, with L1-resident data. None is a card
  measurement.

Intel and Xeon Phi are trademarks of Intel Corporation or its subsidiaries.
