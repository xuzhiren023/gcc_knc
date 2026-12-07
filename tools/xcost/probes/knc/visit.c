/* Dependent visits and linker counters adapted from S16-239's decline probe. */
#ifdef KERNEL
void KERNEL(unsigned *out, unsigned width, unsigned visits)
{
  for (unsigned v = 0; v < visits; ++v) {
    unsigned seed = out[width - 1] + v;
    for (unsigned i = 0; i < width; ++i)
      out[i] = (out[i] ^ seed) + i + 1;
  }
}
#else
#include <string.h>
#include "probe.h"

typedef void kernel(unsigned *, unsigned, unsigned);
typedef unsigned long long u64;
struct knc_autopar_site;
extern kernel serial, adaptive, fixed;
extern u64 __real___knc_autopar_choose_v4(u64, unsigned, unsigned, unsigned,
                                        unsigned, u64, unsigned, unsigned, u64,
                                        struct knc_autopar_site *);
static unsigned choices, forks;

u64 __wrap___knc_autopar_choose_v4(u64 latch, unsigned bytes, unsigned insns, unsigned visits,
                                  unsigned kind, u64 inner, unsigned weight, unsigned chain,
                                  u64 floor, struct knc_autopar_site *site)
{
  ++choices;
  return __real___knc_autopar_choose_v4(latch, bytes, insns, visits, kind, inner,
                                      weight, chain, floor, site);
}

#define WRAP_FORK(name) \
  extern void __real_##name(void (*)(void *), void *, unsigned, unsigned); \
  void __wrap_##name(void (*body)(void *), void *data, unsigned n, unsigned flags) \
  { ++forks; __real_##name(body, data, n, flags); }
WRAP_FORK(__knc_GOMP_parallel)
WRAP_FORK(GOMP_parallel)

enum { tiny = 3, decline = 3456, large = 1 << 20 };
static unsigned out[large] __attribute__((aligned(64)));
static unsigned ref[large] __attribute__((aligned(64)));

static double time_visits(kernel *run, unsigned *data, unsigned width, unsigned batch)
{
  for (unsigned i = 0; i < width; ++i)
    data[i] = 7 + 13 * i;
  double begin = now_ns();
  if (width == tiny)
    run(data, width, batch);
  else
    for (unsigned i = 0; i < batch; ++i)
      run(data, width, 1);
  return (now_ns() - begin) / batch;
}

static int measure(kernel *run, const char *mode, const char *path, unsigned width, unsigned batch)
{
  double costs[repeats], baseline[repeats];
  unsigned wanted_choices = run == adaptive && width != tiny ? batch : 0;
  unsigned wanted_forks = width == large ? batch : 0;
  /* Allow managed first-use admission before collecting warm fork samples. */
  unsigned attempts = width == large ? 128 : 1;
  do {
    choices = forks = 0;
    time_visits(run, out, width, width == decline ? batch : 1);
  } while (width == large && !forks && --attempts);
  int r = 0;
  for (int trial = 0; trial < repeats + 9 && r < repeats; ++trial) {
    choices = forks = 0;
    costs[r] = time_visits(run, out, width, batch);
    printf("PATH %s %s trial=%d choices=%u forks=%u\n", mode, path, trial, choices, forks);
    if (choices != wanted_choices || forks != wanted_forks)
      continue;
    baseline[r] = time_visits(serial, ref, width, batch);
    require(memcmp(out, ref, width * sizeof *out) == 0, "serial-copy result");
    ++r;
  }
  if (r != repeats) {
    fprintf(stderr, "insufficient pure visits for %s %s\n", mode, path);
    return 1;
  }
  char key[96];
  snprintf(key, sizeof key, "autopar.%s.%s", mode, path);
  report(key, costs);
  snprintf(key, sizeof key, "baseline.%s.%s", mode, path);
  report(key, baseline);
  return 0;
}

int main(int argc, char **argv)
{
  require(argc == 2 && (!strcmp(argv[1], "fixed") || !strcmp(argv[1], "adaptive")), "mode");
  kernel *run = !strcmp(argv[1], "fixed") ? fixed : adaptive;
  int failed = measure(run, argv[1], "below_floor", tiny, 100000);
  if (run == adaptive)
    failed |= measure(run, argv[1], "chooser_decline", decline, 512);
  else
    puts("UNSUPPORTED autopar.fixed.chooser_decline explicit fixed-team lowering bypasses selector");
  failed |= measure(run, argv[1], "fork", large, 16);
  return failed;
}
#endif
