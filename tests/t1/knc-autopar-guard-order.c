// S16-232: a fixed-team autopar loop asks the runtime whether a team is active only on a visit whose
// trip count can reach a parallel start. A short visit is serial whatever the answer, and the call
// (through the PLT) was a large part of a tiny hot loop's visit (Kvazaar W6: 25.7M such visits).
// options: -O2 -march=knc -ftree-parallelize-loops=60
// The trip comparison (a three-digit-or-larger constant) precedes the first call to omp_in_parallel.
// scan-asm-func short_rows: \A(?:(?!\bcallq?[ \t]+omp_in_parallel)[\s\S])*?\bcmp[lq][ \t]+\$\d{3,},[^\n]*\n[ \t]*j(?:be?|ae?)[ \t]
// The parallel path keeps the query and the fork.
// scan-asm-func short_rows: \bcallq?[ \t]+omp_in_parallel\b
// scan-asm-func short_rows: \bcallq?[ \t]+GOMP_parallel\b

void
short_rows (float *restrict a, const float *restrict b, int n)
{
  for (int i = 0; i < n; ++i)
    a[i] += b[i];
}
