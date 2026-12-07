// S12-38: preserve the main/local-assignment/return shape of
// gcc/testsuite/gcc.dg/vect/vect-pr123221.c.  Compilation must succeed
// without an ICE in SLP reduction analysis.
// As in the upstream test, disable PRE to retain the triggering form.
// options: -O3 -march=knc -fno-tree-pre
// options: -O3 -march=knc -fno-tree-pre --param=knc-small-nest-slp=1
// S16-59: both packed instructions must survive SLP with contraction enabled.
// scan-asm-func slp_barrier: \A(?![\s\S]*\bvfn?m(?:add|sub)\d*ps\b)(?=[\s\S]*\bvmulps\b)(?=[\s\S]*\bvaddps\b)

int a, d;
struct {
  char b;
} c;

int main()
{
  int f;
  for (; d; d++)
    c.b = f = a ? c.b : 0;
  return 0;
}

void
slp_barrier (float *restrict dst, const float *a, const float *b,
             const float *c)
{
#pragma GCC unroll 16
  for (int i = 0; i < 16; ++i)
    dst[i] = __builtin_assoc_barrier (a[i] * b[i]) + c[i];
}
