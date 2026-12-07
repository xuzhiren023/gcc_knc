/* S16-120: X64 x04, x10, x10b (native bit counts), and x11 (allocation).
   R27 pp. 628-633, 637-638, 641-656, 658 (verified, early specification).  */
// options: -O2 -march=knc
// scan-asm: \bdelay\s+%
// scan-asm: \brdtsc\b
// scan-asm: \bpopcntq?\s+%
// scan-asm: \blzcntq?\s+%
// scan-asm: \btzcntq?\s+%
// scan-asm: \bvprefetch0\s
// scan-asm: \bvprefetch1\s
// scan-asm: \bvprefetch2\s
// scan-asm: \bvprefetchnta\s

#include <mmintrin.h>
#include <xmmintrin.h>
#include <emmintrin.h>
#include <pmmintrin.h>
#include <tmmintrin.h>
#include <smmintrin.h>
#include <nmmintrin.h>
#include <wmmintrin.h>
#include <immintrin.h>
#include <avxintrin.h>
#include <avx2intrin.h>
#include <avx512fintrin.h>
#include <x86intrin.h>
#include <stdint.h>
#include <stdio.h>

#if defined (__MMX__) || defined (__SSE__) || defined (__SSE2__) \
    || defined (__SSE3__) || defined (__SSSE3__) || defined (__SSE4_1__) \
    || defined (__SSE4_2__) || defined (__AVX__) || defined (__AVX2__) \
    || defined (__AVX512F__)
#error KNC must leave the x86 SIMD feature macros undefined
#endif

#ifdef TEST_UNSUPPORTED
void unsupported (void) { _mm_setcsr (0x1f80); }
#else
static __attribute__ ((noipa)) unsigned long long
count_bits (unsigned long long x)
{
  return _mm_popcnt_u64 (x) + _lzcnt_u64 (x) + _tzcnt_u64 (x);
}

int
main (void)
{
  int *p = (int *) _mm_malloc (64, 64);
  if (!p || (uintptr_t) p % 64 != 0)
    return 1;

  p[0] = 7;
#ifdef __SSE4_1__
  int value = _mm_extract_epi32 (_mm_set1_epi32 (p[0]), 0);
#else
  int value = p[0];
#endif

  unsigned long long before = __rdtsc ();
  _mm_prefetch (p, _MM_HINT_T0);
  _mm_prefetch (p, _MM_HINT_T1);
  _mm_prefetch (p, _MM_HINT_T2);
  _mm_prefetch (p, _MM_HINT_NTA);
  _mm_pause ();
  unsigned long long after = __rdtsc ();
  _mm_free (p);

  if (value != 7 || after <= before || count_bits (0) != 128
      || count_bits (0x8000000000000010ULL) != 6)
    return 2;

  puts ("S16-120 scalar x86 helpers PASS");
  return 0;
}
#endif
