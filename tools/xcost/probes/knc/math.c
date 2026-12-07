#define _GNU_SOURCE
#include <math.h>
#include <sched.h>
#include "knc_vmath.h"
#include "probe.h"

enum { batch = 4096 };
static double scalar = 0.875;
static __knc_vmath_v8df vector = {0.875, 0.9, 0.95, 1., 1.05, 1.1, 1.15, 1.2};
static volatile double scalar_sink;
static volatile __knc_vmath_v8df vector_sink;

/* The memory operand retains one call per iteration with hot, finite inputs. */
#define MEASURE(path, name, input, sink, expression) do { \
  double samples[repeats]; \
  sink = (expression); \
  for (int r = 0; r < repeats; ++r) { \
    double start = now_ns(); \
    for (int i = 0; i < batch; ++i) { \
      __asm__ volatile ("" : "+m" (input)); \
      sink = (expression); \
    } \
    samples[r] = (now_ns() - start) / batch; \
  } \
  report("libm." path "." #name, samples); \
} while (0)

#define SCALAR(fn, ...) MEASURE("x87", fn, scalar, scalar_sink, fn(scalar, ##__VA_ARGS__))
#define VECTOR(fn, ...) MEASURE("v8df", fn, vector, vector_sink, \
                                 __knc_vmath_##fn##_8(vector, ##__VA_ARGS__))
#define BOTH(fn) do { SCALAR(fn); VECTOR(fn); } while (0)

int main(void)
{
  setvbuf(stdout, NULL, _IOLBF, 0);
  printf("MATH cpu=%d\n", sched_getcpu());
  __knc_vmath_v8df exponent = {1.25, 1.25, 1.25, 1.25, 1.25, 1.25, 1.25, 1.25};
  BOTH(exp); BOTH(log); BOTH(sin); BOTH(cos); BOTH(erf); BOTH(expm1);
  SCALAR(pow, 1.25);
  VECTOR(pow, exponent);
  SCALAR(sqrt);
  return 0;
}
