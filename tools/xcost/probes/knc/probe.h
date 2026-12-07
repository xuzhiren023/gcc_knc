#include <stdio.h>
#include <stdlib.h>
#include <time.h>

enum { repeats = 9 };

static void require(int pass, const char *message)
{
  if (!pass) {
    fprintf(stderr, "probe failed: %s\n", message);
    exit(2);
  }
}

static inline double now_ns(void)
{
  struct timespec ts;
  require(clock_gettime(CLOCK_MONOTONIC, &ts) == 0, "clock");
  return ts.tv_sec * 1e9 + ts.tv_nsec;
}

static int order(const void *a, const void *b)
{
  double x = *(const double *)a, y = *(const double *)b;
  return (x > y) - (x < y);
}

static inline void report(const char *key, double samples[repeats])
{
  qsort(samples, repeats, sizeof *samples, order);
  printf("COST %s %.3f %.3f %.3f\n", key,
         samples[0], samples[repeats / 2], samples[repeats - 1]);
}
