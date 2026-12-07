/* Copyright (C) 2026 GCC-KNC contributors
   SPDX-License-Identifier: GPL-3.0-or-later WITH GCC-exception-3.1 */
// options: -O2 -march=knc
// scan-asm-func addn_ps: \bvaddnps\s
// scan-asm-func mask_addn_ps: \bvaddnps\s+[^\n]*\{%k[1-7]\}
// scan-asm-func subr_ps: \bvsubrps\s
// scan-asm-func mask_subr_ps: \bvsubrps\s+[^\n]*\{%k[1-7]\}
// scan-asm-func mask_fmsub_ps: \bvfmsub(?:132|213|231)ps\s+[^\n]*\{%k[1-7]\}
// scan-asm-func mask3_fmsub_ps: \bvfmsub(?:132|213|231)ps\s+[^\n]*\{%k[1-7]\}
// scan-asm-func mask_fnmadd_ps: \bvfnmadd(?:132|213|231)ps\s+[^\n]*\{%k[1-7]\}
// scan-asm-func mask3_fnmadd_ps: \bvfnmadd(?:132|213|231)ps\s+[^\n]*\{%k[1-7]\}
// scan-asm-func mask_fnmsub_ps: \bvfnmsub(?:132|213|231)ps\s+[^\n]*\{%k[1-7]\}
// scan-asm-func mask3_fnmsub_ps: \bvfnmsub(?:132|213|231)ps\s+[^\n]*\{%k[1-7]\}
// scan-asm-func addn_pd: \bvaddnpd\s
// scan-asm-func mask_addn_pd: \bvaddnpd\s+[^\n]*\{%k[1-7]\}
// scan-asm-func subr_pd: \bvsubrpd\s
// scan-asm-func mask_subr_pd: \bvsubrpd\s+[^\n]*\{%k[1-7]\}
// scan-asm-func mask_fmsub_pd: \bvfmsub(?:132|213|231)pd\s+[^\n]*\{%k[1-7]\}
// scan-asm-func mask3_fmsub_pd: \bvfmsub(?:132|213|231)pd\s+[^\n]*\{%k[1-7]\}
// scan-asm-func mask_fnmadd_pd: \bvfnmadd(?:132|213|231)pd\s+[^\n]*\{%k[1-7]\}
// scan-asm-func mask3_fnmadd_pd: \bvfnmadd(?:132|213|231)pd\s+[^\n]*\{%k[1-7]\}
// scan-asm-func mask_fnmsub_pd: \bvfnmsub(?:132|213|231)pd\s+[^\n]*\{%k[1-7]\}
// scan-asm-func mask3_fnmsub_pd: \bvfnmsub(?:132|213|231)pd\s+[^\n]*\{%k[1-7]\}
// scan-asm-func add_ps: \bvaddps\s
// scan-asm-func sub_ps: \bvsubps\s
// scan-asm-func mul_ps: \bvmulps\s
// scan-asm-func add_pd: \bvaddpd\s
// scan-asm-func sub_pd: \bvsubpd\s
// scan-asm-func mul_pd: \bvmulpd\s
// scan-asm-func mask_add_ps: \bvaddps\s+[^\n]*\{%k[1-7]\}
// scan-asm-func mask_sub_ps: \bvsubps\s+[^\n]*\{%k[1-7]\}
// scan-asm-func mask_mul_ps: \bvmulps\s+[^\n]*\{%k[1-7]\}
// scan-asm-func mask_add_pd: \bvaddpd\s+[^\n]*\{%k[1-7]\}
// scan-asm-func mask_sub_pd: \bvsubpd\s+[^\n]*\{%k[1-7]\}
// scan-asm-func mask_mul_pd: \bvmulpd\s+[^\n]*\{%k[1-7]\}
// scan-asm-func fmadd_ps: \bvfmadd(?:132|213|231)ps\s
// scan-asm-func fmadd_pd: \bvfmadd(?:132|213|231)pd\s
// scan-asm-func fmsub_ps: \bvfmsub(?:132|213|231)ps\s
// scan-asm-func fmsub_pd: \bvfmsub(?:132|213|231)pd\s
// scan-asm-func fnmadd_ps: \bvfnmadd(?:132|213|231)ps\s
// scan-asm-func fnmadd_pd: \bvfnmadd(?:132|213|231)pd\s
// scan-asm-func fnmsub_ps: \bvfnmsub(?:132|213|231)ps\s
// scan-asm-func fnmsub_pd: \bvfnmsub(?:132|213|231)pd\s
// scan-asm-func mask_fmadd_ps: \bvfmadd(?:132|213|231)ps\s+[^\n]*\{%k[1-7]\}
// scan-asm-func mask_fmadd_pd: \bvfmadd(?:132|213|231)pd\s+[^\n]*\{%k[1-7]\}
// scan-asm-func mask3_fmadd_ps: \bvfmadd(?:132|213|231)ps\s+[^\n]*\{%k[1-7]\}
// scan-asm-func mask3_fmadd_pd: \bvfmadd(?:132|213|231)pd\s+[^\n]*\{%k[1-7]\}
// scan-asm-func contract_ps: (?s)\A(?!.*\bvfn?m(?:add|sub))(?=.*\bvmulps\s).*\bvaddps\s
// scan-asm-func contract_pd: (?s)\A(?!.*\bvfn?m(?:add|sub))(?=.*\bvmulpd\s).*\bvaddpd\s
// scan-asm-func fast_caller: \bvfmadd(?:132|213|231)ps\s

#include <immintrin.h>

#define WRAP(name, s, vec, mask, expr)                                 \
  void name##_##s (vec *out, const vec *a, const vec *b, const vec *c, \
                   mask k)                                             \
  { *out = (expr); }

#define BINARY(op, s, vec, mask)                                       \
  WRAP (op, s, vec, mask, _mm512_##op##_##s (*a, *b))                  \
  WRAP (mask_##op, s, vec, mask, _mm512_mask_##op##_##s (*c, k, *a, *b))
#define FUSED(op, s, vec, mask)                                        \
  WRAP (op, s, vec, mask, _mm512_##op##_##s (*a, *b, *c))              \
  WRAP (mask_##op, s, vec, mask, _mm512_mask_##op##_##s (*a, k, *b, *c)) \
  WRAP (mask3_##op, s, vec, mask, _mm512_mask3_##op##_##s (*a, *b, *c, k))
#define PRECISION(s, vec, mask)                                        \
  BINARY (add, s, vec, mask)                                           \
  BINARY (sub, s, vec, mask)                                           \
  BINARY (mul, s, vec, mask)                                           \
  BINARY (subr, s, vec, mask)                                          \
  BINARY (addn, s, vec, mask)                                          \
  FUSED (fmadd, s, vec, mask)                                          \
  FUSED (fmsub, s, vec, mask)                                          \
  FUSED (fnmadd, s, vec, mask)                                         \
  FUSED (fnmsub, s, vec, mask)                                         \
  WRAP (contract, s, vec, mask, _mm512_add_##s (_mm512_mul_##s (*a, *b), *c))

PRECISION (ps, __m512, __mmask16)
PRECISION (pd, __m512d, __mmask8)

/* Use opposite options in the caller and the intrinsic header. */
__attribute__((optimize ("fast-math"))) __m512
fast_caller (__m512 a, __m512 b, __m512 c)
{
  return _mm512_add_ps (_mm512_mul_ps (a, b), c);
}

__attribute__((optimize ("no-fast-math"))) __m512
strict_caller (__m512 a, __m512 b, __m512 c)
{
  return _mm512_add_ps (_mm512_mul_ps (a, b), c);
}
