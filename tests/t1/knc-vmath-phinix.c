// S16-223: -mphinix preserves the C default for expf, as at -O2.
// options: -O2 -march=knc
// options: -mphinix -mknc-card=generic
// scan-asm-func vmath_expf: \bcall\s+expf\b
// scan-asm-not: \b__knc_vmath_expf_16\b
#include <math.h>

void
vmath_expf (float *restrict out, const float *restrict in, int n)
{
  for (int i = 0; i < n; i++)
    out[i] = expf (in[i]);
}
