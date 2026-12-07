/* S16-271: short-row promotion runs only under -fvect-short-rows, which
   -march=knc turns on.  A compiler for any other target never sets it, so
   it never versions, hoists or unswitches a nest there (tools/portability.py
   x86 checks that x86-64 code is identical).  The k1om driver maps every
   -march to knc, so T1 checks the switch itself: turned off, the nest gets
   no short-row note in any -fopt-info group and no overflow-checked
   footprint test.  ISO mode (-std=c11, no contraction) stays unpromoted:
   the same assembly as with the switch off, and no promotion note.  */
// options: -O3 -march=knc -fno-vect-short-rows -fopt-info-all
// options: -O2 -march=knc -mphinix -fno-vect-short-rows -fopt-info-all
// options: -O3 -march=knc -std=c11 -fopt-info-all
// options: -O2 -march=knc -mphinix -std=c11 -fopt-info-all
// asm-same@3,4: -fno-vect-short-rows
// scan-output-not@1,2: short row
// scan-output-not@3,4: optimized: [^\n]*short row
// scan-asm-func fc_off: \A(?![\s\S]*\b(?:jn?o|setn?o)\b)

__attribute__((noipa)) void
fc_off (float *dest, const float *lhs, const float *rhs,
	long nr, long nk, long n)
{
  for (long r = 0; r < nr; ++r)
    for (long c = 0; c < nk; ++c)
      for (long i = 0; i < n; ++i)
	dest[r * n + i] += rhs[c * n + i] * lhs[r * nk + c];
}
