/* Copyright (C) 2026 GCC-KNC contributors
   SPDX-License-Identifier: GPL-3.0-or-later WITH GCC-exception-3.1 */
// options: -O2 -march=knc
// scan-asm-func imci_add: \bvpaddd\s
// scan-asm-func imci_sub: \bvpsubd\s
// scan-asm-func imci_mullo: \bvpmulld\s
// scan-asm-func imci_and: \bvpandd\s
// scan-asm-func imci_or: \bvpord\s
// scan-asm-func imci_xor: \bvpxord\s

#ifdef __MIC__
#error __MIC__ must remain undefined until the IMCI interface is complete
#endif
#include <immintrin.h>

#ifdef __AVX512F__
#error IMCI must leave __AVX512F__ undefined
#endif

/* Widths verified in R27 ch. 2 p. 21 and ch. 6 p. 147 (early KNC ISA). */
_Static_assert (sizeof (__m512i) == 64 && sizeof (__m512) == 64
                && sizeof (__m512d) == 64, "IMCI vector widths");
_Static_assert (sizeof (__mmask8) == 1 && sizeof (__mmask16) == 2,
                "IMCI mask widths");

#define CHECK_VALUE(name, value) _Static_assert ((name) == (value), #name)
CHECK_VALUE (_MM_BROADCAST_4X16, 2);
CHECK_VALUE (_MM_CMPINT_NLT, 5);
CHECK_VALUE (_MM_DOWNCONV_EPI32_SINT16, 7);
CHECK_VALUE (_MM_DOWNCONV_EPI64_NONE, 0);
CHECK_VALUE (_MM_DOWNCONV_PD_NONE, 0);
CHECK_VALUE (_MM_DOWNCONV_PS_FLOAT16, 3);
CHECK_VALUE (_MM_EXPADJ_24, 5);
CHECK_VALUE (_MM_PERM_CADB, 141);
CHECK_VALUE (_MM_SWIZ_REG_DACB, 3);
CHECK_VALUE (_MM_UPCONV_EPI32_UINT16, 6);
CHECK_VALUE (_MM_UPCONV_EPI64_NONE, 0);
CHECK_VALUE (_MM_UPCONV_PD_NONE, 0);
CHECK_VALUE (_MM_UPCONV_PS_SINT8, 5);
CHECK_VALUE (_MM_HINT_NT, 1);
CHECK_VALUE (_MM_HINT_ET1, 6);
CHECK_VALUE (_MM_ROUND_MODE_TOWARD_ZERO, 3);
#undef CHECK_VALUE

#define BINARY(name)                                                       \
  void imci_##name (__m512i *result, const __m512i *a, const __m512i *b)   \
  {                                                                        \
    *result = _mm512_##name##_epi32 (*a, *b);                              \
  }

/* R27 ch. 6, verified in the early KNC ISA. */
BINARY (add)   /* p. 433 */
BINARY (sub)   /* p. 557 */
BINARY (mullo) /* p. 516 */
BINARY (and)   /* p. 442 */
BINARY (or)    /* p. 519 */
BINARY (xor)   /* p. 572 */
