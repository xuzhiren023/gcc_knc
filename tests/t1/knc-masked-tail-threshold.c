/* S15-72: a loop whose leftover iterations (the whole loop when n is
   below the vector length, otherwise the remainder after the vector
   loop) are fewer than a threshold runs them in the scalar loop; from the
   threshold up they run in the masked vector epilogue.  Card (reproducer,
   2026-11-20): the masked entry costs more than 1 to 4 scalar iterations
   (N=2 962 ns masked against 811 scalar, N=9 -20% scalar) and less than 6
   or 7 (N=15 +5.7% scalar).  So at -O2 -march=knc a loop with an unknown
   count keeps both a scalar loop (x87 for double and float) and the masked
   vector operation.  */
// options: -O2 -march=knc
// scan-asm-func scale_f64: \A(?=[\s\S]*\bfmul)[\s\S]*\bvmulpd\s+%zmm\d+, %zmm\d+, %zmm\d+\{%k\d\}
// scan-asm-func axpy_f32: \A(?=[\s\S]*\bfmul)[\s\S]*\bvfmadd\w*ps\s+[^\n]*\{%k\d\}

void
scale_f64 (double *a, double r, int n)
{
  for (int i = 0; i < n; i++)
    a[i] *= r;
}

void
axpy_f32 (float *restrict y, const float *restrict x, float a, int n)
{
  for (int i = 0; i < n; i++)
    y[i] = y[i] + a * x[i];
}
