/* S15-62: monotonic clock for the solver timing drivers (project code). */
#include <time.h>

long long s62_now_ns(void)
{
  struct timespec ts;
  clock_gettime(CLOCK_MONOTONIC, &ts);
  return (long long) ts.tv_sec * 1000000000LL + ts.tv_nsec;
}
