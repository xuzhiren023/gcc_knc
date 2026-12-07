/* S16-295: a short-row version that is not promoted leaves no run-time check
   and no copy of the nest behind (S16-271 left both in three cases), so
   each function compiles to the original nest alone: no overflow test (jo,
   seto).  The versions here never pay: the inner loop of after_unrolled has
   no vector form (64-bit right shift), and the c loop of unrolled_c has four
   iterations and is unrolled completely after the vectorizer.
   after_unrolled: another loop in the function is vectorized and unrolled
   away first, so that FRE forwards the check into its branch.
   unrolled_c (-O3, and -fno-tree-loop-im: -mphinix keeps the c loop and
   promotes it): the versioned nest is copied and no loop is left to ask;
   -fopt-info says that a check was dropped without a loop (LIM) or that the
   version was dropped (-fno-tree-loop-im, where LIM never runs).
   lim_refuses: the vectorizer keeps the version and LIM drops it.  */
// options: -O2 -march=knc -mphinix -fopt-info-all
// options: -O3 -march=knc -fopt-info-all
// options: -O2 -march=knc -mphinix -fno-tree-loop-im -fopt-info-all
// options: -O3 -march=knc -fno-tree-loop-im -fopt-info-all
// scan-asm-func after_unrolled: \A(?![\s\S]*\b(?:jn?o|setn?o)\b)
// scan-asm-func@2,3,4 unrolled_c: \A(?![\s\S]*\b(?:jn?o|setn?o)\b)
// scan-asm-func lim_refuses: \A(?![\s\S]*\b(?:jn?o|setn?o)\b)
// scan-output@1,2: missed: short row not kept in a register: row access
// scan-output@2: missed: short row checks dropped without a loop: 1
// scan-output@3,4: missed: short row version dropped: loop invariant motion off

__attribute__((noipa)) void
after_unrolled (unsigned long *dest, const unsigned long *rhs, long nr,
		long nk, long n, float *a)
{
  for (int j = 0; j < 20; j++)
    a[j] *= 2.0f;
  for (long r = 0; r < nr; ++r)
    for (long c = 0; c < nk; ++c)
      for (long i = 0; i < n; ++i)
	dest[r * n + i] |= rhs[c * n + i] >> (r & 7);
}

__attribute__((noipa)) void
unrolled_c (float *restrict dest, const float *restrict rhs,
	    const float *restrict lhs, long n)
{
  for (long c = 0; c < 4; ++c)
    for (long i = 0; i < n; ++i)
      dest[i] += rhs[c * n + i] * lhs[c];
}

__attribute__((noipa)) void
neighbour (float *restrict a, const float *restrict b, long n)
{
  for (long i = 0; i < n; ++i)
    a[i] += b[i];
}

/* LIM refuses this nest (its row is stored, not accumulated, so the row has
   no load to keep in a register: "row access") after the vectorizer kept
   the version and FRE forwarded the check into the branch; the check is
   still found and dropped.  */
__attribute__((noipa)) void
lim_refuses (float *dest, const float *lhs, const float *rhs,
	     long nr, long nk, long n, float *a)
{
  for (int j = 0; j < 20; j++)
    a[j] *= 2.0f;
  for (long r = 0; r < nr; ++r)
    for (long c = 0; c < nk; ++c)
      for (long i = 0; i < n; ++i)
	dest[r * n + i] = rhs[c * n + i] * lhs[r * nk + c];
}
