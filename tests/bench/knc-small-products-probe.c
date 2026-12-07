/* S16-59 native probe. Link this driver and the kernel translation unit
   separately so the timed calls remain visible, including the output stores. */
#define _GNU_SOURCE
#include <sched.h>
#include <stdio.h>
#include <string.h>
#include <time.h>

union matrix {
  float f[64];
  double d[64];
} __attribute__ ((aligned (64)));
static union matrix a, b, c, d;

#define MEMBER_float f
#define MEMBER_double d
#define PRODUCT(NAME, T, M, K, N, PAIRED)                               \
  extern void NAME (const T *, const T *, T *, T *);                     \
  static void run_##NAME (unsigned calls)                                \
  {                                                                      \
    while (calls--)                                                      \
      NAME (a.MEMBER_##T, b.MEMBER_##T, c.MEMBER_##T, d.MEMBER_##T);     \
  }
#include "knc-small-products.def"
#undef PRODUCT

struct product {
  const char *name;
  int rows, inner, cols, paired, fp64;
  void (*run) (unsigned);
};
static const struct product products[] = {
#define PRODUCT(NAME, T, M, K, N, PAIRED) \
  { #NAME, M, K, N, PAIRED, sizeof (T) == sizeof (double), run_##NAME },
#include "knc-small-products.def"
#undef PRODUCT
};

static int left (int index)  { return (13*index + 5) % 67 - 33; }
static int right (int index) { return (23*index + 7) % 71 - 35; }

/* Both compilers link the same driver object. Emit every output bit from
   fractional inputs so the card comparison can identify each rounding change. */
static void
fractional_outputs (const struct product *p)
{
  for (int i = 0; i < 64; ++i)
    if (p->fp64) {
      a.d[i] = left (i) / 13.0;
      b.d[i] = right (i) / 17.0;
    } else {
      a.f[i] = left (i) / 13.0f;
      b.f[i] = right (i) / 17.0f;
    }
  p->run (1);
  for (int transposed = 0; transposed <= p->paired; ++transposed) {
    const union matrix *out = transposed ? &d : &c;
    printf ("%s %s", p->name, transposed ? "ABt" : "AB");
    for (int i = 0; i < p->rows*p->cols; ++i) {
      unsigned long long bits = 0;
      if (p->fp64)
        memcpy (&bits, &out->d[i], sizeof out->d[i]);
      else
        memcpy (&bits, &out->f[i], sizeof out->f[i]);
      printf (" %0*llx", p->fp64 ? 16 : 8, bits);
    }
    putchar ('\n');
  }
}

static void
prepare (const struct product *p)
{
  for (int i = 0; i < 64; ++i)
    if (p->fp64) {
      a.d[i] = left (i);
      b.d[i] = right (i);
      c.d[i] = d.d[i] = 1000000;
    } else {
      a.f[i] = left (i);
      b.f[i] = right (i);
      c.f[i] = d.f[i] = 1000000;
    }
}

static int
check (const struct product *p)
{
  prepare (p);
  p->run (1);
  for (int transposed = 0; transposed <= p->paired; ++transposed)
    for (int row = 0; row < p->rows; ++row)
      for (int col = 0; col < p->cols; ++col) {
        int sum = 0;
        for (int k = 0; k < p->inner; ++k)
          sum += left (row*p->inner + k)
                 * right (transposed ? col*p->inner + k : k*p->cols + col);
        const union matrix *out = transposed ? &d : &c;
        int index = row*p->cols + col;
        double got = p->fp64 ? out->d[index] : out->f[index];
        if (got != sum) {
          fprintf (stderr, "%s output %d [%d,%d] expected %d, got %g\n",
                   p->name, transposed, row, col, sum, got);
          return 0;
        }
      }
  return 1;
}

static int
pin_first (void)
{
  cpu_set_t allowed, one;
  if (sched_getaffinity (0, sizeof allowed, &allowed))
    return -1;
  for (int cpu = 0; cpu < CPU_SETSIZE; ++cpu)
    if (CPU_ISSET (cpu, &allowed)) {
      CPU_ZERO (&one);
      CPU_SET (cpu, &one);
      if (sched_setaffinity (0, sizeof one, &one))
        return -1;
      return cpu;
    }
  return -1;
}

int
main (int argc, char **argv)
{
  if (argc != 2 || (strcmp (argv[1], "check") && strcmp (argv[1], "time")
                    && strcmp (argv[1], "fractional"))) {
    fprintf (stderr, "usage: %s check|time|fractional\n", argv[0]);
    return 2;
  }
  int cpu = pin_first ();
  if (cpu < 0) {
    perror ("affinity");
    return 1;
  }
  for (unsigned i = 0; i < sizeof products / sizeof products[0]; ++i)
    if (!check (&products[i]))
      return 1;
  printf ("exact pass cpu=%d\n", cpu);
  if (!strcmp (argv[1], "check"))
    return 0;
  if (!strcmp (argv[1], "fractional")) {
    for (unsigned i = 0; i < sizeof products / sizeof products[0]; ++i)
      fractional_outputs (&products[i]);
    return 0;
  }
  for (unsigned i = 0; i < sizeof products / sizeof products[0]; ++i) {
    const struct product *p = &products[i];
    const unsigned calls = 100000;
    struct timespec first, last;
    prepare (p);
    p->run (32);
    if (clock_gettime (CLOCK_MONOTONIC, &first))
      return 1;
    p->run (calls);
    if (clock_gettime (CLOCK_MONOTONIC, &last))
      return 1;
    double ns = (last.tv_sec - first.tv_sec)*1e9 + last.tv_nsec - first.tv_nsec;
    printf ("%s calls=%u ns/call=%.4f\n", p->name, calls, ns/calls);
  }
  return 0;
}
