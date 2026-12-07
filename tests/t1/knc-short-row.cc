// S16-271: short-row promotion in C++ (tests/t1/knc-short-row.c is the C
// form).  fc_vec is the T1 kernel over std::vector<float> with int indices;
// fc_acc reads and writes through an accessor class; fc_blk is dlib's
// blocked default_matrix_multiply (inclusive std::min block ends, so the trip
// count reaches LIM as a longer chain of copies).  The vectorizer builds
// the row's load and store addresses as two separate chains (conversions of
// one index), and LIM must still see one row: the c loop keeps it in a
// register (one FMA, no store, no scatter, at most one gather per c).
// options: -O3 -march=knc -fopt-info-vec-loop
// options: -O2 -march=knc -mphinix -fopt-info-vec-loop
// scan-asm-func fc_vec: (?m)^(\.L\d+):[^\n]*\n(?:(?:(?![^\n]*\b(?:vgather\w+|vscatter\w+|vpackstore\w+|vfmadd\w+)\b|[^\n]*\bv\w+\s+%zmm\d+,\s*[^\n%]*\()[^\n]*\n)*?(?:[^\n]*\bvgatherdps\b[^\n]*\n(?:(?![^\n]*\b(?:vgather\w+|vscatter\w+|vpackstore\w+|vfmadd\w+)\b|[^\n]*\bv\w+\s+%zmm\d+,\s*[^\n%]*\()[^\n]*\n)*?)?[^\n]*\bvfmadd\d+ps\b[^\n]*\n)+(?:(?![^\n]*\b(?:vgather\w+|vscatter\w+|vpackstore\w+|vfmadd\w+)\b|[^\n]*\bv\w+\s+%zmm\d+,\s*[^\n%]*\()[^\n]*\n)*?\s*j\w+\s+\1\s*$
// scan-asm-func fc_acc: (?m)^(\.L\d+):[^\n]*\n(?:(?:(?![^\n]*\b(?:vgather\w+|vscatter\w+|vpackstore\w+|vfmadd\w+)\b|[^\n]*\bv\w+\s+%zmm\d+,\s*[^\n%]*\()[^\n]*\n)*?(?:[^\n]*\bvgatherdps\b[^\n]*\n(?:(?![^\n]*\b(?:vgather\w+|vscatter\w+|vpackstore\w+|vfmadd\w+)\b|[^\n]*\bv\w+\s+%zmm\d+,\s*[^\n%]*\()[^\n]*\n)*?)?[^\n]*\bvfmadd\d+ps\b[^\n]*\n)+(?:(?![^\n]*\b(?:vgather\w+|vscatter\w+|vpackstore\w+|vfmadd\w+)\b|[^\n]*\bv\w+\s+%zmm\d+,\s*[^\n%]*\()[^\n]*\n)*?\s*j\w+\s+\1\s*$
// scan-asm-func fc_blk: (?m)^(\.L\d+):[^\n]*\n(?:(?:(?![^\n]*\b(?:vgather\w+|vscatter\w+|vpackstore\w+|vfmadd\w+)\b|[^\n]*\bv\w+\s+%zmm\d+,\s*[^\n%]*\()[^\n]*\n)*?(?:[^\n]*\bvgatherdps\b[^\n]*\n(?:(?![^\n]*\b(?:vgather\w+|vscatter\w+|vpackstore\w+|vfmadd\w+)\b|[^\n]*\bv\w+\s+%zmm\d+,\s*[^\n%]*\()[^\n]*\n)*?)?[^\n]*\bvfmadd\d+ps\b[^\n]*\n)+(?:(?![^\n]*\b(?:vgather\w+|vscatter\w+|vpackstore\w+|vfmadd\w+)\b|[^\n]*\bv\w+\s+%zmm\d+,\s*[^\n%]*\()[^\n]*\n)*?\s*j\w+\s+\1\s*$
// scan-output: knc-short-row\.cc:(?:24|25|26):\d+: optimized: short row kept in a register
// scan-output: knc-short-row\.cc:(?:41|42|43):\d+: optimized: short row kept in a register
// scan-output: knc-short-row\.cc:(?:67|68|71|72):\d+: optimized: short row kept in a register
#include <algorithm>
#include <vector>

extern "C" __attribute__((noipa)) void
fc_vec (std::vector<float> &dest, const std::vector<float> &lhs,
	const std::vector<float> &rhs, int nr, int nk, int n)
{
  for (int r = 0; r < nr; ++r)
    for (int c = 0; c < nk; ++c)
      for (int i = 0; i < n; ++i)
	dest[r * n + i] += rhs[c * n + i] * lhs[r * nk + c];
}

struct mat
{
  float *p;
  long ld;
  float &operator() (long r, long c) { return p[r * ld + c]; }
  const float &operator() (long r, long c) const { return p[r * ld + c]; }
};

extern "C" __attribute__((noipa)) void
fc_acc (mat &dest, const mat &lhs, const mat &rhs, long nr, long nk, long n)
{
  for (long r = 0; r < nr; ++r)
    for (long c = 0; c < nk; ++c)
      for (long i = 0; i < n; ++i)
	dest (r, i) += rhs (c, i) * lhs (r, c);
}

struct dmat
{
  float *p;
  long nr_, nc_;
  long nr () const { return nr_; }
  long nc () const { return nc_; }
  float &operator() (long r, long c) const { return p[r * nc_ + c]; }
};

extern "C" __attribute__((noipa)) void
fc_blk (const dmat &dest, const dmat &lhs, const dmat &rhs)
{
  const long bs = 90;
  for (long r0 = 0; r0 < lhs.nr (); r0 += bs)
    for (long c0 = 0; c0 < lhs.nc (); c0 += bs)
      for (long i0 = 0; i0 < rhs.nc (); i0 += bs)
	{
	  long rt = std::min (r0 + bs - 1, lhs.nr () - 1);
	  long ct = std::min (c0 + bs - 1, lhs.nc () - 1);
	  long it = std::min (i0 + bs - 1, rhs.nc () - 1);
	  for (long r = r0; r <= rt; ++r)
	    for (long c = c0; c <= ct; ++c)
	      {
		const float temp = lhs (r, c);
		for (long i = i0; i <= it; ++i)
		  dest (r, i) += rhs (c, i) * temp;
	      }
	}
}
