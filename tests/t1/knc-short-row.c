/* S16-271 (S16-268 D1): an inner loop of at most one vector's iterations whose
   dest row is invariant in the enclosing loop.  Under the run-time checks
   (n <= 16, dest row apart from every rhs and lhs element the c loop reads),
   the c loop holds the row in a register: one FMA, no store, no scatter and
   at most one gather (the rhs row) per c.  The original nest stays for
   overlap and for n above one vector; tests/regress/knc-short-row-card.c runs
   both on the card.  A known trip above one vector is not promoted.  fc_rev
   walks the rhs rows backwards (negative step in the c loop), fc_int indexes
   with int (two address chains for one row) and fc_dbl is the double form
   (V8DF, {1to8} FMA).  -fopt-info reports a row where LIM keeps it in a
   register.  fc_u64's inner loop has no vector form: it reports why it is
   not promoted and keeps no run-time check (no overflow test, no copy of the
   nest).  The product setting (-O2 -mphinix: the cheap cost model) and -O3
   both promote.  knc-short-row.cc and knc-short-row.f90 are the C++ and
   Fortran forms; knc-short-row-off.c turns it off.  */
// options: -O3 -march=knc -fopt-info-vec-loop-optimized-missed
// options: -O2 -march=knc -mphinix -fopt-info-vec-loop-optimized-missed
// scan-asm-func fc_short: (?m)^(\.L\d+):[^\n]*\n(?:(?:(?![^\n]*\b(?:vgather\w+|vscatter\w+|vpackstore\w+|vfmadd\w+)\b|[^\n]*\bv\w+\s+%zmm\d+,\s*[^\n%]*\()[^\n]*\n)*?(?:[^\n]*\bvgatherdps\b[^\n]*\n(?:(?![^\n]*\b(?:vgather\w+|vscatter\w+|vpackstore\w+|vfmadd\w+)\b|[^\n]*\bv\w+\s+%zmm\d+,\s*[^\n%]*\()[^\n]*\n)*?)?[^\n]*\bvfmadd\d+ps\b[^\n]*\n)+(?:(?![^\n]*\b(?:vgather\w+|vscatter\w+|vpackstore\w+|vfmadd\w+)\b|[^\n]*\bv\w+\s+%zmm\d+,\s*[^\n%]*\()[^\n]*\n)*?\s*j\w+\s+\1\s*$
// scan-asm-func fc_short: \b(?:jn?o|setn?o)\b
// scan-asm-func fc_short: (?m)^(\.L\d+):[^\n]*\n(?:(?![^\n]*\bv\w+\s)[^\n]*\n)*?[^\n]*\bfmuls?\b[^\n]*\n(?:(?![^\n]*\bv\w+\s)[^\n]*\n)*?\s*j\w+\s+\1\s*$
// scan-asm-func fc_rev: (?m)^(\.L\d+):[^\n]*\n(?:(?:(?![^\n]*\b(?:vgather\w+|vscatter\w+|vpackstore\w+|vfmadd\w+)\b|[^\n]*\bv\w+\s+%zmm\d+,\s*[^\n%]*\()[^\n]*\n)*?(?:[^\n]*\bvgatherdps\b[^\n]*\n(?:(?![^\n]*\b(?:vgather\w+|vscatter\w+|vpackstore\w+|vfmadd\w+)\b|[^\n]*\bv\w+\s+%zmm\d+,\s*[^\n%]*\()[^\n]*\n)*?)?[^\n]*\bvfmadd\d+ps\b[^\n]*\n)+(?:(?![^\n]*\b(?:vgather\w+|vscatter\w+|vpackstore\w+|vfmadd\w+)\b|[^\n]*\bv\w+\s+%zmm\d+,\s*[^\n%]*\()[^\n]*\n)*?\s*j\w+\s+\1\s*$
// scan-asm-func fc_int: (?m)^(\.L\d+):[^\n]*\n(?:(?:(?![^\n]*\b(?:vgather\w+|vscatter\w+|vpackstore\w+|vfmadd\w+)\b|[^\n]*\bv\w+\s+%zmm\d+,\s*[^\n%]*\()[^\n]*\n)*?(?:[^\n]*\bvgatherdps\b[^\n]*\n(?:(?![^\n]*\b(?:vgather\w+|vscatter\w+|vpackstore\w+|vfmadd\w+)\b|[^\n]*\bv\w+\s+%zmm\d+,\s*[^\n%]*\()[^\n]*\n)*?)?[^\n]*\bvfmadd\d+ps\b[^\n]*\n)+(?:(?![^\n]*\b(?:vgather\w+|vscatter\w+|vpackstore\w+|vfmadd\w+)\b|[^\n]*\bv\w+\s+%zmm\d+,\s*[^\n%]*\()[^\n]*\n)*?\s*j\w+\s+\1\s*$
// scan-asm-func fc_dbl: (?m)^(\.L\d+):[^\n]*\n(?:(?:(?![^\n]*\b(?:vgather\w+|vscatter\w+|vpackstore\w+|vfmadd\w+)\b|[^\n]*\bv\w+\s+%zmm\d+,\s*[^\n%]*\()[^\n]*\n)*?(?:[^\n]*\bvgatherdpd\b[^\n]*\n(?:(?![^\n]*\b(?:vgather\w+|vscatter\w+|vpackstore\w+|vfmadd\w+)\b|[^\n]*\bv\w+\s+%zmm\d+,\s*[^\n%]*\()[^\n]*\n)*?)?[^\n]*\bvfmadd\d+pd\b[^\n]*\n)+(?:(?![^\n]*\b(?:vgather\w+|vscatter\w+|vpackstore\w+|vfmadd\w+)\b|[^\n]*\bv\w+\s+%zmm\d+,\s*[^\n%]*\()[^\n]*\n)*?\s*j\w+\s+\1\s*$
// scan-asm-func fc_u64: \A(?![\s\S]*\b(?:jn?o|setn?o)\b)
// scan-asm-loop-not fc_long: \A(?![\s\S]*?(?:\bv(?:scatter|packstore)\w+|\bv\w+\s+%zmm\d+,\s*[^\n%]*\())[\s\S]*?\bvfmadd\d+ps\b
// scan-output: knc-short-row\.c:(?:4[89]|50):\d+: optimized: short row kept in a register
// scan-output: knc-short-row\.c:(?:69|7[01]):\d+: optimized: short row kept in a register
// scan-output: knc-short-row\.c:(?:79|8[01]):\d+: optimized: short row kept in a register
// scan-output: knc-short-row\.c:10[2-4]:\d+: missed: short row version dropped: inner loop not vectorized
// scan-output-not: knc-short-row\.c:(?:5[89]|6[01]):\d+: optimized: [^\n]*short row

#define FC_LONG_N 20

void fc_short (float *, const float *, const float *, long, long, long);
void fc_long (float *, const float *, const float *, long, long);
void fc_rev (float *, const float *, const float *, long, long, long);
void fc_int (float *, const float *, const float *, int, int, int);
void fc_dbl (double *, const double *, const double *, long, long, long);
void fc_u64 (unsigned long *, const unsigned long *, long, long, long);

#ifndef KNC_SHORT_ROW_DRIVER
/* dlib's fc<4>: dest(r,i) += rhs(c,i) * lhs(r,c), row-major, n = 4 there.  */
__attribute__((noipa)) void
fc_short (float *dest, const float *lhs, const float *rhs,
	  long nr, long nk, long n)
{
  for (long r = 0; r < nr; ++r)
    for (long c = 0; c < nk; ++c)
      for (long i = 0; i < n; ++i)
	dest[r * n + i] += rhs[c * n + i] * lhs[r * nk + c];
}

/* The same nest with a known inner trip above one vector.  */
__attribute__((noipa)) void
fc_long (float *dest, const float *lhs, const float *rhs, long nr, long nk)
{
  for (long r = 0; r < nr; ++r)
    for (long c = 0; c < nk; ++c)
      for (long i = 0; i < FC_LONG_N; ++i)
	dest[r * FC_LONG_N + i] += rhs[c * FC_LONG_N + i] * lhs[r * nk + c];
}

/* fc_short with the rhs rows taken last to first.  */
__attribute__((noipa)) void
fc_rev (float *dest, const float *lhs, const float *rhs,
	long nr, long nk, long n)
{
  for (long r = 0; r < nr; ++r)
    for (long c = 0; c < nk; ++c)
      for (long i = 0; i < n; ++i)
	dest[r * n + i] += rhs[(nk - 1 - c) * n + i] * lhs[r * nk + c];
}

/* fc_short with int indices.  */
__attribute__((noipa)) void
fc_int (float *dest, const float *lhs, const float *rhs, int nr, int nk, int n)
{
  for (int r = 0; r < nr; ++r)
    for (int c = 0; c < nk; ++c)
      for (int i = 0; i < n; ++i)
	dest[r * n + i] += rhs[c * n + i] * lhs[r * nk + c];
}

/* fc_short in double: n <= 8.  */
__attribute__((noipa)) void
fc_dbl (double *dest, const double *lhs, const double *rhs,
	long nr, long nk, long n)
{
  for (long r = 0; r < nr; ++r)
    for (long c = 0; c < nk; ++c)
      for (long i = 0; i < n; ++i)
	dest[r * n + i] += rhs[c * n + i] * lhs[r * nk + c];
}

/* A short row whose inner loop does not vectorize (no 64-bit vector
   shift).  */
__attribute__((noipa)) void
fc_u64 (unsigned long *dest, const unsigned long *rhs, long nr, long nk,
	long n)
{
  for (long r = 0; r < nr; ++r)
    for (long c = 0; c < nk; ++c)
      for (long i = 0; i < n; ++i)
	dest[r * n + i] |= rhs[c * n + i] >> (r & 7);
}
#endif
