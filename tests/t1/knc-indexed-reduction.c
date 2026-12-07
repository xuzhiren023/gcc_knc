// options: -O2 -march=knc -fopenmp
// options: -mphinix -fopenmp
// scan-asm-func sum_signed: \bvgatherdps\s+[^\n]*,\s*(%zmm\d+)\{%k[1-7]\}[\s\S]*?\bvcvtfxpntps2dq\s+\$3,\s*\1,\s*(%zmm\d+)\b[\s\S]*?\bvpaddd\s+[^\n]*\2\b
// scan-asm-func sum_bounded: \bvgatherdps\s+[^\n]*,\s*(%zmm\d+)\{%k[1-7]\}[\s\S]*?\bvcvtfxpntps2dq\s+\$3,\s*\1,\s*(%zmm\d+)\b[\s\S]*?\bvpaddd\s+[^\n]*\2\b
// scan-asm-func omp_signed._omp_fn.0: \bvgatherdps\s+[^\n]*,\s*(%zmm\d+)\{%k[1-7]\}[\s\S]*?\bvcvtfxpntps2dq\s+\$3,\s*\1,\s*(%zmm\d+)\b[\s\S]*?\bvpaddd\s+[^\n]*\2\b
// scan-asm-func omp_bounded._omp_fn.0: \bvgatherdps\s+[^\n]*,\s*(%zmm\d+)\{%k[1-7]\}[\s\S]*?\bvcvtfxpntps2dq\s+\$3,\s*\1,\s*(%zmm\d+)\b[\s\S]*?\bvpaddd\s+[^\n]*\2\b
// scan-asm-func sum_words: \bvpgatherdd\s+[^\n]*,\s*(%zmm\d+)\{%k[1-7]\}[\s\S]*?\bvpaddd\s+[^\n]*\1\b
// scan-asm-func xor_words: \b(?:vpgatherdd|vgatherdps)\s+[^\n]*,\s*(%zmm\d+)\{%k[1-7]\}[\s\S]*?\bvpxord\s+[^\n]*\1\b
// scan-asm-func xor_unbounded: \A(?![\s\S]*\bvp?gather\w*\b)[\s\S]*\b(?:xorl|movl)\s+(?:0)?\([^\n)]*,4\)
// When -mphinix enables adaptive autopar, check the outlined XOR as well.
// scan-asm: \A(?![\s\S]*\b__knc_autopar_choose_v4\b)|^xor_unbounded\._loopfn\.\d+:\n(?:(?!^[ \t]*\.size\b)[\s\S])*?\b(?:xorl|movl)\s+(?:0)?\([^\n)]*,4\)
// scan-asm-not: ^xor_unbounded\._loopfn\.\d+:\n(?:(?!^[ \t]*\.size\b)[\s\S])*?\bvp?gather\w*\b
// scan-asm-func csr_row: \bvgatherdpd\b
// scan-asm-func csr_rows_float: \A(?![\s\S]*\bvgatherdps\b)[\s\S]*\bvprefetch0\s+\([^()\n]*,[^()\n]*,4\)
// scan-asm-func sum_stride20: \bvpaddd\b
// scan-asm-func xor_wide: \bvpgatherdq\b

#define SUM(NAME, TYPE, INDEX, PARALLEL)                                \
  int NAME (const float *x, const TYPE *idx, int n)                     \
  {                                                                    \
    int s = 0;                                                         \
    PARALLEL                                                           \
    for (int i = 0; i < n; ++i)                                        \
      s += (int) x[INDEX];                                             \
    return s;                                                          \
  }

#define TEAM _Pragma ("omp parallel for schedule(static) reduction(+:s)")
SUM (sum_signed, int, idx[i], )
SUM (sum_bounded, unsigned, idx[i] & 0x7fffffffu, )
SUM (omp_signed, int, idx[i], TEAM)
SUM (omp_bounded, unsigned, idx[i] & 0x7fffffffu, TEAM)

unsigned
sum_words (const unsigned *x, const int *idx, int n)
{
  unsigned s = 0;
  for (int i = 0; i < n; ++i)
    s += x[idx[i]];
  return s;
}

unsigned
xor_words (const unsigned *x, const int *idx, int n)
{
  unsigned s = 0;
  for (int i = 0; i < n; ++i)
    s ^= x[idx[i]];
  return s;
}

unsigned
xor_unbounded (const unsigned *x, const unsigned *idx, int n)
{
  unsigned s = 0;
  for (int i = 0; i < n; ++i)
    s ^= x[idx[i]];
  return s;
}

__attribute__ ((optimize ("no-signed-zeros", "no-trapping-math", "associative-math")))
double
csr_row (const double *values, const double *base, const int *idx, int n)
{
  double sum = 0;
  for (int j = 0; j < n; ++j)
    sum += values[j] * base[idx[j]];
  return sum;
}

unsigned long
xor_wide (const unsigned long *base, const int *idx, int n)
{
  unsigned long total = 0;
  for (int j = 0; j < n; ++j)
    total ^= base[idx[j]];
  return total;
}

__attribute__ ((optimize ("prefetch-loop-arrays", "no-signed-zeros",
                          "no-trapping-math", "associative-math")))
void
csr_rows_float (float *out, const float *values, const float *base,
                const int *row, const int *idx, int n)
{
  for (int i = 0; i < n; ++i)
    {
      float sum = 0;
      for (int j = row[i]; j < row[i + 1]; ++j)
        sum += values[j] * base[idx[j]];
      out[i] = sum;
    }
}

__attribute__ ((optimize ("vect-cost-model=unlimited")))
unsigned
sum_stride20 (const unsigned *a)
{
  unsigned sum = 0;
  for (unsigned i = 0; i < 1000; ++i)
    sum += a[i * 20];
  return sum;
}
