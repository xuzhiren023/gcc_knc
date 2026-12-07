// S15-73: KNC unrolls a loop for prefetching only when its expected trip
// count, a compile-time constant or a profile estimate, is known; the pass
// already requires that count to cover four far distances.  Without one the
// loop is not unrolled, so a scalar stream (16 iterations a line) is left
// unprefetched, while a vector stream (a line per iteration) still gets its
// two levels behind the trip-count guard (knc-prefetch-O2.c stream_f32).
// fannkuch-redux walks stack arrays of run-time length 1-10 elements at a
// time; unrolled 16x behind a guard that never passed, the prefetched copies
// raised register pressure for the whole function (S15-69 card probe: scalar
// form 1.17x GCC 5.1.1's time, 0.83x with -fno-prefetch-loop-arrays).
// options: -O2 -fdump-tree-aprefetch-details=stdout
// Copy and flip loops over a stack array of run-time length: no prefetch,
// hence no 16x unrolled copy and no guard.
// scan-asm-loop-not flips_vla: \bvprefetch
// A scalar loop with a long constant trip count is still unrolled 16x and
// prefetched at both levels, 32 and 16 lines ahead, for both of its streams.
// scan-asm-func long_scalar: \bvprefetch1\s+(?:\w+\+)?20[45][0-9]\([^\n]*\n[\s\S]*?\bvprefetch1\s+(?:\w+\+)?20[45][0-9]\(
// scan-asm-func long_scalar: \bvprefetch0\s+(?:\w+\+)?10[1-3][0-9]\([^\n]*\n[\s\S]*?\bvprefetch0\s+(?:\w+\+)?10[1-3][0-9]\(
// A loop of run-time length whose stream steps more than a line (PB-ludcmp's
// column, 4096 bytes) keeps the pass's latency-derived distance: lines give
// 1 iteration, which left each column line a single iteration of warning
// (S15-73 card: ludcmp 1.21x slower than the 8x unrolled base, whose body had
// put 8 column lines in flight).
// scan-output: ;; Function column_sum (?:(?!;; Function)[\s\S])*?\nAhead (?:[2-9]|\d{2,}), unroll factor
// scan-asm-func column_sum: \bvprefetch0\b

double
column_sum (const double *a, const double *b, int n)
{
  double w = 0;
#pragma GCC novector
  for (int k = 0; k < n; k++)
    w -= a[k] * b[k * 512];
  return w;
}

int
flips_vla (const int *src, int n)
{
  int perm[n];
  int flips = 0, k;
#pragma GCC novector
  for (int i = 0; i < n; i++)
    perm[i] = src[i];
  while ((k = perm[0]) != 0)
    {
      int k2 = (k + 1) >> 1;
#pragma GCC novector
      for (int i = 0; i < k2; i++)
	{
	  int t = perm[i];
	  perm[i] = perm[k - i];
	  perm[k - i] = t;
	}
      flips++;
    }
  return flips;
}

/* 32 KiB in all, so the prefetches keep their cached hints (no nontemporal).  */
int out_i[1 << 12], in_i[1 << 12];

void
long_scalar (int a)
{
#pragma GCC novector
  for (int i = 0; i < (1 << 12); i++)
    out_i[i] = a * in_i[i];
}
