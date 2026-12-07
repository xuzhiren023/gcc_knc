/* Accumulate disjoint wall intervals on the program's main thread. */
#include <stdio.h>
#include <time.h>

static int phase, saved;
static long long last, total[5];

void s65phase(int next)
{
  struct timespec t;
  clock_gettime(CLOCK_MONOTONIC_RAW, &t);
  long long now = t.tv_sec * 1000000000LL + t.tv_nsec;
  if (last) total[phase] += now - last;
  last = now;
  if (next == 5) { saved = phase; phase = 2; }
  else phase = next == 6 ? saved : next;
}
void s65phase_(const int *p) { s65phase(*p); }
__attribute__((constructor)) static void begin(void) { s65phase(0); }
__attribute__((destructor)) static void finish(void)
{
  s65phase(3);
  FILE *f = fopen("s65.ns", "w");
  if (f) {
    fprintf(f, "%lld %lld %lld %lld %lld\n", total[0], total[1], total[2], total[3], total[4]);
    fclose(f);
  }
}
