/* Preflight only. Observe the team from inside the original outlined region. */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <stdio.h>
#include <unistd.h>

typedef void (*body)(void *);
struct call { body fn; void *data; int (*size)(void); };
static int seen[241];

static void observe(void *p)
{
  struct call *c = p;
  int n = c->size();
  if (n < 1 || n > 240) _exit(2);
  if (!__atomic_exchange_n(&seen[n], 1, __ATOMIC_RELAXED))
    fprintf(stderr, "S65_TEAM actual=%d\n", n);
  c->fn(c->data);
}

void GOMP_parallel(body fn, void *data, unsigned n, unsigned flags)
{
  void (*dispatch)(body, void *, unsigned, unsigned) = dlsym(RTLD_NEXT, "GOMP_parallel");
  struct call c = {fn, data, dlsym(RTLD_NEXT, "omp_get_num_threads")};
  if (!dispatch || !c.size) _exit(2);
  dispatch(observe, &c, n, flags);
}
