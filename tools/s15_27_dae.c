/* S15-27: decoupled access/execute probe for one KNC core.

   A helper thread on a sibling hardware context runs a loop's address stream ahead of the worker and
   issues prefetches (or, for a linked list, takes the misses itself), with a bounded lead and a cheap
   sync: the worker publishes its position every few elements into a line both threads share through the
   core's own L1; the helper waits (KNC: the delay instruction, which gives up the context's issue
   slots) when it is more than LEAD elements ahead and jumps forward when it falls behind.

   Three loop shapes from the development units' latency candidates:
     indirect  y[i] = sum_j a[j] * x[col[j]] in source order (NPB-CG conj_grad, HPCG SpMV form)
     scatter   out[ptr[key[i] >> shift]++] = key[i] (NPB-IS rank: the bucket scatter pass)
     chase     walk a linked list of 64-byte nodes in random memory order with W dependent x87
               operations per node (MilkyWay tree walk, b-tree and hash-chain walks)
   Variants, all on one core:
     1W     one worker, today's code
     1W+pf  one worker with in-thread software prefetch (bounds-guarded; next node for chase)
     1W+1H  one worker (today's code plus a position store) and one helper on a sibling context
     2W     two workers on two sibling contexts, today's code, work split in halves
     2W+pf  two workers with the in-thread prefetch (timing only; checked against 1W internally)
   Every variant must produce exactly the 1W result (same per-row summation order, same scatter
   positions, same per-node arithmetic); the program exits 1 otherwise.

   Usage: s15-27-dae.mic [--check] [--samples N] [--case NAME]
   Card: the lead runs it under card_run --benchmark; the program pins itself to the first CPU of its
   affinity mask and that CPU's first sibling (sysfs thread_siblings_list), and prints both.
   Host: --check runs tiny sizes without pinning (correctness only, used by tests/tools/test_s15_27.py). */
#define _GNU_SOURCE
#include <pthread.h>
#include <sched.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

#define LINE 64
#define NOINLINE __attribute__((noinline))

static inline void relax(void)
{
#ifdef __KNC__
  __asm__ volatile ("delay %0" :: "r"(16) : "memory");
#else
  __asm__ volatile ("" ::: "memory");
  /* host check: plain spin, so the helper keeps running on its own host core */
#endif
}

static inline long ld(volatile long *p) { return __atomic_load_n(p, __ATOMIC_RELAXED); }
static inline void st(volatile long *p, long v) { __atomic_store_n(p, v, __ATOMIC_RELAXED); }

/* Shared sync block: each field on its own line. */
struct sync {
  volatile long progress __attribute__((aligned(LINE)));   /* worker position, elements */
  volatile long cursor __attribute__((aligned(LINE)));     /* chase: worker's current node */
  volatile long done __attribute__((aligned(LINE)));
  long lead_max __attribute__((aligned(LINE)));            /* helper: largest lead at an issue */
  long covered;                                            /* helper: elements hinted or walked */
};

/* ---------------- indirect: CSR rows ---------------- */

NOINLINE void csr_plain(const int *rowptr, const int *col, const double *a, const double *x,
                        double *y, long r0, long r1)
{
  for (long i = r0; i < r1; i++) {
    double s = 0.0;
    for (long j = rowptr[i]; j < rowptr[i + 1]; j++)
      s += a[j] * x[col[j]];
    y[i] = s;
  }
}

/* In-thread: near hint (L1) at dn elements ahead, far hint (L2) at df ahead when FAR.  The row is split
   where the look-ahead index would leave col[0..nnz), so the hinted part has no per-element guard (the
   form a compiler would emit after proving the bound once per row). */
static inline __attribute__((always_inline)) void
csr_pf_body(const int *rowptr, const int *col, const double *a, const double *x, double *y, long r0,
            long r1, long nnz, long dn, long df, const int far)
{
  long dmax = far ? df : dn;
  for (long i = r0; i < r1; i++) {
    double s = 0.0;
    long j = rowptr[i], je = rowptr[i + 1];
    long jp = je < nnz - dmax ? je : nnz - dmax;
    for (; j < jp; j++) {
      if (far)
        __builtin_prefetch(&x[col[j + df]], 0, 2);
      __builtin_prefetch(&x[col[j + dn]], 0, 3);
      s += a[j] * x[col[j]];
    }
    for (; j < je; j++)
      s += a[j] * x[col[j]];
    y[i] = s;
  }
}

NOINLINE void csr_pf(const int *rowptr, const int *col, const double *a, const double *x,
                     double *y, long r0, long r1, long nnz, long dn, long df)
{
  if (df)
    csr_pf_body(rowptr, col, a, x, y, r0, r1, nnz, dn, df, 1);
  else
    csr_pf_body(rowptr, col, a, x, y, r0, r1, nnz, dn, 0, 0);
}

NOINLINE void csr_pub(const int *rowptr, const int *col, const double *a, const double *x,
                      double *y, long r0, long r1, struct sync *sy)
{
  /* Publish the next element's position every 16 elements, inside rows: a per-row publish lets a helper
     with a lead shorter than a row hint only the head of each row (first card run, 2026-11-19). */
  for (long i = r0; i < r1; i++) {
    double s = 0.0;
    long j = rowptr[i], je = rowptr[i + 1];
    while (j < je) {
      long e = j + 16 < je ? j + 16 : je;
      st(&sy->progress, j);
      for (; j < e; j++)
        s += a[j] * x[col[j]];
    }
    y[i] = s;
  }
}

/* Helper: frontier h runs at most `lead` elements ahead of the published position; near hints trail
   the frontier by (lead - near) elements when a far hint is used. */
NOINLINE void csr_helper(const int *col, const double *x, long j0, long j1, long lead, long near,
                         int far, struct sync *sy)
{
  long h = j0, lmax = 0, cov = 0;
  long gap = far ? lead - near : 0;
  while (h < j1 && !ld(&sy->done)) {
    long w = ld(&sy->progress);
    if (h < w)
      h = w;
    if (h > w + lead) {
      relax();
      continue;
    }
    long end = h + 16 < j1 ? h + 16 : j1, h0 = h;
    if (end - w > lmax)
      lmax = end - w;
    for (; h < end; h++) {
      if (far) {
        __builtin_prefetch(&x[col[h]], 0, 2);
        if (h - gap >= w)
          __builtin_prefetch(&x[col[h - gap]], 0, 3);
      } else
        __builtin_prefetch(&x[col[h]], 0, 3);
    }
    cov += end - h0;   /* frontier hints, issued at or beyond the published position */
  }
  sy->lead_max = lmax;
  sy->covered = cov;
}

/* ---------------- scatter: IS bucket pass ---------------- */

NOINLINE void scat_plain(const int *key, int *out, long *ptr, int shift, long i0, long i1)
{
  for (long i = i0; i < i1; i++) {
    int k = key[i];
    out[ptr[k >> shift]++] = k;
  }
}

NOINLINE void scat_pf(const int *key, int *out, long *ptr, int shift, long i0, long i1, long d)
{
  long i = i0, ip = i1 - d;
  for (; i < ip; i++) {
    __builtin_prefetch(&out[ptr[key[i + d] >> shift]], 1, 3);
    int k = key[i];
    out[ptr[k >> shift]++] = k;
  }
  for (; i < i1; i++) {
    int k = key[i];
    out[ptr[k >> shift]++] = k;
  }
}

NOINLINE void scat_pub(const int *key, int *out, long *ptr, int shift, long i0, long i1,
                       struct sync *sy)
{
  for (long i = i0; i < i1; i += 16) {   /* publish the next key's position every 16 keys */
    long e = i + 16 < i1 ? i + 16 : i1;
    st(&sy->progress, i);
    for (long m = i; m < e; m++) {
      int k = key[m];
      out[ptr[k >> shift]++] = k;
    }
  }
}

/* The helper reads the worker's live bucket pointers: a stale value names the same or the next line. */
NOINLINE void scat_helper(const int *key, const int *out, const long *ptr, int shift, long i0,
                          long i1, long lead, struct sync *sy)
{
  long h = i0, lmax = 0, cov = 0;
  while (h < i1 && !ld(&sy->done)) {
    long w = ld(&sy->progress);
    if (h < w)
      h = w;
    if (h > w + lead) {
      relax();
      continue;
    }
    long end = h + 16 < i1 ? h + 16 : i1, h0 = h;
    if (end - w > lmax)
      lmax = end - w;
    for (; h < end; h++)
      __builtin_prefetch(&out[((volatile const long *)ptr)[key[h] >> shift]], 1, 3);
    cov += end - h0;
  }
  sy->lead_max = lmax;
  sy->covered = cov;
}

/* ---------------- chase: linked list, W dependent x87 ops per node ---------------- */

struct node {
  struct node *next;
  double v0, v1, v2;
  double out;
  char pad[LINE - sizeof(void *) - 4 * sizeof(double)];
} __attribute__((aligned(LINE)));

static inline double work(const struct node *p, int w)
{
  double acc = p->v0 * p->v1 + p->v2;
  for (int k = 0; k < w; k++)
    acc = acc * 0.9990234375 + 0.25;
  return acc;
}

NOINLINE void chase_plain(struct node *p, long n, int w)
{
  for (long c = 0; c < n; c++) {
    p->out = work(p, w);
    p = p->next;
  }
}

NOINLINE void chase_pf(struct node *p, long n, int w)
{
  for (long c = 0; c < n; c++) {
    struct node *q = p->next;
    __builtin_prefetch(q, 0, 3);
    p->out = work(p, w);
    p = q;
  }
}

NOINLINE void chase_pub(struct node *p, long n, int w, struct sync *sy)
{
  for (long c = 0; c < n; c++) {
    p->out = work(p, w);
    p = p->next;
    if ((c & 7) == 7) {
      st(&sy->cursor, (long)p);
      __atomic_store_n(&sy->progress, c + 1, __ATOMIC_RELEASE);   /* cursor before progress */
    }
  }
}

/* The helper walks the same list; its own loads bring the nodes into the shared L1/L2. */
NOINLINE void chase_helper(struct node *p, long n, long lead, struct sync *sy)
{
  long h = 0, lmax = 0, cov = 0;
  while (h < n && !ld(&sy->done)) {
    long w = __atomic_load_n(&sy->progress, __ATOMIC_ACQUIRE);
    if (h < w) {
      struct node *c = (struct node *)ld(&sy->cursor);
      long w2 = __atomic_load_n(&sy->progress, __ATOMIC_ACQUIRE);
      if (w2 != w || !c)
        continue;
      p = c;
      h = w;
    }
    if (h > w + lead) {
      relax();
      continue;
    }
    long end = h + 8 < n ? h + 8 : n;
    if (end - w > lmax)
      lmax = end - w;
    long h0 = h;
    for (; h < end && p; h++)
      p = *(struct node *volatile *)&p->next;
    cov += h - h0;
    if (!p)
      break;
  }
  sy->lead_max = lmax;
  sy->covered = cov;
}

#ifndef S15_27_TWIN_ONLY
/* ---------------- driver ---------------- */

static int check_mode;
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
  if (posix_memalign(&p, 2 * 1024 * 1024, n ? n : LINE)) {
    fprintf(stderr, "out of memory (%zu bytes)\n", n);
    exit(2);
  }
  memset(p, 0, n);
  return p;
}

/* Up to three other CPUs of `cpu`'s core that are in the mask, from sysfs. */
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

/* One timed run on nctx contexts of one core.  The main thread is context 0; contexts in
   `workers` (bit mask) end the timed region when all have finished; the others are helpers. */
struct job {
  void (*fn)(void *, int);
  void *arg;
  int nctx, workers;
  volatile long go, ready, fin[4];
};
struct tctx { struct job *j; int ctx; };

static void *thread_main(void *v)
{
  struct tctx *t = v;
  pin_self(pinned_cpu[t->ctx]);
  __atomic_add_fetch(&t->j->ready, 1, __ATOMIC_SEQ_CST);
  while (!ld(&t->j->go))
    ;
  t->j->fn(t->j->arg, t->ctx);
  st(&t->j->fin[t->ctx], 1);
  return NULL;
}

static double timed(struct job *j)
{
  pthread_t th[4];
  struct tctx tc[4];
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
  j->fn(j->arg, 0);
  for (int c = 1; c < j->nctx; c++)
    if (j->workers & (1 << c))
      while (!ld(&j->fin[c]))
        ;
  double t1 = now();
  for (int c = 1; c < j->nctx; c++)
    pthread_join(th[c], NULL);
  return t1 - t0;
}

/* The first four are the variants the ticket compares; 2W+pf and 2W+2H (two workers, each with its
   own helper: all four contexts) answer the OpenMP question for programs whose best density is two
   per core (S13-02). */
enum { V1W, V1WPF, V1W1H, V2W, V2WPF, V2W2H, NVAR };
static const char *vname[NVAR] = {"1W", "1W+pf", "1W+1H", "2W", "2W+pf", "2W+2H"};
static const int vctx[NVAR] = {1, 1, 2, 2, 2, 4};
static const int vworkers[NVAR] = {1, 1, 1, 3, 3, 5};
static int ncontexts = 4;   /* contexts available on the core (card: pinned siblings) */

/* Worker index and role of a context: 2W*: ctx 0, 1 are workers 0, 1; 2W+2H: ctx 0, 2 workers, 1, 3 helpers. */
static int worker_of(int var, int ctx) { return var == V2W2H ? ctx / 2 : var == V1W1H ? 0 : ctx; }
static int is_helper(int var, int ctx) { return var == V1W1H ? ctx == 1 : var == V2W2H ? (ctx & 1) : 0; }

static uint64_t hash_bytes(const void *p, size_t n)
{
  const unsigned char *b = p;
  uint64_t h = 1469598103934665603ull;
  for (size_t i = 0; i < n; i++)
    h = (h ^ b[i]) * 1099511628211ull;
  return h;
}

/* ---- indirect case ---- */
struct ind {
  long rows, n, xlen, nnz, dn, df, lead, near;
  int far, var;
  int *rowptr, *col;
  double *a, *x, *y;
  struct sync *sy;   /* two blocks */
};

static void ind_fn(void *v, int ctx)
{
  struct ind *c = v;
  int halves = c->var >= V2W, w = worker_of(c->var, ctx);
  long r0 = halves && w ? c->rows / 2 : 0, r1 = halves && !w ? c->rows / 2 : c->rows;
  struct sync *sy = &c->sy[w];
  switch (c->var) {
  case V1W: case V2W:
    csr_plain(c->rowptr, c->col, c->a, c->x, c->y, r0, r1);
    break;
  case V1WPF: case V2WPF:
    csr_pf(c->rowptr, c->col, c->a, c->x, c->y, r0, r1, c->nnz, c->dn, c->df);
    break;
  default:
    if (is_helper(c->var, ctx))
      csr_helper(c->col, c->x, c->rowptr[r0], c->rowptr[r1], c->lead, c->near, c->far, sy);
    else {
      csr_pub(c->rowptr, c->col, c->a, c->x, c->y, r0, r1, sy);
      st(&sy->done, 1);
    }
  }
}

static void ind_reset(struct ind *c)
{
  memset(c->y, 0, c->rows * sizeof(double));
  memset((void *)c->sy, 0, 2 * sizeof *c->sy);
  c->sy[1].progress = c->var >= V2W ? c->rowptr[c->rows / 2] : 0;
}

/* ---- scatter case ---- */
struct sca {
  long keys, range, buckets, d, lead;
  int shift, var;
  int *key, *out;
  long *ptr0, *ptr1;
  struct sync *sy;
};

static void sca_fn(void *v, int ctx)
{
  struct sca *c = v;
  int halves = c->var >= V2W, w = worker_of(c->var, ctx);
  long i0 = halves && w ? c->keys / 2 : 0, i1 = halves && !w ? c->keys / 2 : c->keys;
  long *ptr = w ? c->ptr1 : c->ptr0;
  struct sync *sy = &c->sy[w];
  switch (c->var) {
  case V1W: case V2W:
    scat_plain(c->key, c->out, ptr, c->shift, i0, i1);
    break;
  case V1WPF: case V2WPF:
    scat_pf(c->key, c->out, ptr, c->shift, i0, i1, c->d);
    break;
  default:
    if (is_helper(c->var, ctx))
      scat_helper(c->key, c->out, ptr, c->shift, i0, i1, c->lead, sy);
    else {
      scat_pub(c->key, c->out, ptr, c->shift, i0, i1, sy);
      st(&sy->done, 1);
    }
  }
}

/* Bucket starts as NPB-IS computes them: one worker's keys from bucket start; with two workers,
   worker 0's keys first in each bucket, then worker 1's.  Both give the same output array. */
static void sca_reset(struct sca *c)
{
  long half = c->keys / 2;
  long *cnt0 = calloc(c->buckets, sizeof(long)), *cnt1 = calloc(c->buckets, sizeof(long));
  for (long i = 0; i < c->keys; i++)
    (i < half ? cnt0 : cnt1)[c->key[i] >> c->shift]++;
  long s = 0;
  for (long b = 0; b < c->buckets; b++) {
    c->ptr0[b] = s;
    c->ptr1[b] = s + cnt0[b];
    s += cnt0[b] + cnt1[b];
  }
  free(cnt0);
  free(cnt1);
  memset(c->out, 0, c->keys * sizeof(int));
  memset((void *)c->sy, 0, 2 * sizeof *c->sy);
  c->sy[1].progress = c->var >= V2W ? half : 0;
}

/* ---- chase case ---- */
struct cha {
  long nodes, lead;
  int w, var;
  struct node *pool, *head, *mid;
  struct sync *sy;
};

static void cha_fn(void *v, int ctx)
{
  struct cha *c = v;
  int halves = c->var >= V2W, w = worker_of(c->var, ctx);
  struct node *p = halves && w ? c->mid : c->head;
  long n = !halves ? c->nodes : w ? c->nodes - c->nodes / 2 : c->nodes / 2;
  struct sync *sy = &c->sy[w];
  switch (c->var) {
  case V1W: case V2W:
    chase_plain(p, n, c->w);
    break;
  case V1WPF: case V2WPF:
    chase_pf(p, n, c->w);
    break;
  default:
    if (is_helper(c->var, ctx))
      chase_helper(p, n, c->lead, sy);
    else {
      chase_pub(p, n, c->w, sy);
      st(&sy->done, 1);
    }
  }
}

static void cha_reset(struct cha *c)
{
  for (long i = 0; i < c->nodes; i++)
    c->pool[i].out = 0;
  memset((void *)c->sy, 0, 2 * sizeof *c->sy);
}

static uint64_t cha_hash(struct cha *c)
{
  uint64_t h = 1469598103934665603ull;
  for (long i = 0; i < c->nodes; i++)
    h = (h ^ hash_bytes(&c->pool[i].out, sizeof(double))) * 1099511628211ull;
  return h;
}

/* ---- running a case ---- */
struct casedef {
  const char *name, *shape;
  int kind;          /* 0 indirect, 1 scatter, 2 chase */
  long p1, p2, p3;   /* indirect: rows, n, xlen; scatter: keys, range, buckets; chase: nodes, w */
  long reps;         /* runs inside one timed sample */
};

static int samples = 3;
static int failures;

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

static void run_case(struct casedef *cd)
{
  struct sync *sy = xalloc(2 * sizeof *sy);
  struct ind ic;
  struct sca sc;
  struct cha cc;
  void *arg;
  void (*fn)(void *, int);
  int *varp;
  long elems, reps = cd->reps, bound;

  memset(&ic, 0, sizeof ic);
  memset(&sc, 0, sizeof sc);
  memset(&cc, 0, sizeof cc);
  if (cd->kind == 0) {
    ic.rows = cd->p1; ic.n = cd->p2; ic.xlen = cd->p3; ic.nnz = ic.rows * ic.n;
    ic.far = ic.xlen * 8 > 512 * 1024;   /* x larger than one core's L2: far (L2) and near (L1) hints */
    ic.dn = 8; ic.df = ic.far ? 64 : 0;
    ic.lead = ic.far ? 96 : 32; ic.near = 32;   /* far hint 80-96 ahead, near 16-32 ahead */
    ic.rowptr = xalloc((ic.rows + 1) * sizeof(int));
    ic.col = xalloc(ic.nnz * sizeof(int));
    ic.a = xalloc(ic.nnz * sizeof(double));
    ic.x = xalloc(ic.xlen * sizeof(double));
    ic.y = xalloc(ic.rows * sizeof(double));
    for (long i = 0; i <= ic.rows; i++)
      ic.rowptr[i] = (int)(i * ic.n);
    for (long j = 0; j < ic.nnz; j++) {
      ic.col[j] = (int)(rnd() % ic.xlen);
      ic.a[j] = (double)(int)(rnd() % 2001 - 1000) / 64.0;
    }
    for (long k = 0; k < ic.xlen; k++)
      ic.x[k] = (double)(int)(rnd() % 2001 - 1000) / 128.0;
    ic.sy = sy;
    arg = &ic; fn = ind_fn; varp = &ic.var; elems = ic.nnz; bound = ic.lead + 16;
  } else if (cd->kind == 1) {
    sc.keys = cd->p1; sc.range = cd->p2; sc.buckets = cd->p3;
    int lr = 0, lb = 0;
    while ((1L << lr) < sc.range) lr++;
    while ((1L << lb) < sc.buckets) lb++;
    sc.shift = lr - lb;
    sc.d = 16; sc.lead = 32;
    sc.key = xalloc(sc.keys * sizeof(int));
    sc.out = xalloc(sc.keys * sizeof(int));
    sc.ptr0 = xalloc(sc.buckets * sizeof(long));
    sc.ptr1 = xalloc(sc.buckets * sizeof(long));
    /* NPB-IS draws the mean of four uniforms: a bell over the key range. */
    for (long i = 0; i < sc.keys; i++) {
      uint64_t s = (rnd() % sc.range) + (rnd() % sc.range) + (rnd() % sc.range) + (rnd() % sc.range);
      sc.key[i] = (int)(s / 4);
    }
    sc.sy = sy;
    arg = &sc; fn = sca_fn; varp = &sc.var; elems = sc.keys; bound = sc.lead + 16;
  } else {
    cc.nodes = cd->p1; cc.w = (int)cd->p2; cc.lead = 16;
    cc.pool = xalloc(cc.nodes * sizeof(struct node));
    long *perm = xalloc(cc.nodes * sizeof(long));
    for (long i = 0; i < cc.nodes; i++)
      perm[i] = i;
    for (long i = cc.nodes - 1; i > 0; i--) {
      long k = (long)(rnd() % (uint64_t)(i + 1)), t = perm[i];
      perm[i] = perm[k]; perm[k] = t;
    }
    for (long i = 0; i < cc.nodes; i++) {
      struct node *p = &cc.pool[perm[i]];
      p->next = i + 1 < cc.nodes ? &cc.pool[perm[i + 1]] : NULL;
      p->v0 = (double)(int)(rnd() % 2001 - 1000) / 64.0;
      p->v1 = (double)(int)(rnd() % 2001 - 1000) / 64.0;
      p->v2 = (double)(int)(rnd() % 2001 - 1000) / 64.0;
    }
    cc.head = &cc.pool[perm[0]];
    cc.mid = &cc.pool[perm[cc.nodes / 2]];
    free(perm);
    cc.sy = sy;
    arg = &cc; fn = cha_fn; varp = &cc.var; elems = cc.nodes; bound = cc.lead + 8;
  }

  uint64_t result[NVAR] = {0};
  long lead_max[NVAR] = {0};
  double coverage[NVAR] = {0};
  double secs[NVAR][16];
  int ran[NVAR] = {0};
  for (int s = 0; s < samples; s++) {
    for (int k = 0; k < NVAR; k++) {
      int var = (s % 2) ? NVAR - 1 - k : k;   /* reverse the order on odd samples */
      if (vctx[var] > ncontexts)
        continue;
      struct job j;
      memset(&j, 0, sizeof j);
      j.fn = fn; j.arg = arg; j.nctx = vctx[var]; j.workers = vworkers[var];
      *varp = var;
      double t = 0;
      long lm = 0;
      for (long r = 0; r < reps; r++) {
        if (cd->kind == 0) ind_reset(&ic);
        else if (cd->kind == 1) sca_reset(&sc);
        else cha_reset(&cc);
        t += timed(&j);
        long cov = 0;
        for (int b = 0; b < 2; b++) {
          if (sy[b].lead_max > lm)
            lm = sy[b].lead_max;
          cov += sy[b].covered;
        }
        if (var == V1W1H || var == V2W2H) {   /* report the worst run */
          double c = (double)cov / elems;
          if ((s == 0 && r == 0) || c < coverage[var])
            coverage[var] = c;
        }
      }
      secs[var][s] = t;
      ran[var] = 1;
      uint64_t h = cd->kind == 0 ? hash_bytes(ic.y, ic.rows * sizeof(double))
                 : cd->kind == 1 ? hash_bytes(sc.out, sc.keys * sizeof(int)) : cha_hash(&cc);
      if (lm > lead_max[var])
        lead_max[var] = lm;
      if (s == 0)
        result[var] = h;
      else if (result[var] != h)
        result[var] = ~0ull;
    }
  }
  for (int var = 0; var < NVAR; var++) {
    if (!ran[var])
      continue;
    if (result[var] != result[V1W] || ((var == V1W1H || var == V2W2H) && lead_max[var] > bound)) {
      printf("FAIL %s %s %s result=%016llx expected=%016llx lead_max=%ld lead_bound=%ld\n", cd->shape,
             cd->name, vname[var], (unsigned long long)result[var], (unsigned long long)result[V1W],
             lead_max[var], bound);
      failures++;
    }
    if (var <= V2W)
      printf("CHECK %s %s result=%016llx lead_max=%ld lead_bound=%ld coverage=%.3f\n", cd->shape,
             vname[var], (unsigned long long)result[var], lead_max[var], bound, coverage[var]);
  }
  if (!check_mode) {
    double base = median(secs[V1W], samples);
    for (int var = 0; var < NVAR; var++) {
      if (!ran[var])
        continue;
      for (int s = 0; s < samples; s++)
        printf("TIME %s %s %s sample=%d seconds=%.9f ns_per_elem=%.3f\n", cd->shape, cd->name, vname[var],
               s, secs[var][s], 1e9 * secs[var][s] / ((double)elems * reps));
      double m = median(secs[var], samples);
      printf("SUMMARY %s %s %s median_ns_per_elem=%.3f speedup_vs_1W=%.4f\n", cd->shape, cd->name,
             vname[var], 1e9 * m / ((double)elems * reps), base / m);
    }
  }
  fflush(stdout);
}

int main(int argc, char **argv)
{
  const char *only = NULL;
  for (int i = 1; i < argc; i++) {
    if (!strcmp(argv[i], "--check"))
      check_mode = 1;
    else if (!strcmp(argv[i], "--samples") && i + 1 < argc)
      samples = atoi(argv[++i]);
    else if (!strcmp(argv[i], "--case") && i + 1 < argc)
      only = argv[++i];
    else {
      fprintf(stderr, "usage: %s [--check] [--samples N] [--case NAME]\n", argv[0]);
      return 2;
    }
  }
  if (samples < 1 || samples > 16)
    samples = 3;

  /* Full sizes: NPB-CG class A rows (14000 rows of 132 against a 112 KB x, L2-resident), the same rows
     against a 16 MiB x, NPB-IS class A (2^23 keys, 2^19 range, 1024 buckets), and a 16 MiB list with
     light (W=0) and heavy (W=48) per-node work.  --check uses tiny sizes and no pinning. */
  struct casedef full[] = {
    {"cg-a-l2", "indirect", 0, 14000, 132, 14000, 3},
    {"x-16mib", "indirect", 0, 2000, 132, 2097152, 1},
    {"is-a", "scatter", 1, 1L << 23, 1L << 19, 1024, 1},
    {"w0-16mib", "chase", 2, 1L << 18, 0, 0, 1},
    {"w48-16mib", "chase", 2, 1L << 18, 48, 0, 1},
  };
  struct casedef small[] = {
    /* indirect check: rows of 528 against a 32 MiB x, so a helper that hints only the head of each row
       reads below 0.25 coverage, and host memory latency lets a working helper stay ahead */
    {"check", "indirect", 0, 300, 528, 1L << 22, 2},
    {"check", "scatter", 1, 1L << 20, 1L << 20, 8192, 1},   /* 8192 open output lines: beyond a host core's L2 */
    {"check", "chase", 2, 4096, 3, 0, 1},
  };
  struct casedef *cases = check_mode ? small : full;
  int ncases = check_mode ? 3 : 5;
  if (check_mode)
    samples = 2;

  if (!check_mode) {
    cpu_set_t mask;
    CPU_ZERO(&mask);
    if (sched_getaffinity(0, sizeof mask, &mask)) {
      fprintf(stderr, "sched_getaffinity failed\n");
      return 2;
    }
    int first = -1, sib[3];
    for (int c = 0; c < CPU_SETSIZE; c++)
      if (CPU_ISSET(c, &mask)) {
        first = c;
        break;
      }
    int n = first >= 0 ? siblings_of(first, &mask, sib) : 0;
    if (n < 1) {
      fprintf(stderr, "no sibling CPU of %d in the affinity mask; refusing to time\n", first);
      return 2;
    }
    pinned_cpu[0] = first;
    for (int i = 0; i < n; i++)
      pinned_cpu[i + 1] = sib[i];
    ncontexts = n + 1 >= 4 ? 4 : 2;
    pin_self(first);
    printf("PIN contexts=%d cpus=%d,%d,%d,%d (one core; -1 unused)\n", ncontexts, pinned_cpu[0], pinned_cpu[1],
           pinned_cpu[2], pinned_cpu[3]);
  }
  for (int i = 0; i < ncases; i++)
    if (!only || !strcmp(only, cases[i].name))
      run_case(&cases[i]);
  if (failures) {
    printf("FAIL S15-27 %d mismatches\n", failures);
    return 1;
  }
  printf(check_mode ? "PASS S15-27 check\n" : "PASS S15-27 probe complete\n");
  return 0;
}
#endif
