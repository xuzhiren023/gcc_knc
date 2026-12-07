/* One FFTW generic-simd128-style radix-2 butterfly on V4SF (two complex
   floats per vector), written from the pattern, not copied: t = w*b
   (complex multiply via duplicate-real, duplicate-imag, flip-and-sign),
   a' = a+t, b' = a-t.  Today's GCC-KNC lowering for vector_size(16).  */
typedef float v4 __attribute__ ((vector_size (16)));
typedef int i4 __attribute__ ((vector_size (16)));
#define REPS 8   /* repeat over the same L1-resident arrays: steady state */
void bfly (v4 *restrict oa, v4 *restrict ob, const v4 *restrict a,
           const v4 *restrict b, const v4 *restrict w, int n)
{
  const v4 sgn = { -1.0f, 1.0f, -1.0f, 1.0f };
  for (int r = 0; r < REPS; r++)
  for (int i = 0; i < n; i++)
    {
      v4 x = a[i], y = b[i], t = w[i];
      v4 tr = __builtin_shuffle (t, (i4) { 0, 0, 2, 2 });
      v4 ti = __builtin_shuffle (t, (i4) { 1, 1, 3, 3 });
      v4 yf = __builtin_shuffle (y, (i4) { 1, 0, 3, 2 }) * sgn;
      v4 p = tr * y + ti * yf;
      oa[i] = x + p;
      ob[i] = x - p;
    }
}
