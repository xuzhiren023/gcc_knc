# First differing operations in the S16-65 serial replay

S16-88, 2026-11-29. All eleven differences fall within the existing ADR-0003 defaults. Six start with a source-precision SIMD operation where scalar x87 retains extra precision (ludcmp, Jacobi and spectral-norm, both sizes). Five involve that precision difference and a multiply-add allowed by the frozen contraction setting (atax-large and both sizes of CG and MG). The seven host replays match every archived binary64 output element from both arms. Native checkpoints locate the first unequal residual stores in the four NPB cases. All eleven cases remain excluded from exact-output scoring.

C is the frozen serial build at `-O3 -march=knc -fno-openmp`. B adds `-fno-tree-vectorize`. The assembly below comes from the S16-65 source copies and recorded build options with the frozen `gcc-knc-16.2.0-s16base` drivers. Both drivers report `-ffp-contract=fast`. For the classified loops, the generated code establishes the addition or subtraction order. The comparison follows source iteration order, including masked tails. Hexadecimal values distinguish an x87 register value from its binary64 store.

## Atax-large

The first different **stored** value is the update of `y[3750]` at outer iteration 3, with zero-based indices. Before it, the two paths have the same binary64 inputs, dot-product stores and previous `y` stores. The initializer itself has an earlier transient precision difference at `A[0][1] = 1 / 20480`. The quotient rounds to the same binary64 store in both paths for every numerator 0 through 4095. The initializer for `x` is exact.

At `atax.c:84`, both arms use an x87 multiply followed by an ordered x87 add. At line 86, the scalar first column uses the live accumulator in both arms. The vector path reloads the stored binary64 `tmp[i]` for the remaining columns. The corresponding scalar updates reload the same stored value. At the first unequal store the operands are:

| `A[3][3750]` | Stored `tmp[3]` | Old `y[3750]` |
| --- | --- | --- |
| `0x1.774cccccccccdp-3` | `0x1.55155cccccccdp+9` | `0x1.76ef67d6ae148p+8` |

C's `vfmadd231pd` produces `0x1.f3f18f600a3d7p+8`. B's `fmull`, `faddl` and `fstpl` produce `0x1.f3f18f600a3d8p+8`. Relative to the exact rational product plus addend, the signed errors in binary64 ulps are -0.499919 and +0.500082 respectively, rounded here. Separate binary64 operations also produce the upper value for these operands. Permitted contraction and scalar excess precision explain the difference under ADR-0003 points 3 and 6.

A host replay of the frozen arithmetic paths, using a hardware binary64 FMA, reproduces the native first final pair at `y[11]`, 251359.20920410153 and 251359.20920410156, and the native count of 115/4096.

## Ludcmp, Jacobi and spectral-norm

| Configuration | First differing arithmetic and first affected store in source order | Reproduced S16-65 final evidence |
| --- | --- | --- |
| ludcmp-small | At `ludcmp.c:129`, row 12, column 11, `0x1.a8p-1 * 0x1.2e69afd53071fp-7` gives C `0x1.f4df0b39183cbp-8`, B `0x1.f4df0b39183cb58p-8`. The stored `y[12]` ends in hex `453a` / `4539`. | First final `x[1]` is -0.00025867241332757496 / -0.00025867241332758694. 50/64 differ. |
| ludcmp-large | At the same source multiply, row 8, column 7, `0x1.f9p-1 * 0x1.03078f16968b4p-10` gives C `0x1.fef9e9438ef8bp-11`, B `0x1.fef9e9438ef8b14p-11`. The first unequal binary64 store occurs at `y[12]`, ending in hex `900a` / `900b`. | First final `x[1]` is -3.8410391988469468e-06 / -3.8410391988497657e-06. 460/512 differ. |
| jacobi-small | First sweep, `B[1][1]`, final multiply by the binary64 literal 0.2. C gets `0x1.4p-4` and B holds `0x1.40000000000005p-4`; that store agrees. First unequal store is `B[1][9]` in the third half-sweep. The addition of the right neighbor first separates the partial sums in that expression. The stored results are `0x1.a3d70a3d70a3dp-3` / `0x1.a3d70a3d70a3ep-3`. | First final `A[65]` is 0.094343094956249138 / 0.094343094956249124. 1710/4096 differ. |
| jacobi-large | First sweep, same multiply at `B[1][1]`, C `0x1.4p-7`, B `0x1.40000000000005p-7`, same store. First unequal store is `A[383][1]` in the second half-sweep. Its additions agree exactly. Multiplication by 0.2 and the store produce `0x1.32f3333333333p+1` / `0x1.32f3333333334p+1`. | First final `A[514]` is 0.013565017842871330 / 0.013565017842871329. 202204/262144 differ. |
| spectral-norm-small | First `eval_A_times_u`, row 0, column 3. The denominators start 1, 2, 4, 7. The first inexact division is `1/7`, C `0x1.2492492492492p-3`, B `0x1.2492492492492492p-3`. The first unequal row store is row 17, `0x1.894d6cfa2c7fap-4` / `0x1.894d6cfa2c7fbp-4`. | First final `u[6]` is 1768.4060394436415 / 1768.4060394436417. 31/200 differ across u and v. |
| spectral-norm-large | Same first quotient. The first unequal row store is row 4, `0x1.afaa0947c65b8p-2` / `0x1.afaa0947c65b7p-2`. | First final `u[0]` is 30387.757502884506 / 30387.757502884509. 1870/2000 differ across u and v. |

**Ludcmp.** The generated lower triangular factor has unit diagonal and entries `1-j/n` below the diagonal. Both sizes are powers of two. Gram matrix construction and elimination sums have denominator dividing `n²` and magnitude at most `n`. The pivots are one. These operations recover the factor and its transpose exactly at both precisions. The first inexact path difference occurs in the forward solve. C rounds the products with `vmulpd` then subtracts each lane in order on x87. Complete groups of eight and remainders of four or more use the packed multiply. B keeps the product in x87. The exact first products are representable in B. C differs from them by -0.34375 and -0.078125 binary64 ulps respectively.

**Jacobi.** The initial grids are exactly representable. The stencil adds center, left, right, down and up in that order and multiplies by the same binary64 constant in both arms. C uses packed binary64 adds and multiply. B keeps four adds and the multiply in x87 until the store. Against exact rational evaluation on the common inputs of the first unequal store, the small C/B signed errors are -1.21 / -0.21 ulps. The large errors are -0.499756 / +0.500244 ulps, rounded here. The bound of half an ulp for one correctly rounded operation does not apply to the whole stencil.

**Spectral-norm.** C's packed division expansion delivers the source-width quotient. B's `fdivr` carries the quotient through multiplication into the ordered x87 sum. Its first input multiplier is exactly one. Relative to the exact fraction 1/7, the quotient errors are -2/7 of a binary64 ulp for C and -1/14336 of a binary64 ulp for B. The host replay includes all 40 matrix-vector products.

All six are ADR-0003 points 2 and 6, source-precision SIMD versus scalar x87 excess precision. Across these six cases and atax-large, all 546,224 reconstructed binary64 elements match their respective frozen C or B array bit for bit. The comparison covers 14 archived payloads, including both final spectral-norm vectors.

## CG on the card

The first arithmetic difference in the initial conjugate-gradient solve occurs when C rounds `alpha = rho0 / d` to binary64 for the vector broadcast. Both builds first compute the same x87 quotient at `cg.f90:583`. In C, `fstl` supplies the rounded operand to `vbroadcastsd`. B retains the extended quotient for the multiply. At lines 591–592, both builds store the same z, but the residual update `r(j) = r(j) - alpha*q(j)` produces the first unequal array element. C uses a contracted binary64 update. B multiplies and subtracts in x87 precision before storing to binary64.

| CG size | Common x87 alpha / C broadcast | First unequal r store (Fortran index), with old r = 1 |
| --- | --- | --- |
| large | `-0xb.a2d931b39b9b564p-6` / `-0x1.745b263673737p-3` | `r(2)`, q = `-0x1.a585a6e429e7ap+3`, C = `-0x1.651c4bf15f0fbp+0`, B = `-0x1.651c4bf15f0fap+0` |
| small | `-0x9.570c18ee7ff0497p-5` / `-0x1.2ae1831dcffe1p-2` | `r(1)`, q = `-0x1.16924a018b7c4p+1`, C = `0x1.7588a133b6ffbp-2`, B = `0x1.7588a133b6ffcp-2` |

The probes copied alpha immediately after division and stopped before beta. Row pointers, column indices and all 1,853,104 large or 78,148 small matrix entries agreed in each pair. So did p, the first matrix-vector product q and the stored z vector. In this step p is one and d sums q in row order. The timed solve starts with the same x and matrix as the warm-up.

With the observed q and extended alpha, exact rational evaluation of `1-alpha*q` gives signed C/B errors of -0.936471 / +0.063529 binary64 ulps for large and -0.970943 / +0.029057 for small. Substituting the rounded alpha in the x87 update already gives the C store at both witnesses. A separate binary64 multiply and subtract gives the adjacent B store at both. The first precision change is the alpha broadcast (ADR-0003 point 6), and the contraction at the residual update follows point 3. The host scalar runs passed NPB verification and reproduced the frozen B iteration-1 printed residual at each size. [Native CG checkpoints, lines 95–98, 294–300, 496–499 and 695–701](../../.work/_shared/S16-88/card/checkpoints.txt)

## MG on the card

At both sizes the first unequal grid store occurs in `resid` on level 2, during ascent of the warm-up V-cycle. The fine grid starts with zero u and signed units in v. Restriction, coarsest smoothing and interpolation use dyadic coefficients on these inputs. The native comparison found equal coarsest smoothing outputs, equal inputs to the level-2 residual and equal stencil coefficients. It checked the interior stores in Fortran loop order, before considering the copied halo values.

At the first unequal cell, the first differing partial result is `v - a(0)*u` in `mg.f90:619–628`. The masked vector path uses four active lanes and fuses each of the three multiply-subtract terms in source order. B computes separate x87 products and subtractions. The coefficients for -8/3, 1/6 and 1/12 are the same stored binary64 numbers in both arms. The checkpoint captured the cell and all 26 neighbors. Replaying those operands with exact rational arithmetic and rounding each operation at the emitted precision gives both observed stores.

| MG size | First unequal cell (Fortran subscripts) | Inputs v and central u | C / B stored residual | C / B error in binary64 ulps against the exact stencil |
| --- | --- | --- | --- | --- |
| small | (2,3,2) | `-0x1.acp-5`, `0x1.88p-7` | `-0x1.d000000000001p-6` / `-0x1.d000000000000p-6` | -0.6171875 / +0.3828125 |
| large | (3,4,3) | `-0x1.3fap-11`, `0x1.2c18p-12` | `-0x1.1f00000000001p-12` / `-0x1.1f00000000000p-12` | -0.656005859375 / +0.343994140625 |

Both cases fall under ADR-0003 points 3 and 6. The first unequal partial comes from binary64 contraction versus separate extended-precision arithmetic. Both frozen sizes passed MG verification in S16-65. [Native MG inputs and stores, lines 1097–1109 and 1510–1522](../../.work/_shared/S16-88/card/checkpoints.txt)

## Evidence and disposition

All reference errors above apply to the indicated operation or stencil on the observed inputs. The compiler preserved reduction order and the frozen contraction setting permits each identified FMA. These findings resolve the eleven numerical classifications. ADR-0020 decision 8 governs any future scoring exception and requires an independent bound, program verification and an owner decision on the default. The original exclusions and the separate large-Jacobi timing quarantine still apply. This change documents existing compiler behavior. x86 identity was not run.

- [S16-65 native replay results](autopar-ablation.md)
- [ADR-0003 floating-point defaults](../adr/0003-fp-defaults-and-division.md)
- The S16-88 logs are in `.work/_shared/S16-88/run-state/logs/`. Frozen assembly and option queries used `s16_88_frozen_assembly-20261129-160654.log` and `s16_88_frozen_fp_options-20261129-161645.log`.
- The Jacobi replay is in `s16_88_host_intermediates-20261129-160944.log`. For atax, ludcmp and spectral-norm use `s16_88_host_rounding_paths-20261129-161035.log`. The preliminary atax host path used a library FMA that did not reproduce the native results. The final path uses hardware FMA. The final ludcmp/spectral paths include the packed masked remainders.
- Host NPB matrix and stencil probes are in `s16_88_host_npb-20261129-161410.log`. Exact rational witness evaluations are in `s16_88_exact_witnesses-20261129-161614.log`. All eight KNC checkpoint binaries built and passed instruction lint under `s16_88_npb_checkpoints-20261129-161248.log`.
- The full native array comparison is in `s16_88_native_archive-20261129-202550.log`. The CG/MG checkpoint job exited 0. Its inputs, observed results and exit status are in the [card capture](../../.work/_shared/S16-88/card/checkpoints.txt).
