/* S16-81: selected by tools/option_compat.py.  No default T1 case.  */
#if defined (AUDIT_VECTOR)
void
axpy (float *restrict y, const float *restrict x, float a, int n)
{
  for (int i = 0; i < n; ++i)
    y[i] += a * x[i];
}

void
axpy_split (float *restrict y, const float *restrict x, float a, int n)
{
  for (int i = 0; i < n; ++i)
    {
      float t = a * x[i];
      y[i] = y[i] + t;
    }
}

void
slp (float *restrict y, const float *restrict x)
{
  y = __builtin_assume_aligned (y, 64);
  x = __builtin_assume_aligned (x, 64);
#define SCALE(I) y[I] = x[I] * 3
  SCALE (0);  SCALE (1);  SCALE (2);  SCALE (3);
  SCALE (4);  SCALE (5);  SCALE (6);  SCALE (7);
  SCALE (8);  SCALE (9);  SCALE (10); SCALE (11);
  SCALE (12); SCALE (13); SCALE (14); SCALE (15);
#undef SCALE
}

float
explicit_fma (float a, float b, float c)
{
  return __builtin_fmaf (a, b, c);
}

#elif defined (AUDIT_FUNCTION_OPTIONS)
#if defined (FUNCTION_PRAGMA)
#pragma GCC push_options
#pragma GCC optimize ("unsafe-math-optimizations")
#define FUNCTION_OPTIONS
#elif defined (FUNCTION_ATTRIBUTE)
#define FUNCTION_OPTIONS __attribute__ ((optimize ("unsafe-math-optimizations")))
#elif defined (FUNCTION_VERY_CHEAP)
#define FUNCTION_OPTIONS \
  __attribute__ ((optimize ("unsafe-math-optimizations", "vect-cost-model=very-cheap")))
#else
#define FUNCTION_OPTIONS
#endif

FUNCTION_OPTIONS void
alias_axpy (float *y, const float *x, float a, int n)
{
  for (int i = 0; i < n; ++i)
    y[i] += a * x[i];
}

FUNCTION_OPTIONS void
stride_scale (double *restrict y, const double *restrict x, double a, long s, int n)
{
  for (int i = 0; i < n; ++i)
    y[i * s] = a * x[i * s];
}

/* Volatile copies keep the callee between the generic and KNC -O2 inline
   size limits.  Keep the out-of-line copy to avoid called-once inlining.  */
FUNCTION_OPTIONS static inline __attribute__ ((used)) void
copy_volatile (volatile unsigned *out, const volatile unsigned *in)
{
#define COPY(I) out[I] = in[I]
#define COPY_TEN(I) \
  COPY (I); COPY (I + 1); COPY (I + 2); COPY (I + 3); COPY (I + 4); \
  COPY (I + 5); COPY (I + 6); COPY (I + 7); COPY (I + 8); COPY (I + 9)
  COPY_TEN (0); COPY_TEN (10); COPY_TEN (20);
  COPY_TEN (30); COPY_TEN (40); COPY_TEN (50);
  COPY_TEN (60); COPY_TEN (70); COPY_TEN (80);
  COPY_TEN (90); COPY_TEN (100); COPY_TEN (110);
  COPY_TEN (120); COPY_TEN (130); COPY_TEN (140); COPY_TEN (150);
#undef COPY_TEN
#undef COPY
}

FUNCTION_OPTIONS void
inline_caller (volatile unsigned *out, const volatile unsigned *in)
{
  copy_volatile (out, in);
}

#if defined (FUNCTION_PRAGMA)
#pragma GCC pop_options
#endif
#undef FUNCTION_OPTIONS

#elif defined (AUDIT_PREFETCH)
void
stream (float *restrict y, const float *restrict x, float a, unsigned long n)
{
  for (unsigned long i = 0; i < n; ++i)
    y[i] = a * x[i];
}

void
stream_rows (float *restrict y, const float *restrict x, float a, unsigned long n)
{
  for (unsigned long i = 0; i < n; ++i)
    y[16 * i] = a * x[16 * i];
}

double
indirect (const double *data, const int *index, const double *weights, int n)
{
  double sum = 0;
  for (int i = 0; i < n; ++i)
    sum += data[index[i]] * weights[i];
  return sum;
}

void
indexed (double *restrict dst, const double *restrict src,
         const int *restrict index, long n)
{
  for (long i = 0; i < n; ++i)
    dst[i] = src[index[i]];
}

#elif defined (AUDIT_LDIST)
void
copy_vectors (int *restrict dst, const int *restrict src, int n)
{
  for (int i = 0; i < n; ++i)
    dst[i] = src[i];
}

#elif defined (AUDIT_AUTOPAR)
__attribute__ ((noipa)) void
fill (unsigned *out, unsigned n, unsigned seed)
{
  for (unsigned i = 0; i < n; ++i)
    out[i] = seed ^ (3u * i);
}

void
alias_guard (double *out, const double *in, long rows, long cols)
{
  for (long i = 1; i < rows - 1; ++i)
    for (long j = 1; j < cols - 1; ++j)
      out[i * cols + j] = 0.2 * (in[i * cols + j] + in[i * cols + j - 1]
                               + in[i * cols + j + 1]
                               + in[(i + 1) * cols + j]
                               + in[(i - 1) * cols + j]);
}

float
sum (const float *a, int n)
{
  float value = 0;
  for (int i = 0; i < n; ++i)
    value += a[i];
  return value;
}

#elif defined (AUDIT_MATH)
#define _GNU_SOURCE
#include <math.h>

void
exponential (float *restrict y, const float *restrict x, int n)
{
  for (int i = 0; i < n; ++i)
    y[i] = __builtin_expf (x[i]);
}

void
error_function (double *restrict y, const double *restrict x, int n)
{
  for (int i = 0; i < n; ++i)
    y[i] = __builtin_erf (x[i]);
}

void
error_complement (double *restrict y, const double *restrict x, int n)
{
  for (int i = 0; i < n; ++i)
    y[i] = __builtin_erfc (x[i]);
}

/* Use the library spelling so the vectorizer has a combined call to split.  */
void
sine_cosine (double *s, double *c, double *x, int n)
{
  for (int i = 0; i < n; ++i)
    sincos (x[i], s + i, c + i);
}

#elif defined (AUDIT_RECIP)
/* Vector expressions also probe the backend when loop vectorization is off. */
typedef float v16sf __attribute__ ((vector_size (64)));
typedef double v8df __attribute__ ((vector_size (64)));

v16sf
divide (v16sf x, v16sf y)
{
  return x / y;
}

v8df
divide_double (v8df x, v8df y)
{
  return x / y;
}

void
root (float *restrict y, const float *restrict x, int n)
{
  for (int i = 0; i < n; ++i)
    y[i] = __builtin_sqrtf (x[i]);
}

void
root_double (double *restrict y, const double *restrict x, int n)
{
  for (int i = 0; i < n; ++i)
    y[i] = 1.0 / __builtin_sqrt (x[i]);
}

void
reciprocal_root (float *restrict y, const float *restrict x, int n)
{
  for (int i = 0; i < n; ++i)
    y[i] = 1.0f / __builtin_sqrtf (x[i]);
}

float
shared_divisor (float a, float b, float c, float d)
{
  return a / d + b / d + c / d;
}

#elif defined (AUDIT_OMP)
void
user_parallel (unsigned *out, unsigned n)
{
  #pragma omp parallel for
  for (unsigned i = 0; i < n; ++i)
    out[i] = i * 3u;
}
#endif
