# S15-120: vector math census

**Point.** The vector math set reaches the programs only when a loop is otherwise vectorizable and `-fno-math-errno` is on.
Across 194 programs the scalar libm calls that remain in loops are, in order of count: `sincos`/`sincosf` (never bound),
`log`/`exp` (loops refused for non-math reasons, and, without `-fno-math-errno`, for errno), `sin`/`cos`/`sinf`/`cosf` and
`atan2f`/`acosf` in loops that are not vectorized for other reasons (control flow, SLP, masked-epilogue rejection), and
`atan` (double, unbound). Run-time cost is small: only NPB-EP (37% of samples outside the executable, scalar `log` in its loop)
and `bullet` (4.9% outside, seven scalar float functions) have a visible share.

## Ranked table (function, programs, refusal reason, run-time share)

Programs are counted at `-O2 -march=knc`; share is the S15-83 "outside the executable" share (upper bound on scalar libm: libraries
cannot be named, section 3). Programs without a profile show "-".

| rank | function | programs (loop call sites) | why it stays scalar | run-time share |
|---|---|---|---|---|
| 1 | `log` | 13 (NPB-EP, bots.alignment, Adobe-C++ x4 ...) | loop refused for another reason (control flow, SLP, masked epilogue); at `-O2` also errno (`log` 4 loops) | NPB-EP up to 37% |
| 2 | `exp` | 12 | same; errno at `-O2` (5 loops) | tramp3d-v4 up to 5.5% |
| 3 | `sincos`, `sincosf` | 6 + bullet | no entry point: an explicit `sincos` call is not bound (only a `sin`/`cos` pair on one argument is) | bullet up to 4.9% |
| 4 | `cos`, `sin`, `cosf`, `sinf`, `tan` | 8 | bound, but loop not vectorized (non-math refusal) | bullet, up to 4.9% |
| 5 | `atan2f`, `acosf`, `asin`, `atan2`, `acos`, `hypot`, `pow`, `expf` | 9 | bound, loop not vectorized (non-math refusal) or fallback epilogue | bullet; NPB-CG `pow` 0.1% |
| 6 | `atan` (double) | 1 (whetstone) | no entry point (accepted gap, S10-07) | - |
| 7 | `fmod`, `fmodf` | 2 (bullet, almabench) | outside the set (libmvec has no fmod) | bullet up to 4.9% |
| 8 | `cexp` | 1 (fftbench) | complex, outside the set | - |
| 9 | `sqrt`, `sqrtf` | 16 | with `-fmath-errno` the inline `sqrt` keeps a call for the errno path; gone with `-fno-math-errno` (0 loop calls) | - |
| - | `acosh`, `asinh`, `atanh`, `lgamma`, `tgamma`, Bessel, `remainder`, `long double` | none in the 194 programs | no entry point or outside the set; confirmed unbound by a probe, no program uses them | - |

## Findings, each checked

- Unbound (probe, `-O2 -march=knc -fno-math-errno`): double `atan` (4 scalar calls in a loop, float `atanf` is bound), `acosh`, `asinh`,
  `atanh`, and an explicit `sincos(x, &s, &c)` all stay scalar calls. In the programs: `sincos` in 6, `atan` in whetstone. Others do not occur.
- errno rule as measured (probe, double and float alike): with `-fmath-errno` only `sin cos tan tanh erf cbrt` bind; `exp log pow log2 log10
  log1p expm1 exp2 exp10 acos asin atan2 cosh sinh erfc hypot` need `-fno-math-errno`. The programs agree: `__knc_vmath_*` call sites
  rise from 6 in 2 programs at `-O2` to 39 in 13 programs with `-fno-math-errno` and 42 in 13 with `-mphinix`. The flags page row now says this.
- At `-O2` no loop was refused for rounding (`-frounding-math` not used).
- The scalar call sites in loops after `-fno-math-errno` (147 in 27 programs, mostly `sincos`) sit in loops refused for other reasons;
  `-fno-math-errno` removes the math refusal but not the loop's other refusals. The most common other reasons at `-O2`: "KNC rejected
  masked epilogue candidate: non-contiguous or backward mask" (21 loops), unsupported control flow (7), unsupported SLP instances (7).
- Programs use no `long double` math and one complex function (`cexp`). No program failed to build.

## Recommended next fixes

1. Bind explicit `sincos`/`sincosf` calls to the sin/cos pair (or a `__knc_vmath_sincos_*`): the largest bound-able remainder (6 programs, bullet).
2. Make `-mphinix` the only advice for math code in the docs: most of the gain is `-fno-math-errno`; consider whether `exp`/`log` calls should
   bind under `-fmath-errno` with a scalar errno fallback (the libmvec-on-x86 behaviour needs `-fno-math-errno` too, so this is optional).
3. Look at why `log`/`exp` loops of the Adobe-C++ and bots programs are refused for control flow and the masked epilogue: that, not the math set,
   now keeps NPB-EP-like loops scalar (a ticket on the loops, not on the library).
4. Add double `atan`, `acosh`, `asinh`, `atanh` only if a program needs them: none of the 194 does.
5. Card profile: none needed; NPB-EP is profiled. Splitting its 37% between `log` and libc would need a map in the profiler (`profile-sigprof.c`).

## Method and data

194 programs (19 M5 units, S15-63 whole programs, S15-57 breadth programs, held-out excluded), each built with
`-O2 -march=knc`, `... -fno-math-errno` and `-mphinix -march=knc -mknc-card=7120`, plus `-fopt-info-vec-missed`, compiler slot 1;
the unstripped binaries were scanned with objdump (`tools/s15_120.py` parsers, test `tests/tools/test_s15_120.py`). Run time: S15-83 SIGPROF
captures. The loop-refusal table, the per-callee call table, the profile table and the driver are in `.work/_shared/S15-120/`
(`tables.md`, `census.py`; not in git).
