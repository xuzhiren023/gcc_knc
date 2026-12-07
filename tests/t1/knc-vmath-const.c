// S15-18 / ADR-0014 Amendment 2 point 7: the by-value libknc_vmath entry points are const, nothrow
// and leaf, so a call with loop-invariant arguments in hand-written vector code leaves the loop.
// options: -O2 -march=knc -fno-math-errno -Icontrib/knc-vecmath/libknc_vmath
// scan-asm-func hoist_expf: \bcall\s+__knc_vmath_expf_16\b
// scan-asm-loop-not hoist_expf: \bcall\b
// scan-asm-func hoist_pow: \bcall\s+__knc_vmath_pow_8\b
// scan-asm-loop-not hoist_pow: \bcall\b
// scan-asm-func hoist_sinf_m: \bcall\s+__knc_vmath_sinf_16_m\b
// scan-asm-loop-not hoist_sinf_m: \bcall\b
#include "knc_vmath.h"

typedef __knc_vmath_v16sf v16;
typedef __knc_vmath_v8df v8;

void
hoist_expf (v16 *restrict out, const v16 *restrict in, v16 k, int n)
{
  for (int i = 0; i < n; i++)
    out[i] = in[i] * __knc_vmath_expf_16 (k);
}

void
hoist_pow (v8 *restrict out, const v8 *restrict in, v8 x, v8 y, int n)
{
  for (int i = 0; i < n; i++)
    out[i] = in[i] * __knc_vmath_pow_8 (x, y);
}

void
hoist_sinf_m (v16 *restrict out, const v16 *restrict in, v16 k, unsigned mask, int n)
{
  for (int i = 0; i < n; i++)
    out[i] = in[i] * __knc_vmath_sinf_16_m (k, mask);
}
