/* libgomp: OMP_PLACES='{0}:8' OMP_PROC_BIND=spread ./a.out on a machine with 8+ CPUs (LP64).
   The 3-thread team leaves an old thread off its places; team.c then does diff = -affinity_count
   with affinity_count unsigned, so gomp_managed_threads gains about 2^32, and from then on every
   wait spins only the throttled count and sleeps in futex ("after" is much slower than "before").
   Checked on the S15-60 host harness (4, 4, 3, 4: managed 3, 3, 2^32+2, 2^33+3); not run on Linux.  */
#include <omp.h>
#include <stdio.h>
static double us_per_region (void)
{
  double t = omp_get_wtime ();
  for (int i = 0; i < 10000; i++)
    {
#pragma omp parallel num_threads (4)
      ;
    }
  return (omp_get_wtime () - t) * 100;
}
int main (void)
{
  double before = us_per_region ();
#pragma omp parallel num_threads (3)
  ;
  printf ("4-thread region: before %.2f us, after %.2f us\n", before, us_per_region ());
  return 0;
}
