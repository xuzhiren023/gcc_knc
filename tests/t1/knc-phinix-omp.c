// S16-82: the pragma requires explicit -fopenmp.  The autopar variant
// exercises a compiler-generated parallel region without -fopenmp.
#ifdef KNC_PHINIX_AUTOPAR

__attribute__ ((noipa)) static void
fill (unsigned *out, unsigned n, unsigned seed)
{
  for (unsigned i = 0; i < n; ++i)
    out[i] = seed ^ (3u * i);
}

int
main (void)
{
  enum { count = 4096 };
  static unsigned result[count];
  fill (result, count, 7);
  for (unsigned i = 0; i < count; ++i)
    if (result[i] != (7u ^ (3u * i)))
      return 1;
  return 0;
}

#else
#include <stdio.h>

int
main (void)
{
  double s = 0;
#pragma omp parallel for reduction(+:s)
  for (int i = 0; i < 1000; i++)
    s += i;
  printf ("%g\n", s);
  return 0;
}
#endif
