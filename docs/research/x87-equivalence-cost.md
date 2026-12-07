# What historical x87 self-equivalence costs

S16-70 compares historical output with source-precision arithmetic under [ADR-0003](../adr/0003-fp-defaults-and-division.md).
[ADR-0020 decision 8](../adr/0020-automatic-whole-card-acceleration.md#decision) requires an independent numerical
reference, program verification, and owner authorization for any default change. The decision threshold for this experiment
is 5% of baseline panel seconds. The final S16-64 census listed zero seconds under “x87 rounding requirement”, so that
label adds no cases. These eight cases include the subsequent Hotspot3D and paired-product requests.

| Case | Exact order and comparison | Native speed ratio, errors against wide reference, verification |
| --- | --- | --- |
| S15-117 shared Gram setup (cholesky and ludcmp, N=512) | Original column walk, exact tiled transpose, then binary64 lanes on the same tile | **2.52×** for setup including transpose (2.349 → 0.931 s). Both forms within 4 ULP and 7.35e-16 relative on the fractional Gram. Packed solve within 97,858 ULP and 1.29e-11 relative, with maximum backward error 2.09e-17. |
| S15-125 rowsub (ludcmp, N=512) | Ordered x87 dot suffix against eight independent binary64 accumulators | **7.03×** in rowsub (1.918 → 0.273 s), **1.73×** for the solve. The final solution is within 88,990 ULP and 1.40e-11 relative, with maximum backward error 1.17e-16. |
| S15-125 fwd (ludcmp, N=512) | Ordered x87 triangular row against a binary64 strip updated by finished pivots | **9.07×** in fwd (1.999 → 0.221 s), **1.84×** for the solve. The final solution is within 43,433 ULP and 6.90e-12 relative, with maximum backward error 6.32e-17. The ratio includes the traversal change. |
| S15-96 NPB-CG A | Same 60-worker outlined row multiply, with a 64-bit instead of 80-bit value carried across its fork | **1.00×** (4.314 → 4.322 s whole, 0.87 s solve in all six launches). Both pass class A verification and print identical final zeta and error. Each is within 35,437 ULP and 4.18e-12 relative of the independent warmup replay. Their two native warmup vectors are byte-identical. |
| S15-96 HPCG SpMV (32 cubed check) | Same 60-worker sparse row multiply, with binary64 significand rounding for normal finite intermediates | **1.16×** per SpMV call in the median of three launches, with overlapping sample ranges. Both pass application verification. The exact sample matches all 32,768 rounded wide-reference values. The 53-bit sample differs from the reference on 19,111 rows, by at most 9 ULP and 1.57e-15 relative. |
| S16-59 paired AB and ABᵀ, binary32 | Archived 783.2301 → 103.9013 ns/call, 5 alternating samples | **7.54×.** Exact x87 0 ULP, 5.26e-8 relative. Packed 4 ULP, 4.25e-7 relative. All integer checks pass and all 32 fractional outputs match the separate multiply/add replay. |
| S16-59 paired AB and ABᵀ, binary64 | Archived 782.6123 → 128.9560 ns/call, 5 alternating samples | **6.07×.** Exact x87 0 ULP, 9.85e-17 relative. Packed 11 ULP, 2.21e-15 relative. All integer checks pass and all 32 fractional outputs match the separate multiply/add replay. |
| Rodinia Hotspot3D (both frozen inputs) | Archived GNU C `-O2` exact reference, `-O3` fast and standard, spill-width intervention, packed binary32 interior with scalar boundaries | **1.47× / 3.90×** stencil and **1.02× / 1.15×** whole (2/100 iterations, packed vs. exact). Packed errors against wide: 4 / 81 ULP, 3.57e-7 / 7.40e-6 relative. Both full outputs pass the 1e-5 relative gate. |

The pair data are from GCC `cdb87799763` on/off and the fractional frozen `7fabe5e308c` capture. Both off outputs match
frozen byte for byte. The host computes each dot with exact rational arithmetic on the stored inputs and compares against
the reference rounded once for ULP and unrounded for relative error. The packed-width replay rounds separately after every
multiply and every add in source order. It matches every candidate lane at both widths, including ABᵀ. This isolates source
rounding from reassociation or contraction on the exercised inputs.
Evidence is in `.work/_shared/S16-59/card-rebased.txt`, `card-candidate.txt`, and the S16-70 `S16_70_pairs` log.

## Model

The common measurements are on the project 7120P, one pinned worker for dense and paired products and 60 workers for the
sparse and stencil comparisons. The dense and sparse builds use frozen `7fabe5e308c`. Hotspot3D uses the panel compiler
prefix and archived one-worker binary. The cycle estimates below use the 1.238 GHz production reference in
`knc-machine.yaml`. The x87 dependency values from S6-03 are reported TSC ticks at 1.232 GHz, so cycles and ticks
are used separately (within about 0.5% at the published clocks). Pairing follows R01 pp. 19, 23–24 and R02 pp. 32–34, 56,
architectural evidence without a qualified production stepping. R17 slides 10–14 give the architectural latency context.
The empirical x87 and vector timings are reported production-card observations from S6-03.

| Region and accounting unit | Conditional terms | Prediction and what could reject it |
| --- | --- | --- |
| Gram, 134,217,728 updates | Tiled x87 inner body `.L51`: 7 instructions including 4 x87, at least 4 bundles with ideal pairing, 8 cycles per update (0.87 s). Packed `.L41`: 8 vector arithmetic operations across 32 updates, one per cycle at the core, at least 2 cycles per bundle per context. Ideal issue including packing and prefetch is about 1 cycle/update (0.11 s). | Tiled x87 about 1–4 s, packed 0.2–1 s. Preserve a binary64 store after each update in both arms. S15-117 measured 3.828 s setup with exact tiling at contraction off. Time the transpose in both witnesses, and compare the matched layout to exclude a pure locality saving. |
| Rowsub, 22,369,536 multiply-subtract steps | x87 recurrence about 3.02 ticks per subtract. Packed recurrence 4 cycles per group of 8 rowsub outputs, plus operand loading and issue. Scalar heads remain. | Prefer the candidate only if the observed regional saving persists with the same prepared matrix. Timing below uses the complete rowsub phase, not a dot estimated from one vector. |
| Fwd, 22,238,720 multiply-subtract steps and 130,816 divides | Same recurrence floor for the subtracts, but each finished pivot is needed by the next output. Divide latency alone accounts for roughly 0.0042 s at 39.25 ticks per output. The candidate loads and writes the strip on each step, even when the original can carry a dot in registers. | A large regional gain is plausible from contiguous strip traffic and packed updates. The observed ratio includes the locality change from putting steps outside columns, which is also available in an exact extended strip. The result is an upper bound on attributable precision headroom for this witness. |
| CG A, one whole benchmark invocation | 400 warmup/timed CG steps, one changed store/reload pair per step, same team and same ordered rows. Even 50 ticks per changed pair is only 16 μs. | A repeatable whole-program delta much above noise needs a cause beyond the changed store/reload width. The legal exact team already exists. |
| HPCG, one 27-nonzero interior row | Both arms retain the same 27 x87 adds, 27 multiplies and indirect accesses. The add-chain floor is about 82 ticks before memory/issue, unchanged by rounding. The binary64 arm also saves, sets and restores the x87 control word in each worker. | No gain expected from precision alone in this witness. S12-31 validates the twin on the original 104-cubed serial row to 3.7% median error, but does not model this 60-worker launch or shared memory. |
| Paired 4×4, one call | 128 multiply/add updates over 32 outputs. S16-59 knc-twin status `ok`, frozen binary32 trace bound 909 cycles, packed 75, both limited by per-context issue spacing. | Twin predictions 1,343 and 134 core cycles, `unvalidated_scenario_estimate`, one context on the measured 7120 profile. The conversion reports complete parser, ISA, functional and timing coverage for the frozen function. This is a register/issue estimate plus modeled memory, with no panel time weight. |
| Hotspot3D, 2,097,152 cells per step | x87 has 9 multiplies and 8 adds per point before address, boundary and memory costs. Packed has 8 multiplies and 8 adds per 16 interior points, plus coefficient setup, neighbor copies and 32 x87 boundary cells in a 512-cell row. Two neighbor loads still need unaligned handling. | Expect a regional gain only if the added transfers and setup stay below the saved x87 issue. The stencil distributes 8 z planes, so a 60-worker job is not 60 independent workers doing stencil arithmetic. Input parsing, the serial verifier and printing cap the whole-program effect. |

The issue and dependency terms above use a shared maximum for work on one core. They exclude unknown cache
contention and system effects. The Gram and row arithmetic predictions assume partially overlapped address work and
loads. The planned 15% comparison tolerance keeps dispatch, cache and I/O effects visible.
New knc-twin CLI runs and its assembly adapter generate content hashes even in scratch, so this experiment reuses
the archived runs. The new witness bounds are analytical and do not carry a simulator accuracy claim. The packed
pair's 75-cycle bound accounts for about 58% of the native binary32 call (129 cycles at reference clock), and its
134-cycle prediction for about 104%. The frozen bound and prediction account for about 94% and 139%, respectively.
No separate binary64 twin result was recorded.

The Gram issue terms account for 37% of the exact and 12% of the packed setup medians. The modeled x87
subtract-chain term alone is about 0.055 s for each LU phase, about 3% of either measured baseline. Contiguous
access, load and execution overlap account for more of the opportunity than this dependency term. The exact
retile already cut the original Gram time from 4.496 to 2.339 s in verification. The remaining matched-layout
Gram speedup is therefore separate from that locality gain. For HPCG the measured SpMV range was 0.866–1.108 ms
per call with x87 and 0.741–0.916 ms at 53 bits. The overlapping ranges, different counts (136 vs. 134), and
unchanged hot arithmetic are insufficient to attribute the whole-program median change to precision.
For Hotspot3D the two-step stencil gains 0.042 s out of a 28.800 s exact launch. The 100-step stencil gains
2.172 s out of 53.452 s. This leaves much less program time exposed than the regional factors suggest.

## Measurement and verification

- The original and tiled dense arms matched all Gram, factor and solution bytes before timing. The exact
  dyadic PolyBench input also matched the wide Gram at every element. The timed fractional variant uses divisor 513.
  The host long-double Gram and elimination form the reference. Every native solve checks componentwise scaled
  residual against its own prepared matrix at 1e-12, and all passed. The common exact fractional solve was
  within 97,858 ULP and 1.29e-11 relative. The large ULP count reflects small solution components. Every fractional
  solve's maximum absolute error was at most 1.10e-14. The packed fwd arm keeps scalar x87 divides and has
  source-rounded products and updates in its aligned interior. Contraction was disabled.
- NPB-CG uses an isolated store/load width intervention around `conj_grad._loopfn.1` rather than changing the Fortran
  declaration. Declaring the carry volatile prevented the tested compiler from selecting the same outer row loop.
  The matched arm changes only `fstpt/fldt` to `fstpl/fldl` at the live-across-fork stack slot. Program verification
  uses CG's class A check. Serial and the exact team printed identical semantic output. The narrowed arm's first
  printed difference is the iteration-2 residual and both arms finish with zeta 17.1302350540299 (iteration table).
  The host independently replays the warmup with a binary128 accumulator for the row multiply. The direct
  rerun compared separate files and found all 14,000 warmup step-2 values identical between native arms.
  Each differed from the independent host warmup at 13,877 values, with maximum absolute difference 1.21e-13.
  Those counts compare separately computed warmups, so they do not measure the effect of narrowing the carry.
  The first job stopped after both diagnostic binaries wrote the same filename. The renamed files resolve that
  ambiguity while the printed residual differences still establish loss of historical equivalence later in the run.
  With equal teams and work the verified arms can be timed as two precision policies. The exact wall range was
  4.301–4.326 s and the narrowed range 4.297–4.325 s. The change has no resolved timing benefit.
- HPCG uses its replaceable `ComputeSPMV` entry and leaves `ComputeSPMV_ref` intact. Its exact team must match every
  diagnostic output byte from that reference before timing, and both versions passed the application's validity check.
  The 53-bit precision control witness keeps the x87 exponent range, so its interpretation is limited to the normal
  finite values of this diagnostic. The first captured multiply occurs during `TestCG`, which temporarily scales
  the diagonal. The first host reference used the ordinary diagonal. Its wide-error values are invalid for that
  sample. The corrected long-double reference uses the active diagonal. The diagnostic-only rerun matches the
  native exact result at all 32,768 rows and measures maximum absolute error 4.77e-7 for the narrowed form.
- Hotspot3D checks all 2,097,152 indexed temperatures against a host long-double stencil, with the published buffer
  parity preserved. At 2 and 100 requested iterations the original program writes the buffers after steps 1 and 99.
  The narrow-spill diagnostic keeps the compiled `-O3` order and all other instructions. Its scratch slot holds
  binary64, sufficient for the finite product of two binary32 values in this input. The diagnostic compares it to
  both the original `-O3` and the archived `-O2` output. The initial job was rejected before execution by the
  64 MiB upload cap. The payload was restaged with lossless compression verified against the original four files.

Native captures are in `.work/_shared/S16-70/card/out/{dense,cg-matched,hpcg,hpcg-reference,hot}.txt`.
Timing medians and ranges are in `S16_70_native_results-20261129-154427.log` under the ticket's run-state logs.

## Hotspot3D

GCC's `-fexcess-precision=fast` is selected by the original GNU C options. The upstream GCC 16.2 manual
(`gcc/doc/invoke.texi`, *Code Generation Options*, `-fexcess-precision`) leaves the source-format rounding points
unspecified in this mode. The observed narrowing of the compiler temporary is legal and the tested `-O3` fast
code follows that policy. With `standard`, the corresponding spill and reload use extended precision and
semantic casts and assignments narrow to their specified types. The standard output is byte-different from the
historical fast output. Its program verifier reports zero RMS error on both inputs, and its maximum errors
against the independent wide stencil are 0 / 5 ULP and 4.76e-8 / 4.45e-7 relative.

The exact rebuilt `-O2` and archived outputs agree on all 2,097,152 cells at each size. The `-O3` fast
arm changes 6 cells after the first update (max 1 ULP, 9.32e-8 relative to `-O2`) and 205 after the
99th (max 2 ULP, 1.83e-7 relative). The absolute maxima are 3.05e-5 and 6.10e-5. The first changed
indices are 368,647 and 7, respectively, in file order. Widening only the west-product spill and reload
restores every cell to the historical output, establishing the cause on both inputs. The fast x87 arms are
within 1 / 67 ULP and 1.07e-7 / 6.11e-6 relative of the independent wide stencil.

| Requested steps | `-O2` stencil / wall (s) | `-O3 fast` stencil / wall (s) | `-O3 standard` stencil / wall (s) | Packed stencil / wall (s) |
| --- | ---: | ---: | ---: | ---: |
| 2 | 0.130 / 28.800 | 0.115 / 27.952 | 0.116 / 28.687 | 0.089 / 28.367 |
| 100 | 2.920 / 53.452 | 2.430 / 48.069 | 2.370 / 48.443 | 0.748 / 46.548 |

These are medians of three 60-worker launches per arm. Selecting `standard` at `-O3` costs 0.735 s
(2.63%) and 0.374 s (0.78%) in whole-program medians. The standard stencil medians move by +0.001 s
and −0.060 s. The stencil sample ranges overlap for both inputs. The large packed arm gains 6.904 s
of wall time and 2.172 s inside the stencil. The rest of the wall difference cannot be attributed to
source-precision stencil arithmetic.

## Panel-weighted decision

**NO-GO. Matched stencil headroom is 2.232 s out of 2,234.153 s of exact panel baseline wall time, or 0.10%.**
The S15-90 head table has 84 timed exact rows and four without an exact time. For each of the two matched
Hotspot3D rows, multiply its exact panel wall time by the measured fraction of whole-program time saved in the
stencil, `(stencil_exact − stencil_packed) / wall_exact`. At 60 workers the contributions are 0.041 s and
2.191 s. CG's exact team already gets the gain with no resolved benefit from narrowing. HPCG's 32-cubed probe
has no matched panel row at that size and placement. The standalone matrix pairs have no measured panel weight.

As a sensitivity check, credit the entire observed Hotspot3D wall improvement and every second of both sizes
of cholesky and ludcmp, including phases outside these dense witnesses. That totals 15.690 s (0.70%) before
any hypothetical HPCG transfer. This scenario would still need another 96.018 s from HPCG to reach 5%,
about 46% of its entire 210.595 s serial SpMV exposure in S16-64. The noisy 32-cubed probe does not support
that transfer. The dense ratios show local possibilities, including traversal gains, with no matched weights
for their phases in the winning panel arms.

Under `-fexcess-precision=fast` in GNU C modes and Fortran, SLP and independent-output forms may use source
precision in principle where they preserve evaluation order, selected contraction and other observable
semantics. The paired-product replay confirms that class of rounding without reassociation for these inputs.
ADR-0020 decision 8 still requires opt-in for a result-changing transformation until the owner authorizes a
default. Keep that opt-in. Under ISO C with standard x87 excess precision, arithmetic that remains extended
in GIMPLE cannot be replaced with source-precision IMCI arithmetic. The current per-language GCC defaults
stay in place. The measured panel headroom is below the 5% threshold, so the scalar FP, FP-region SLP and
independent-output FP work gets no further capacity from this experiment.
