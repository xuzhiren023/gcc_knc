// options: -O2 -march=knc -fno-fast-math -ffp-contract=off
#include <immintrin.h>
#if defined(_STDIO_H) || defined(_TIME_H) || defined(_MATH_H) || defined(_FENV_H)
#error intrinsic header exposed a system header
#endif
#include <fenv.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#if defined (__KNC__) && (defined (__SSE__) || defined (__SSE2__) \
    || defined (__SSE3__) || defined (__SSSE3__) || defined (__SSE4_1__) \
    || defined (__SSE4_2__) || defined (__AVX__) || defined (__AVX2__) \
    || defined (__FMA__))
#error unexpected x86 SIMD feature macro on KNC
#endif

static void
row (const char *family, const void *data, size_t size)
{
  const unsigned char *bytes = data;
  printf ("%s ", family);
  for (size_t i = 0; i < size; ++i)
    printf ("%02x", (unsigned) bytes[i]);
  putchar ('\n');
}
static __attribute__ ((noipa)) void
integer_rows (const int *in)
{
  __m128i a = _mm_loadu_si128 ((const __m128i *) in);
  __m128i b = _mm_set1_epi32 (7);
  __m128i lo = _mm_mullo_epi32 (a, b);
  __m256i wide = _mm256_loadu_si256 ((const __m256i *) in);
  __m256i sum = _mm256_add_epi32 (wide, _mm256_set1_epi32 (11));
  __m128i diff = _mm_sub_epi32 (a, b);
  __m128i absval = _mm_abs_epi32 (a);
  uint32_t crc = _mm_crc32_u32 (0x12345678u, (uint32_t) in[0]);
  row ("SSE2", &diff, sizeof diff);
  row ("SSSE3", &absval, sizeof absval);
  row ("SSE4.1", &lo, sizeof lo);
  row ("SSE4.2", &crc, sizeof crc);
  row ("AVX2", &sum, sizeof sum);
}
static __attribute__ ((noipa)) void
lane_rows (const int8_t *bytes, const int16_t *words, const uint64_t *quads)
{
  __m256i a = _mm256_loadu_si256 ((const __m256i *) bytes);
  __m256i b = _mm256_loadu_si256 ((const __m256i *) words);
  __m256i c = _mm256_loadu_si256 ((const __m256i *) quads);
  __m256i byte_step = _mm256_set1_epi8 (17), word_step = _mm256_set1_epi16 (257);
  __m256i byte_sat[] = { _mm256_adds_epi8 (a, byte_step), _mm256_adds_epu8 (a, byte_step) };
  __m256i word_sat[] = { _mm256_subs_epi16 (b, word_step), _mm256_subs_epu16 (b, word_step) };
  __m256i packs[] = { _mm256_packs_epi16 (b, word_sat[0]), _mm256_packus_epi16 (b, word_sat[1]) };
  __m256i words_hi = _mm256_unpackhi_epi16 (b, word_sat[0]);
  __m256i quads_permuted = _mm256_permute4x64_epi64 (_mm256_add_epi64 (c, _mm256_set1_epi64x (1)), 0x72);
  row ("saturate-byte", byte_sat, sizeof byte_sat);
  row ("saturate-word", word_sat, sizeof word_sat);
  row ("pack-by-half", packs, sizeof packs);
  row ("unpack-word", &words_hi, sizeof words_hi);
  row ("permute-qword", &quads_permuted, sizeof quads_permuted);
}
static __attribute__ ((noipa)) void
reduction_rows (const uint16_t *in)
{
  __m128i narrow = _mm_loadu_si128 ((const __m128i *) in);
  __m256i wide = _mm256_loadu_si256 ((const __m256i *) in);
  _mm256_zeroupper ();
  _mm256_zeroall ();
#define REDUCTIONS(prefix, v, bits) { \
  prefix##_reduce_add_epi##bits (v), prefix##_reduce_mul_epi##bits (v), \
  prefix##_reduce_and_epi##bits (v), prefix##_reduce_or_epi##bits (v), \
  prefix##_reduce_min_epi##bits (v), prefix##_reduce_max_epi##bits (v), \
  prefix##_reduce_min_epu##bits (v), prefix##_reduce_max_epu##bits (v) }
  int bytes128[] = REDUCTIONS (_mm, narrow, 8);
  int words128[] = REDUCTIONS (_mm, narrow, 16);
  int bytes256[] = REDUCTIONS (_mm256, wide, 8);
  int words256[] = REDUCTIONS (_mm256, wide, 16);
#undef REDUCTIONS
  row ("reduce-128-byte", bytes128, sizeof bytes128);
  row ("reduce-128-word", words128, sizeof words128);
  row ("reduce-256-byte", bytes256, sizeof bytes256);
  row ("reduce-256-word", words256, sizeof words256);
}
static __attribute__ ((noipa)) void
float_rows (const float *in)
{
  __m128 a = _mm_loadu_ps (in);
  __m128 pairs = _mm_hadd_ps (a, _mm_loadu_ps (in + 4));
  __m256 wide = _mm256_loadu_ps (in);
  __m256 halves = _mm256_permute2f128_ps (wide, _mm256_set1_ps (12), 0x21);
  __m256 b = _mm256_set1_ps (0x1.fffffcp-1f);
  __m256 c = _mm256_set1_ps (-1.0f);
  __m256 separate = _mm256_add_ps (_mm256_mul_ps (wide, b), c);
  __m256 fused = _mm256_fmadd_ps (wide, b, c);
  row ("SSE3", &pairs, sizeof pairs);
  row ("AVX", &halves, sizeof halves);
  row ("mul-add", &separate, sizeof separate);
  row ("FMA", &fused, sizeof fused);
}
static __attribute__ ((noipa)) void
fma_rows (const float *floats, const double *doubles)
{
#define FMA_ROW(type, label, ...) do { \
    type result[] = { __VA_ARGS__ }; \
    row (label, result, sizeof result); \
  } while (0)
#define FMA_BASE(prefix, suffix, a, b, c) \
  prefix##_fmadd_##suffix (a, b, c), prefix##_fmsub_##suffix (a, b, c), \
  prefix##_fnmadd_##suffix (a, b, c), prefix##_fnmsub_##suffix (a, b, c)
#define FMA_PACKED(prefix, suffix, a, b, c) \
  FMA_BASE (prefix, suffix, a, b, c), \
  prefix##_fmaddsub_##suffix (a, b, c), prefix##_fmsubadd_##suffix (a, b, c)
  __m128 a = _mm_loadu_ps (floats), b = _mm_set1_ps (0x1.fffffcp-1f), c = _mm_set1_ps (-1);
  __m128d x = _mm_loadu_pd (doubles), y = _mm_set1_pd (0x1.ffffffffffffep-1), z = _mm_set1_pd (-1);
  __m256 af = _mm256_loadu_ps (floats), bf = _mm256_set1_ps (0x1.fffffcp-1f), cf = _mm256_set1_ps (-1);
  __m256d xd = _mm256_loadu_pd (doubles), yd = _mm256_set1_pd (0x1.ffffffffffffep-1), zd = _mm256_set1_pd (-1);
  FMA_ROW (__m128, "fma-ss", FMA_BASE (_mm, ss, a, b, c));
  FMA_ROW (__m128d, "fma-sd", FMA_BASE (_mm, sd, x, y, z));
  FMA_ROW (__m128, "fma-128-ps", FMA_PACKED (_mm, ps, a, b, c));
  FMA_ROW (__m128d, "fma-128-pd", FMA_PACKED (_mm, pd, x, y, z));
  FMA_ROW (__m256, "fma-256-ps", FMA_PACKED (_mm256, ps, af, bf, cf));
  FMA_ROW (__m256d, "fma-256-pd", FMA_PACKED (_mm256, pd, xd, yd, zd));
#undef FMA_PACKED
#undef FMA_BASE
#undef FMA_ROW
}
static __attribute__ ((noipa)) void
round_rows (const float *in, const double *d)
{
  __m128 a = _mm_loadu_ps (in);
  __m128d b = _mm_loadu_pd (d);
  __m128i cvt = _mm_cvtps_epi32 (a);
  __m128d nearest = _mm_round_pd (b, _MM_FROUND_NINT | _MM_FROUND_NO_EXC);
  __m128 directions[] = { _mm_round_ps (a, _MM_FROUND_CUR_DIRECTION), _mm_floor_ps (a),
                          _mm_ceil_ps (a), _mm_round_ps (a, _MM_FROUND_TO_ZERO) };
  __m256 wide = _mm256_round_ps (_mm256_castps128_ps256 (a), _MM_FROUND_NINT);
  __m128 low = _mm256_castps256_ps128 (wide);
  row ("convert", &cvt, sizeof cvt);
  row ("directions", directions, sizeof directions);
  row ("nearest-pd", &nearest, sizeof nearest);
  row ("nearest-ps", &low, sizeof low);
}
static __attribute__ ((noipa)) void
edge_rows (const float *in, const double *d)
{
  __m128 a = _mm_loadu_ps (in), one = _mm_set1_ps (1);
  __m128i trunc = _mm_cvttps_epi32 (a);
  __m128 sub = _mm_fmsub_ss (one, one, a);
  __m128d excess = _mm_add_pd (_mm_loadu_pd (d), _mm_set1_pd (1));
  row ("truncate", &trunc, sizeof trunc);
  row ("sub-NaN", &sub, sizeof sub);
  row ("x87-add-pd", &excess, sizeof excess);
}

static __attribute__ ((noipa)) int
estimates (const uint32_t input[8])
{
  __m256 x;
  uint32_t r[8], s[8];
  float reciprocal, rsqrt;
  memcpy (&x, input, sizeof x);
  __m256 a = _mm256_rcp_ps (x), b = _mm256_rsqrt_ps (x);
  memcpy (r, &a, sizeof r);
  memcpy (s, &b, sizeof s);
  memcpy (&reciprocal, &r[0], sizeof reciprocal);
  memcpy (&rsqrt, &s[0], sizeof rsqrt);
  return __builtin_fabs (3.0 * reciprocal - 1) <= 0x1.8p-12
    && __builtin_fabs (1.7320508075688772 * rsqrt - 1) <= 0x1.8p-12
    && r[1] == 0xff800000 && s[1] == r[1]
    && r[2] == 0x7f800000 && s[2] == r[2]
    && r[3] == 0 && s[3] == 0 && r[4] == 0x80000000 && s[4] == 0xffc00000
    && s[5] == 0xffc00000 && r[6] == 0x7fc00123 && s[6] == r[6] && r[7] == 0;
}

static __attribute__ ((noipa)) int
estimate_points (const float *in)
{
  __m256 x = _mm256_loadu_ps (in);
  float r[8], s[8];
  uint32_t negative_rsqrt;
  _mm256_storeu_ps (r, _mm256_rcp_ps (x));
  _mm256_storeu_ps (s, _mm256_rsqrt_ps (x));
  memcpy (&negative_rsqrt, &s[4], sizeof negative_rsqrt);
  return __builtin_fabs (2.0 * r[0] - 1) <= 0x1.8p-12
    && __builtin_fabs (1.4142135623730951 * s[0] - 1) <= 0x1.8p-12
    && __builtin_fabs (16.0 * r[3] - 1) <= 0x1.8p-12
    && __builtin_fabs (4.0 * s[3] - 1) <= 0x1.8p-12
    && __builtin_fabs (-7.0 * r[4] - 1) <= 0x1.8p-12 && negative_rsqrt == 0xffc00000;
}

static __attribute__ ((noipa)) void
predicate_rows (const float *f, const double *d)
{
  __m128 a = _mm_loadu_ps (f), b = _mm_set1_ps (1);
  __m128d x = _mm_loadu_pd (d), y = _mm_set1_pd (1);
#define NEGATED(form, a, b) { _mm_cmpnlt_##form (a, b), _mm_cmpnle_##form (a, b), \
                               _mm_cmpngt_##form (a, b), _mm_cmpnge_##form (a, b) }
  __m128 ps[] = NEGATED (ps, a, b), ss[] = NEGATED (ss, a, b);
  __m128d pd[] = NEGATED (pd, x, y), sd[] = NEGATED (sd, x, y);
#undef NEGATED
  row ("negated-ps", ps, sizeof ps);
  row ("negated-ss", ss, sizeof ss);
  row ("negated-pd", pd, sizeof pd);
  row ("negated-sd", sd, sizeof sd);
}

static __attribute__ ((noipa)) void
conversion_rows (const double *d, const float *f)
{
  __m128d a = _mm_loadu_pd (d);
  __m128 b = _mm_loadu_ps (f);
  int scalar[] = { _mm_cvtsd_si32 (a), _mm_cvttsd_si32 (a) };
  __m128i packed[] = { _mm_cvtpd_epi32 (a), _mm_cvttpd_epi32 (a) };
  __m64 narrow[] = { _mm_cvtps_pi16 (b), _mm_cvtps_pi8 (b) };
  _mm_empty ();
  row ("int32-max-sd", scalar, sizeof scalar);
  row ("int32-max-pd", packed, sizeof packed);
  row ("saturate-pi16-pi8", narrow, sizeof narrow);
}

static __attribute__ ((noipa)) void
float_limit_row (const float *f)
{
  __m128 a = _mm_loadu_ps (f);
  int scalar = _mm_cvttss_si32 (a);
  __m128i packed = _mm_cvttps_epi32 (a);
  row ("float-limit-ss", &scalar, sizeof scalar);
  row ("float-limit-ps", &packed, sizeof packed);
}

static __attribute__ ((noipa)) void
ucomi_row (const char *label, const uint32_t *f, const uint64_t *d)
{
  __m128 a, b = _mm_set1_ps (1);
  __m128d x, y = _mm_set1_pd (1);
  memcpy (&a, f, sizeof a);
  memcpy (&x, d, sizeof x);
  feclearexcept (FE_ALL_EXCEPT);
#define UCOMI(form, a, b) _mm_ucomilt_##form (a, b), _mm_ucomile_##form (a, b), \
                          _mm_ucomigt_##form (a, b), _mm_ucomige_##form (a, b)
  int result[] = { UCOMI (ss, a, b), UCOMI (sd, x, y) };
#undef UCOMI
  __asm__ volatile ("" : : "m" (result) : "memory");
  unsigned char invalid = !!fetestexcept (FE_INVALID);
  row (label, &invalid, sizeof invalid);
}

static __attribute__ ((noipa)) void
sticky_row (const double *d)
{
  /* Set x87 invalid directly so the MXCSR copy cannot hide a cleared flag. */
  __asm__ volatile ("fldz; fldz; fdivp; fstp %%st(0)" : : : "st", "st(1)", "memory");
  int result = _mm_cvtsd_si32 (_mm_load_sd (d));
  unsigned short status;
  __asm__ volatile ("fnstsw %0" : "=a" (status) : "m" (result));
  unsigned char invalid = status & 1;
  row ("round-preserves-invalid", &invalid, sizeof invalid);
}

int
main (void)
{
#ifndef EDGES_ONLY
  const int integers[] = { -3, 0x71234567, INT32_MIN, 17, -11, 41, 9, 71 };
  const float floats[] = { 0x1.000002p0f, 2, -3, 4, -5, 9, 0, -0.0f };
  integer_rows (integers);
  lane_rows ((int8_t[]){127, -128, -1, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13,
                        111, -2, -3, -4, -5, -6, -7, -8, -9, -10, -11, -12, 14, 15, 16, 17},
             (int16_t[]){-32768, 32767, -129, 128, 255, 256, -1, 1,
                         -32767, 32760, -130, 129, 254, 257, -2, 2},
             (uint64_t[]){INT64_MAX, UINT64_MAX, UINT64_C (0x0123456789abcdef), UINT64_C (0x8000000000000000)});
  reduction_rows ((uint16_t[]){0xfff1, 0xc183, 0x6d21, 0x0573, 0x7123, 0x8351, 0x1d43, 0x9771,
                               0xfffb, 0x0b85, 0x818f, 0x376d, 0x5557, 0x5fab, 0x7ff9, 0x0149});
  float_rows (floats);
  fma_rows (floats, (double[]){0x1.0000000000001p0, -3, 5, -7});
  if (!estimate_points ((float[]){2, 3, 5, 16, -7, 6, 8, 9}))
    return puts ("additional estimate check failed"), 1;
  const unsigned modes[] = { _MM_ROUND_NEAREST, _MM_ROUND_DOWN, _MM_ROUND_UP, _MM_ROUND_TOWARD_ZERO };
  unsigned saved = _MM_GET_ROUNDING_MODE ();
  for (unsigned i = 0; i < 4; ++i)
    {
      _MM_SET_ROUNDING_MODE (modes[i]);
      if (_MM_GET_ROUNDING_MODE () != modes[i] || (_mm_getcsr () & 0x7f80) != (modes[i] | 0x1f80))
        return puts ("rounding control mismatch"), 1;
      round_rows ((float[]){0.5f, 1.5f, 2.5f, -0.5f}, (double[]){2.5, -0.5});
      if (modes[i] == _MM_ROUND_DOWN || modes[i] == _MM_ROUND_TOWARD_ZERO)
        float_limit_row ((float[]){2147483520.0f, 0x1p31f, -1.5f, 0});
    }
  _MM_SET_ROUNDING_MODE (saved);
  predicate_rows ((float[]){__builtin_nanf (""), 1, 2, -1}, (double[]){__builtin_nan (""), 1});
  conversion_rows ((double[]){2147483647.0, 2147483648.0}, (float[]){40000, -40000, 0x1p32f, 2.5f});
  ucomi_row ("ucomi-quiet-invalid", (uint32_t[4]){0x7fc00001}, (uint64_t[2]){UINT64_C (0x7ff8000000000001)});
  ucomi_row ("ucomi-signaling-invalid", (uint32_t[4]){0x7f800001}, (uint64_t[2]){UINT64_C (0x7ff0000000000001)});
  sticky_row ((double[]){1.5});
#endif
  edge_rows ((float[]){__builtin_nanf ("1"), 3e9f, -3e9f, 1.5f}, (double[]){0x1.002p-53, 0});
  const uint32_t inputs[] = { 0x40400000, 0x80000000, 1, 0x7f800000,
                              0xff800000, 0xbf800000, 0x7f800123, 0x7f7fffff };
  if (!estimates (inputs))
    return puts ("estimate check failed"), 1;
  return 0;
}
