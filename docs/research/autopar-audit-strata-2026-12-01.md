# Automatic parallelization across the code strata: N, C, G, B and x64-written code

**1 December 2026, 10:06 EST.** Follow-up to `autopar-capability-audit-2026-12-01.md` (the "prior audit").
Owner's corrections that this report answers:

- "my program select is not a good statistic sample for general programing. Our auto par needs to work and
  be effective on the six categories of programs we decided before." Focus: N, C, G, B, "especially N".
- "most of code gcc-knc encountered in real life will be code written primarily for x64, even optimized
  for them, not for knc. So our gcc-knc needs to enable optimization for x64 program."

GCC-KNC audited at knc `2e522e3a1b9` (slot 3 compiler, `cc1` built 07:21 EST). Five stratum auditors wrote
and compiled probes; five verifiers reran a sample of each; I checked the corrections and merged the result.

## Executive summary

1. **About half of the naive-code shapes parallelize today, and the half that does not fails for a short
   list of reasons.** Share of probe kernels with at least one parallelized loop at the prior audit's flags:
   **N 54%** (84 of 157) and 53% (61 of 115) in two independent probe sets; **C 53%** (55 of 103);
   **G 60%** (43 of 72); **B 37%** (34 of 93). These are shares of hand-written probes, not of real programs.
2. **One wrong-code hazard, found twice independently (N and G).** A flattened subscript `c[i*n+j]` with a
   run-time stride is parallelized on the outer loop with no check that the inner extent fits the stride.
   Upstream GCC 14.4 on the host gives wrong results every run. Inherited from upstream; not yet run on the
   card. This needs a ticket before any new mechanism.
3. **x64-tuned code is treated worse than naive code.** Of 44 x64-written probes, 11 do not compile and 22
   get a parallel loop. `-march=native` is accepted silently and emits AVX code the card cannot run. Any
   include of an x86 intrinsic header is a hard error. Cache tiling, fixed thread counts and hand prefetch
   make the result worse than the plain form of the same kernel. Only the scalar arm of an `#ifdef` ISA
   ladder is served well (512-bit vectors plus autopar).
4. **The ranking changes when strata replace census seconds.** The prior audit ranked call effects and array
   privatization first and put conditional reductions fourth at 1.65 s. Across the strata, **integer
   reductions as people write them** (under an `if`, signed, into a global or struct field) are the widest
   gap: they appear in all four strata and are the main blocker in B. A **KNC-only x87 refusal** on values
   computed just before a loop (13 of 13 probe cases in N and G) is the cheapest high-reach fix.
5. **Ordinary x64 build flags cost as much as missing mechanisms.** `-fno-strict-aliasing` halves the C++
   result (55 to 27 functions), `-D_GLIBCXX_ASSERTIONS` cuts it to 36, `-fwrapv` loses 14 of 84 accepted
   naive shapes, and `-O2` loses the outer loop of flattened nests.
6. **Agreed work still fits.** S16-111 (call effects) and S16-113 (privatization) stay near the top.
   S16-112 should deliver its integer forms at default flags first. S16-14 helps naive code only where each
   summed term is expensive. S16-110 stays parked, though early exits are common in N, B, C and G.
7. **All of this rests on synthetic probes and judgment of prevalence.** No frequency data exists for N, C
   or G. The frozen tramp3d dump accepts 106 of 2,980 loop candidates (3.6%), far below the 53% C probe
   rate. A real stratified development corpus needs downloads the owner must approve.

## 1. How this was checked

- **Compiler and flags.** Slot 3 head compiler, `-O3 -march=knc -ftree-parallelize-loops=60
  -fopt-info-loop-optimized`, with `-fdump-tree-parloops2-details` where a reason was needed, then upstream
  options (`-ffast-math`, `-fno-math-errno`, `-fwrapv`, `-fno-strict-aliasing`, `-flto`, `-fipa-pta`,
  `-O2`, Graphite flags, `-fopenmp`, `-fopenmp-simd`). Host only. No card job.
- **Probes.** Written by the auditors as small kernels of common idioms. Nothing was downloaded or copied.
  No held-out unit was used or looked up. Population V was not touched.

  | Set | Folder under `.work/_shared/audit-strata/` | Kernels | Parallelized at base flags |
  |---|---|---:|---|
  | N part 1 | `N-idioms/` (28 files) | 163 shapes | 84 of 157 compiled; 6 more do not compile |
  | N part 2 | `N-probes/` (60 files) | 115 naive loop cases + 22 x64-form files | 61 of 115; 11 of the 22 x64-form files do not build |
  | C | `C/` (43 files) | 174 kernels; 103 functions in the idiom files | 55 of 103 (86 of 174 over all files) |
  | G | `G/` (45 files) | 72 generated-style kernels + 22 x64-form kernels | 43 of 72; 10 of 22 |
  | B | `B/` (53 files) | 93 branchy kernels + 29 x64-form kernels | 34 of 93; 14 of 29, and 8 of 24 x64-form files do not compile |
  | x64 | `X64/` (44 probes) | 44 | 22 with a parallel loop; 11 do not compile |

- **What a probe shows.** That the compiler takes or refuses a shape, and the reason in the dump. It does
  not show a speedup. "Parallelized" includes inner-loop-only results that are likely too small to pay.
- **Exactness.** Category A (bit-identical to serial at the same flags) by default. Category B (FP
  reassociation) only when the user passes `-ffast-math`-class options (ADR-0022, amended 2026-12-01).
- **Mechanism numbers.** "Row n" is a row of the prior audit's matrix. Rows 58 to 66 are new here
  (section 3).
- **Prevalence.** Marked **J** where it is judgment with no count. Sources are listed in section 7.

## 2. Per-stratum tables

### 2.1 Stratum N: naive and untuned code (owner's first priority)

Probe files: `N-idioms/n1_*.c` (functions a1 to x09) and `N-probes/n2_*.c`. Rows are ordered by the
auditors' judged prevalence, after the correctness item.

| # | Idiom | Prevalence evidence | Today | Unlocking mechanism | Cat. | Profit note | Probes |
|---|---|---|---|---|---|---|---|
| N1 | Flattened subscript `c[i*n+j]` whose inner extent is not the row stride (overlap-add, sliding windows) | Flat 2-D indexing is the normal form for malloc'ed matrices; the overlapping case is a minority. J | **Wrong-code hazard.** Outer loop parallelized with no check that extent <= stride. Host GCC 14.4, 8 threads: 28 elements wrong in 3 of 3 runs (deterministic: 7 chunk boundaries x 4 overlapping elements). Only at `-O3` with default signed overflow. Not run on the card | Fix, not unlock: add "inner extent <= stride" to the existing versioning guard, or refuse when the dependence is flagged non-affine (row 62) | A, violated today | Every accepted flat nest is correct only because its bound happens to equal the stride | n2_34, n2_35, `N-probes/hostcheck/` |
| N2 | Plain independent loops in naive dress: globals, pointer parameters without `restrict`, flat `a[i*n+j]` at `-O3`, VLA parameters, AoS updates, same-file helpers, `while`/`do`/pointer-walk loops, wrong loop order, ijk matmul, all-pairs with per-row accumulation, Mandelbrot | Baseline shapes of teaching code. Pani 2013: `for` is 64/46/82/89% of loops in four suites. Alves 2015: 62.78% of pointer pairs stay may-alias on PolyBench | **Works.** Pointer forms run behind 1 to 9 overlap checks. Wrong-order nests are interchanged, then the outer loop is taken | None (rows 1, 4, 7, 10, 14, 26, 30, 37, 38) | A | The compile-time guard is 100 iterations per thread; the run-time selector must decline short loops | n1 a, b, c, d, e, f; n2_00 to n2_09, n2_15 to n2_23 |
| N3 | Scalar accumulation in a local: sum, dot, mean and variance, pi integration, count, min/max | Ginsbach and O'Boyle 2017: 84 scalar reductions in three suites. Mattson's OpenMP exercises 2 to 4 are the pi sum | Unsigned sums, integer min/max, OR/AND flags: parallelized. Signed sums: refused, taken with `-fwrapv`. FP sums and dots: refused at default, taken with `-ffast-math` (18 more shapes) but then lose vectorization (X4). FP min/max needs `-ffinite-math-only -fno-signed-zeros`. A float sum with a double constant is refused even under `-ffast-math` | Signed sums in the unsigned type (row 12). FP extrema with a first-winner rule (row 20). FP sums: exact route is S16-14 where the summed term is costly (divide, `exp`, energy); category B route is S16-112 under fast-math, which must look through float/double conversions | A integer and extrema; A via S16-14; B via S16-112 | Most common parallel shape in teaching and analysis code. A plain sum or dot is a serial add chain, so S16-14 gains only when the term is expensive | n1 h, e10 to e12, m4, f6, f10 to f13; n2_08, n2_12b, n2_13 |
| N4 | Accumulating straight into memory: a global, a struct field, an output pointer | Globals and struct state are named N properties in `code-style-coverage.md`. J | Refused in every variant when the accumulator can alias the data (h1, h3, h5, b11, h15; n2_13 dot_out, n2_14 vec_sum), also with `-ffast-math -fipa-pta`. Unsigned accumulators next to double data pass through type-based aliasing | Alias-versioned store motion, then ordinary reduction recognition (rows 18 and 4) | A integer, B FP | The same loop works with a local `s` and fails with a global `total` | n1 h1 to h5, h15, b11; n2_13, n2_14 |
| N5 | Conditional accumulation and counting: `if (x > t) count++`, sum-if, count primes, count characters | Standard data-analysis loop. Prior audit: 76 census refusals read "not a part of reduction" (all reduction kinds together) | Refused under every option, including `-ffast-math -fwrapv` together. The branch-free form `c += (d[i] > t)` on an unsigned counter is parallelized | Reductions under a condition (row 16): if-convert the body before parloops2, or recognize a reduction PHI merged under a condition. Cheap first step: turn a guarded increment into an add of the comparison. Needs row 12 for signed counters | A integer, B FP | Integer counts are exact, so this is default-flag gain | n1 h7, h8, g14, l5; n2_08, n2_12, n2_24, n2_27; `N-verify/cnt.c` |
| N6 | An FP value computed just before the loop and used in it: `inv = 1.0/total`, `h = (b-a)/n`, `mean = sum/n` | Very common in numerical code of every stratum. J. x64 never sees it, because scalar FP there is SSE | **Refused, KNC-specific:** "a value held in excess precision is used in the loop", 7 of 7 cases. `-ffast-math` or `-std=c99` removes the refusal, but `-std=c99` also removes vectorization and turns `sqrt` into a call | Extend the row 54 carry to values used inside the loop (row 63): pass the invariant to the workers. Where the serial code already rounds it to double before a vector loop, the double is exact; the 80-bit value is needed only for scalar iterations | A | Whole-array loops. Likely the cheapest high-reach item in N | n2_32, n2_29, n2_22; n1 m4 |
| N7 | Outer loop holding two or more inner loops in sequence (zero then accumulate, sum then normalize) | The normal way untuned code is written. Allamanis 2018 (record only): 90% of loops are un-nested and simple. J | Refused: "cannot analyze data dependencies", before any data reference is built. Upstream `find_loop_nest_1` rejects an inner loop with a sibling. The hand-fused form is accepted. Graphite flags take the outer loop | Dependence analysis for an outer loop with sibling inner loops (row 58). This alone unlocks o1 and j8-like shapes; o6, n6, n7 and m11 also need N4 or N6 | A | Costs the whole outer loop, where the work is | n1 o1, o2, o6, n6, n7, m11, j8; n2_33, n2_29 |
| N8 | Flattened 2-D indexing with run-time sizes, as written with `unsigned` or `uint32_t` indices, or built with `-fwrapv` | Larsen 2012 (abstract): access patterns and loop bounds are main obstacles. J | `-O3` with `int` or `size_t`: outer loop taken. `unsigned` 32-bit index: refused ("not affine"). `-fwrapv`: 14 of 84 accepted shapes lost. `-O2`: inner loop only | Version the loop on run-time no-wrap conditions before scalar evolution (row 60). Restore unswitching at `-O2` (rank 7) | A | Same loops as N2; only the index type or one flag differs | n1 d, e8; n2_31, n2_17 |
| N9 | Math-library calls in the body: `sin`, `exp`, `pow`, `floor` | Named S and N property in `code-style-coverage.md`. J | Refused at default flags (errno). Taken with `-fno-math-errno` or `-ffast-math`. `sqrt` of a non-negative value already works | Upstream `-fno-math-errno` (row 27), plus a refusal message that names the option. S16-111 can treat errno as the only effect of these calls | A under the upstream option | Heavy bodies that pay for a fork. Naive users will not know the option | n1 g6 to g9; n2_11 |
| N10 | Loop bound or base pointer re-read from memory that a store may change: `int` data with a global or struct `int` count, 8-bit image structs, `strlen(s)` in the condition | `-fno-strict-aliasing` is widespread in x64 projects. J | Refused: "number of iterations not known". Double-data twins pass only through type-based aliasing; `-fno-strict-aliasing` loses 8 more shapes. Copying to locals fixes it | Add the bound and base-pointer locations to the run-time overlap check, then hoist them (row 59) | A | Image and buffer loops are long and simple | n1 b5, b8, g13, n4; n2_02, n2_14, n2_24, n2_25 |
| N11 | Triangular loops: `for j = i+1` or `j = i` (pairwise distances, upper triangle) | Standard N-body and clustering exercise shape. J | `j < i`: accepted. `j` from `i+1` or `i`: refused. The written reference's own self-dependence comes back "don't know", because upstream gives up when one subscript is multivariate and there is more than one subscript | Compute self-distances per subscript; the plain `i` subscript already fixes the outer distance at 0. Small and local. The mirrored store `D[i][j] = D[j][i]` still needs the bounds-aware test (row 2) | A | O(n^2) work behind the outer loop. Unbalanced, so it wants a non-static schedule | n1 o3 to o5, n2, n3, d8 |
| N12 | Calls to small helpers in another file | Tiny callees are a named N property. J. x64 projects rarely enable LTO | Same-file helpers: fine, including a recursive pure function per element. Other file: refused; parallelized with `-flto` | Call effects in dependence analysis (rows 22, 23; S16-111) and an `-flto` arm in the documented recipe | A | Loops with calls are the coarse-grained ones | n1 g1 to g5, l1, l2, l6; n2_09, n2_10 |
| N13 | Early exits inside a compute loop: search with `break`, error `return`, `exit(1)` after a message, `assert()` | Pani 2013: only 37 to 55% of loops are syntactically terminating. Prior audit: 619 of 2,282 census candidates lack a single exit | All refused. `-DNDEBUG` unlocks the assert loop. An inner early-exit loop under a parallel outer loop is fine | Research-class (row 45, S16-110). Exact only if no store after the first failing iteration becomes visible: a check-only pre-pass, buffered stores, or a no-return exit with nothing observable after it. Cheap partial: tell the user | A under that condition | Common, but no reference compiler ships it | n1 f5, f7 to f9; n2_26 |
| N14 | Matrices as `double **` (malloc'ed rows) and arrays of pointers to structs | The textbook C way to get a run-time 2-D array. J | Inner loop only, one fork per row; matmul on `double **` gets nothing; `-fno-strict-aliasing` loses the inner loops too | Run-time inspector that the rows are pairwise disjoint (rows 40 to 42 family). No reference compiler has it | A | One fork per row pays only for rows of tens of thousands of elements | n1 a3, a7, j3, j4, c6; n2_06 |
| N15 | Loop-control forms: `while`, `do`, pointer walks, mixed `int`/`size_t`, short or FP counters | Pani 2013: `while` is 28/47/16/10% of loops | Mostly accepted. Refused: `short` counter, `unsigned i <= n`, `double` counter | Row 60 (version on the iteration-count assumptions) | A | Mostly fine already | n1 e, f1 to f4; n2_17 |
| N16 | Small and run-time trip counts; a 3-iteration loop outside a long one | Thin evidence on trip counts (`code-style-coverage.md`). J | Run-time counts get an iteration guard. A 3-iteration channel loop outside a long loop: `-O3` interchanges, then parallelizes nothing, silently (the size filter in parloops) | Judge a nest by total work, not outer trip count (rank 7; S16-68). Keep the S16-102 selector | A | This is where autopar can lose time; needs card checks | n1 j5 to j7, x07a |
| N17 | Program-wide scratch state: a file-scope temporary written each iteration, a scalar read after the loop, one buffer reused by every row | File-scope temporaries are typical of translated Fortran and old C. J. The share inside the census's 76 refusals is unmeasured | Refused: "it is not a part of reduction" (m2, m13; n2_19). Reused row buffer: inner loops only | Last-value scalars and array privatization (rows 8, 9; S16-113). Scalars first | A | Needed for the outer loops of temp-buffer code | n1 m1 to m3, m13, j8; n2_19 |
| N18 | Histogram, arg-max, max-difference convergence test | Ginsbach and O'Boyle 2017: 6 histograms against 84 scalar reductions | Refused. The Jacobi sweep with an in-loop max-difference test loses the whole sweep | Rows 17, 20, 21 | A integer; A with a first-winner rule | About 1 in 15 of reductions by the one count available | n1 h9 to h12, f11, f12; n2_30 |
| N19 | FP induction: a coordinate carried by `x += dx`, or a loop controlled by an FP variable | Common in plotting and rendering code. J | Refused under every option. The index-computed twin is parallelized | Category B: substitute `x = x0 + i*dx` under fast-math. Category A only with a serial coordinate pass first | B (A with a serial pass) | Escape-time rendering is heavy per pixel and uneven | n2_22, n2_23; n1 m5 |
| N20 | Output and randomness in the body: progress `printf`, debug print under a flag, `rand()` | Console prints are one of the debugging techniques in Prabhu 2011 (Fig. 1c). Mattson's exercise 9 is Monte Carlo | Progress print: refused. Print under a loop-invariant flag: accepted at `-O3` by unswitching, refused at `-O2`. `rand()`: refused | No exact route for `rand()`; the product is an accurate "why not" message. Unswitching at `-O2` (rank 7) | A where possible | The verbose-flag case is a real win that `-O2` builds lose | n1 g10 to g12, m6; n2_27 |
| N21 | Linked lists and recursion | Mattson's exercises 7, 8, 11. J | Lists: refused. Linear recursion with an accumulator is turned into a loop by GCC: `fib` parallelizes with `-fwrapv`, a recursive FP sum with `-ffast-math`. Branching recursion: nothing | Linear recursion follows N3. Lists and trees need pipelines or tasks (row 44); research-class | A | Light per node; lowest priority | n1 k, l3, l4, `l_fib` |
| N22 | Periodic boundaries with `%` in the subscript | Simple simulation codes. J | Global arrays: parallelized. Through pointer parameters: refused; the overlap guard cannot bound a non-affine read | Bound the read by its value range (0 to n-1) in the overlap guard | A | Whole-array loops | n2_28; n1 b9, n1 |
| N23 | Build line: no parallelize flag, `-O0`/`-Os`, `-O2` | Prabhu 2011: a little under 10% of 114 researchers use compiler optimization flags. `-O2` is most build systems' default. J | Autopar is off unless `-ftree-parallelize-loops` is given. `-O2`: flattened nests lose the outer loop (inner fork per row instead); `-funswitch-loops` restores it; interchange is lost | Make the documented acceleration mode imply the loop canonicalization parloops depends on at `-O2` (rank 7) | A | Gate for everything else in N. The x64 flags are in table 2.5 | `N-idioms/out/extra/`, `N-probes/out/MATRIX.txt` |

### 2.2 Stratum C: abstraction-heavy C++

Probe files: `C/c01` to `c24`, `lto/`. Counts are functions with a parallelized loop out of 103.
Base 55; `-O2` 55; `-ffast-math` 64; `-fno-exceptions` and `-fipa-pta` no change.

| # | Idiom | Prevalence evidence | Today | Unlocking mechanism | Cat. | Profit note | Probes |
|---|---|---|---|---|---|---|---|
| C1 | `std::vector` with `operator[]`, iterators, range-for, `std::transform`/`for_each`/`fill`, lambdas, C++20 `span` and ranges | Core of the stratum definition. Caution: the frozen tramp3d dump accepts 106 of 2,980 candidates | **Works** at `-O3` and `-O2`, most behind 1 to 3 overlap checks | None: inlining, type-based aliasing and the S15-93 guard | A | Each loop is forked twice in the dump (both parloops passes) | c01 to c04, c06, c17, c19, c22 |
| C2 | Classes holding pointers, inline getters, expression templates, `unique_ptr<double[]>`, `std::array`, `std::valarray` | Stratum definition | **Works** | None | A | Acceptance only | c07, c09a, c10, c11a, c14, c18 |
| C3 | The same loops built with `-fno-strict-aliasing` | No source for how common the flag is. J | **55 drops to 27.** `begin`/`end`/`size` are reloaded every iteration: "number of iterations not known"; not vectorized either | Versioned hoisting of container-header loads under a run-time overlap check (row 59). LLVM has the idea as a versioning pass | A | Largest single loss in C; restores vectorization too | `C/m.nsa.txt` |
| C4 | Byte or `char` elements (image buffers, `std::string`), and containers whose element type equals a header field type | Image, text and codec loops. J | Refused at all options; controls with size and pointer hoisted by hand parallelize | Row 59: the byte store may alias the container's own pointers | A | Acceptance only | c08, c20f, c23j, c23l |
| C5 | Outer row loop over a matrix class with `operator()(i,j)`, inner local sum | Dense-matrix wrappers are standard in scientific C++. J (the HPCG counts the auditor cited are sparse row loops, not this idiom) | Outer loop refused. The header loads sit in the inner loop's conditional preheader, so they stay inside the outer loop | Cheaper than row 59: decide the invariant condition once before the outer loop (unswitching or hoisting the invariant load). No header guard is needed under default aliasing. Verified by a hand-modified probe | A | Outer-loop parallelism is the profitable form | c15c, c15e, c24a, c24c; `verify-C/vc15.cc` |
| C6 | Bounds-checked access: `vector::at()`, `-D_GLIBCXX_ASSERTIONS`, `-fhardened`, `assert`/`abort` in the body | GCC manual: `-fhardened` defines `_GLIBCXX_ASSERTIONS`. How common the flag is: no source. J | **55 drops to 36** with `-D_GLIBCXX_ASSERTIONS`. `at()` and abort checks: refused, no single exit | Range-check hoisting by loop versioning (row 61): a pre-loop test picks a check-free parallel copy or the original serial loop, which keeps the exact throw or abort. LLVM has inductive range check elimination | A | 19 functions lost to one packaging flag | `C/m.asrt.txt`, c13a, c13g, c23d, c23e |
| C7 | 32-bit unsigned index against a 64-bit bound; `-fwrapv`; libstdc++'s 4x hand-unrolled `reduce` | Textbook beginner form `for (unsigned i = 0; i < v.size(); i++)`. J. Frozen "niter not known" counts (tramp3d 253, Bullet 302, HPCG 47) are an upper bound shared with C3 and C8 | "number of iterations not known" (c01c, c23n, c19j) | Row 60. Not a small reuse of the vectorizer: the vectorizer versions c01c on the assumption and still fails ("evolution of base is not affine"). The loop must be versioned before scalar evolution | A | A hand-guarded copy parallelizes (`verify-C/vx09.cc`) | c01c, c23n, c19j, x11b |
| C8 | Out-of-line or cross-file accessors, external `noexcept` functions, `std::function`, function pointers | tramp3d frozen dump: 145 "cannot analyze" refusals; Bullet 52 | Refused. `-flto` helps only when it inlines; a read-only accessor kept as a call is "clobbers memory" | Call effects (rows 22 to 24; S16-111), plus C3's hoisting because the call forces the header reload | A | Put `-flto` in the C++ recipe either way | c09, c13e, c17, c23a, c23c, `lto/` |
| C9 | Virtual calls per element | Named in the stratum definition | Final class or visible type: devirtualized and parallelized. Unknown receiver: speculative devirtualization leaves a split loop, refused | Test the vtable target once before the loop, run the inlined version, original loop otherwise; needs row 60 | A | Per-element heterogeneous dispatch stays out of reach | c12, c23b, c23m |
| C10 | Exception-enabled code: `try`/`catch`, destructors | Default for all C++ | **Not a blocker.** `-fno-exceptions` changes 0 of 96 functions. A real `throw` in the body is an early exit | Nothing | A | No work needed | c13 |
| C11 | `std::complex` arithmetic over vectors | Signal processing, wave codes. J | `norm`, `abs`: parallelized. Add and scale-add: refused at every option set and not vectorized. A hand-written two-float struct parallelizes | Compare whole-object complex reads with real/imaginary part stores by base, offset and size, or lower them to parts before parloops | A | Also a vectorization gap | c11c to c11f, c23g |
| C12 | Arrays of small value types across two containers (`vector<array<double,3>>`), all-pairs through inlined `Vec3` members | Small value types are a named C property; Bullet frozen dump: 175 "data dependencies" refusals | In place on one container: parallelized. Across two containers: refused with a spurious distance-1 dependence | Row 2 family: compare by base address, constant offset, size and stride | A | The all-pairs case is an O(n^2) outer loop | c11b, c16, c23h |
| C13 | Reductions through the library: `accumulate`, `inner_product`, `valarray::sum`, `transform_reduce` | Rows 11 to 13 | FP: refused at default, taken with `-ffast-math`. Signed int: needs `-fwrapv`. Unsigned: parallelized | Rows 12, 13 (S16-112); the 4x-unrolled library loops also need row 60 | A integer, B FP | 9 more functions under `-ffast-math` | c05, c14c, c16d, c19j |
| C14 | Results accumulated in a data member or through a reference | Usual shape of "stats" classes. J | Refused, also with `-ffast-math` | Row 18 with a run-time guard that the target is outside the ranges read | A integer, B FP | Small once the guard exists | c21 |
| C15 | Conditional reductions and searches through algorithms: `count_if`, `max_element`, `find`, `any_of`, filter views | Same classes as N5, N13, N18 | Refused | Rows 16, 21, 45. No C++-specific work: the abstraction inlines away | A integer | The C mechanism decides | c19d to c19k, c22e |
| C16 | `vector<vector<double>>` | The usual first 2-D container. J | Inner loop per row; outer loop refused | Row-pointer inspector, as N14 | A | A fork per row | c15a, c15b, c15f, c24d |
| C17 | Per-iteration temporary container (`std::vector<double> tmp(m)` in the body) | Common where containers are returned by value. J | Outer loop refused (operator new and delete). Parallelized inside: the fill loop and libstdc++'s zero-fill. The user's sum loop is an FP reduction and stays serial | Treat a matched new/delete as iteration-private storage (row 9 with row 22) | A | Needs a scalable allocator in a 60-way team; unmeasured | c13d |
| C18 | `push_back` growth and filters, `std::map`/`std::list` traversal, `vector<bool>`, histogram through `operator[]` | Frequent in application C++. J | All refused | None classic (rows 17, 42 to 47) | A where a scheme exists | Do not plan gain here | c20, c18c, c18d, c23k |
| C19 | Math functions through `valarray` or algorithms | As N9 | Refused; parallelized with `-fno-math-errno` | Row 27 | A under the upstream option | Recipe note | c14e |

### 2.3 Stratum G: generated code

Probe files: `G/g01` to `g26`, `gv01` (host check). The probes imitate generator output by hand; no
generator was run. 43 of 72 kernels parallelize at base flags by my recount (the auditor's own figure,
48 of 100 with a different denominator, was not reproduced by the verifier or by me).

| # | Idiom | Prevalence evidence | Today | Unlocking mechanism | Cat. | Profit note | Probes |
|---|---|---|---|---|---|---|---|
| G1 | Flattened 2-D index with a run-time stride, `T[i*ld + j]` (f2c `a_dim1`, column-major array code) | f2c flattens by design (f2c paper). Other generators: J | **Wrong-code hazard, same as N1.** Outer loop parallelized; the parametric self-dependence is dropped (`DDR_AFFINE_P` false is never read by parloops). Host GCC 14.4: 50 of 50 runs wrong at cols=3000, ld=2000 and at cols=2001; 0 wrong at cols <= ld. GCC-KNC makes the same decision in its dump | Row 62: run-time guard "inner extent <= stride", exactly the boundary the host check found | A | The most common array shape in generated code | g14, g05, gv01 |
| G2 | Flattened index with a compile-time-constant stride, `T[i*56 + j]`, `j < 56` | Tensor-operator and model generators bake sizes in. J | **Refused**, on a distance vector (1, -56) that needs `j >= 56` and cannot happen. The same loop on a declared 2-D array parallelizes | Drop a self-distance whose inner component is at least the inner loop's bound (row 2, narrow form) | A | Outer loops of every fixed-size generated nest | g14 flat_const, g09 |
| G3 | Flattened 3-D index, unsigned 32-bit index arithmetic, builds with `-fwrapv` or `-fno-strict-aliasing` | Python extension builds pass `-fwrapv` (general knowledge, not fetched). J | 3-D: middle loop only. `uint32` index: refused. `-fwrapv`: f2c loops lose "number of iterations". `-fno-strict-aliasing`: struct-field data pointers all refused | Rows 59 and 60 | A | The flags alone affect a whole class of extension modules | g24, g04, g05, g08, g03 |
| G4 | Loop-invariant FP product hoisted out of the loop (`K1*K2`, `k*Ts`, `1.0/n`) | In nearly every generated model step. J | **Refused in 6 of 6**, same KNC x87 message as N6. `-fexcess-precision=standard`, `-std=c11` or `-ffast-math` unlock all six; the default `-std=gnu*` does not | Row 63, as N6. Keep vector and scalar iterations split as in the serial code | A | Probably the broadest single blocker in G | g25, g26, gx08b; `G-verify/p/v25n.c` |
| G5 | Scalar temporaries in global storage (block-signal struct written every iteration) | Global signal structs are the default storage of model-based generators (general knowledge). f2c statics: f2c man page | Global struct scalars: refused, "not a part of reduction". f2c function-static temporaries: parallelized | Last-value scalars for memory scalars (row 8; S16-113) | A | Scalar-signal loops; vector signals already work | g02, g06 |
| G6 | Nest with small constant outer trip counts (64 x 56 x 56 outputs, 576 multiply-adds each) | With 60 threads an outer extent below 120 is normal. J | **Skipped silently:** every outer loop has fewer than 2 x 60 iterations and is dropped before analysis. At 16 threads the outer loop parallelizes | Judge the nest by total work and clamp the team to the trip count; collapse the perfect nest if still needed (row 33) | A | 115 million multiply-adds left serial in the probe shape; specific to a 60-core card | g09 |
| G7 | Only the innermost loop parallelizes (f2c column sweeps and matmul, x64-sized tiles, per-row scratch pipelines) | Column-oriented code is what Fortran-to-C produces. J | One fork per column, per tile row, or twice per row | Interchange where each output keeps its own order (row 30, category A). Reduction into memory across columns regroups each `y[i]` sum, so it is category B. Privatization for scratch (row 9) | A (interchange, privatization); B (row 18 across columns) | Accepted on paper, likely unprofitable as emitted | g07, g22, g08 |
| G8 | Many pointer arguments in one loop (reusable model functions) | Reentrant code-generation interfaces pass every signal group by pointer. J | Up to 10 range pairs: parallelized. Above: refused (12 and 33 pairs needed). `--param=parloops-max-alias-checks=16`/`64` parallelizes both | Raise the default, or compare each written range against merged read ranges | A | One parameter default | g18, g23, g16 |
| G9 | Huge straight-line loop bodies with math calls (160 numbered temporaries) | Output style of symbolic-algebra code printers (general knowledge) | Refused at default (errno); parallelized behind 9 range pairs with `-fno-math-errno`. Body size is no obstacle | Row 27; a message naming the option | A under the upstream option | Heavy per iteration | g16 |
| G10 | Reductions as generators write them (multi-accumulator dot, size ladders) | J | FP: need `-ffast-math`. Integer sum under an `if` ladder: refused under every option. Branch-free form: parallelized | Row 16; S16-112 for FP | A integer, B FP | Small | g15, g03, g12 |
| G11 | Lookup-table interpolation with clamp branches | Table lookups are among the most used blocks in control code (general knowledge) | Refused **with no message, in the dump too**: a PHI argument holds a global table's address. With `-fno-tree-pre` it parallelizes | Accept invariant addresses of non-thread-local globals in PHI arguments. Separately, print refusal reasons for all loops (the reason lambda prints only for deferred loops) | A | A few lines | g20, g20b |
| G12 | Loops with an error exit (default bounds check with `goto error`) | Bounds checking is Cython's default (Cython docs) | Refused, no single exit. With checks off: parallelized | Row 61, as versioning, never plain removal: the serial loop must still do the earlier stores and raise the error | A | Classic and cheaper than row 45 | g10, g17 |
| G13 | State machines and cursors (lexers, varint decoding), binding wrappers | re2c and flex shapes (`code-style-coverage.md`) | Refused, correctly | None: true recurrences | A (none) | This part of G behaves like B | g11, g12, g13 |
| G14 | Vector-signal model steps, f2c automatic and static locals, column-major loops, cast-heavy bodies, counted `goto` loops, per-instance state-chart switch | J | **Works** | None | A | Delivered | g01, g04 to g06, g17, g19, g21 |

### 2.4 Stratum B: branch-heavy code

Probe files: `B/b01` to `b29`. 34 of 93 kernels parallelize at base flags. `-ffast-math` adds 2,
`-fwrapv` adds 1. This table is rebuilt from the probe folder's dumps and the verifier's reruns, because
the B auditor's written findings did not reach me (see Verification notes).

| # | Idiom | Prevalence evidence | Today | Unlocking mechanism | Cat. | Profit note | Probes |
|---|---|---|---|---|---|---|---|
| B1 | One store per element under branches: if/else-if chain, `switch` on a tag, clamp, table translate on globals, `tolower`, sticky error flag, any/all | J. SQLite and zlib represent the stratum in the frozen corpus | **Works** (20 kernels) | None (row 39) | A | Byte data is often not vectorized, so threads are the only lever there | b01, b02, b17, b10, b22, b23, b16, b13, b29 |
| B2 | Independent queries, each with a branchy inner search; one conditional count per row | J | **Works** on the outer loop (4 of 4) | None | A | Coarse grain; the profitable form | b18, b26 |
| B3 | Conditional count, conditional integer sum, class counters, error count, run count | As N5. The prior audit's static count: 102 census candidates refused on control flow plus a reduction or scalar failure, 84 of them in Bullet | **Refused under every option tried**, about 19 kernels with the x64 forms. Hand branch-free forms that add a comparison result or a mask to an unsigned or `size_t` counter parallelize; a signed counter needs `-fwrapv`; a ternary sum and a masked min are still refused. A 64-bit counter also blocks vectorization, even on `int` data; 32-bit counters on `int` data vectorize 16-wide | Row 16 in parloops2 (if-conversion before it, or a conditional-PHI reduction recognizer) plus row 12. The post-vectorization pass is not a route: it sees only loops parloops2 already accepted without reductions | A | **The single largest B gap.** Threads are the only lever for byte data and for 64-bit counters | b05, b06, b11, b15, b16, b20, b26, b27, b29; `B-verify/t_bytecnt.c` |
| B4 | Early exit: first match, first differing byte, string length, return on first error, sortedness | As N13 | Refused (no single exit, or iteration count unknown) | Row 45 (S16-110, parked) | A with the N13 condition | Short when the hit is early | b04, b19, b16, b20 |
| B5 | Byte histogram, conditional histogram | As N18 | Refused: "data dependencies exist" | Row 17 (per-thread bins; S16-10 draft, S16-112) | A integer | 256 bins per thread is cheap | b12 |
| B6 | Filter and compaction, two-way partition, last match | J | Refused. Last match is a max-index reduction under a condition | Rows 46, 47 (research-class); last match by rows 16 and 21 | A integer | Do not plan gain for compaction | b07, b21, b25 |
| B7 | Min or max with index, min under a validity mask, FP min | As N18 | Integer min and max together: parallelized. With index or mask: refused. FP min: needs fast-math options | Rows 16, 20, 21 | A with a first-winner rule | Small | b08, b09 |
| B8 | Carried state: word-count flag, table DFA, bytecode interpreter, varint decode, CRC, Fletcher and Adler sums | clox and SQLite's VM have this shape | Refused, correctly. Plain byte sum and XOR parallelize | None established. CRC and block checksums are combinable (row 48, S15-109, research-class) | A (none) | No autopar gain for interpreters | b13, b14, b15, b23, b24 |
| B9 | Byte loops as library code writes them: no `restrict`, in-place through a table pointer, length from `strlen` in the condition, NUL-terminated walk | J | With `restrict`, a `const` table, an explicit `n`, or `strlen` hoisted: parallelized. Table that may alias the output: refused. `strlen` in the condition and NUL walks: "number of iterations not known" | Bound the table read by its value range (256 bytes) in the overlap guard; row 59 for the `strlen` bound. NUL walks are uncounted | A | Long simple loops | b10, b28 |
| B10 | Per-element calls: function-pointer table, external helper on a rare arm, `strlen`/`strcmp`/`memchr` per record | As N12, C8 | `switch` to same-file helpers: parallelized. The rest: "cannot analyze data dependencies" | Rows 22 to 24 (S16-111); the string functions only read their arguments | A | Per-record work is coarse enough to pay | b03, b29, b16 |

### 2.5 Cross-stratum: code written and tuned for x64, compiled unchanged for KNC

Probe files: `X64/` (44 probes, 22 parallelized, 11 not compiling), plus the x64-form probes of each
stratum (`N-idioms/n1_x*`, `N-probes/n2_x*`, `C/x01` to `x12`, `G/gx*`, `B/x*`). Rows are ordered by how
much real code is affected (judgment). "Should do" is what GCC-KNC needs to run that program well.

| # | x64 form | Prevalence evidence | Today | What GCC-KNC should do | Cat. | Profit note | Probes |
|---|---|---|---|---|---|---|---|
| X1 | Build flags carried over: `-march=native`, `-march=haswell`/`x86-64-v3`, `-mavx2`, `-msse2`, `-mfma`, `-mbmi2`, `-mfpmath=sse` | Standard x64 tuning advice; no count found. J | Three outcomes. `-mavx2`/`-msse2`/`-msse4.2`/`-mfma`/`-mavx512f`: **hard error**. `-march=native`/`haswell`/`x86-64-v3`/`skylake-avx512` after `-march=knc`: **accepted silently**; "native" resolves to the build host, `__AVX2__` is defined, `__KNC__` is gone, the output is ymm/xmm code the k1om assembler rejects. `-mbmi2`/`-mbmi`/`-mmovbe`: accepted and emit instructions outside the KNC set. `-mtune=native`, `-Ofast`, `-funroll-loops`, `-fPIC`: fine. `-mfpmath=sse`: warning, x87 used | Driver mapping on the k1om target (row 65): `native` means knc; a named x64 `-march` and the ISA switches are mapped or ignored with one note instead of an error or unrunnable code. Which of these is an owner decision | n/a (build) | Decides whether an x64 project builds at all and keeps 512-bit vectors | `X64/t00.c`, `N-probes/out/FLAGS.txt`, `C/x12`, `B/out` flag tags |
| X2 | SSE/AVX/AVX-512 intrinsics and x86 headers, including headers pulled in only for `_mm_pause`, `_mm_prefetch`, `__rdtsc`, `_mm_malloc`, crc32; code that takes `__x86_64__` to mean SSE2 | No study counts intrinsics use. Rigger 2018: 28.1% of the 327 most popular C projects contain x86-64 inline assembly (11.2% of 937 others). This project's corpus research: 7 of 53 candidates key SSE2 on `__x86_64__` | **Compile error in every case:** 714 errors (`emmintrin.h`) to 9,617 (`x86intrin.h`), 7,369 for `<experimental/simd>`. No IMCI header at this head, so AVX-512F-named code fails too. `<cpuid.h>` and `mm_malloc.h` alone compile | Already decided: **ADR-0025** (headers on generic vectors plus IMCI, feature macros undefined until measured faster; S16-114 inventory, S20B implementation). New for the owner: AVX-512F names under `-march=knc` (ADR-0013 point 7 says no; ADR-0025 does not cover them), and whether the non-vector helpers come earlier than S20B | A | A 128-bit kernel uses 2 of 8 double lanes; the scalar arm of the same source gets all lanes plus autopar | `X64/x01` to `x05`, `x10`, `x11`, `x30`, `x34`; `verify-N1/v_x86_64_dispatch.c` |
| X3 | OpenMP written for 8 to 64 threads: `num_threads(8)`, `omp_set_num_threads(16)`, per-thread arrays sized `[8]`, a 16-iteration parallel outer loop, `schedule(dynamic)`, `critical`/`atomic` in hot loops | Kadosh 2023: OpenMP is 45% of repositories using a parallel API; `schedule(static)` 8,705 occurrences in C; dynamic second (read from a figure). Kizildere 2023: `omp_get_thread_num` in 71 of 109 samples. Share with fixed `num_threads`: not found | Honoured literally: 8 of the card's 240 contexts. A 16-iteration outer loop feeds 16 threads. Autopar leaves user regions alone and takes serial loops beside them, with the same short-outer limit (one fork per block, 16 forks). Without `-fopenmp` the pragmas are ignored and autopar recovers plain loops but not FP reductions, histograms or critical sums | No single switch. A diagnostic when a region asks for fewer threads than cores. Short-outer handling (rank 7). Histogram and sum recognition for `atomic`/`critical` forms (rows 16, 17). Rescaling `num_threads` is not OpenMP-conforming and breaks fixed per-thread arrays: owner decision, opt-in only | A; B for FP sums | By arithmetic only: 8 of 60 cores | `X64/x15` to `x19`, `x35`, `x36`, `x38` |
| X4 | FP sum, dot and norm built with `-ffast-math`/`-Ofast` | Kadosh 2023: OpenMP directives cover 0.16% of C and 0.54% of C++ for-loops, so most reduction loops reach the compiler as serial loops | Parallelized **but scalar**: parloops marks the outlined loop dont-vectorize; worker and serial fallback use x87. With parloops off the same loop vectorizes with 64-byte vectors | Keep outlined reduction loops vectorizable (row 66). Qualifies prior row 13 | B | Up to 8 (double) or 16 (float) lanes lost per thread; the fallback is slower than without autopar | `X64/x39`, `x19`, `x22`, `x29` |
| X5 | Hand-unrolled loops with 2 to 4 accumulators | Gong 2018: source form changed GCC results by at least 1.15x in 46.7% of 1,000 nests | 4-accumulator dot: scalar x87 at default (the vectorizer rejects an 8-lane in-order plan on cost), parallel but scalar under `-ffast-math` (X4). Unrolled stores: re-rolled, vectorized, parallelized. Integer forms: parallelized | Under `-ffast-math`: X4. A 4-lane exact form (one lane per source chain) is plausible but unproven as the missing piece; it is a vectorizer experiment, not an autopar item | A in the ADR-0003 sense for 4 lanes; B re-rolled FP; A integer | Unmeasured | `X64/x22`; `X64-verify/x22_miss.log` |
| X6 | Cache blocking and strip-mining sized for x64 caches (64 and 512 tiles, `MIN()` bounds) | Textbook x64 optimization; no count | **The x64-optimized source parallelizes worse than the naive source.** Blocked matmul: nothing at 60 threads; tile loops have 4 to 32 iterations, below the 2 x 60 outer gate. At 8 threads the tile loop is still refused (the analyzer does not use the `MIN` bound to separate tiles) and the row loop inside a tile is forked 1,024 times. With unsigned strides the tile loops fail earlier on the iteration count. `-O3` unroll-and-jam leaves ikj and blocked matmul with only the innermost loop; `-fno-loop-unroll-and-jam` or `-O2` gives the outer loop | Bounds-aware dependence with `MIN` bounds, or strip-mine coalescing (row 2); short-outer handling and pass order (rank 7); row 60 for unsigned strides. Re-tiling for the card's 512 KiB L2 is a separate locality question | A | Bounded at the tile count without collapse. Unmeasured | `X64/x20`, `x37`; `N-idioms/n1_x09`; `C/x09`; `G/g22`; `B/x11` |
| X7 | Thread pools with pthreads or `std::thread`: fixed 8, or sized to `hardware_concurrency()` | Standard pre-OpenMP idiom. J | Compiles. Autopar parallelizes the loop inside the worker; the nesting guard is `omp_in_parallel()`, which is false in a thread OpenMP did not create. So 8 x 60, or 240 x 60, threads are possible. The KNC runtime reads a process-wide thread counter only to throttle spinning. **Read from the assembly, not run** | A process-wide core budget for autopar regions (row 64), built on the existing counter. Not "serialize non-main threads": one compute thread beside an I/O main thread is a common pattern. Card measurement first | A | Risk of loss first; a small fixed pool could fill the card | `X64/x24`, `x25`; `N-probes/n2_x11`, `n2_x12`; `C/x07`; `G/gx09` |
| X8 | Vectorization hints written for AVX: `omp simd` with `simdlen(4)`/`safelen(4)`/`aligned(:32)`, `GCC ivdep`, `declare simd`, `restrict`, `__builtin_expect` | Kadosh 2023: `simd` directive 54,557 occurrences in C++, 9,942 in C. Rigger 2019: `__builtin_expect` is the most used GCC builtin (890 projects) | `omp simd` is honoured with `-fopenmp`/`-fopenmp-simd` at 512 bits. `safelen(4)` or `safelen(8)` below the KNC vector length: **not vectorized at all**. `restrict` removes the overlap guard. `ivdep` and `simd` do not remove it and do not unlock indirect stores. `declare simd`: no KNC clone | `safelen` below the vector length: vectorize with that many active lanes. `declare simd` clones for the KNC vector ABI. **Not** `ivdep` or `simd` as a thread-level proof: they promise SIMD concurrency only (Verification notes) | A | The AVX-sized `safelen` costs the whole vector speedup | `X64/x13`, `x14`, `x40`; `N-probes/n2_x08`; `C/x10`; `B/x08` |
| X9 | x64 scalar FP assumptions: error-free transforms, compensated sums, magic-number rounding | The x86-64 psABI makes SSE2 scalar FP the baseline. J | Compiles, behaves differently: `FLT_EVAL_METHOD` is 2, scalar FP is x87 (ADR-0003). TwoSum is evaluated with no intermediate rounding to double | Scalar FP in zmm lane 0 (S16-52 draft), or `-fexcess-precision=standard` as a target default (needs a named ADR-0023 exception). Owner or ADR decision. It would also remove the N6/G4 refusals at the root | A | Correctness against x64 reference results first | `X64/x27`, `x28` |
| X10 | Run-time CPU dispatch: `__builtin_cpu_supports`, `target("avx2")`, `target_clones`, `xgetbv` | Rigger 2019: `__builtin_cpu_supports` then `__builtin_cpu_init` are the most used x86-specific builtins | `__builtin_cpu_supports` compiles. `target("avx2")` and `target_clones` are **hard errors**. Inline-asm `xgetbv` is rejected by the assembler | Fold `__builtin_cpu_supports` for SSE/AVX features to 0 on k1om; for `target()`/`target_clones` naming a non-KNC ISA keep only the default version and warn. New for the owner (not in ADR-0025) | A | Build blocker for libraries that multiversion; the generic path then gets 512 bits | `X64/x06` to `x08`; `B/x06`; `G/gx05` |
| X11 | 32-byte alignment promises and AVX-shaped data (struct of 4 doubles) | Vendor practice, facts only (`icc-knc-inventory.md` item C2): alignment information gave 1.32x to 1.45x on short L1-resident adds | Globals are raised to 64 bytes. Pointers with a 32-byte promise take the unaligned path. Struct-of-4-doubles nests use 20 gathers and 10 scatters instead of contiguous loads | Use the 32-byte fact (one masked step from 64); promote 16/32-byte `aligned_alloc` requests to 64; flatten a constant-4 inner loop into one stream. Vectorizer items | A | Bounded by the vendor figures above; unmeasured here | `X64/x21`, `x33` |
| X12 | x86 inline assembly and instruction habits: `rdtsc`, `cpuid`, `pause`, `mfence`/`sfence`, `rdtscp`, CMOV-style branchless code, manual prefetch at x64 distances | Rigger 2018, share of projects with inline assembly: `rdtsc` 27.4%, `cpuid` 25.4%, `pause` 13.7% (table; 15.1% in the text), `mfence` 6.6%, `prefetch` 3.6% (table) | `rdtsc`, `cpuid`, `pause` assemble. `mfence`, `sfence`, `rdtscp`, `xgetbv` and SSE-register asm are rejected by the assembler. A stream loop with manual `__builtin_prefetch` is parallelized but not vectorized. A loop that only prefetches is forked | Treat a user prefetch in a loop as a removable hint and re-issue KNC distances; do not fork prefetch-only loops; a clear diagnostic for the rejected mnemonics | A | A hand-prefetched stream loop loses the full vector factor today | `X64/x09`, `x23`, `x31`, `x32` |
| X13 | The portable arm of x64-tuned code: the scalar fallback of an `#ifdef __SSE2__`/`__AVX2__` ladder, GCC generic vectors, libm loops under `-fno-math-errno`, C++17 parallel algorithms without TBB | Portable libraries normally keep a scalar fallback. J | **Works.** The fallback is vectorized at 512 bits and parallelized. In B the fallback is often a conditional count, so it still fails on row 16 | None. Design rule: keep `__SSE2__` and `__AVX__` undefined under `-march=knc` (ADR-0025 point 3 agrees) | A | Already delivered | `X64/x04`, `x12`, `x26`, `x29` |

## 3. Mechanisms re-ranked by strata coverage

**Rule used.** Correctness and build blockers first, unranked. Then mechanisms are ordered by how many of
N, C, G, B and x64-written code they unlock at least one refused idiom in, with N counted twice, and by
the number of probe kernels behind them. Size breaks ties. This is a coverage ranking; it contains no
seconds and no measured speedup. New rows continue the prior matrix:

| Row | Mechanism | In a reference system? | GCC-KNC class |
|---|---|---|---|
| 58 | Dependence analysis for an outer loop with sibling inner loops | ICC, SUIF, Polly; Graphite proves these legal | MISSING |
| 59 | Versioned hoisting of loop-bound and base-pointer loads under a run-time overlap check | LLVM (loop versioning for LICM, off by default) | MISSING |
| 60 | Versioning on iteration-count and no-wrap assumptions before scalar evolution | Polly (optimistic assumptions [P4]); GCC's vectorizer for the count only | MISSING |
| 61 | Range-check hoisting by loop versioning | LLVM (inductive range check elimination) | MISSING |
| 62 | Extent <= stride guard for flattened subscripts (correctness) | Implied by delinearization | MISSING; wrong code today |
| 63 | x87 excess-precision invariant used inside the loop (extends row 54) | n/a (KNC only) | MISSING; row 54 covers live-across values only |
| 64 | Process-wide core budget for autopar regions entered from foreign threads | None documented | MISSING |
| 65 | x64 build-line compatibility in the driver (flags, CPU dispatch, target attributes) | n/a | MISSING; headers are ADR-0025 |
| 66 | Outlined reduction loops stay vectorizable | n/a | INEFFECTIVE; qualifies rows 13 and 53 |

**Do first, outside the ranking.**

- **Row 62, the wrong-code guard.** N1, G1, and every accepted flat nest in C and B.
- **Row 65, the x64 build line.** X1, X10. It precedes any performance question for x64 projects.
- **Row 64, as a card measurement.** X7 is a possible slowdown that nobody has run.

**Ranked list.**

| Rank | Mechanism (rows) | Idioms unlocked | N | C | G | B | x64 | Rough size | Prior audit | Movement |
|---|---|---|:-:|:-:|:-:|:-:|:-:|---|---|---|
| 1 | **Integer reductions as written:** under a condition, signed, into memory, histogram (16, 12, 18, 17) | N3, N4, N5, N18, C13, C14, C15, G10, B3, B5, B6, X3, X13 | Y | Y | Y | Y | Y | Medium, 350-700 lines in pieces | Rank 4 (1.65 s exact; rows 12 and 18 "under 2 s" and "unmeasured") | **Up 3.** Roughly 50 refused probe kernels, some of them FP (category B); the main B gap |
| 2 | **x87 invariant used in the loop** (63) | N6, N3 (pi integration), G4, parts of N7 | Y | - | Y | - | Y | Small, 100-250 lines | Row 54 listed as SUPPORTED, not ranked | **New.** 13 of 13 cases refused; KNC-only |
| 3 | **Call effects, math errno, LTO arm** (22-24, 27) | N9, N12, C8, C19, G9, B10 | Y | Y | Y | Y | - | In progress (S16-111) | Rank 1 | Down 2 places, **still top tier** |
| 4 | **Nest shape:** sibling inner loops (58), per-subscript self-distance for triangular nests, constant-stride flat self-distance (2, narrow forms) | N7, N11, G2, C12 (part), X6 (two-pass blocks) | Y | part | Y | - | Y | Medium for 58; small for the two narrow forms | Rank 3 as one bounds-aware test (3.9 s) | **Up in weight**, split into smaller exact pieces |
| 5 | **Loop-header versioning:** hoist bound and base loads (59), iteration-count and no-wrap assumptions (60) | N8, N10, N15, N22, C3, C4, C7, C9, G3, B9, X6 | Y | Y | Y | Y | Y | Large, two tickets; design first | Not in the matrix | **New.** Widest reach, biggest work; carries the `-fno-strict-aliasing` and `-fwrapv` losses |
| 6 | **Privatization and last-value scalars** (8, 9) | N17, N7 (row buffer), C17, G5, G7 (scratch) | Y | Y | Y | - | - | 505-680 lines (S16-113 design) | Rank 2 | Down 4, **still needed** (outer loops of temp-buffer code; EP gate) |
| 7 | **Reaching the outer loop:** parloops against unroll-and-jam and interchange order, unswitching at `-O2`, outer gate by total work, collapse last (30, 33) | N16, N20, N23, C5, G6, G7, X3, X6 | Y | Y | Y | - | Y | Small experiments, then small changes | Row 33 "do not start"; row 30 INEFFECTIVE | **Up.** On 60 cores an outer extent below 120 is normal |
| 8 | **Range-check versioning** (61) | C6, G12, N13 (assert only) | part | Y | Y | - | - | Medium, 300-600 lines | Not in the matrix | **New** |
| 9 | **Tiled and strip-mined loops** (2 with `MIN` bounds, coalescing) | X6 in N, C, G, B forms | - | - | part | - | Y | Medium to large | Part of rank 3 | Same weight; x64-tuned code only |
| 10 | **Extrema and max with index** (20, 21) | N3, N18, B6, B7, C15 | Y | Y | - | Y | - | 150-350 lines | Rank 5 | Down, low either way |

**Small items that do not need a rank** (each one a few lines to one small ticket):

- Alias-check limit default (G8).
- Invariant global address in a PHI argument (G11).
- Refusal reasons printed for every loop, and messages naming `-fno-math-errno`, `-DNDEBUG` and
  "fewer threads than cores" (N9, N13, N20, G9, G11, X3). Prior row 57 is only partly true today.
- Value-range bound for table and modulo reads in the overlap guard (N22, B9).
- Keeping outlined reductions vectorizable (row 66; X4). Belongs in S16-112's acceptance.

**What moves down under strata weighting.**

- **Level scheduling (row 41, S16-107/108, done).** 483 census seconds, but HPCG only: it unlocks no N, C,
  G or B idiom. It was right to finish; it says nothing about general code.
- **Exact ordered fold (row 15, S16-14).** Second on census seconds through EP. In N it applies only to
  sums whose term is expensive (pi integration, energy sums, per-element `exp`). Plain sums and dots stay
  a serial add chain.
- **Indirect-write inspector, RNG recurrences, scan, counting-sort scatter (rows 42, 46-48).** Seen in the
  strata only as B6, B8 and the x64 scatter probes. Still research-class, still not started.
- **Polyhedral scheduling and Graphite (rows 3, 36).** Graphite flags take several N7 and N11 loops, which
  shows they are legal, but the release has no isl and S15-83 measured no gain and a wrong result.

**What stays where it was.** S16-110 parked. Early exits are more widespread than the census's 7.0 s
suggested (N13, B4, C15, G12, and 619 of 2,282 census candidates), but the general mechanism is still
research-class and the classic slice of it is rank 8.

## 4. Ticket recommendations, in order

Sizes are screening figures, not budgets. "Strata" lists where the probes show a gain.

| Order | Ticket | General pattern | Strata | Size | Status |
|---|---|---|---|---|---|
| 1 | **Wrong code: stride guard for flattened subscripts** (row 62). Add "inner extent <= stride" to the versioning condition, or refuse when the dependence is non-affine. Card test of n2_35 and gv01 | Any `a[i*n+j]` nest with a run-time stride | N, G, C, B, S | Small | New. Start now |
| 2 | **x64 build line in the driver** (row 65). `-march=native` means knc; never emit non-KNC instructions silently (`-march=haswell`, `-mbmi2`, `-mmovbe`); fold `__builtin_cpu_supports` for SSE/AVX; default-only `target`/`target_clones` | An unmodified x64 Makefile builds a runnable binary | All six | Small | New. Needs owner decisions 1-3 below |
| 3 | **S16-112, re-scoped in two steps.** (a) Integer forms at default flags, category A: reductions under a condition, signed sums in the unsigned type, reductions into memory behind an alias guard, per-thread histogram bins. Recognizer in parloops2, starting with guarded increment to compare-add. (b) FP forms under fast-math options, with the outlined loop still vectorized (row 66), conversions inside the chain handled, and the x87 check passing under the reassociation set | `if (p) count++`, `total += x` on a global, `h[k]++` | N, B, C, G, x64 | Medium | Ready. Its title says fast-math; its integer half should not wait on that framing |
| 4 | **x87 invariant used in the loop** (row 63) | `inv = 1.0/total; for (...) a[i] *= inv` | N, G, S | Small | New |
| 5 | **S16-111, call effects.** Add from the strata: libm calls whose only effect is errno, read-only string functions, out-of-line accessors, the `-flto` arm. Count firings on the strata probes as well as the census | Loops calling helpers | N, C, B, G | In progress | Doing |
| 6 | **S16-113, privatization.** Last-value and global scratch scalars first, then arrays and per-iteration heap temporaries | `tmp` at file scope; one row buffer reused | N, G, C | 505-680 lines | Todo, after S16-111 |
| 7 | **Nest shape.** Sibling inner loops in the nest builder (row 58); self-distance per subscript; constant-stride flat self-distance | Zero-then-accumulate rows; `for j = i+1`; `T[i*56+j]` | N, G | Medium plus two small | New |
| 8 | **Outer-loop reach.** Experiments first: parloops before unroll-and-jam; unswitching at `-O2` in the acceleration mode; then the outer gate by total work, inside S16-68. Collapse only if a gap remains | ikj matmul; flat nests at `-O2`; 64 x 56 x 56 nests | N, G, x64 | Small | New; touches S16-68 (doing) |
| 9 | **Loop-header versioning, design ticket with a reach count.** Row 59, then row 60. C5's unswitching case comes out of order 8 | `for (i = 0; i < v->n; i++)` on `int` or byte data; `unsigned` indices; `-fno-strict-aliasing`, `-fwrapv` | C, N, G, B, x64 | Large | New; design before implementation |
| 10 | **Range-check versioning** (row 61), reusing order 9's versioning | `at()`, `_GLIBCXX_ASSERTIONS`, generated bounds checks | C, G | Medium | New, after order 9 |
| 11 | **Foreign-thread budget** (row 64). Card run of `X64/x24b` and `n2_x11` first; then a budget on the existing thread counter | pthread or `std::thread` pools with autopar inside | N, C, G, x64 | Small measurement, then small-medium | New |
| 12 | **Diagnostics.** Print the refusal reason for every loop; name the unlocking upstream option | Users who do not know `-fno-math-errno`, `-flto`, `-DNDEBUG` | N first | Small | New |

**How the agreed work fits.**

- **S16-14 (exact in-order fold).** Continue as planned. It is the category A route ADR-0022 requires
  before category B, and it is the only exact route for FP sums at default flags. Strata note: credit it
  for sums of expensive terms, and price each firing by term cost against the serial add chain.
- **S16-111 and S16-113 (call effects, privatization).** Both confirmed by the strata: call effects in
  four strata, privatization in three. They move from ranks 1 and 2 to 3 and 6 only because two cheaper
  items with wider N reach come first; they are already running, so nothing changes in practice.
- **S16-112 (fast-math reductions).** The most important change in this report: its integer half is the
  top-ranked mechanism at default flags. Under fast-math it must also fix row 66, or parallel FP
  reductions run scalar x87 inside each thread.
- **S16-110 (first-hit search).** Stays parked. Unpark condition: a reach scan on a real stratified corpus
  shows early-exit loops holding time that order 10 does not cover.
- **ADR-0025 and S16-114.** Own X2. This report supplies the usage facts the ADR asked for (table 2.5).

**Decisions for the owner.**

1. May an explicit x64 `-march` (haswell, x86-64-v3) be mapped to knc with a note, or should it be an
   error? Today it silently produces a binary that cannot run on the card.
2. Should `-msse*`/`-mavx*`/`-mfma` be accepted and ignored with a warning (an x64 Makefile builds), or
   stay hard errors?
3. `target("avx2")` and `target_clones`: keep only the default version and warn?
4. AVX-512F intrinsic names under `-march=knc`: ADR-0013 point 7 keeps them unavailable; ADR-0025 does
   not cover them.
5. Should the non-vector header helpers (`_mm_pause`, `_mm_prefetch`, `__rdtsc`, `_mm_malloc`) come
   before S20B? They alone cause many of the compile failures.
6. Hard-coded `num_threads`: diagnostic only (recommended), or an opt-in rescale that is not
   OpenMP-conforming and breaks code with fixed per-thread arrays?
7. Scalar FP in zmm lane 0 (S16-52), or `-fexcess-precision=standard` as a target default. Either removes
   the N6/G4 refusals at the root and gives x64 FP results.
8. Whether to report the stride-guard bug upstream (it reproduces on GCC 14.4).
9. Approval of the 60-program development corpus download (section 5).

Not recommended: treating `ivdep`/`omp simd`, or a `reduction` clause in a pragma ignored without
`-fopenmp`, as consent for thread-level parallelization or reassociation. Both go beyond the upstream
meaning (ADR-0023).

## 5. What evidence is still missing

- **No frequency data.** Every "J" in the tables is judgment. No census of naive, generated or
  abstraction-heavy code with idiom frequencies was found, and `code-style-coverage.md` section 1 says the
  same. The ranking in section 3 counts strata and probe kernels, and probe kernels were chosen by the
  auditors.
- **No speed.** Nothing here is a measured speedup. Several "parallelized" results are inner-loop forks
  that probably lose (N14, C16, G7, X6). The no-loss rule (S16-69) has to be checked on the card.
- **Not run on the card:** the stride hazard on KNC itself, the `-march=native` illegal instruction, and
  thread-pool oversubscription. All three are read from dumps or assembly.
- **Synthetic probes overstate real acceptance.** C probes parallelize at 53%; the frozen tramp3d dump
  accepts 3.6% of its loop candidates. Maleki et al. (2011) saw the same gap for vectorizers. The
  accept/refuse facts and refusal reasons are solid (verifiers reproduced them, 107 of 107 functions in
  the N part 1 sample). The ordering between mechanisms is not: it depends on how often each idiom occurs
  in real programs and how much time sits behind it.
- **G probes imitate generators.** No generator was run; real f2c, Cython, Halide or model-generator
  output would need downloads.
- **A real stratified development corpus.** `docs/research/dev-corpus-candidates-2026-12-01.md` proposes 60
  programs over the six strata (N 13, S 10, H 11, C 8, G 8, B 10; about 0.43 to 1.0 GB). Nothing is
  downloaded; it waits for the owner's approval. First use after approval: a compile-only reach count of
  each ranked mechanism per stratum, then timing for the top three. That would replace the "J" entries.
- **S and H were not probed here.** The owner's focus was N, C, G and B.
- **One compiler build.** The slot 3 `cc1` (07:21 EST) behaves like committed head as far as checked, but
  slot 3 is the S16-14 engineer's live worktree. Reruns should use a frozen copy.

## 6. Verification notes

Five verifiers reran samples with the same compiler and flags: X64 18 of 44 probes; N part 1 13 of 28
files (107 of 107 function verdicts matched); N part 2 21 probes; C 16 files, about 75 functions; G 17
files, 34 variants; B 16 probes. I rechecked each correction against the source, the dumps or the ADRs
before applying it.

**Applied (confirmed).**

- **`ivdep` and `omp simd` are not a thread-level proof** (X64, N part 2, C verifiers). Confirmed in
  `gcc/doc/extend.texi` (the assertion is about SIMD execution of consecutive iterations) and
  `tree-cfg.cc` (`ivdep` sets `safelen` only; `can_be_parallel` is set by a different annotation).
  `a[i] = a[i] + b[i]` with `b == a+1` is a valid `ivdep` loop and a race across thread chunks. The
  proposals to let them discharge the overlap guard are dropped from X8 and from all strata. No narrower
  category A rule survives for pointer pairs, because the unknown dependence may be exactly that case.
- **X6:** the "unimplemented" message is not the reason for the blocked matmul (0 occurrences in both x20
  dumps, 15 in x37). The tile loop fails on the `C[i][j]` self-dependence; tile loops have 4 to 32
  iterations; at 8 threads the result is 1,024 forks, not a passed gate.
- **X5:** "bit-identical" withdrawn (today's scalar code is x87 with excess precision; a vector form
  contracts to FMA); the missing 4-lane mode is unproven as the cause (the vectorizer rejects on cost); the
  integer byte sum is category A.
- **X3:** the serial init loop beside a user region is parallelized at the inner loop only, 16 forks.
- **Citations:** Rigger 2018's 28.1% is the 327 most popular projects (11.2% for the other 937); `pause`
  and `prefetch` use the paper's table values; Kadosh's "dynamic second" is read from a figure; Kadosh's
  `simd` counts are OpenMP directives and are no longer cited as evidence for intrinsics use; Prabhu's
  print-statement claim is reworded; the MATLAB Coder SIMD-default citation is dropped (the cited page
  states no default).
- **N11:** the blocker is upstream `add_other_self_distances` giving up on a multivariate subscript
  (`tree-data-ref.cc`), not the "unimplemented" test. The fix is smaller than row 2.
- **N3:** S16-14 is category A and in progress (ADR-0022, amended 2026-12-01), not research-class.
- **X2 and its copies in N, C, G:** ADR-0025 already decides the intrinsic headers; `__x86_64__`-keyed
  SSE2 code is a compile error (verifier's new probe).
- **N21:** linear recursion becomes a loop; `fib` parallelizes with `-fwrapv`. Counts corrected to 18
  gained under fast-math and 4 under `-fwrapv`.
- **X7:** the rule is a process-wide budget, not "serialize non-main threads"; the runtime already reads
  `gomp_managed_threads` (`team.c`), only to throttle spinning.
- **N13:** category A needs the stated visibility condition, not a plain over-run.
- **N7:** fixing the nest builder alone unlocks o1 and j8-like shapes, not all six.
- **X1:** `-mtune=native` keeps `__k1om__` and `__KNC__` (the auditor's own `FLAGS.txt` shows it).
- **N5:** the cause was isolated with a separate probe; guarded increment to compare-add is the first step.
- **N17:** the share of last-value scalars inside the census's 76 refusals is unmeasured.
- **N6 and G4:** the serial code already rounds the invariant to double before a vector loop; the 80-bit
  carry is needed only for scalar iterations. `-std=c11` unlocks; `-std=gnu*` does not.
- **N1:** the error is deterministic, and limited to `-O3` with default signed overflow.
- **C7:** row 60 is not a small reuse of the vectorizer, and it does not unlock the cache-blocked loops
  alone. **C5:** unswitching suffices under default aliasing. **C17:** the two parallelized inner loops
  are the fill loop and the library zero-fill. **C3, C5, C6, C7 prevalence:** flag frequency has no
  source; the frozen "niter" counts are an upper bound shared by three mechanisms; HPCG's counts do not
  support the dense-wrapper idiom.
- **G7:** reduction into memory across columns is category B. **G11:** the dump has no reason line
  either; the reason lambda prints only for deferred loops (`tree-parloops.cc`). **G12:** stated as
  versioning.
- **B3:** the post-vectorization pass is not a route for conditional reductions (it continues past loops
  without `parloops_vf`, and deferral requires an empty reduction list). A 64-bit counter blocks
  vectorization by itself, so "threads are the only lever" covers byte data and 64-bit accumulators.

**Changed or not taken as stated.**

- **X8, narrower `ivdep` rule.** The X64 verifier suggested parloops could still drop "unknown"
  dependences under `ivdep`. Not taken: for pointer pairs the unknown dependence can be the forward
  anti-dependence that SIMD tolerates and threads do not.
- **N9, errno as a last-value.** The N auditor proposed running errno-setting math calls in parallel and
  restoring errno from the highest iteration that set it. Kept only as a possible part of S16-111/S16-113;
  the default route stays the upstream option plus a message.
- **G count.** The auditor's "48 of 100" was not reproduced. My recount from `results.log` gives 43 of 72
  generated-style kernels and 10 of 22 x64-form kernels.
- **B table.** The workflow text I received was cut off inside the G findings, so the B auditor's written
  findings and all but the first two B verifier corrections did not reach me. Table 2.4 is rebuilt from
  `B/out` (per-function parloops2 verdicts for 122 functions, three flag sets) and `B-verify/`. The
  verifier's summary named two wrong prevalence citations (the "Mask" programs and the description of the
  76/102 static count); I use neither, and cite the prior audit's own wording for the static count.
- **G x64 rows.** For the same reason the G auditor's x64-form rows are rebuilt from `G/results.log`.
- **Row 57 (reports) and row 54 (excess precision)** of the prior matrix are qualified here, not
  re-classed: both work for the cases they were built for.

**Not verified by anyone.** Speed of any kind; card behaviour; the value `__builtin_cpu_supports` returns
on the card; papers read only as abstracts or records (Ginsbach, Allamanis, Larsen, Gong); statements
about LLVM passes beyond the two source headers the C auditor read.

## 7. Sources

Project records: `autopar-capability-audit-2026-12-01.md`, `code-style-coverage.md`,
`dev-corpus-candidates-2026-12-01.md`, `icc-knc-inventory.md`, ADR-0003, ADR-0013, ADR-0020, ADR-0022,
ADR-0023, ADR-0025; tickets S16-14, S16-110 to S16-114; frozen dumps under
`.work/_shared/S16-64/build/knc-par60/`. Probe evidence: the folders in section 1; each log starts with
its command.

- Prabhu et al., "A Survey of the Practice of Computational Science", SC 2011.
  <https://www.cs.princeton.edu/~dpw/papers/survey-sc11.pdf>
- Pani, "Loop Patterns in C Programs", thesis, TU Wien, 2013.
  <https://repositum.tuwien.at/bitstream/20.500.12708/2540/2/Pani%20Thomas%20-%202013%20-%20Loop%20patterns%20in%20C%20programs.pdf>
- Kadosh et al., "Quantifying OpenMP", 2023. <https://arxiv.org/abs/2308.08002>
- Alves et al., "Runtime Pointer Disambiguation", OOPSLA 2015.
  <https://homepages.dcc.ufmg.br/~fernando/publications/papers/OOPSLA15.pdf>
- Mattson, OpenMP exercises. <https://www.dcc.fc.up.pt/~edrdo/aulas/cp/notes/bib/openmp_exercices.pdf>
- Ginsbach and O'Boyle, CGO 2017 (abstract-level record). <https://researchr.org/publication/GinsbachO17>
- Allamanis et al., "Mining Semantic Loop Idioms", TSE 2018 (record only).
  <https://www.microsoft.com/en-us/research/publication/mining-semantic-loop-idioms-big-code/>
- Larsen et al., ICPP 2012 (abstract). <https://research.chalmers.se/en/publication/169410>
- Rigger et al., VEE 2018 (x86-64 inline assembly in 1,264 C projects).
  <https://ssw.jku.at/General/Staff/ManuelRigger/VEE18.pdf>
- Rigger et al., ESEC/FSE 2019 (GCC builtins in 4,913 projects). <https://arxiv.org/abs/1907.00863>
- Kizildere, BSc thesis, University of Basel, 2023.
  <https://hpc.dmi.unibas.ch/wp-content/uploads/sites/87/2023/10/bsc_thesis_ilhan_kizildere.pdf>
- TSVC2 rerun, 2025. <https://arxiv.org/abs/2502.11906>
- Feldman et al., f2c paper and man page. <https://netlib.sandia.gov/f2c/f2c.pdf>,
  <https://manpages.debian.org/unstable/f2c/f2c.1.en.html>
- GCC manual, Instrumentation Options (`-fhardened`).
  <https://gcc.gnu.org/onlinedocs/gcc/Instrumentation-Options.html>
- LLVM source headers, `LoopVersioningLICM.cpp` and `InductiveRangeCheckElimination.cpp`.
  <https://github.com/llvm/llvm-project/tree/main/llvm/lib/Transforms/Scalar>
- Maleki et al. (PACT 2011) and Gong et al. (OOPSLA 2018): as cited in `code-style-coverage.md`.
