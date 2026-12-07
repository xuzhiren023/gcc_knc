// S15-122 / ADR-0014 point 2: the functions loops still called scalar after
// v1b (S15-120 census).  A loop of double atan, or of acosh, asinh or atanh
// on floats or doubles, calls its libknc_vmath entry point.  An explicit
// sincos () or sincosf () call whose argument is read from memory the loop
// may write reaches the vectorizer as one cexpi (a const argument is folded
// into separate sin and cos calls instead, as in knc-vmath-v1b.c); its two
// parts become the sin and cos entry points, whether the results go to two
// arrays or to locals that the loop combines.
// options: -O2 -march=knc -fno-math-errno
// scan-asm-func vmath_atan: \bcall\s+__knc_vmath_atan_8\b
// scan-asm-func vmath_acoshf: \bcall\s+__knc_vmath_acoshf_16\b
// scan-asm-func vmath_asinhf: \bcall\s+__knc_vmath_asinhf_16\b
// scan-asm-func vmath_atanhf: \bcall\s+__knc_vmath_atanhf_16\b
// scan-asm-func vmath_acosh: \bcall\s+__knc_vmath_acosh_8\b
// scan-asm-func vmath_asinh: \bcall\s+__knc_vmath_asinh_8\b
// scan-asm-func vmath_atanh: \bcall\s+__knc_vmath_atanh_8\b
// scan-asm-func sincos_arrays: \bcall\s+__knc_vmath_sin_8\b
// scan-asm-func sincos_arrays: \bcall\s+__knc_vmath_cos_8\b
// scan-asm-func sincos_locals: \bcall\s+__knc_vmath_sin_8\b
// scan-asm-func sincos_locals: \bcall\s+__knc_vmath_cos_8\b
// scan-asm-func sincosf_arrays: \bcall\s+__knc_vmath_sinf_16\b
// scan-asm-func sincosf_arrays: \bcall\s+__knc_vmath_cosf_16\b
// scan-asm-func sincosf_locals: \bcall\s+__knc_vmath_sinf_16\b
// scan-asm-func sincosf_locals: \bcall\s+__knc_vmath_cosf_16\b
#define _GNU_SOURCE
#include <math.h>

#define LOOP1(name, type) \
  void \
  vmath_##name (type *restrict out, const type *restrict in, int n) \
  { \
    for (int i = 0; i < n; i++) \
      out[i] = name (in[i]); \
  }

/* The census's shape: no restrict, so the loop is versioned for alias.  */
#define SINCOS_ARRAYS(name, type) \
  void \
  name##_arrays (type *x, type *s, type *c, int n) \
  { \
    for (int i = 0; i < n; i++) \
      name (x[i], s + i, c + i); \
  }

#define SINCOS_LOCALS(name, type) \
  void \
  name##_locals (type *restrict x, type *restrict y, int n) \
  { \
    for (int i = 0; i < n; i++) \
      { \
	type s, c; \
	name (x[i], &s, &c); \
	y[i] = s * c + x[i]; \
      } \
  }

LOOP1 (atan, double)
LOOP1 (acoshf, float)
LOOP1 (asinhf, float)
LOOP1 (atanhf, float)
LOOP1 (acosh, double)
LOOP1 (asinh, double)
LOOP1 (atanh, double)
SINCOS_ARRAYS (sincos, double)
SINCOS_LOCALS (sincos, double)
SINCOS_ARRAYS (sincosf, float)
SINCOS_LOCALS (sincosf, float)
