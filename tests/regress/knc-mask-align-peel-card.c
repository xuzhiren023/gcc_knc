/* Compile the T1 kernel separately at -O3 -march=knc and this driver at -O0.  */
#define _GNU_SOURCE 1
#include <stdio.h>
#include <sys/mman.h>
#include <unistd.h>

#define KNC_PEEL_DRIVER 1
#include "../t1/knc-mask-align-peel.c"

int
main (void)
{
  long page = sysconf (_SC_PAGESIZE);
  if (page < (PEEL_LONG_N + 1) * (long) sizeof (float) || page % 64 != 0)
    return 2;

  char *region = mmap (NULL, 2 * page, PROT_READ | PROT_WRITE,
                       MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
  if (region == MAP_FAILED || munmap (region + page, page) != 0)
    {
      perror ("S15-54 guard page setup");
      return 2;
    }

  float *a = (float *) (region + page) - PEEL_LONG_N;
  a[-1] = -123.0f;
  for (int i = 0; i < PEEL_LONG_N; ++i)
    a[i] = i * 0.25f;
  peel_long (a);

  if (a[-1] != -123.0f)
    {
      fputs ("S15-54 wrote before the array\n", stderr);
      return 1;
    }
  for (int i = 0; i < PEEL_LONG_N; ++i)
    if (a[i] != (i * 0.25f) * (i * 0.25f))
      {
        fprintf (stderr, "S15-54 mismatch at %d: %g\n", i, (double) a[i]);
        return 1;
      }

  if (munmap (region, page) != 0)
    return 2;
  puts ("S15-54 page-end PASS");
  return 0;
}
