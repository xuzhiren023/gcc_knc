/* S14-01 (ADR-0014 amendment 1 points 2 and 4), native by-value case.
   At a call boundary only the low 16 or 32 bytes of zmm0/zmm1 are defined.
   The caller here (a 64-byte-vector call through a function pointer, so
   the callee sees zmm0/zmm1 as the ABI hands them over) fills every
   upper byte of both arguments with signaling NaNs.  sum_T must re-establish
   its replicated home before the lane-wise add, so MXCSR must show no
   invalid (IE) afterward and the low bytes of zmm0 must be a + b.
   Needs the S14-01 backend: today the 16-byte functions do not compile
   ("unsupported KNC register ABI mode").  Build (installed or slot-4 GCC),
   run on the card only, one thread:
     $CC -O1 -march=knc -Wall -Wa,--march=k1om \
         tests/regress/knc-s14-01-byvalue-card.c -o knc-s14-01-byvalue-card.mic
   Last line "S14-01 BYVALUE PASS ..." exit 0, or FAIL exit 1.  Lines show
   IE and the result check per type.  Dyadic inputs: sums are exact.  */
#include <stdint.h>
#include <stdio.h>
#include <string.h>

#define DEF(T, SC, BYTES, BIG)                                              \
  typedef SC T __attribute__ ((vector_size (BYTES)));                       \
  typedef SC BIG __attribute__ ((vector_size (64)));                        \
  __attribute__ ((noinline)) T sum_##T (T a, T b) { return a + b; }

DEF (v4sf, float, 16, big_v4sf)
DEF (v2df, double, 16, big_v2df)
DEF (v8sf, float, 32, big_v8sf)
DEF (v4df, double, 32, big_v4df)

static unsigned get_mxcsr (void)
{ unsigned m; __asm__ volatile ("stmxcsr %0" : "=m" (m)); return m; }
static void set_mxcsr (unsigned m)
{ __asm__ volatile ("ldmxcsr %0" : : "m" (m)); }

static int failures;

#define CASE(T, SC, BYTES, SNAN_BITS, UINT)                                  \
  static void case_##T (void)                                                \
  {                                                                          \
    enum { N = BYTES / sizeof (SC), M = 64 / sizeof (SC) };                  \
    union { big_##T v; SC e[M]; UINT u[M]; } a, b, r;                        \
    for (int i = 0; i < M; i++)                                              \
      {                                                                      \
        if (i < N) { a.e[i] = (SC) (i + 1) * 0.5; b.e[i] = (SC) (10 - i); }  \
        else { a.u[i] = SNAN_BITS; b.u[i] = SNAN_BITS; }                     \
      }                                                                      \
    big_##T (*volatile fp) (big_##T, big_##T)                                \
      = (big_##T (*) (big_##T, big_##T)) sum_##T;                            \
    unsigned base = get_mxcsr ();                                            \
    set_mxcsr (base & ~0x3fu);                                               \
    r.v = fp (a.v, b.v);                                                     \
    unsigned flags = get_mxcsr () & 0x3fu;                                   \
    set_mxcsr (base);                                                        \
    int ok = !(flags & 1);                                                   \
    for (int i = 0; i < N; i++)                                              \
      if (r.e[i] != a.e[i] + b.e[i]) ok = 0;                                 \
    printf ("S14-01 byvalue %-5s flags=0x%02x %s\n", #T, flags,              \
            ok ? "OK" : "FAIL");                                             \
    if (!ok) failures++;                                                     \
  }

CASE (v4sf, float, 16, 0x7fa00000u, uint32_t)
CASE (v2df, double, 16, 0x7ff4000000000000ull, uint64_t)
CASE (v8sf, float, 32, 0x7fa00000u, uint32_t)
CASE (v4df, double, 32, 0x7ff4000000000000ull, uint64_t)

int main (void)
{
  case_v4sf (); case_v2df (); case_v8sf (); case_v4df ();
  printf ("S14-01 BYVALUE %s failures=%d\n", failures ? "FAIL" : "PASS", failures);
  return failures != 0;
}
