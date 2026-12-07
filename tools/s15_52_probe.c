/* S15-52 phase 1 probe: does a prefetch helper on a sibling hardware context beat the best in-thread
   prefetch, and on which loops?  One KNC core, hand-written forms of what the compiler would emit.

   S15-27 run 2 measured a helper 1.32x over an in-thread hint on a scatter, but the in-thread hint ran at
   one distance (16) and the probe's layout was not NPB-IS's.  This probe separates the helper from the
   distance and measures NPB-IS's own rank passes:

     is-count    cnt[key[i] >> shift]++                       (rank pass 1; 4 KiB table)
     is-scatter  out[ptr[key[i] >> shift]++] = key[i]         (rank pass 2; NPB-IS class A sizes and types)
     is-bucket   per bucket: clear, hist[out[k]]++, prefix    (rank pass 3; 2 KiB window per bucket)
     hist-SIZE   hist[key[i]]++, table of SIZE bytes          (one-load address slice; footprint sweep)
     gather-SIZE s += a[j] * x[col[j]], x of SIZE bytes       (indirect load; footprint sweep)

   Variants (W = workers on sibling contexts of one core, work split in halves for 2W):
     plain       today's code
     pfD         in-thread hint D elements ahead (bounds-split loop, no per-element guard)
     pf2-D       in-thread two-stage hint: the pointer table 2D ahead, the target line D ahead (scatter);
                 near hint D and far (L2) hint 8D ahead (gather)
     HD / 2HD    one helper per worker on a sibling context, lead D elements; the worker publishes its
                 position every 16 elements; the helper waits (KNC: delay) while it is D ahead, jumps
                 forward when behind, and clamps every table index it loads (S12-30: no fault from a
                 helper load, whatever it reads)
   Every variant must give the plain loop's result bit for bit, or the program exits 1.

   Usage: s15-52-probe.mic [--check] [--huge] [--samples N] [--case NAME]
   --huge puts the scatter target on 2 MiB pages (MAP_HUGETLB; fails if the pool has none).
   Card: the lead runs it under card_run --benchmark; it pins itself to the first CPU of its affinity
   mask and that CPU's siblings (sysfs thread_siblings_list) and prints them.
   Host: --check runs small sizes unpinned, correctness only (tests/tools/test_s15_52.py).  */
#define _GNU_SOURCE
#include <pthread.h>
#include <sched.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <time.h>

#define LINE 64
#define NOINLINE __attribute__((noinline))
#define PUB 16   /* worker publishes its position every PUB elements */

static inline void relax(void)
{
#ifdef __KNC__
  __asm__ volatile ("delay %0" :: "r"(16) : "memory");
#else
  __asm__ volatile ("" ::: "memory");
#endif
}

static inline long ld(volatile long *p) { return __atomic_load_n(p, __ATOMIC_RELAXED); }
static inline void st(volatile long *p, long v) { __atomic_store_n(p, v, __ATOMIC_RELAXED); }

struct sync {
  volatile long progress __attribute__((aligned(LINE)));   /* worker's next element */
  volatile long done __attribute__((aligned(LINE)));
  long lead_max __attribute__((aligned(LINE)));            /* helper: largest lead at an issue */
  long covered;                                            /* helper: elements hinted at or beyond progress */
};

/* The helper's lead control, shared by the three helpers: returns the end of the next block to hint
   (h is advanced to the worker's position when behind), or -1 to wait. */
static inline __attribute__((always_inline)) long
helper_next(long *h, long end, long lead, struct sync *sy, long *lmax)
{
  long w = ld(&sy->progress);
  if (*h < w)
    *h = w;
  if (*h > w + lead)
    return -1;
  long e = *h + PUB < end ? *h + PUB : end;
  if (e - w > *lmax)
    *lmax = e - w;
  return e;
}

/* ---------------- NPB-IS rank, class A sizes and types ---------------- */

typedef int ikey;   /* NPB-IS INT_TYPE for class A */

NOINLINE void is_count(const ikey *key, ikey *cnt, int shift, long i0, long i1)
{
  for (long i = i0; i < i1; i++)
    cnt[key[i] >> shift]++;
}

NOINLINE void scat_plain(const ikey *key, ikey *out, ikey *ptr, int shift, long i0, long i1)
{
  for (long i = i0; i < i1; i++) {
    ikey k = key[i];
    out[ptr[k >> shift]++] = k;
  }
}

NOINLINE void scat_pf(const ikey *key, ikey *out, ikey *ptr, int shift, long i0, long i1, long d)
{
  long i = i0, ip = i1 - d;
  for (; i < ip; i++) {
    __builtin_prefetch(&out[ptr[key[i + d] >> shift]], 1, 3);
    ikey k = key[i];
    out[ptr[k >> shift]++] = k;
  }
  for (; i < i1; i++) {
    ikey k = key[i];
    out[ptr[k >> shift]++] = k;
  }
}

/* Two-stage: the pointer-table line 2d ahead, so the load that forms the target address d ahead hits. */
NOINLINE void scat_pf2(const ikey *key, ikey *out, ikey *ptr, int shift, long i0, long i1, long d)
{
  long i = i0, ip = i1 - 2 * d;
  for (; i < ip; i++) {
    __builtin_prefetch(&ptr[key[i + 2 * d] >> shift], 1, 3);
    __builtin_prefetch(&out[ptr[key[i + d] >> shift]], 1, 3);
    ikey k = key[i];
    out[ptr[k >> shift]++] = k;
  }
  for (; i < i1; i++) {
    ikey k = key[i];
    out[ptr[k >> shift]++] = k;
  }
}

NOINLINE void scat_pub(const ikey *key, ikey *out, ikey *ptr, int shift, long i0, long i1, struct sync *sy)
{
  for (long i = i0; i < i1; i += PUB) {
    long e = i + PUB < i1 ? i + PUB : i1;
    st(&sy->progress, i);
    for (long m = i; m < e; m++) {
      ikey k = key[m];
      out[ptr[k >> shift]++] = k;
    }
  }
}

/* The helper reads the worker's live pointers (a stale value names the same or the next line).  The
   bucket index is clamped to the table, so the load cannot fault even if the keys change under it. */
NOINLINE void scat_helper(const ikey *key, const ikey *out, const ikey *ptr, int shift, unsigned long nb,
                          long i0, long i1, long lead, struct sync *sy)
{
  long h = i0, lmax = 0, cov = 0;
  while (h < i1 && !ld(&sy->done)) {
    long e = helper_next(&h, i1, lead, sy, &lmax);
    if (e < 0) {
      relax();
      continue;
    }
    cov += e - h;
    for (; h < e; h++) {
      unsigned long b = (unsigned long)(long)(key[h] >> shift);
      b = b < nb ? b : nb - 1;
      __builtin_prefetch(&out[((volatile const ikey *)ptr)[b]], 1, 3);
    }
  }
  sy->lead_max = lmax;
  sy->covered = cov;
}

NOINLINE void is_bucket(const ikey *out, ikey *hist, const long *bstart, long nkeys_per_bucket, long b0,
                        long b1)
{
  for (long b = b0; b < b1; b++) {
    long k1 = b * nkeys_per_bucket, k2 = k1 + nkeys_per_bucket, m = bstart[b];
    for (long k = k1; k < k2; k++)
      hist[k] = 0;
    for (long k = m; k < bstart[b + 1]; k++)
      hist[out[k]]++;
    hist[k1] += (ikey)m;
    for (long k = k1 + 1; k < k2; k++)
      hist[k] += hist[k - 1];
  }
}

/* ---------------- histogram: one-load slice ---------------- */

NOINLINE void hist_plain(const unsigned *key, unsigned *hist, long i0, long i1)
{
  for (long i = i0; i < i1; i++)
    hist[key[i]]++;
}

NOINLINE void hist_pf(const unsigned *key, unsigned *hist, long i0, long i1, long d)
{
  long i = i0, ip = i1 - d;
  for (; i < ip; i++) {
    __builtin_prefetch(&hist[key[i + d]], 1, 3);
    hist[key[i]]++;
  }
  for (; i < i1; i++)
    hist[key[i]]++;
}

NOINLINE void hist_pub(const unsigned *key, unsigned *hist, long i0, long i1, struct sync *sy)
{
  for (long i = i0; i < i1; i += PUB) {
    long e = i + PUB < i1 ? i + PUB : i1;
    st(&sy->progress, i);
    for (long m = i; m < e; m++)
      hist[key[m]]++;
  }
}

NOINLINE void hist_helper(const unsigned *key, const unsigned *hist, long i0, long i1, long lead,
                          struct sync *sy)
{
  long h = i0, lmax = 0, cov = 0;
  while (h < i1 && !ld(&sy->done)) {
    long e = helper_next(&h, i1, lead, sy, &lmax);
    if (e < 0) {
      relax();
      continue;
    }
    cov += e - h;
    for (; h < e; h++)
      __builtin_prefetch(&hist[key[h]], 1, 3);   /* last level: a hint only, never a load */
  }
  sy->lead_max = lmax;
  sy->covered = cov;
}

/* ---------------- gather: indirect load, sums of 128 products in source order ---------------- */

#define GBLOCK 128

NOINLINE void gat_plain(const int *col, const double *a, const double *x, double *y, long j0, long j1)
{
  for (long j = j0; j < j1; j += GBLOCK) {
    double s = 0.0;
    for (long m = j; m < j + GBLOCK; m++)
      s += a[m] * x[col[m]];
    y[j / GBLOCK] = s;
  }
}

static inline __attribute__((always_inline)) void
gat_pf_body(const int *col, const double *a, const double *x, double *y, long j0, long j1, long n, long dn,
            long df, const int far)
{
  long dmax = far ? df : dn;
  for (long j = j0; j < j1; j += GBLOCK) {
    double s = 0.0;
    long m = j, e = j + GBLOCK, ep = e < n - dmax ? e : n - dmax;
    for (; m < ep; m++) {
      if (far)
        __builtin_prefetch(&x[col[m + df]], 0, 2);
      __builtin_prefetch(&x[col[m + dn]], 0, 3);
      s += a[m] * x[col[m]];
    }
    for (; m < e; m++)
      s += a[m] * x[col[m]];
    y[j / GBLOCK] = s;
  }
}

NOINLINE void gat_pf(const int *col, const double *a, const double *x, double *y, long j0, long j1, long n,
                     long d)
{
  gat_pf_body(col, a, x, y, j0, j1, n, d, 0, 0);
}

NOINLINE void gat_pf2(const int *col, const double *a, const double *x, double *y, long j0, long j1, long n,
                      long d)
{
  gat_pf_body(col, a, x, y, j0, j1, n, d, 8 * d, 1);
}

NOINLINE void gat_pub(const int *col, const double *a, const double *x, double *y, long j0, long j1,
                      struct sync *sy)
{
  for (long j = j0; j < j1; j += GBLOCK) {
    double s = 0.0;
    for (long m = j; m < j + GBLOCK; m += PUB) {
      st(&sy->progress, m);
      for (long q = m; q < m + PUB; q++)
        s += a[q] * x[col[q]];
    }
    y[j / GBLOCK] = s;
  }
}

NOINLINE void gat_helper(const int *col, const double *x, long j0, long j1, long lead, struct sync *sy)
{
  long h = j0, lmax = 0, cov = 0;
  while (h < j1 && !ld(&sy->done)) {
    long e = helper_next(&h, j1, lead, sy, &lmax);
    if (e < 0) {
      relax();
      continue;
    }
    cov += e - h;
    for (; h < e; h++)
      __builtin_prefetch(&x[col[h]], 0, 3);
  }
  sy->lead_max = lmax;
  sy->covered = cov;
}

#ifndef S15_52_TWIN_ONLY
/* ---------------- driver ---------------- */

static int check_mode, samples = 3, failures, ncontexts = 4;
static int pinned_cpu[4] = {-1, -1, -1, -1};

static double now(void)
{
  struct timespec t;
  clock_gettime(CLOCK_MONOTONIC, &t);
  return t.tv_sec + 1e-9 * t.tv_nsec;
}

static uint64_t rng = 0x9e3779b97f4a7c15ull;
static uint64_t rnd(void)
{
  rng ^= rng << 13;
  rng ^= rng >> 7;
  rng ^= rng << 17;
  return rng;
}

static void *xalloc(size_t n)
{
  void *p = NULL;
  if (posix_memalign(&p, 4096, n ? n : LINE)) {
    fprintf(stderr, "out of memory (%zu bytes)\n", n);
    exit(2);
  }
  memset(p, 0, n);
  return p;
}

static uint64_t hash_bytes(const void *p, size_t n)
{
  const uint64_t *b = p;   /* every hashed array is a whole number of 8-byte words */
  uint64_t h = 1469598103934665603ull;
  for (size_t i = 0; i < n / 8; i++)
    h = (h ^ b[i]) * 1099511628211ull;
  return h;
}

static int siblings_of(int cpu, cpu_set_t *mask, int *out)
{
  char path[128], buf[256];
  int n = 0;
  snprintf(path, sizeof path, "/sys/devices/system/cpu/cpu%d/topology/thread_siblings_list", cpu);
  FILE *f = fopen(path, "r");
  if (!f)
    return 0;
  if (!fgets(buf, sizeof buf, f)) {
    fclose(f);
    return 0;
  }
  fclose(f);
  for (char *s = buf; *s && n < 3;) {
    char *e;
    long a = strtol(s, &e, 10), b = a;
    if (e == s)
      break;
    if (*e == '-')
      b = strtol(e + 1, &e, 10);
    for (long c = a; c <= b && n < 3; c++)
      if (c != cpu && CPU_ISSET(c, mask))
        out[n++] = (int)c;
    if (*e != ',')
      break;
    s = e + 1;
  }
  return n;
}

static void pin_self(int cpu)
{
  if (cpu < 0)
    return;
  cpu_set_t m;
  CPU_ZERO(&m);
  CPU_SET(cpu, &m);
  if (pthread_setaffinity_np(pthread_self(), sizeof m, &m)) {
    fprintf(stderr, "pin to cpu %d failed\n", cpu);
    exit(2);
  }
}

/* Variant: kind, parameter, workers.  Context roles: nw workers without helpers use contexts 0..nw-1;
   with helpers, worker w is context 2w and its helper 2w+1. */
enum { PLAIN, PF, PF2, HELP };
struct variant { int kind; long d; int nw; char name[24]; };

struct kase {
  const char *name;
  long elems;                    /* units of work per run */
  void (*reset)(int nw);
  void (*work)(const struct variant *v, int w, struct sync *sy);
  void (*help)(const struct variant *v, int w, struct sync *sy);
  uint64_t (*hash)(void);
  int reps;
};

struct job {
  const struct kase *k;
  const struct variant *v;
  struct sync *sy;
  int nctx;
  volatile long go, ready, fin[4];
};
struct tctx { struct job *j; int ctx; };

static void run_ctx(struct job *j, int ctx)
{
  int helpers = j->v->kind == HELP;
  int w = helpers ? ctx / 2 : ctx;
  if (helpers && (ctx & 1))
    j->k->help(j->v, w, &j->sy[w]);
  else {
    j->k->work(j->v, w, &j->sy[w]);
    st(&j->sy[w].done, 1);
  }
  st(&j->fin[ctx], 1);
}

static void *thread_main(void *p)
{
  struct tctx *t = p;
  pin_self(pinned_cpu[t->ctx]);
  __atomic_add_fetch(&t->j->ready, 1, __ATOMIC_SEQ_CST);
  while (!ld(&t->j->go))
    ;
  run_ctx(t->j, t->ctx);
  return NULL;
}

static double timed(struct job *j)
{
  pthread_t th[4];
  struct tctx tc[4];
  int helpers = j->v->kind == HELP;
  j->go = j->ready = 0;
  for (int c = 0; c < 4; c++)
    j->fin[c] = 0;
  for (int c = 1; c < j->nctx; c++) {
    tc[c].j = j;
    tc[c].ctx = c;
    if (pthread_create(&th[c], NULL, thread_main, &tc[c])) {
      fprintf(stderr, "pthread_create failed\n");
      exit(2);
    }
  }
  while (ld(&j->ready) != j->nctx - 1)
    relax();
  double t0 = now();
  st(&j->go, 1);
  run_ctx(j, 0);
  for (int c = 1; c < j->nctx; c++)
    if (!helpers || !(c & 1))   /* the timed region ends when every worker has finished */
      while (!ld(&j->fin[c]))
        ;
  double t1 = now();
  for (int c = 1; c < j->nctx; c++)
    pthread_join(th[c], NULL);
  return t1 - t0;
}

static double median(double *v, int n)
{
  double t[16];
  memcpy(t, v, n * sizeof *v);
  for (int i = 1; i < n; i++)
    for (int k = i; k > 0 && t[k] < t[k - 1]; k--) {
      double s = t[k]; t[k] = t[k - 1]; t[k - 1] = s;
    }
  return n % 2 ? t[n / 2] : 0.5 * (t[n / 2 - 1] + t[n / 2]);
}

/* ---- NPB-IS data: class A (2^23 keys below 2^19, 2^10 buckets), static like the benchmark's ---- */
#define IS_KEYS_LOG 23
#define IS_MAXKEY_LOG 19
#define IS_BUCKETS_LOG 10
#define IS_NB (1L << IS_BUCKETS_LOG)
static ikey is_key[1L << IS_KEYS_LOG], is_out_small[1L << IS_KEYS_LOG], is_hist[1L << IS_MAXKEY_LOG];
static ikey *is_out = is_out_small;   /* --huge: 2 MiB pages instead (is the rest of the stall the TLB?) */
static ikey is_cnt[2][1L << IS_BUCKETS_LOG] __attribute__((aligned(4096)));
static ikey is_ptr[2][1L << IS_BUCKETS_LOG] __attribute__((aligned(4096)));
static long is_bstart[(1L << IS_BUCKETS_LOG) + 1];
static long is_n;
static const int is_shift = IS_MAXKEY_LOG - IS_BUCKETS_LOG;

static void is_range(int w, int nw, long n, long *i0, long *i1)
{
  *i0 = nw == 1 ? 0 : w ? n / 2 : 0;
  *i1 = nw == 1 ? n : w ? n : n / 2;
}

/* Bucket pointers as NPB-IS computes them: worker 0's keys first in each bucket, then worker 1's.
   Computed once per worker count (untimed) and copied in before every run. */
static ikey is_ptr_init[3][2][1L << IS_BUCKETS_LOG];
static void is_ptr_setup(int nw)
{
  long half = nw == 1 ? is_n : is_n / 2, s = 0;
  memset(is_cnt, 0, sizeof is_cnt);
  for (long i = 0; i < is_n; i++)
    is_cnt[i < half ? 0 : 1][is_key[i] >> is_shift]++;
  for (long b = 0; b < IS_NB; b++) {
    is_bstart[b] = s;
    is_ptr_init[nw][0][b] = (ikey)s;
    is_ptr_init[nw][1][b] = (ikey)(s + is_cnt[0][b]);
    s += is_cnt[0][b] + is_cnt[1][b];
  }
  is_bstart[IS_NB] = s;
}
static void is_reset(int nw) { memcpy(is_ptr, is_ptr_init[nw], sizeof is_ptr); }

static void is_setup(void)
{
  is_n = check_mode ? 1L << 17 : 1L << IS_KEYS_LOG;
  /* NPB-IS draws the mean of four uniforms: a bell over the key range. */
  for (long i = 0; i < is_n; i++) {
    uint64_t s = 0;
    for (int q = 0; q < 4; q++)
      s += rnd() >> (64 - IS_MAXKEY_LOG);
    is_key[i] = (ikey)(s / 4);
  }
  is_ptr_setup(2);
  is_ptr_setup(1);
  is_reset(1);
  scat_plain(is_key, is_out, is_ptr[0], is_shift, 0, is_n);   /* is-bucket reads the scattered keys */
}

static void isc_reset(int nw) { (void)nw; memset(is_cnt, 0, sizeof is_cnt); }
static void isc_work(const struct variant *v, int w, struct sync *sy)
{
  long i0, i1;
  (void)sy;
  is_range(w, v->nw, is_n, &i0, &i1);
  is_count(is_key, is_cnt[w], is_shift, i0, i1);
}
static uint64_t isc_hash(void)
{
  ikey sum[1L << IS_BUCKETS_LOG];
  for (long b = 0; b < IS_NB; b++)
    sum[b] = is_cnt[0][b] + is_cnt[1][b];
  return hash_bytes(sum, sizeof sum);
}

static void iss_work(const struct variant *v, int w, struct sync *sy)
{
  long i0, i1;
  is_range(w, v->nw, is_n, &i0, &i1);
  switch (v->kind) {
  case PLAIN: scat_plain(is_key, is_out, is_ptr[w], is_shift, i0, i1); break;
  case PF: scat_pf(is_key, is_out, is_ptr[w], is_shift, i0, i1, v->d); break;
  case PF2: scat_pf2(is_key, is_out, is_ptr[w], is_shift, i0, i1, v->d); break;
  default: scat_pub(is_key, is_out, is_ptr[w], is_shift, i0, i1, sy);
  }
}
static void iss_help(const struct variant *v, int w, struct sync *sy)
{
  long i0, i1;
  is_range(w, v->nw, is_n, &i0, &i1);
  scat_helper(is_key, is_out, is_ptr[w], is_shift, IS_NB, i0, i1, v->d, sy);
}
static uint64_t iss_hash(void) { return hash_bytes(is_out, is_n * sizeof(ikey)); }

static void isb_reset(int nw) { (void)nw; }
static void isb_work(const struct variant *v, int w, struct sync *sy)
{
  long b0, b1;
  (void)sy;
  is_range(w, v->nw, IS_NB, &b0, &b1);
  is_bucket(is_out, is_hist, is_bstart, 1L << is_shift, b0, b1);
}
static uint64_t isb_hash(void) { return hash_bytes(is_hist, sizeof is_hist); }

/* ---- histogram data ---- */
static unsigned *h_key, *h_tab;
static long h_n, h_entries;

static void h_setup(long bytes)
{
  h_n = check_mode ? 1L << 16 : 1L << 22;
  h_entries = bytes / (long)sizeof(unsigned);
  free(h_key);
  free(h_tab);
  h_key = xalloc(h_n * sizeof(unsigned));
  h_tab = xalloc(bytes);
  for (long i = 0; i < h_n; i++)
    h_key[i] = (unsigned)(rnd() % (uint64_t)h_entries);
}
static void h_reset(int nw) { (void)nw; memset(h_tab, 0, h_entries * sizeof(unsigned)); }
static void h_work(const struct variant *v, int w, struct sync *sy)
{
  (void)w;
  switch (v->kind) {
  case PLAIN: hist_plain(h_key, h_tab, 0, h_n); break;
  case PF: hist_pf(h_key, h_tab, 0, h_n, v->d); break;
  default: hist_pub(h_key, h_tab, 0, h_n, sy);
  }
}
static void h_help(const struct variant *v, int w, struct sync *sy)
{
  (void)w;
  hist_helper(h_key, h_tab, 0, h_n, v->d, sy);
}
static uint64_t h_hash(void) { return hash_bytes(h_tab, h_entries * sizeof(unsigned)); }

/* ---- gather data ---- */
static int *g_col;
static double *g_a, *g_x, *g_y;
static long g_n, g_xlen;

static void g_setup(long bytes)
{
  g_n = check_mode ? 1L << 15 : 1L << 21;
  g_xlen = bytes / 8;
  free(g_col); free(g_a); free(g_x); free(g_y);
  g_col = xalloc(g_n * sizeof(int));
  g_a = xalloc(g_n * sizeof(double));
  g_x = xalloc(bytes);
  g_y = xalloc(g_n / GBLOCK * sizeof(double));
  for (long j = 0; j < g_n; j++) {
    g_col[j] = (int)(rnd() % (uint64_t)g_xlen);
    g_a[j] = (double)(int)(rnd() % 2001 - 1000) / 64.0;
  }
  for (long k = 0; k < g_xlen; k++)
    g_x[k] = (double)(int)(rnd() % 2001 - 1000) / 128.0;
}
static void g_reset(int nw) { (void)nw; memset(g_y, 0, g_n / GBLOCK * sizeof(double)); }
static void g_work(const struct variant *v, int w, struct sync *sy)
{
  long j0, j1;
  is_range(w, v->nw, g_n, &j0, &j1);
  switch (v->kind) {
  case PLAIN: gat_plain(g_col, g_a, g_x, g_y, j0, j1); break;
  case PF: gat_pf(g_col, g_a, g_x, g_y, j0, j1, g_n, v->d); break;
  case PF2: gat_pf2(g_col, g_a, g_x, g_y, j0, j1, g_n, v->d); break;
  default: gat_pub(g_col, g_a, g_x, g_y, j0, j1, sy);
  }
}
static void g_help(const struct variant *v, int w, struct sync *sy)
{
  long j0, j1;
  is_range(w, v->nw, g_n, &j0, &j1);
  gat_helper(g_col, g_x, j0, j1, v->d, sy);
}
static uint64_t g_hash(void) { return hash_bytes(g_y, g_n / GBLOCK * sizeof(double)); }

/* ---- variant lists ---- */
#define MAXV 32
static int add(struct variant *v, int n, int kind, long d, int nw)
{
  v[n].kind = kind; v[n].d = d; v[n].nw = nw;
  if (kind == PLAIN)
    snprintf(v[n].name, sizeof v[n].name, "%dW", nw);
  else if (kind == HELP && nw == 1)
    snprintf(v[n].name, sizeof v[n].name, "1W+H%ld", d);
  else if (kind == HELP)
    snprintf(v[n].name, sizeof v[n].name, "%dW+%dH%ld", nw, nw, d);
  else
    snprintf(v[n].name, sizeof v[n].name, "%dW+pf%s%ld", nw, kind == PF2 ? "2-" : "", d);
  return n + 1;
}

/* sweep: in-thread distances pf[], two-stage distances pf2[], helper leads one[] (1W) and two[] (2W) */
static int sweep(struct variant *v, const long *pf, const long *pf2, const long *one, const long *two,
                 int two_workers)
{
  int n = 0;
  for (int nw = 1; nw <= (two_workers ? 2 : 1); nw++) {
    n = add(v, n, PLAIN, 0, nw);
    for (const long *p = pf; *p; p++) n = add(v, n, PF, *p, nw);
    for (const long *p = pf2; *p; p++) n = add(v, n, PF2, *p, nw);
    for (const long *p = nw == 1 ? one : two; *p; p++) n = add(v, n, HELP, *p, nw);
  }
  return n;
}

static void run_case(const struct kase *k, struct variant *v, int nv)
{
  struct sync *sy = xalloc(2 * sizeof *sy);
  uint64_t result[MAXV] = {0};
  long lead_max[MAXV] = {0};
  double coverage[MAXV], secs[MAXV][16];
  int ran[MAXV] = {0};
  for (int s = 0; s < samples; s++)
    for (int q = 0; q < nv; q++) {
      int i = (s % 2) ? nv - 1 - q : q;   /* reverse the order on odd samples */
      int nctx = v[i].nw * (v[i].kind == HELP ? 2 : 1);
      if (nctx > ncontexts)
        continue;
      struct job j;
      memset(&j, 0, sizeof j);
      j.k = k; j.v = &v[i]; j.sy = sy; j.nctx = nctx;
      double t = 0;
      for (int r = 0; r < k->reps; r++) {
        k->reset(v[i].nw);
        memset((void *)sy, 0, 2 * sizeof *sy);
        long lo, hi;
        is_range(1, v[i].nw, k->elems, &lo, &hi);
        sy[1].progress = v[i].nw == 2 ? lo : 0;
        t += timed(&j);
        if (v[i].kind == HELP) {
          double c = (double)(sy[0].covered + sy[1].covered) / k->elems;
          if (!ran[i] || c < coverage[i])
            coverage[i] = c;   /* worst run */
          for (int b = 0; b < 2; b++)
            if (sy[b].lead_max > lead_max[i])
              lead_max[i] = sy[b].lead_max;
        } else if (!ran[i])
          coverage[i] = 0;
        ran[i] = 1;
      }
      secs[i][s] = t;
      uint64_t h = k->hash();
      if (s == 0)
        result[i] = h;
      else if (result[i] != h)
        result[i] = ~0ull;
    }
  double base = median(secs[0], samples);
  double best_in[3] = {0}, best_h[3] = {0}, plain[3] = {0};
  const char *name_in[3] = {0}, *name_h[3] = {0};
  for (int i = 0; i < nv; i++) {
    if (!ran[i])
      continue;
    long bound = v[i].d + PUB;
    if (result[i] != result[0] || (v[i].kind == HELP && lead_max[i] > bound)) {
      printf("FAIL %s %s result=%016llx expected=%016llx lead_max=%ld lead_bound=%ld\n", k->name, v[i].name,
             (unsigned long long)result[i], (unsigned long long)result[0], lead_max[i], bound);
      failures++;
    }
    printf("CHECK %s %s result=%016llx lead_max=%ld lead_bound=%ld coverage=%.3f\n", k->name, v[i].name,
           (unsigned long long)result[i], lead_max[i], v[i].kind == HELP ? bound : 0, coverage[i]);
    if (check_mode)
      continue;
    double per = 1e9 / ((double)k->elems * k->reps);
    for (int s = 0; s < samples; s++)
      printf("TIME %s %s sample=%d seconds=%.9f ns_per_elem=%.3f\n", k->name, v[i].name, s, secs[i][s],
             secs[i][s] * per);
    double m = median(secs[i], samples);
    printf("SUMMARY %s %s median_ns_per_elem=%.3f speedup_vs_1W=%.4f\n", k->name, v[i].name, m * per, base / m);
    int nw = v[i].nw;
    if (v[i].kind == PLAIN)
      plain[nw] = m;
    else if (v[i].kind == HELP) {
      if (!best_h[nw] || m < best_h[nw]) { best_h[nw] = m; name_h[nw] = v[i].name; }
    } else if (!best_in[nw] || m < best_in[nw]) { best_in[nw] = m; name_in[nw] = v[i].name; }
  }
  /* The comparison the decision rule reads: best helper against the best single-thread form (today's
     code or any in-thread hint), per worker count. */
  for (int nw = 1; nw <= 2 && !check_mode; nw++)
    if (best_h[nw] && plain[nw]) {
      double rival = best_in[nw] && best_in[nw] < plain[nw] ? best_in[nw] : plain[nw];
      printf("BEST %s workers=%d in_thread=%s helper=%s helper_vs_best_in_thread=%.4f helper_vs_plain=%.4f "
             "in_thread_vs_plain=%.4f\n", k->name, nw,
             best_in[nw] && best_in[nw] < plain[nw] ? name_in[nw] : "none(plain)", name_h[nw],
             rival / best_h[nw], plain[nw] / best_h[nw], plain[nw] / rival);
    }
  fflush(stdout);
  free(sy);
}

int main(int argc, char **argv)
{
  const char *only = NULL;
  for (int i = 1; i < argc; i++) {
    if (!strcmp(argv[i], "--check"))
      check_mode = 1;
    else if (!strcmp(argv[i], "--huge")) {
#ifdef MAP_HUGETLB
      void *p = mmap(NULL, sizeof is_out_small, PROT_READ | PROT_WRITE,
                     MAP_PRIVATE | MAP_ANONYMOUS | MAP_HUGETLB, -1, 0);
#else
      void *p = MAP_FAILED;
#endif
      if (p == MAP_FAILED) {
        printf("FAIL --huge: no 2 MiB pages for the scatter target\n");
        return 1;
      }
      is_out = p;
    } else if (!strcmp(argv[i], "--samples") && i + 1 < argc)
      samples = atoi(argv[++i]);
    else if (!strcmp(argv[i], "--case") && i + 1 < argc)
      only = argv[++i];
    else {
      fprintf(stderr, "usage: %s [--check] [--huge] [--samples N] [--case NAME]\n", argv[0]);
      return 2;
    }
  }
  if (check_mode)
    samples = 1;
  if (samples < 1 || samples > 15)
    return 2;
  if (!check_mode) {
    cpu_set_t mask;
    if (sched_getaffinity(0, sizeof mask, &mask))
      return 2;
    int first = -1;
    for (int c = 0; c < CPU_SETSIZE && first < 0; c++)
      if (CPU_ISSET(c, &mask))
        first = c;
    int sib[3] = {-1, -1, -1};
    int n = siblings_of(first, &mask, sib);
    pinned_cpu[0] = first;
    for (int q = 0; q < 3; q++)
      pinned_cpu[q + 1] = sib[q];
    ncontexts = 1 + n;
    pin_self(first);
    printf("PIN contexts=%d cpus=%d,%d,%d,%d (one core; -1 unused)\n", ncontexts, pinned_cpu[0],
           pinned_cpu[1], pinned_cpu[2], pinned_cpu[3]);
    printf("PAGES scatter_target=%s\n", is_out == is_out_small ? "small" : "huge");
    if (ncontexts < 4) {
      printf("FAIL fewer than four contexts of one core in the affinity mask\n");
      return 1;
    }
  }

  static const long none[] = {0};
  static const long d4[] = {16, 32, 64, 128, 0}, d3[] = {16, 32, 64, 0};
  static const long hd[] = {16, 32, 64, 0}, hl[] = {32, 64, 0};
  static const long gd[] = {8, 16, 32, 64, 0}, g2[] = {8, 0}, gl[] = {32, 64, 128, 0};
  struct variant v[MAXV];
  int nv;

  is_setup();
  struct kase kc = {"is-count", is_n, isc_reset, isc_work, NULL, isc_hash, 1};
  struct kase ks = {"is-scatter", is_n, is_reset, iss_work, iss_help, iss_hash, 1};
  struct kase kb = {"is-bucket", is_n, isb_reset, isb_work, NULL, isb_hash, 1};
  if (!only || !strcmp(only, kc.name)) {
    nv = sweep(v, none, none, none, none, 1);
    run_case(&kc, v, nv);
  }
  if (!only || !strcmp(only, ks.name)) {
    nv = sweep(v, d4, d3, d4, d3, 1);
    run_case(&ks, v, nv);
  }
  if (!only || !strcmp(only, kb.name)) {
    nv = sweep(v, none, none, none, none, 1);
    run_case(&kb, v, nv);
  }

  static const struct { const char *name; long bytes; } hs[] = {
    {"hist-64k", 64L << 10}, {"hist-512k", 512L << 10}, {"hist-4m", 4L << 20}, {"hist-64m", 64L << 20}};
  for (unsigned q = 0; q < sizeof hs / sizeof *hs; q++) {
    if (only && strcmp(only, hs[q].name))
      continue;
    h_setup(hs[q].bytes);
    struct kase kh = {hs[q].name, h_n, h_reset, h_work, h_help, h_hash, 1};
    nv = sweep(v, hd, none, hl, none, 0);
    run_case(&kh, v, nv);
  }

  static const struct { const char *name; long bytes; } gs[] = {
    {"gather-1m", 1L << 20}, {"gather-16m", 16L << 20}};
  for (unsigned q = 0; q < sizeof gs / sizeof *gs; q++) {
    if (only && strcmp(only, gs[q].name))
      continue;
    g_setup(gs[q].bytes);
    struct kase kg = {gs[q].name, g_n, g_reset, g_work, g_help, g_hash, check_mode ? 1 : 2};
    nv = sweep(v, gd, g2, gl, gl, 1);
    run_case(&kg, v, nv);
  }

  if (failures) {
    printf("FAIL S15-52 %d failures\n", failures);
    return 1;
  }
  printf(check_mode ? "PASS S15-52 check\n" : "PASS S15-52 probe complete\n");
  return 0;
}
#endif
