/* S15-86 card check: the place and place partition of every thread in a sequence of non-nested
   teams (the S15-85 probe's sizes, then shrink and grow), one line per thread:
   "r=<region> n=<size> t=<thread> place=<num> part=<first>+<len>".  run.sh compares the output of
   two libgomp builds under the same environment; it must be the same.  */
#include <omp.h>
#include <stdio.h>

#define MAXT 256

int
main (void)
{
  static const int order[] = { 16, 240, 16, 60, 60, 240, 120, 60, 16, 240 };
  static int place[MAXT], first[MAXT], len[MAXT];
  int r, t, nr = sizeof order / sizeof order[0];

  for (r = 0; r < nr; r++)
    {
      int n = order[r];
#pragma omp parallel num_threads (n)
      {
        int me = omp_get_thread_num (), nums[MAXT];
        place[me] = omp_get_place_num ();
        len[me] = omp_get_partition_num_places ();
        if (len[me] > MAXT)
          len[me] = -1;
        else if (len[me] > 0)
          omp_get_partition_place_nums (nums);
        first[me] = len[me] > 0 ? nums[0] : -1;
      }
      for (t = 0; t < n; t++)
        printf ("r=%d n=%d t=%d place=%d part=%d+%d\n", r, n, t, place[t], first[t], len[t]);
    }
  return 0;
}
