/* Copyright (C) 2026 GCC-KNC contributors
   SPDX-License-Identifier: GPL-3.0-or-later WITH GCC-exception-3.1 */
// options: -O2 -march=knc
// scan-asm-func test_load_epi32: \A(?![\s\S]*\{(?:eh|nt)\})[\s\S]*\bvmovdqa32\s+[^\n,]*\([^\n)]*\)[^\n,]*,\s*%zmm
// scan-asm-func test_mask_load_epi32: \A(?![\s\S]*\{(?:eh|nt)\})[\s\S]*\bvmovdqa32\s+(?=[^\n]*\{%k[1-7]\})[^\n,]*\([^\n)]*\)[^\n,]*,\s*%zmm
// scan-asm-func test_store_epi32: \A(?![\s\S]*\{(?:eh|nt)\})[\s\S]*\bvmovdqa32\s+%zmm[^\n,]*,\s*[^\n]*\(
// scan-asm-func test_mask_store_epi32: \A(?![\s\S]*\{(?:eh|nt)\})[\s\S]*\bvmovdqa32\s+(?=[^\n]*\{%k[1-7]\})%zmm[^\n,]*,\s*[^\n]*\(
// scan-asm-func test_extload_epi32: \bvpbroadcastd\s+(?=[^\n]*\{(?:eh|nt)\})(?=[^\n]*\{uint16\})[^\n,]*\([^\n)]*\)[^\n,]*,\s*%zmm
// scan-asm-func test_mask_extload_epi32: \bvbroadcasti32x4\s+(?=[^\n]*\{(?:eh|nt)\})(?=[^\n]*\{%k[1-7]\})(?=[^\n]*\{sint8\})[^\n,]*\([^\n)]*\)[^\n,]*,\s*%zmm
// scan-asm-func test_extstore_epi32: \bvmovdqa32\s+(?=[^\n]*\{(?:eh|nt)\})(?=[^\n]*\{sint16\})%zmm[^\n,]*,\s*[^\n]*\(
// scan-asm-func test_mask_extstore_epi32: \bvmovdqa32\s+(?=[^\n]*\{(?:eh|nt)\})(?=[^\n]*\{%k[1-7]\})(?=[^\n]*\{uint8\})%zmm[^\n,]*,\s*[^\n]*\(
// scan-asm-func test_load_epi64: \A(?![\s\S]*\{(?:eh|nt)\})[\s\S]*\bvmovdqa64\s+[^\n,]*\([^\n)]*\)[^\n,]*,\s*%zmm
// scan-asm-func test_mask_load_epi64: \A(?![\s\S]*\{(?:eh|nt)\})[\s\S]*\bvmovdqa64\s+(?=[^\n]*\{%k[1-7]\})[^\n,]*\([^\n)]*\)[^\n,]*,\s*%zmm
// scan-asm-func test_store_epi64: \A(?![\s\S]*\{(?:eh|nt)\})[\s\S]*\bvmovdqa64\s+%zmm[^\n,]*,\s*[^\n]*\(
// scan-asm-func test_mask_store_epi64: \A(?![\s\S]*\{(?:eh|nt)\})[\s\S]*\bvmovdqa64\s+(?=[^\n]*\{%k[1-7]\})%zmm[^\n,]*,\s*[^\n]*\(
// scan-asm-func test_extstore_epi64: \A(?![\s\S]*\{(?:eh|nt)\})[\s\S]*\bvmovdqa64\s+%zmm[^\n,]*,\s*[^\n]*\(
// scan-asm-func test_mask_extstore_epi64: \bvmovdqa64\s+(?=[^\n]*\{(?:eh|nt)\})(?=[^\n]*\{%k[1-7]\})%zmm[^\n,]*,\s*[^\n]*\(
// scan-asm-func test_load_ps: \A(?![\s\S]*\{(?:eh|nt)\})[\s\S]*\bvmovaps\s+[^\n,]*\([^\n)]*\)[^\n,]*,\s*%zmm
// scan-asm-func test_mask_load_ps: \A(?![\s\S]*\{(?:eh|nt)\})[\s\S]*\bvmovaps\s+(?=[^\n]*\{%k[1-7]\})[^\n,]*\([^\n)]*\)[^\n,]*,\s*%zmm
// scan-asm-func test_store_ps: \A(?![\s\S]*\{(?:eh|nt)\})[\s\S]*\bvmovaps\s+%zmm[^\n,]*,\s*[^\n]*\(
// scan-asm-func test_mask_store_ps: \A(?![\s\S]*\{(?:eh|nt)\})[\s\S]*\bvmovaps\s+(?=[^\n]*\{%k[1-7]\})%zmm[^\n,]*,\s*[^\n]*\(
// scan-asm-func test_extload_ps: \A(?![\s\S]*\{(?:eh|nt)\})[\s\S]*\bvmovaps\s+(?=[^\n]*\{float16\})[^\n,]*\([^\n)]*\)[^\n,]*,\s*%zmm
// scan-asm-func test_mask_extload_ps: \bvbroadcastss\s+(?=[^\n]*\{(?:eh|nt)\})(?=[^\n]*\{%k[1-7]\})(?=[^\n]*\{sint16\})[^\n,]*\([^\n)]*\)[^\n,]*,\s*%zmm
// scan-asm-func test_extstore_ps: \A(?![\s\S]*\{(?:eh|nt)\})[\s\S]*\bvmovaps\s+(?=[^\n]*\{uint16\})%zmm[^\n,]*,\s*[^\n]*\(
// scan-asm-func test_mask_extstore_ps: \bvmovaps\s+(?=[^\n]*\{(?:eh|nt)\})(?=[^\n]*\{%k[1-7]\})(?=[^\n]*\{float16\})%zmm[^\n,]*,\s*[^\n]*\(
// scan-asm-func test_storenr_ps: \A(?![\s\S]*\{(?:eh|nt)\})[\s\S]*\bvmovnraps\s+%zmm[^\n,]*,\s*[^\n]*\(
// scan-asm-func test_storenrngo_ps: \A(?![\s\S]*\{(?:eh|nt)\})[\s\S]*\bvmovnrngoaps\s+%zmm[^\n,]*,\s*[^\n]*\(
// scan-asm-func test_load_pd: \A(?![\s\S]*\{(?:eh|nt)\})[\s\S]*\bvmovapd\s+[^\n,]*\([^\n)]*\)[^\n,]*,\s*%zmm
// scan-asm-func test_mask_load_pd: \A(?![\s\S]*\{(?:eh|nt)\})[\s\S]*\bvmovapd\s+(?=[^\n]*\{%k[1-7]\})[^\n,]*\([^\n)]*\)[^\n,]*,\s*%zmm
// scan-asm-func test_store_pd: \A(?![\s\S]*\{(?:eh|nt)\})[\s\S]*\bvmovapd\s+%zmm[^\n,]*,\s*[^\n]*\(
// scan-asm-func test_mask_store_pd: \A(?![\s\S]*\{(?:eh|nt)\})[\s\S]*\bvmovapd\s+(?=[^\n]*\{%k[1-7]\})%zmm[^\n,]*,\s*[^\n]*\(
// scan-asm-func test_extstore_pd: \bvmovapd\s+(?=[^\n]*\{(?:eh|nt)\})%zmm[^\n,]*,\s*[^\n]*\(
// scan-asm-func test_mask_extstore_pd: \bvmovapd\s+(?=[^\n]*\{(?:eh|nt)\})(?=[^\n]*\{%k[1-7]\})%zmm[^\n,]*,\s*[^\n]*\(
// scan-asm-func test_storenr_pd: \A(?![\s\S]*\{(?:eh|nt)\})[\s\S]*\bvmovnrapd\s+%zmm[^\n,]*,\s*[^\n]*\(
// scan-asm-func test_storenrngo_pd: \A(?![\s\S]*\{(?:eh|nt)\})[\s\S]*\bvmovnrngoapd\s+%zmm[^\n,]*,\s*[^\n]*\(

#include <immintrin.h>

/* Both pointers designate aligned vectors. For loads, dst also holds the
   initial merge value. The card driver calls these same functions.  */
#define LOAD(NAME, TYPE, ...)                                             \
  void test_##NAME (void *dst, const void *src, unsigned mask)            \
  { *(TYPE *) dst = _mm512_##NAME (__VA_ARGS__); }
#define STORE(NAME, ...)                                                  \
  void test_##NAME (void *dst, const void *src, unsigned mask)            \
  { _mm512_##NAME (__VA_ARGS__); }

LOAD (load_epi32, __m512i, src)
LOAD (mask_load_epi32, __m512i, *(__m512i *) dst, mask, src)
STORE (store_epi32, dst, *(const __m512i *) src)
STORE (mask_store_epi32, dst, mask, *(const __m512i *) src)
LOAD (extload_epi32, __m512i, src,
       _MM_UPCONV_EPI32_UINT16, _MM_BROADCAST_1X16, _MM_HINT_NT)
LOAD (mask_extload_epi32, __m512i, *(__m512i *) dst, mask, src,
       _MM_UPCONV_EPI32_SINT8, _MM_BROADCAST_4X16, _MM_HINT_NT)
STORE (extstore_epi32, dst, *(const __m512i *) src,
       _MM_DOWNCONV_EPI32_SINT16, _MM_HINT_NT)
STORE (mask_extstore_epi32, dst, mask, *(const __m512i *) src,
       _MM_DOWNCONV_EPI32_UINT8, _MM_HINT_NT)

LOAD (load_epi64, __m512i, src)
LOAD (mask_load_epi64, __m512i, *(__m512i *) dst, mask, src)
STORE (store_epi64, dst, *(const __m512i *) src)
STORE (mask_store_epi64, dst, mask, *(const __m512i *) src)
STORE (extstore_epi64, dst, *(const __m512i *) src,
       _MM_DOWNCONV_EPI64_NONE, _MM_HINT_NONE)
STORE (mask_extstore_epi64, dst, mask, *(const __m512i *) src,
       _MM_DOWNCONV_EPI64_NONE, _MM_HINT_NT)

LOAD (load_ps, __m512, src)
LOAD (mask_load_ps, __m512, *(__m512 *) dst, mask, src)
STORE (store_ps, dst, *(const __m512 *) src)
STORE (mask_store_ps, dst, mask, *(const __m512 *) src)
LOAD (extload_ps, __m512, src,
       _MM_UPCONV_PS_FLOAT16, _MM_BROADCAST_16X16, _MM_HINT_NONE)
LOAD (mask_extload_ps, __m512, *(__m512 *) dst, mask, src,
       _MM_UPCONV_PS_SINT16, _MM_BROADCAST_1X16, _MM_HINT_NT)
STORE (extstore_ps, dst, *(const __m512 *) src,
       _MM_DOWNCONV_PS_UINT16, _MM_HINT_NONE)
STORE (mask_extstore_ps, dst, mask, *(const __m512 *) src,
       _MM_DOWNCONV_PS_FLOAT16, _MM_HINT_NT)
STORE (storenr_ps, dst, *(const __m512 *) src)
STORE (storenrngo_ps, dst, *(const __m512 *) src)

LOAD (load_pd, __m512d, src)
LOAD (mask_load_pd, __m512d, *(__m512d *) dst, mask, src)
STORE (store_pd, dst, *(const __m512d *) src)
STORE (mask_store_pd, dst, mask, *(const __m512d *) src)
STORE (extstore_pd, dst, *(const __m512d *) src,
       _MM_DOWNCONV_PD_NONE, _MM_HINT_NT)
STORE (mask_extstore_pd, dst, mask, *(const __m512d *) src,
       _MM_DOWNCONV_PD_NONE, _MM_HINT_NT)
STORE (storenr_pd, dst, *(const __m512d *) src)
STORE (storenrngo_pd, dst, *(const __m512d *) src)

// scan-asm-func fold_load_ps: \A(?![\s\S]*\{(?:eh|nt)\})[\s\S]*\bvaddps\s+[^\n,]*\([^)]*\),\s*%zmm\d+,\s*%zmm\d+
void
fold_load_ps (__m512 *acc, const void *p)
{
  __m512 x = *acc;
  __asm__ ("" : "+YJ" (x));
  *acc = x + _mm512_load_ps (p);
}

// scan-asm-func narrow_with_tail: \A(?![\s\S]*\{(?:eh|nt)\})[\s\S]*\bvmovdqa32\s+%zmm\d+\{uint8\},
int
narrow_with_tail (unsigned char *p, const __m512i *src)
{
  p[20] = 7;
  _mm512_extstore_epi32 (p, *src, _MM_DOWNCONV_EPI32_UINT8, _MM_HINT_NONE);
  return p[20];
}

// scan-asm-func merge_sint8: \A(?![\s\S]*\{(?:eh|nt)\})[\s\S]*\bvmovdqa32\s+%zmm\d+\{sint8\},
void
merge_sint8 (signed char *p, const __m512i *first, const __m512i *second,
             __mmask16 mask)
{
  _mm512_extstore_epi32 (p, *first, _MM_DOWNCONV_EPI32_SINT8, _MM_HINT_NONE);
  _mm512_mask_extstore_epi32 (p, mask, *second, _MM_DOWNCONV_EPI32_SINT8,
                              _MM_HINT_NONE);
}

// scan-asm-func broadcast_bytes: \A(?![\s\S]*\{(?:eh|nt)\})[\s\S]*\bvbroadcastf32x4\s+[^\n,]*\{uint8\},
void
broadcast_bytes (__m512 *dst, unsigned char *p, unsigned char last)
{
  p[3] = last;
  *dst = _mm512_extload_ps (p, _MM_UPCONV_PS_UINT8, _MM_BROADCAST_4X16,
                            _MM_HINT_NONE);
  p[3] = 0;
}

// scan-asm-func upconvert_words: \A(?![\s\S]*\{(?:eh|nt)\})[\s\S]*\bvmovaps\s+[^\n,]*\{uint16\},
void
upconvert_words (__m512 *dst, const unsigned short *p)
{
  *dst = _mm512_extload_ps (p, _MM_UPCONV_PS_UINT16, _MM_BROADCAST_16X16,
                            _MM_HINT_NONE);
}
