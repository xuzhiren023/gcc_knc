#include <stddef.h>
#include <stdint.h>

#define ELEMENTS (64u << 20)

__attribute__ ((noipa)) uint32_t
omp_signed (const uint32_t *x, const int32_t *col)
{
  uint32_t s = 0;
#pragma omp parallel for reduction(^:s) schedule(static)
  for (int i = 0; i < (int) ELEMENTS; ++i)
    s ^= x[col[i]];
  return s;
}

__attribute__ ((noipa)) uint32_t
omp_unsigned (const uint32_t *x, const uint32_t *col)
{
  uint32_t s = 0;
#pragma omp parallel for reduction(^:s) schedule(static)
  for (size_t i = 0; i < ELEMENTS; ++i)
    s ^= x[col[i]];
  return s;
}

__attribute__ ((noipa)) uint32_t
auto_signed (const uint32_t *x, const int32_t *col, int n)
{
  uint32_t s = 0;
  for (int i = 0; i < n; ++i)
    s ^= x[col[i]];
  return s;
}

__attribute__ ((noipa)) uint32_t
auto_unsigned (const uint32_t *x, const uint32_t *col, size_t n)
{
  uint32_t s = 0;
  for (size_t i = 0; i < n; ++i)
    s ^= x[col[i]];
  return s;
}

#ifdef RUN_CARD
#include <inttypes.h>
#include <omp.h>
#include <stdio.h>
#include <stdlib.h>

#ifdef RUN_AUTOPAR
static unsigned forks;
extern void __real_GOMP_parallel (void (*) (void *), void *, unsigned, unsigned);

void
__wrap_GOMP_parallel (void (*worker) (void *), void *data, unsigned threads,
                      unsigned flags)
{
  ++forks;
  __real_GOMP_parallel (worker, data, threads, flags);
}
#endif

static uint32_t
value (uint32_t i)
{
  uint32_t mixed = i * UINT32_C (2654435761);
  return mixed ^ (mixed >> 13);
}

int
main (int argc, char **argv)
{
#ifdef RUN_AUTOPAR
  const size_t n = ELEMENTS / 64;
  if (omp_get_thread_limit () != 1)
    return 2;
#else
  const size_t n = ELEMENTS;
#endif
  if (argc != 2)
    return 2;
  uint32_t *x, *col, expected = 0;
  if (posix_memalign ((void **) &x, 64, n * sizeof (*x))
      || posix_memalign ((void **) &col, 64, n * sizeof (*col)))
    return 2;

  int workers;
#pragma omp parallel
#pragma omp single
  workers = omp_get_num_threads ();
  if (workers != atoi (argv[1]))
    {
      fprintf (stderr, "expected %s workers, got %d\n", argv[1], workers);
      return 2;
    }

#pragma omp parallel for reduction(^:expected) schedule(static)
  for (size_t i = 0; i < n; ++i)
    {
      uint64_t stream = i * UINT64_C (0x9e3779b97f4a7c15);
      uint32_t key = (stream >> 20) % n;
      x[i] = value (i);
      col[i] = key;
      expected ^= value (key);
    }

#ifdef RUN_AUTOPAR
  for (int sign = 0; sign < 2; ++sign)
    {
      unsigned before = forks;
      uint32_t got = sign ? auto_signed (x, (const int32_t *) col, n)
                          : auto_unsigned (x, col, n);
      printf ("autopar index=%s forks=%u got=%08" PRIx32 " expected=%08" PRIx32 "\n",
              sign ? "signed" : "unsigned", forks - before, got, expected);
      if (got != expected || forks - before != 1)
        return 1;
    }
#else
  for (int r = 0; r < 5; ++r)
    for (int sign = 0; sign < 2; ++sign)
      {
        double start = omp_get_wtime ();
        uint32_t got = sign ? omp_signed (x, (const int32_t *) col)
                            : omp_unsigned (x, col);
        double elapsed = omp_get_wtime () - start;
        printf ("workers=%d index=%s sample=%d seconds=%.8f got=%08" PRIx32
                " expected=%08" PRIx32 "\n",
                workers, sign ? "signed" : "unsigned", r, elapsed, got, expected);
        if (got != expected)
          return 1;
      }
#endif

  free (col);
  free (x);
  return 0;
}
#endif
