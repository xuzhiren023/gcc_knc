/* S15-69: on KNC, loop distribution must not turn fannkuch-redux's
   per-permutation copy and rotate loops (S15-63) into calls to the k1om
   glibc memcpy and memmove.  Both run a handful of elements per call;
   glibc costs 42-126 ticks per call below 16 B (S15-08 memprobe), and the
   rotate is an overlapping move the vectorizer handles like a copy.  A
   large known-size copy stays the vector loop S15-66 chose.  */
// options: -O2 -march=knc
// options: -O3 -march=knc
// scan-asm-func copy_perm: \A(?![\s\S]*\bmem(cpy|move)\b)
// scan-asm-func rotate_perm: \A(?![\s\S]*\bmem(cpy|move)\b)
// scan-asm-func copy_large: \A(?![\s\S]*\bmemcpy\b)[\s\S]*%zmm\d+, \S*dst\b

/* perm[i] = perm1[i]: two distinct arrays, runtime length.  */
void
copy_perm (int *restrict perm, const int *restrict perm1, int n)
{
  for (int i = 0; i < n; i++)
    perm[i] = perm1[i];
}

/* Rotate perm1[0..r] left by one: an overlapping forward move.  */
void
rotate_perm (int *perm1, int r)
{
  int perm0 = perm1[0];
  int i = 0;
  while (i < r)
    {
      int j = i + 1;
      perm1[i] = perm1[j];
      i = j;
    }
  perm1[r] = perm0;
}

#define N (1 << 20)

int src[N], dst[N];

void
copy_large (void)
{
  for (int i = 0; i < N; i++)
    dst[i] = src[i];
}
