# S15-77: what -ffast-math buys (card, serial, one core, ECC off, Turbo off; ended 2026-11-21 00:11 EST)

Arms per program, all in one card job, 3 launches each (HPCG 1): GCC 5.1.1 `-O2` (baseline; SQLite `-O3`, M4's fallback) and `-O3 -ffast-math`; GCC-KNC `-O3 -march=knc` (exact reference) and `-mphinix`, each with and without `-ffast-math`. Every fast arm also carries `-U__FINITE_MATH_ONLY__ -D__FINITE_MATH_ONLY__=0`: the card libm (MPSS glibc 2.21) has no `__powf_finite`, `__exp_finite` and similar, so plain `-ffast-math` does not link bullet or tramp3d-v4 with either compiler. That only turns off glibc's header redirects to those functions; code is still compiled as `-ffinite-math-only`. Programs: 6 S15-63 whole programs and 19 M5 development units (25), no held-out unit. A run passes if it exits 0, its own check passes and every printed number or array value is within 1e-12 absolute or 1e-6 relative of the exact arm. Full table: `.work/_shared/S15-77/collect.txt` (`python tools/s15_77.py collect .work/_shared/S15-77/card/out/*.txt`).

**Fast math fails on 3 of 25 programs, in all three fast arms, so they get no timing:** clox fails upstream test `number/nan_equality.lox` (NaN compares are folded under finite-math), Q2 fails its special-value check and exits 1, and MilkyWay's likelihood moves from -2456.554 to -2454.236 (GCC 5.1.1: -2454.233), a relative error of 9.4e-4. On the other 22 the largest relative error is 2.1e-10 (PB-ludcmp). NPB-CG and NPB-MG report 0.02 relative, but only on values near zero (absolute error 3e-15 or less). NPB-EP's sums change by 1.6e-4 out of 1.7e8 (9.4e-13). Sixteen of the 22 print bit-identical output.

| Over the 22 programs all fast arms pass | median | geomean |
|---|---|---|
| GCC-KNC -O3 / -mphinix vs GCC 5.1.1 -O2, exact | 1.149 / 1.144 | 1.498 / 1.493 |
| same with -ffast-math vs GCC 5.1.1 -O2 | 1.160 / 1.160 | 1.538 / 1.528 |
| -ffast-math over its own exact arm: -O3 / -mphinix | 1.005 / 1.010 | 1.026 / 1.024 |
| GCC 5.1.1 -O3 -ffast-math vs its -O2 (also has the -O3 effect) | 1.020 | 1.065 |

**Who gains (-O3 / -mphinix fast over exact):**
- Math-library-heavy programs gain the most. NPB-EP: 1.358 / 1.358. `-funsafe-math-optimizations` expands `log` inline to x87 `fyl2x`; the binary's one `call log` is gone (GCC 5.1.1 gains 1.306). tramp3d-v4: 1.118 / 1.088. The two `sqrt` calls kept as an errno fallback are gone, inline `fsqrt` goes from 4 to 16, and FMAs drop from 2060 to 1390 because expressions are reassociated.
- Two PolyBench kernels gain: atax 1.180 / 1.180 and heat-3d 1.052 / 1.064. Opt-info lists the same vectorized loops in both arms. The code inside the loops changes (FMAs 20 to 10 and 38 to 16, more instructions), but which change pays was not isolated.
- Everything else is within ±5%, including the integer programs (fannkuch, NPB-IS, zlib, SQLite) and gemm, jacobi-2d, STREAM, HPCG, nbody, spectral-norm, bullet and Q1/Q4.
- The slowdowns (0.88 to 0.95) are inside known noise: cholesky 0.953 / 0.881 and ludcmp 0.949 / 1.023 (S15-28 measured 7-10% between runs of one binary), and Q6 0.950 / 0.931 (a 5 ms process).

**Link to S15-53:** none of the gains comes from a vector divide or square root. EP's gain is a scalar x87 `log`, tramp3d's is scalar x87 `sqrt`, and atax and heat-3d vectorize the same loops either way. So approximate vector divide or square root under `-ffast-math` would not change these numbers. A fast-math default like ICC's `fp-model fast=1` would be worth about 2.5% geomean on these programs, up to 36% on a log-bound kernel, and it fails programs that rely on NaN, on special values, or on the last digits of a long sum.
