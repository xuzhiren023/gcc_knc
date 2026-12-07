/* S15-07 card probe: cost of the x87 control-word truncation sequence against its alternatives.

   Built by `python3.12.exe tools/s15_07_census.py stage` with gcc-knc-16.2.0-4 -O2 -march=knc
   -fno-tree-vectorize (the shapes are scalar loops; the flag only stops the throughput loop from
   being vectorized, which would hide the sequence measured here).

   Conversion variants (one double -> int32, truncating):
     base   (int)x as GCC emits it: fldcw (truncate), fistpl, fldcw (restore), fnstcw where GCC puts it
     hoist  candidate (a): the same fldcw/fistpl/fldcw, control words computed once outside the loop
     vec    candidate (b): vcvtfxpntpd2dq with RZ in the low lane, lane 0 stored with vpackstoreld;
            NaN gives 0 and out-of-range saturates (differs from x87, measured for cost only)
     vecx   candidate (b), exact: as vec plus a compare against 2^31 and a merge of 0x80000000, so NaN
            and every out-of-range input give the x87 integer indefinite as today
     rn     candidate (c): fistl in the default round-to-nearest mode, then a one-step correction;
            valid only for inputs known non-negative and in range and the default rounding mode
   x87-source forms first store st(0) (fstpl); memory-source forms convert the loaded element directly.

   Kernels: thr (independent conversions from memory, ticks per element), bins (knc-boinc
   S13-17 shape: sum[(int)use[i]] += var[i] when use[i] >= 0, ticks per element), randlc (NPB IS
   randlc chain, four conversions per call, ticks per call), micro (fldcw alone; fldcw inside a
   dependent fmul chain).
   Each case runs with 1 worker and with 4 workers on the four hardware threads of one core
   (thread siblings of the first CPU in the affinity mask); every worker times its own loop with
   rdtsc; samples alternate variants; one RESULT line per case with the median over samples of the
   median over workers. All outputs are checked against base before timing; an edge-value check
   compares vecx and base on NaN, infinities and the int32 limits, flags included.
   Usage: dtoi.mic [samples]   (default 7).  Exit 0 only if every check passes. */
#define _GNU_SOURCE
#include <fenv.h>
#include <math.h>
#include <pthread.h>
#include <sched.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define N 2048
#define BINS 27
#define MAXW 4

static inline uint64_t tsc(void)
{
  uint32_t lo, hi;
  __asm__ volatile ("rdtsc" : "=a" (lo), "=d" (hi));
  return ((uint64_t) hi << 32) | lo;
}

/* ---- conversion variants ---- */
static const double two31 = 2147483648.0;
static const int indef = (int) 0x80000000u;

static inline int conv_hoist (double x, const unsigned short *cwt, const unsigned short *cwo)
{
  int r;
  __asm__ ("fldcw %2\n\tfistpl %0\n\tfldcw %3" : "=m" (r) : "t" (x), "m" (*cwt), "m" (*cwo) : "st");
  return r;
}

static inline int conv_vec_x (double x)
{
  int r;
  double t;
  __asm__ ("fstpl %1\n\tvcvtfxpntpd2dq $3, %1%{1to8%}, %%zmm7\n\tkmov %3, %%k1\n\t"
           "vpackstoreld %%zmm7, %0%{%%k1%}"
           : "=m" (r), "=m" (t) : "t" (x), "r" (1) : "st", "zmm7", "k1");
  return r;
}

static inline int conv_vecx_x (double x)
{
  int r;
  double t;
  __asm__ ("fstpl %1\n\tvbroadcastsd %1, %%zmm6\n\tvcmpltpd %4%{1to8%}, %%zmm6, %%k2\n\t"
           "vpbroadcastd %5, %%zmm7\n\tvcvtfxpntpd2dq $3, %%zmm6, %%zmm7%{%%k2%}\n\t"
           "kmov %3, %%k1\n\tvpackstoreld %%zmm7, %0%{%%k1%}"
           : "=m" (r), "=m" (t) : "t" (x), "r" (1), "m" (two31), "m" (indef)
           : "st", "zmm6", "zmm7", "k1", "k2");
  return r;
}

/* x87 source with excess precision: the vector path is exact only when st(0) equals its double
   rounding; otherwise (rare) take the control-word path. This is (b) made exact for x87 values. */
static unsigned short g_cwo, g_cwt;
static inline int conv_vecg_x (double x)
{
  int r;
  double t;
  __asm__ ("fstl %1\n\tfcoml %1\n\tfnstsw %%ax\n\tandb $0x45, %%ah\n\tcmpb $0x40, %%ah\n\tjne 1f\n\t"
           "fstp %%st(0)\n\tvbroadcastsd %1, %%zmm6\n\tvcmpltpd %4%{1to8%}, %%zmm6, %%k2\n\t"
           "vpbroadcastd %5, %%zmm7\n\tvcvtfxpntpd2dq $3, %%zmm6, %%zmm7%{%%k2%}\n\t"
           "kmov %3, %%k1\n\tvpackstoreld %%zmm7, %0%{%%k1%}\n\tjmp 2f\n"
           "1:\tfldcw %6\n\tfistpl %0\n\tfldcw %7\n2:"
           : "=m" (r), "=m" (t) : "t" (x), "r" (1), "m" (two31), "m" (indef), "m" (g_cwt), "m" (g_cwo)
           : "st", "ax", "zmm6", "zmm7", "k1", "k2", "cc");
  return r;
}

static inline int conv_vec_m (const double *p)
{
  int r;
  __asm__ ("vcvtfxpntpd2dq $3, %1%{1to8%}, %%zmm7\n\tkmov %2, %%k1\n\tvpackstoreld %%zmm7, %0%{%%k1%}"
           : "=m" (r) : "m" (*p), "r" (1) : "zmm7", "k1");
  return r;
}

static inline int conv_vecx_m (const double *p)
{
  int r;
  __asm__ ("vbroadcastsd %1, %%zmm6\n\tvcmpltpd %3%{1to8%}, %%zmm6, %%k2\n\t"
           "vpbroadcastd %4, %%zmm7\n\tvcvtfxpntpd2dq $3, %%zmm6, %%zmm7%{%%k2%}\n\t"
           "kmov %2, %%k1\n\tvpackstoreld %%zmm7, %0%{%%k1%}"
           : "=m" (r) : "m" (*p), "r" (1), "m" (two31), "m" (indef) : "zmm6", "zmm7", "k1", "k2");
  return r;
}

static inline int conv_rn (double x)
{
  int r;
  __asm__ ("fistl %0" : "=m" (r) : "t" (x));
  return (double) r > x ? r - 1 : r;
}

static void cw_words (unsigned short *cwo, unsigned short *cwt)
{
  __asm__ volatile ("fnstcw %0" : "=m" (*cwo));
  *cwt = *cwo | 0x0c00;
}

/* ---- kernels: one call = one unit block; return value keeps the work observable ---- */
static double in[N], use[N], var[N];
static int out[MAXW][N];
static double sums[MAXW][BINS];

/* Store forms: the result goes straight to its destination, as GCC does for a store of the cast. */
static inline void st_hoist (int *d, double x, const unsigned short *cwt, const unsigned short *cwo)
{
  __asm__ ("fldcw %2\n\tfistpl %0\n\tfldcw %3" : "=m" (*d) : "t" (x), "m" (*cwt), "m" (*cwo) : "st");
}
static inline void st_vec (int *d, const double *p)
{
  __asm__ ("vcvtfxpntpd2dq $3, %1%{1to8%}, %%zmm7\n\tkmov %2, %%k1\n\tvpackstoreld %%zmm7, %0%{%%k1%}"
           : "=m" (*d) : "m" (*p), "r" (1) : "zmm7", "k1");
}
static inline void st_vecx (int *d, const double *p)
{
  __asm__ ("vbroadcastsd %1, %%zmm6\n\tvcmpltpd %3%{1to8%}, %%zmm6, %%k2\n\t"
           "vpbroadcastd %4, %%zmm7\n\tvcvtfxpntpd2dq $3, %%zmm6, %%zmm7%{%%k2%}\n\t"
           "kmov %2, %%k1\n\tvpackstoreld %%zmm7, %0%{%%k1%}"
           : "=m" (*d) : "m" (*p), "r" (1), "m" (two31), "m" (indef) : "zmm6", "zmm7", "k1", "k2");
}

#define THR(NAME, STMT) \
  static void __attribute__ ((noinline)) NAME (int *o) \
  { unsigned short cwo, cwt; cw_words (&cwo, &cwt); (void) cwt; \
    _Pragma ("GCC unroll 1") for (int i = 0; i < N; ++i) STMT; }
THR (thr_base, o[i] = (int) in[i])
THR (thr_hoist, st_hoist (&o[i], in[i], &cwt, &cwo))
THR (thr_vec, st_vec (&o[i], &in[i]))
THR (thr_vecx, st_vecx (&o[i], &in[i]))
THR (thr_rn, o[i] = conv_rn (in[i]))

#define BINSK(NAME, CONV) \
  static void __attribute__ ((noinline)) NAME (double *sum) \
  { unsigned short cwo, cwt; cw_words (&cwo, &cwt); (void) cwt; \
    _Pragma ("GCC unroll 1") for (int i = 0; i < N; ++i) if (use[i] >= 0) sum[CONV] += var[i]; }
BINSK (bins_base, (int) use[i])
BINSK (bins_hoist, conv_hoist (use[i], &cwt, &cwo))
BINSK (bins_vec, conv_vec_m (&use[i]))
BINSK (bins_vecx, conv_vecx_m (&use[i]))
BINSK (bins_rn, conv_rn (use[i]))

/* NPB IS randlc: R23 = 2^-23, T23 = 2^23, R46 = 2^-46, T46 = 2^46, loaded from memory as IS does. */
double R23 = 0x1p-23, T23 = 0x1p23, R46 = 0x1p-46, T46 = 0x1p46;
#define RANDLC(NAME, CV) \
  static double __attribute__ ((noinline)) NAME (double *X, const double *A) \
  { double T1, T2, T4, A1, A2, X1, X2, Z, T3; \
    T1 = R23 * *A; A1 = CV (T1); A2 = *A - T23 * A1; \
    T1 = R23 * *X; X1 = CV (T1); X2 = *X - T23 * X1; \
    T1 = A1 * X2 + A2 * X1; T2 = CV (R23 * T1); Z = T1 - T23 * T2; \
    T3 = T23 * Z + A2 * X2; T4 = CV (R46 * T3); *X = T3 - T46 * T4; \
    return R46 * *X; }
#define CV_BASE(x) ((double) (int) (x))
#define CV_VEC(x) ((double) conv_vec_x (x))
#define CV_VECX(x) ((double) conv_vecx_x (x))
#define CV_RN(x) ((double) conv_rn (x))
#define CV_VECG(x) ((double) conv_vecg_x (x))
RANDLC (randlc_base, CV_BASE)
RANDLC (randlc_vec, CV_VEC)
RANDLC (randlc_vecx, CV_VECX)
RANDLC (randlc_rn, CV_RN)
RANDLC (randlc_vecg, CV_VECG)

#define CALLS 1024 /* randlc calls per block (create_seq: four per key) */
typedef double (*randlc_fn) (double *, const double *);
static double run_randlc (randlc_fn f, double *seed)
{
  const double a = 1220703125.0;
  double s = 0;
  for (int k = 0; k < CALLS / 4; ++k)
    {
      double x = f (seed, &a);
      x += f (seed, &a);
      x += f (seed, &a);
      x += f (seed, &a);
      s += x;
    }
  return s;
}

/* micro: 16 fldcw alternating truncate/restore; dependent fmul chain without and with a fldcw pair per fmul */
static void __attribute__ ((noinline)) micro_fldcw (int *o)
{
  unsigned short cwo, cwt;
  cw_words (&cwo, &cwt);
  for (int i = 0; i < N / 16; ++i)
    __asm__ volatile ("fldcw %0\n\tfldcw %1\n\tfldcw %0\n\tfldcw %1\n\tfldcw %0\n\tfldcw %1\n\t"
                      "fldcw %0\n\tfldcw %1\n\tfldcw %0\n\tfldcw %1\n\tfldcw %0\n\tfldcw %1\n\t"
                      "fldcw %0\n\tfldcw %1\n\tfldcw %0\n\tfldcw %1" :: "m" (cwt), "m" (cwo));
  o[0] = cwo;
}
static double chain_x = 1.0, chain_m = 0.999999;
static void __attribute__ ((noinline)) micro_chain (int *o)
{
  double x = chain_x;
  for (int i = 0; i < N; ++i)
    __asm__ volatile ("fmul %1, %0" : "+t" (x) : "f" (chain_m));
  o[0] = (int) (x * 1000);
}
static void __attribute__ ((noinline)) micro_chain_fldcw (int *o)
{
  unsigned short cwo, cwt;
  cw_words (&cwo, &cwt);
  double x = chain_x;
  for (int i = 0; i < N; ++i)
    __asm__ volatile ("fmul %1, %0\n\tfldcw %2\n\tfldcw %3" : "+t" (x) : "f" (chain_m), "m" (cwt), "m" (cwo));
  o[0] = (int) (x * 1000);
}

/* ---- cases ---- */
enum { K_THR, K_BINS, K_RANDLC, K_MICRO };
struct variant { const char *name; int kind; void (*ki) (int *); void (*kd) (double *); randlc_fn kr; double units; };
static struct variant cases[] = {
  { "thr/base", K_THR, thr_base, 0, 0, N }, { "thr/hoist", K_THR, thr_hoist, 0, 0, N },
  { "thr/vec", K_THR, thr_vec, 0, 0, N }, { "thr/vecx", K_THR, thr_vecx, 0, 0, N },
  { "thr/rn", K_THR, thr_rn, 0, 0, N },
  { "bins/base", K_BINS, 0, bins_base, 0, N }, { "bins/hoist", K_BINS, 0, bins_hoist, 0, N },
  { "bins/vec", K_BINS, 0, bins_vec, 0, N }, { "bins/vecx", K_BINS, 0, bins_vecx, 0, N },
  { "bins/rn", K_BINS, 0, bins_rn, 0, N },
  { "randlc/base", K_RANDLC, 0, 0, randlc_base, CALLS }, { "randlc/vec", K_RANDLC, 0, 0, randlc_vec, CALLS },
  { "randlc/vecx", K_RANDLC, 0, 0, randlc_vecx, CALLS }, { "randlc/rn", K_RANDLC, 0, 0, randlc_rn, CALLS },
  { "randlc/vecg", K_RANDLC, 0, 0, randlc_vecg, CALLS },
  { "micro/fldcw", K_MICRO, micro_fldcw, 0, 0, N }, { "micro/fmul", K_MICRO, micro_chain, 0, 0, N },
  { "micro/fmul+fldcw2", K_MICRO, micro_chain_fldcw, 0, 0, N },
};
#define NCASES ((int) (sizeof cases / sizeof cases[0]))

static double block (int c, int w, double *seed)
{
  struct variant *v = &cases[c];
  switch (v->kind)
    {
    case K_THR: case K_MICRO: v->ki (out[w]); return out[w][N - 1];
    case K_BINS: v->kd (sums[w]); return sums[w][0];
    default: return run_randlc (v->kr, seed);
    }
}

static int nworkers, cpus[MAXW], reps[NCASES], samples = 7;
static double ticks[2][NCASES][15][MAXW];   /* [workers-config][case][sample][worker] */
static pthread_barrier_t bar;
static int config;

struct warg { int w; };
static void *worker (void *p)
{
  int w = ((struct warg *) p)->w;
  cpu_set_t s;
  CPU_ZERO (&s);
  CPU_SET (cpus[w], &s);
  if (sched_setaffinity (0, sizeof s, &s)) { perror ("sched_setaffinity"); exit (2); }
  double seed = 314159265.0 + w, sink = 0;
  for (int sm = 0; sm < samples; ++sm)
    for (int c = 0; c < NCASES; ++c)
      {
        pthread_barrier_wait (&bar);
        uint64_t t0 = tsc ();
        for (int r = 0; r < reps[c]; ++r)
          sink += block (c, w, &seed);
        uint64_t t1 = tsc ();
        ticks[config][c][sm][w] = (double) (t1 - t0) / (reps[c] * cases[c].units);
      }
  return (void *) (intptr_t) (sink != sink);
}

static int cmpd (const void *a, const void *b)
{
  double x = *(const double *) a, y = *(const double *) b;
  return (x > y) - (x < y);
}
static double median (double *v, int n)
{
  double t[16];
  memcpy (t, v, n * sizeof *t);
  qsort (t, n, sizeof *t, cmpd);
  return n % 2 ? t[n / 2] : 0.5 * (t[n / 2 - 1] + t[n / 2]);
}

static int siblings (int cpu, int *list)
{
  char path[128], buf[128];
  snprintf (path, sizeof path, "/sys/devices/system/cpu/cpu%d/topology/thread_siblings_list", cpu);
  FILE *f = fopen (path, "r");
  if (!f || !fgets (buf, sizeof buf, f)) { if (f) fclose (f); list[0] = cpu; return 1; }
  fclose (f);
  int n = 0;
  for (char *p = buf; *p && n < MAXW;)
    {
      int a = strtol (p, &p, 10), b = a;
      if (*p == '-') b = strtol (p + 1, &p, 10);
      for (int c = a; c <= b && n < MAXW; ++c) list[n++] = c;
      while (*p == ',' || *p == '\n') ++p;
    }
  return n;
}

/* ---- checks ---- */
static int check_outputs (void)
{
  int bad = 0, ref[N];
  double sref[BINS];
  thr_base (ref);
  for (int c = 0; c < NCASES; ++c)
    if (cases[c].kind == K_THR)
      {
        memset (out[0], 0, sizeof out[0]);
        cases[c].ki (out[0]);
        if (memcmp (out[0], ref, sizeof ref)) { printf ("CHECK FAIL %s\n", cases[c].name); bad = 1; }
      }
  memset (sref, 0, sizeof sref);
  bins_base (sref);
  for (int c = 0; c < NCASES; ++c)
    if (cases[c].kind == K_BINS)
      {
        memset (sums[0], 0, sizeof sums[0]);
        cases[c].kd (sums[0]);
        if (memcmp (sums[0], sref, sizeof sref)) { printf ("CHECK FAIL %s\n", cases[c].name); bad = 1; }
      }
  double s0 = 314159265.0, r0 = run_randlc (randlc_base, &s0);
  for (int c = 0; c < NCASES; ++c)
    if (cases[c].kind == K_RANDLC)
      {
        double s = 314159265.0, r = run_randlc (cases[c].kr, &s);
        if (r != r0 || s != s0) { printf ("CHECK FAIL %s\n", cases[c].name); bad = 1; }
      }
  /* IS randlc sequence: the integer recurrence x <- a*x mod 2^46, independent of the FP code */
  uint64_t xi = 314159265ull;
  for (int k = 0; k < CALLS; ++k) xi = (xi * 1220703125ull) & ((1ull << 46) - 1);
  if ((double) xi != s0) { printf ("CHECK FAIL randlc recurrence\n"); bad = 1; }
  return bad;
}

static volatile double edge_src[] = {
  0.0, -0.0, 0.5, -0.5, 1.0, -1.0, 2147483647.0, 2147483647.5, 2147483647.999999,
  2147483648.0, 2147483648.5, 4294967296.0, -2147483648.0, -2147483648.5, -2147483648.999999,
  -2147483649.0, -4294967296.0, 1e300, -1e300, 0x1p-1074, -0x1p-1074,
  1.0 / 0.0, -1.0 / 0.0
};
static int check_edges (void)
{
  int n = sizeof edge_src / sizeof edge_src[0], bad = 0, vecdiff = 0;
  double src[32];
  for (int i = 0; i < n; ++i) src[i] = edge_src[i];
  src[n++] = __builtin_nan ("");
  src[n++] = -__builtin_nan ("");
  for (int i = 0; i < n; ++i)
    {
      double x = src[i];
      feclearexcept (FE_ALL_EXCEPT);
      int b = (int) *(volatile double *) &x;
      int fb = fetestexcept (FE_INVALID | FE_INEXACT);
      feclearexcept (FE_ALL_EXCEPT);
      int vm = conv_vecx_m (&src[i]);
      int fvm = fetestexcept (FE_INVALID | FE_INEXACT);
      feclearexcept (FE_ALL_EXCEPT);
      int vx = conv_vecx_x (src[i]);
      int fvx = fetestexcept (FE_INVALID | FE_INEXACT);
      int v = conv_vec_m (&src[i]);
      if (v != b) ++vecdiff;
      printf ("EDGE x=%a base=%d/%s%s vecx_m=%d/%s%s vecx_x=%d/%s%s vec=%d\n", x,
              b, fb & FE_INVALID ? "I" : "-", fb & FE_INEXACT ? "P" : "-",
              vm, fvm & FE_INVALID ? "I" : "-", fvm & FE_INEXACT ? "P" : "-",
              vx, fvx & FE_INVALID ? "I" : "-", fvx & FE_INEXACT ? "P" : "-", v);
      if (vm != b || vx != b) bad = 1;
      if (fvm != fb || fvx != fb) printf ("EDGE FLAGS DIFFER x=%a\n", x);
    }
  printf ("EDGE values: vecx %s; vec differs on %d of %d inputs (expected: NaN and positive overflow)\n",
          bad ? "FAIL" : "PASS", vecdiff, n);
  for (int i = 0; i < n; ++i)
    if (conv_vecg_x (src[i]) != (int) *(volatile double *) &src[i]) { printf ("EDGE vecg FAIL x=%a\n", src[i]); bad = 1; }
  /* Excess precision (GNU C default -fexcess-precision=fast): 3 - 2^-60 is held exactly in st(0) and
     truncates to 2; its double rounding is 3.0. */
  volatile double ea = 3.0, eb = 0x1p-60;
  int xb = (int) (ea - eb), xv = conv_vecx_x (ea - eb), xg = conv_vecg_x (ea - eb);
  printf ("EXCESS base=%d vecx_x=%d vecg=%d (expected 2 3 2: the x87-source vector form rounds to double first)\n",
          xb, xv, xg);
  if (xg != xb) bad = 1;
  return bad;
}

int main (int argc, char **argv)
{
  if (argc > 1) samples = atoi (argv[1]);
  if (samples < 1 || samples > 15) samples = 7;
  for (int i = 0; i < N; ++i)
    {
      unsigned h = (unsigned) i * 2654435761u;
      in[i] = (h % 100000000u) * 0.37;               /* non-negative, in range, fractional */
      use[i] = (h % 5u) == 0 ? -1.0 : (h % 2700u) * 0.01; /* 20% skipped, bins 0..26 */
      var[i] = (double) (h % 1000u) * 0.125;
    }
  cw_words (&g_cwo, &g_cwt);
  int bad = check_outputs () | check_edges ();

  cpu_set_t s;
  if (sched_getaffinity (0, sizeof s, &s)) { perror ("sched_getaffinity"); return 2; }
  int first = -1;
  for (int c = 0; c < CPU_SETSIZE; ++c) if (CPU_ISSET (c, &s)) { first = c; break; }
  int all[MAXW], sib[MAXW], na = siblings (first, all), ns = 0;
  printf ("CPU first=%d siblings:", first);
  for (int i = 0; i < na; ++i)
    {
      int ok = CPU_ISSET (all[i], &s);
      printf (" %d%s", all[i], ok ? "" : "(not granted)");
      if (ok) sib[ns++] = all[i];
    }
  printf ("\n");
  if (ns < MAXW) printf ("NOTE only %d hardware threads of the core granted; run with --threads 4\n", ns);

  /* calibrate repetitions on one worker: at least about 20 ms per sample */
  memcpy (cpus, sib, sizeof cpus);
  for (int c = 0; c < NCASES; ++c)
    {
      double seed = 314159265.0;
      int r = 1;
      for (;;)
        {
          uint64_t t0 = tsc ();
          for (int k = 0; k < r; ++k) block (c, 0, &seed);
          if (tsc () - t0 > 25000000ull || r >= (1 << 20)) break;
          r *= 2;
        }
      reps[c] = r;
    }

  for (config = 0; config < 2; ++config)
    {
      nworkers = config ? (ns < MAXW ? ns : MAXW) : 1;
      pthread_t th[MAXW];
      struct warg a[MAXW];
      pthread_barrier_init (&bar, 0, nworkers);
      for (int w = 0; w < nworkers; ++w)
        {
          a[w].w = w;
          pthread_create (&th[w], 0, worker, &a[w]);
        }
      for (int w = 0; w < nworkers; ++w) pthread_join (th[w], 0);
      pthread_barrier_destroy (&bar);
      for (int c = 0; c < NCASES; ++c)
        {
          double per[15];
          for (int sm = 0; sm < samples; ++sm) per[sm] = median (ticks[config][c][sm], nworkers);
          double lo = per[0], hi = per[0];
          for (int sm = 1; sm < samples; ++sm) { if (per[sm] < lo) lo = per[sm]; if (per[sm] > hi) hi = per[sm]; }
          printf ("RESULT case=%s workers=%d reps=%d unit=%s ticks_median=%.2f min=%.2f max=%.2f\n",
                  cases[c].name, nworkers, reps[c], cases[c].kind == K_RANDLC ? "call" : "element",
                  median (per, samples), lo, hi);
        }
    }
  printf ("S15_07_CHECK %s\n", bad ? "FAIL" : "PASS");
  return bad;
}
