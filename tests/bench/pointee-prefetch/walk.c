/* S16-272 card kernel: a pointer walk over objects larger than L2, as in C1's
   residual-block walk.  Build the new arm with the compiler under test and
   -O2 -march=knc --param=knc-pointee-prefetch=1 (the pass is off by default),
   the base arm without the param; the lead runs both on the card.
   usage: walk.mic [--rounds R]
   The pointer array ends at a page end followed by a PROT_NONE page: a
   missing index clamp crashes (SIGSEGV).  Prints "checksum=<hex>" (must be identical for both builds) and per-round
   seconds for the walk.  Exit 0 when the checksum matches the scalar
   reference computed in the same run, 1 otherwise.  */
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/mman.h>
#include <unistd.h>
#include <string.h>
#include <time.h>

#define NOBJ (1L << 19)            /* 512Ki objects x 96 bytes = 48 MiB > L2 */

struct obj { double v[12]; };

__attribute__ ((noinline)) double
walk (struct obj **a, long n)
{
  double s = 0;
  for (long i = 0; i < n; ++i)
    {
      struct obj *p = a[i];
      s += p->v[0] * p->v[1] + p->v[11];
    }
  return s;
}

__attribute__ ((noinline)) double
walk_ptr (struct obj **a, struct obj **end)
{
  double s = 0;
  for (struct obj **q = a; q != end; ++q)
    {
      struct obj *p = *q;
      s += p->v[0] * p->v[1] + p->v[11];
    }
  return s;
}

static double
now (void)
{
  struct timespec t;
  clock_gettime (CLOCK_MONOTONIC, &t);
  return t.tv_sec + 1e-9 * t.tv_nsec;
}

int
main (int argc, char **argv)
{
  int rounds = argc > 2 && !strcmp (argv[1], "--rounds") ? atoi (argv[2]) : 7;
  struct obj *pool = malloc (NOBJ * sizeof *pool);
  /* The pointer array ends exactly at a page end and the next page is
     PROT_NONE, so an unguarded load of a[i+d] past the end faults.  */
  long page = sysconf (_SC_PAGESIZE);
  size_t bytes = ((NOBJ * sizeof (struct obj *) + page - 1) / page) * page;
  char *map = mmap (0, bytes + page, PROT_READ | PROT_WRITE,
		    MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
  if (map == MAP_FAILED || mprotect (map + bytes, page, PROT_NONE))
    return 2;
  struct obj **a = (struct obj **) (map + bytes - NOBJ * sizeof (struct obj *));
  if (!pool)
    return 2;
  for (long i = 0; i < NOBJ; ++i)
    for (int k = 0; k < 12; ++k)
      pool[i].v[k] = (double) ((i * 7 + k) & 15);
  /* Shuffle the pointers so pointees are not in memory order.  */
  uint64_t x = 88172645463325252ull;
  for (long i = 0; i < NOBJ; ++i)
    a[i] = pool + i;
  for (long i = NOBJ - 1; i > 0; --i)
    {
      x ^= x << 13; x ^= x >> 7; x ^= x << 17;
      long j = x % (i + 1);
      struct obj *t = a[i]; a[i] = a[j]; a[j] = t;
    }
  double ref = 0;
  for (long i = 0; i < NOBJ; ++i)
    {
      volatile struct obj *p = a[i];
      ref += p->v[0] * p->v[1] + p->v[11];
    }
  double s = 0;
  for (int r = 0; r < rounds; ++r)
    {
      double t0 = now ();
      s = walk (a, NOBJ);
      /* The pointer walk over the same guarded array: same sum.  */
      if (walk_ptr (a, a + NOBJ) != s)
	return 1;
      printf ("round %d %.6f s\n", r, now () - t0);
    }
  uint64_t bits;
  memcpy (&bits, &s, 8);
  printf ("checksum=%016llx\n", (unsigned long long) bits);
  return s == ref ? 0 : 1;
}
