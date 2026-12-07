/* S14-01 (ADR-0014 amendment 1 point 3), native page-end case with the
   compiler's own code: 16- and 32-byte generic vectors loaded, added and
   stored at the last bytes before a PROT_NONE page and the first bytes
   after one must neither fault nor write outside the object.  The kernel
   functions take pointers, so the loads are the compiler's broadcasts and
   the stores its exact-mask packstores.  Build with the S14-01 compiler:
     $CC -O2 -march=knc -Wall -Wa,--march=k1om \
         tests/regress/knc-s14-01-pageend-card.c -o knc-s14-01-pageend-card.mic
   Run on the card, one thread.  A fault prints S14-01 FAULT and exits 3;
   the last line is "S14-01 PAGEEND PASS ..." (exit 0) or FAIL (exit 1).  */
#define _GNU_SOURCE 1
#include <signal.h>
#include <stdio.h>
#include <string.h>
#include <sys/mman.h>
#include <unistd.h>

typedef float v4sf __attribute__ ((vector_size (16)));
typedef double v2df __attribute__ ((vector_size (16)));
typedef float v8sf __attribute__ ((vector_size (32)));
typedef double v4df __attribute__ ((vector_size (32)));

#define K(T) \
  __attribute__ ((noinline)) void k_##T (T *r, const T *a, const T *b) \
  { *r = *a + *b; }
K (v4sf) K (v2df) K (v8sf) K (v4df)

static long page;
static void on_fault (int sig, siginfo_t *info, void *ctx)
{
  (void) ctx;
  printf ("S14-01 FAULT sig=%d addr=%p\n", sig, info->si_addr);
  fflush (stdout);
  _exit (3);
}

static int failures, checks;

/* The three objects (a, b, r) of SZ bytes sit at offset OFF of the line at
   the start (WHERE 0) or the end (WHERE 1) of the mapped page.  */
#define TEST(T, SC, SZ)                                                     \
  static void t_##T (unsigned char *pg)                                     \
  {                                                                         \
    for (int where = 0; where < 2; where++)                                 \
      for (int off = 0; off < 64; off += SZ)                                \
        {                                                                   \
          unsigned char *line = where ? pg + page - 192 : pg;               \
          memset (line, 0xA5, 192);                                         \
          SC *a = (SC *) (line + off), *b = (SC *) (line + 64 + off);       \
          SC *r = (SC *) (line + 128 + off);                                \
          for (unsigned i = 0; i < SZ / sizeof (SC); i++)                   \
            { a[i] = (SC) (i + 1); b[i] = (SC) (10 * (i + 1)); }            \
          k_##T ((T *) r, (T *) a, (T *) b);                                \
          int ok = 1;                                                       \
          for (unsigned i = 0; i < SZ / sizeof (SC); i++)                   \
            ok &= r[i] == a[i] + b[i];                                      \
          for (int i = 128; i < 192; i++)                                   \
            if ((i < 128 + off || i >= 128 + off + SZ)                      \
                && line[i] != 0xA5) ok = 0;                                 \
          checks++; if (!ok) { failures++;                                  \
            printf ("S14-01 FAIL %s where=%d off=%d\n", #T, where, off); }  \
        }                                                                   \
  }
TEST (v4sf, float, 16) TEST (v2df, double, 16)
TEST (v8sf, float, 32) TEST (v4df, double, 32)

int main (void)
{
  struct sigaction sa;
  memset (&sa, 0, sizeof sa);
  sa.sa_sigaction = on_fault; sa.sa_flags = SA_SIGINFO;
  sigaction (SIGSEGV, &sa, 0); sigaction (SIGBUS, &sa, 0);
  page = sysconf (_SC_PAGESIZE);
  unsigned char *p = mmap (0, 3 * page, PROT_READ | PROT_WRITE,
                           MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
  if (p == MAP_FAILED) return 2;
  mprotect (p, page, PROT_NONE);
  mprotect (p + 2 * page, page, PROT_NONE);
  unsigned char *pg = p + page;
  t_v4sf (pg); t_v2df (pg); t_v8sf (pg); t_v4df (pg);
  printf ("S14-01 PAGEEND %s checks=%d failures=%d\n",
          failures ? "FAIL" : "PASS", checks, failures);
  return failures != 0;
}
