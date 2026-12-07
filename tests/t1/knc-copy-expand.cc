/* S17C-05: a C++ library or front-end copy of an array reaches the middle
   end as memmove, memcpy or an aggregate copy, and the k1om glibc routine
   is a scalar 8-byte copy without prefetch (S15-08).  From
   --param=knc-copy-loop-min bytes (64 on KNC) the copy becomes the word loop
   the vectorizer expands, as a hand-written loop does (S15-66).  The loop
   copies 64-bit integers, so no bit pattern changes.  Below the limit
   the call stays.  A memmove keeps the call for a destination inside the
   source range (the forward loop is not memmove there).  */
// options: -O2 -march=knc
// scan-asm-func ce_std_copy: \A(?![\s\S]*\b(?:memcpy|memmove)\b)[\s\S]*(?:vmov\w*pd|vpackstorelq)\s+%zmm\d+,
// scan-asm-func ce_array_assign: \A(?![\s\S]*\b(?:memcpy|memmove)\b)[\s\S]*(?:vmov\w*pd|vpackstorelq)\s+%zmm\d+,
// scan-asm-func ce_vector_copy: (?:vmov\w*pd|vpackstorelq)\s+%zmm\d+,[\s\S]*(?:call|jmp)\s+memmove\b
// scan-asm-func ce_small_array: \A(?![\s\S]*%zmm)(?![\s\S]*\b(?:memcpy|memmove)\b)

#include <algorithm>
#include <array>
#include <cstddef>
#include <iterator>
#include <vector>

constexpr long N = 1L << 24;
double a[N], c[N];
std::array<double, N> sa, sc;
std::array<double, 4> ta, tc;
std::vector<double> va, vc;

extern "C" {
/* std::copy over two arrays: constant size, no call left.  */
void ce_std_copy (void)
{
  std::copy (std::begin (a), std::end (a), std::begin (c));
}

/* std::array assignment: an aggregate copy.  */
void ce_array_assign (void)
{
  sc = sa;
}

/* std::copy of two vectors: unknown size, so the loop is guarded; a small
   copy and a destination inside the source keep memmove.  */
void ce_vector_copy (void)
{
  std::copy (va.begin (), va.end (), vc.begin ());
}

/* 32 bytes: below the limit, plain moves, no loop and no call.  */
void ce_small_array (void)
{
  tc = ta;
}
}
