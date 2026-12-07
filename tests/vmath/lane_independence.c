/* S15-18 / ADR-0014 Amendment 2 point 7: the lane-independence contract of libknc_vmath's by-value
   entry points, for each one. With random lanes (finite values of all magnitudes, now and then a
   zero, an infinity or a NaN) and random masks:
     1. lane i of f (x) equals lane i of f (every lane set to x[i]), bit for bit;
     2. an active lane of f_m (x, mask) equals lane i of f (x), bit for bit;
     3. an inactive lane of f_m (x, mask) is the first argument's lane, bit for bit.
   The calls go through volatile pointers so that the const attribute lets GCC fold none of them.
   Run: lane_independence [rounds] (default 2000). Prints FAIL lines and exits 1 on any mismatch. */
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "knc_vmath.h"

static uint64_t state = 0x9e3779b97f4a7c15ull;
static uint64_t next(void)
{
  state ^= state << 13; state ^= state >> 7; state ^= state << 17;
  return state;
}
static double unit(void) { return (next() >> 11) * (1.0 / 9007199254740992.0); }

/* A random value: sign, magnitude 2^-30 .. 2^30, with a few special values. */
static double sample(void)
{
  unsigned pick = next() % 32;
  if (pick == 0) return 0.0;
  if (pick == 1) return -0.0;
  if (pick == 2) return __builtin_inf();
  if (pick == 3) return -__builtin_inf();
  if (pick == 4) return __builtin_nan("");
  double v = (1.0 + unit()) * __builtin_ldexp(1.0, (int) (next() % 61) - 30);
  if (pick < 12) v = unit() * 2 - 1;
  return next() & 1 ? -v : v;
}

static unsigned long checked, failures;


/* Negative control: -DNEGATIVE_CONTROL flips one bit of one lane of every unmasked result, which
   the test must then report as FAIL. */
#ifdef NEGATIVE_CONTROL
#define CORRUPT(lane) lane ^= 1;
#else
#define CORRUPT(lane)
#endif

typedef __knc_vmath_v16sf v16;
typedef __knc_vmath_v8df v8;

/* One test per entry point. ARITY 1 or 2; MASKED 0 for the six core entry points, which have no _m. */
#define TEST(name, lanes, vector, word, scalar, arity, masked) \
  static void test_##name##_##lanes(unsigned rounds) \
  { \
    vector (*volatile f1)(vector) = (void *) __knc_vmath_##name##_##lanes; \
    vector (*volatile f2)(vector, vector) = (void *) __knc_vmath_##name##_##lanes; \
    vector (*volatile m1)(vector, unsigned) = (void *) MASKED_##masked(name, lanes, 1); \
    vector (*volatile m2)(vector, vector, unsigned) = (void *) MASKED_##masked(name, lanes, 2); \
    for (unsigned r = 0; r < rounds; r++) \
      { \
        union { vector v; word w[lanes]; } a, b, plain, part, whole; \
        for (int i = 0; i < lanes; i++) \
          { \
            scalar s = (scalar) sample (), t = (scalar) sample (); \
            memcpy (&a.w[i], &s, sizeof s); memcpy (&b.w[i], &t, sizeof t); \
          } \
        unsigned mask = (unsigned) next () & ((1u << lanes) - 1); \
        if (r % 8 == 0) mask = r % 16 == 0 ? 0 : (1u << lanes) - 1; \
        plain.v = arity == 1 ? f1 (a.v) : f2 (a.v, b.v); \
        CORRUPT (plain.w[lanes / 2]) \
        if (masked) part.v = arity == 1 ? m1 (a.v, mask) : m2 (a.v, b.v, mask); \
        for (int i = 0; i < lanes; i++) \
          { \
            union { vector v; word w[lanes]; } xa, xb; \
            for (int j = 0; j < lanes; j++) { xa.w[j] = a.w[i]; xb.w[j] = b.w[i]; } \
            whole.v = arity == 1 ? f1 (xa.v) : f2 (xa.v, xb.v); \
            checked++; \
            if (plain.w[i] != whole.w[i]) \
              { failures++; printf ("FAIL " #name "_" #lanes " lane %d depends on other lanes\n", i); } \
            if (masked) \
              { \
                word want = (mask >> i & 1) ? plain.w[i] : a.w[i]; \
                if (part.w[i] != want) \
                  { failures++; printf ("FAIL " #name "_" #lanes "_m lane %d mask %x\n", i, mask); } \
              } \
          } \
      } \
  }
#define MASKED_0(name, lanes, n) 0
#define MASKED_1(name, lanes, n) __knc_vmath_##name##_##lanes##_m

TEST(expf, 16, v16, uint32_t, float, 1, 0)
TEST(logf, 16, v16, uint32_t, float, 1, 0)
TEST(powf, 16, v16, uint32_t, float, 2, 0)
TEST(exp, 8, v8, uint64_t, double, 1, 0)
TEST(log, 8, v8, uint64_t, double, 1, 0)
TEST(pow, 8, v8, uint64_t, double, 2, 0)
TEST(sinf, 16, v16, uint32_t, float, 1, 1)
TEST(cosf, 16, v16, uint32_t, float, 1, 1)
TEST(tanf, 16, v16, uint32_t, float, 1, 1)
TEST(log10f, 16, v16, uint32_t, float, 1, 1)
TEST(atanf, 16, v16, uint32_t, float, 1, 1)
TEST(atan2f, 16, v16, uint32_t, float, 2, 1)
TEST(sinhf, 16, v16, uint32_t, float, 1, 1)
TEST(coshf, 16, v16, uint32_t, float, 1, 1)
TEST(tanhf, 16, v16, uint32_t, float, 1, 1)
TEST(sin, 8, v8, uint64_t, double, 1, 1)
TEST(cos, 8, v8, uint64_t, double, 1, 1)
TEST(tan, 8, v8, uint64_t, double, 1, 1)
TEST(log10, 8, v8, uint64_t, double, 1, 1)
TEST(atan2, 8, v8, uint64_t, double, 2, 1)
TEST(sinh, 8, v8, uint64_t, double, 1, 1)
TEST(cosh, 8, v8, uint64_t, double, 1, 1)
TEST(tanh, 8, v8, uint64_t, double, 1, 1)
TEST(acosf, 16, v16, uint32_t, float, 1, 1)
TEST(asinf, 16, v16, uint32_t, float, 1, 1)
TEST(cbrtf, 16, v16, uint32_t, float, 1, 1)
TEST(erff, 16, v16, uint32_t, float, 1, 1)
TEST(erfcf, 16, v16, uint32_t, float, 1, 1)
TEST(exp2f, 16, v16, uint32_t, float, 1, 1)
TEST(exp10f, 16, v16, uint32_t, float, 1, 1)
TEST(expm1f, 16, v16, uint32_t, float, 1, 1)
TEST(log1pf, 16, v16, uint32_t, float, 1, 1)
TEST(log2f, 16, v16, uint32_t, float, 1, 1)
TEST(hypotf, 16, v16, uint32_t, float, 2, 1)
TEST(acos, 8, v8, uint64_t, double, 1, 1)
TEST(asin, 8, v8, uint64_t, double, 1, 1)
TEST(cbrt, 8, v8, uint64_t, double, 1, 1)
TEST(erf, 8, v8, uint64_t, double, 1, 1)
TEST(erfc, 8, v8, uint64_t, double, 1, 1)
TEST(exp2, 8, v8, uint64_t, double, 1, 1)
TEST(exp10, 8, v8, uint64_t, double, 1, 1)
TEST(expm1, 8, v8, uint64_t, double, 1, 1)
TEST(log1p, 8, v8, uint64_t, double, 1, 1)
TEST(log2, 8, v8, uint64_t, double, 1, 1)
TEST(hypot, 8, v8, uint64_t, double, 2, 1)

int main(int argc, char **argv)
{
  unsigned rounds = argc > 1 ? (unsigned) atoi(argv[1]) : 2000;
  test_expf_16(rounds);
  test_logf_16(rounds);
  test_powf_16(rounds);
  test_exp_8(rounds);
  test_log_8(rounds);
  test_pow_8(rounds);
  test_sinf_16(rounds);
  test_cosf_16(rounds);
  test_tanf_16(rounds);
  test_log10f_16(rounds);
  test_atanf_16(rounds);
  test_atan2f_16(rounds);
  test_sinhf_16(rounds);
  test_coshf_16(rounds);
  test_tanhf_16(rounds);
  test_sin_8(rounds);
  test_cos_8(rounds);
  test_tan_8(rounds);
  test_log10_8(rounds);
  test_atan2_8(rounds);
  test_sinh_8(rounds);
  test_cosh_8(rounds);
  test_tanh_8(rounds);
  test_acosf_16(rounds);
  test_asinf_16(rounds);
  test_cbrtf_16(rounds);
  test_erff_16(rounds);
  test_erfcf_16(rounds);
  test_exp2f_16(rounds);
  test_exp10f_16(rounds);
  test_expm1f_16(rounds);
  test_log1pf_16(rounds);
  test_log2f_16(rounds);
  test_hypotf_16(rounds);
  test_acos_8(rounds);
  test_asin_8(rounds);
  test_cbrt_8(rounds);
  test_erf_8(rounds);
  test_erfc_8(rounds);
  test_exp2_8(rounds);
  test_exp10_8(rounds);
  test_expm1_8(rounds);
  test_log1p_8(rounds);
  test_log2_8(rounds);
  test_hypot_8(rounds);
  printf("%s: %lu lane checks, %lu failures\n", failures ? "FAIL" : "PASS", checked, failures);
  return failures != 0;
}
