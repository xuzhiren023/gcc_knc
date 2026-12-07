/* The cheap phase bypasses a straight-line sequence of calls.  Keep the
   callee opaque when compiling the loop so both paths share one static price.  */
extern unsigned periodic_value (unsigned) __attribute__ ((const, nothrow));

static inline unsigned
periodic_row (unsigned x)
{
  if (x)
    {
      x = periodic_value (x);
      x = periodic_value (x);
      x = periodic_value (x);
      x = periodic_value (x);
      x = periodic_value (x);
      x = periodic_value (x);
      x = periodic_value (x);
      x = periodic_value (x);
    }
  return x;
}

#ifdef PROBE_LOOP

void
periodic_work (unsigned *restrict out, const unsigned *restrict in, unsigned n)
{
  for (unsigned i = 0; i < n; ++i)
    out[i] = periodic_row (in[i]) ^ i;
}

#else

#include <stdio.h>
#include <unistd.h>

extern void periodic_work (unsigned *, const unsigned *, unsigned);
extern void __real___knc_GOMP_parallel (void (*) (void *), void *, unsigned, unsigned);

enum { phases = 4, rows = 512, cycles = 12 };
static unsigned inputs[phases][rows], out[rows], workers;

unsigned
periodic_value (unsigned x)
{
  for (unsigned i = 0; i < 4096; ++i)
    x = (x ^ (x >> 13)) * 33u + 1;
  return x;
}

void
__wrap___knc_GOMP_parallel (void (*body) (void *), void *data,
                           unsigned count, unsigned flags)
{
  workers = count;
  __real___knc_GOMP_parallel (body, data, count, flags);
}

int
main (void)
{
  unsigned expected[phases];
  for (unsigned phase = 0; phase < phases; ++phase)
    {
      expected[phase] = periodic_row (phase);
      for (unsigned i = 0; i < rows; ++i)
        inputs[phase][i] = phase;
    }

  for (unsigned visit = 0; visit < phases * cycles; ++visit)
    {
      unsigned phase = visit % phases;
      for (unsigned i = 0; i < rows; ++i)
        out[i] = ~(expected[phase] ^ i);
      periodic_work (out, inputs[phase], rows);
      for (unsigned i = 0; i < rows; ++i)
        if (out[i] != (expected[phase] ^ i))
          {
            printf ("visit=%u row=%u got=%u expected=%u\n",
                    visit + 1, i, out[i], expected[phase] ^ i);
            return 1;
          }
      if (workers > 1)
        {
          printf ("first fork on visit=%u workers=%u results exact\n",
                  visit + 1, workers);
          return 0;
        }
      if (visit == 0)
        usleep (1000);
    }
  printf ("no fork in %u visits, results exact\n", phases * cycles);
  return 1;
}

#endif
