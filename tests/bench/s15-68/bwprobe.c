/* S15-68 bwprobe: channel-comb read/write probe, reserved-core chase and
   request-pool bursts for the 7120P bandwidth ceiling. Original code.
   Instruction interfaces only: Intel 327364-001 (R27) VMOVAPS pp.379-382,
   VMOVNRNGOAPS pp.393-398, VPREFETCH* pp.641-656. Design and decision rules:
   docs/research/bandwidth-moonshot-2.md; the `wext`, `cext`, `sext` write cases are S15-36's
   (docs/research/bandwidth-p8-write.md). */
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <pthread.h>
#include <sched.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <time.h>
#include <unistd.h>
#if defined(__linux__)
#include <setjmp.h>
#include <sys/vfs.h>
#endif

#if defined(__KNC__) || defined(__k1om__)
#define NATIVE 1
typedef float Vec __attribute__((vector_size(64)));
typedef uint32_t Uvec __attribute__((vector_size(64)));
#define ACC_DECL(s) Uvec acc; memcpy(&acc, (s), 64)
#define ACC_ADD(p) do { Vec v_; Uvec u_; \
    __asm__ volatile("vmovaps %1,%g0" : "=YJ"(v_) : "m"(*(const Vec *)(p))); \
    memcpy(&u_, &v_, 64); acc += u_; } while (0)
#define ACC_SAVE(s) memcpy((s), &acc, 64)
#define PF(insn, p) __asm__ volatile(insn " %0" : : "m"(*(const Vec *)(p)))
#define STORE_NGO(p, src) do { Vec v_; \
    __asm__ volatile("vmovaps %1,%g0" : "=YJ"(v_) : "m"(*(const Vec *)(src))); \
    __asm__ volatile("vmovnrngoaps %g1,%0" : "=m"(*(Vec *)(p)) : "YJ"(v_)); } while (0)
#else
#define NATIVE 0
#define ACC_DECL(s) uint32_t acc[16]; memcpy(acc, (s), 64)
#define ACC_ADD(p) do { uint32_t u_[16]; memcpy(u_, (p), 64); \
    for (int j_ = 0; j_ < 16; j_++) acc[j_] += u_[j_]; } while (0)
#define ACC_SAVE(s) memcpy((s), acc, 64)
#define PF(insn, p) ((void)(p))
#define STORE_NGO(p, src) memcpy((p), (src), 64)
#endif
/* S15-36: register-sourced NGO bursts. Line L stores regval[L % 8]; the long burst is the loop shape of
   S8-01's c1.store.ngo (32 straight-line stores of eight registers per 2 KiB, then the address update),
   the short one stores 4 lines between loop-control steps. */
static float regval[8][16] __attribute__((aligned(64)));
static long drop_line = -1;     /* host tests only (BWPROBE_DROP_LINE): the register kernel skips this line */
#if NATIVE
#define LOADV(v, src) __asm__ volatile("vmovaps %1,%g0" : "=YJ"(v) : "m"(*(const Vec *)(src)))
#define NGO4(r0, r1, r2, r3, a, b, c, d) "vmovnrngoaps %g" #r0 "," #a "(%0)\n\t" "vmovnrngoaps %g" #r1 "," #b "(%0)\n\t" \
    "vmovnrngoaps %g" #r2 "," #c "(%0)\n\t" "vmovnrngoaps %g" #r3 "," #d "(%0)\n\t"
#define NGO8(a, b, c, d, e, f, g, h) NGO4(1, 2, 3, 4, a, b, c, d) NGO4(5, 6, 7, 8, e, f, g, h)
#define REGS "r"(p), "YJ"(v0), "YJ"(v1), "YJ"(v2), "YJ"(v3), "YJ"(v4), "YJ"(v5), "YJ"(v6), "YJ"(v7)
#endif
static __attribute__((noinline)) void write_reg(char *p, size_t n, size_t line, int burst) {
#if NATIVE
    while (n && line % 8) { STORE_NGO(p, regval[line % 8]); p += 64; line++; n--; }
    Vec v0, v1, v2, v3, v4, v5, v6, v7;
    LOADV(v0, regval[0]); LOADV(v1, regval[1]); LOADV(v2, regval[2]); LOADV(v3, regval[3]);
    LOADV(v4, regval[4]); LOADV(v5, regval[5]); LOADV(v6, regval[6]); LOADV(v7, regval[7]);
    if (burst == 32)
#pragma GCC unroll 1
        for (; n >= 32; n -= 32, p += 2048, line += 32)
            __asm__ volatile(NGO8(0, 64, 128, 192, 256, 320, 384, 448) NGO8(512, 576, 640, 704, 768, 832, 896, 960)
                             NGO8(1024, 1088, 1152, 1216, 1280, 1344, 1408, 1472) NGO8(1536, 1600, 1664, 1728, 1792, 1856, 1920, 1984)
                             : : REGS : "memory");
    else
        for (;;) {      /* lines 0-3 of an 8-line group, loop control, lines 4-7, loop control */
            if (n < 4) break;
            __asm__ volatile(NGO4(1, 2, 3, 4, 0, 64, 128, 192) : : REGS : "memory");
            p += 256; n -= 4; line += 4;
            if (n < 4) break;
            __asm__ volatile(NGO4(5, 6, 7, 8, 0, 64, 128, 192) : : REGS : "memory");
            p += 256; n -= 4; line += 4;
        }
    for (; n; n--, p += 64, line++) STORE_NGO(p, regval[line % 8]);
#else
    (void)burst;
    for (; n; n--, p += 64, line++) if ((long)line != drop_line) memcpy(p, regval[line % 8], 64);
#endif
}
#define PF0(p) PF("vprefetch0", p)
#define PF1(p) PF("vprefetch1", p)
#define PF2(p) PF("vprefetch2", p)
#define PFE1(p) PF("vprefetche1", p)
#define NOPF(p) ((void)(p))

enum { R_IDLE, R_READ, R_WRITE };
enum { A_INIT, A_CHECK, A_POISON, A_RUN, A_QUIT, A_RCHECK };
typedef struct { uint32_t v[16]; } Sum;
typedef struct { uint32_t start, n; } Run;
typedef struct { const Run *run; size_t n, j; uint32_t o; } Cursor;
typedef struct __attribute__((aligned(64))) {
    int id, cpu, core, role, valid;
    Run *run;
    size_t nrun, cap, d0, d1;
    double t0, t1;
    uint64_t lines;
    pthread_t thread;
    int cls, fixed, queue;      /* class (-1 none); passes of fixed work (0: time-boxed); claims from its class queue */
    int body;                   /* writers: 0 pattern loads and NGO stores (write_ngo), 1 long, 2 short register bursts */
    size_t *log, nlog, logcap;  /* queue mode: the first run index of every claimed chunk */
} Worker;
/* Queue mode: the workers of a class take chunks of CHUNK runs of that class in turn. */
#define CHUNK 64
typedef struct __attribute__((aligned(64))) { size_t next; Run *run; size_t n, cap; } Queue;
static Queue queues[64];
static int case_fixed;

static struct {
    int mib, huge, cores, siblings, chase_core, chase_mib, repeats, alarm, fake_pfn, scan, pool, far, shuffle;
    unsigned G, M, phase;
    double seconds, scan_seconds;
    size_t d0, d1;
} cfg = {2048, 1, 0, 1, -1, 64, 5, 120, 0, 0, 0, 0, 0, 62, 16, 0, 0.4, 0.2, 8, 64};
static const char *far_names[] = {"p1", "p2", "e1"};   /* the far hint: vprefetch1, vprefetch2 or vprefetche1 */

static char *base;                      /* the array: `lines` 64-byte lines */
static size_t lines, lpp, npage;        /* lpp: lines per page */
static uint64_t *pfn;                   /* 4 KiB frame number of each page */
static int actual_huge, pfn_ok, map_found;
static Run *allrun;                     /* every (page-clipped) run for the current G and phase */
static unsigned char *allcls;           /* its class: run index, (physical line - phase) / G, modulo M */
static size_t nall;
static Worker workers[1024];
static int nworkers, ncores, allowed, cpu_list[1024], core_list[1024], rank_list[1024];
static pthread_barrier_t gate, done;
static volatile int action;
static volatile int stop_flag __attribute__((aligned(64)));
static float pattern[251][16] __attribute__((aligned(64)));
static uint32_t prefix[252][16];

static void die(const char *why) { fprintf(stderr, "bwprobe: %s (%s)\n", why, strerror(errno)); exit(2); }
static double now(void) {
    struct timespec t;
    if (clock_gettime(CLOCK_MONOTONIC, &t)) die("clock_gettime");
    return t.tv_sec + t.tv_nsec * 1e-9;
}
static uint64_t rdtsc(void) {
    uint32_t lo, hi;
    __asm__ volatile("rdtsc" : "=a"(lo), "=d"(hi));
    return ((uint64_t)hi << 32) | lo;
}
static void nap(double seconds) {
    struct timespec ts = {(time_t)seconds, (long)((seconds - (time_t)seconds) * 1e9)};
    nanosleep(&ts, NULL);
}
static void fence(void) {
    int local = 0;
    __asm__ volatile("lock; addl $0,%0" : "+m"(local) : : "memory", "cc");
}
static int fake_cpus;   /* host tests only: BWPROBE_FAKE_CPUS pretends that many CPUs and pins nothing */
static void pin(int cpu) {
    cpu_set_t set; CPU_ZERO(&set); CPU_SET(cpu, &set);
    if (fake_cpus) return;
    int err = pthread_setaffinity_np(pthread_self(), sizeof(set), &set);
    if (err) { errno = err; die("pthread_setaffinity_np"); }
}

/* Read kernels: far (vprefetch1) and near (vprefetch0) hints follow their own
   cursors, so the distances are counted in lines of the worker's own sequence. */
#define READ_KERNEL(NAME, FAR, NEAR) \
static __attribute__((noinline)) void NAME(const char *p, size_t n, const char *f, const char *q, Sum *s) { \
    ACC_DECL(s); size_t i = 0; (void)f; (void)q; \
    for (; i + 4 <= n; i += 4, p += 256, f += 256, q += 256) { \
        FAR(f); NEAR(q); ACC_ADD(p); FAR(f + 64); NEAR(q + 64); ACC_ADD(p + 64); \
        FAR(f + 128); NEAR(q + 128); ACC_ADD(p + 128); FAR(f + 192); NEAR(q + 192); ACC_ADD(p + 192); \
    } \
    for (; i < n; i++, p += 64, f += 64, q += 64) { FAR(f); NEAR(q); ACC_ADD(p); } \
    ACC_SAVE(s); }
READ_KERNEL(read_none, NOPF, NOPF)
READ_KERNEL(read_near, NOPF, PF0)
READ_KERNEL(read_far, PF1, NOPF)
READ_KERNEL(read_both, PF1, PF0)
READ_KERNEL(read_far2, PF2, NOPF)
READ_KERNEL(read_both2, PF2, PF0)
READ_KERNEL(read_fare, PFE1, NOPF)
READ_KERNEL(read_bothe, PFE1, PF0)
typedef void (*ReadFn)(const char *, size_t, const char *, const char *, Sum *);
static const ReadFn read_kernels[3][4] = {{read_none, read_near, read_far, read_both},
    {read_none, read_near, read_far2, read_both2}, {read_none, read_near, read_fare, read_bothe}};
/* Whole-line streaming stores of the line's own pattern: the array never changes value. */
static __attribute__((noinline)) void write_ngo(char *p, size_t n, size_t line, int poison) {
    size_t m = (line + (size_t)poison) % 251;
    while (n) {
        const size_t k = 251 - m < n ? 251 - m : n;     /* lines until the pattern wraps */
        const char *src = (const char *)pattern[m];
        size_t i = 0;
        for (; i + 4 <= k; i += 4, p += 256, src += 256) {
            STORE_NGO(p, src); STORE_NGO(p + 64, src + 64); STORE_NGO(p + 128, src + 128); STORE_NGO(p + 192, src + 192);
        }
        for (; i < k; i++, p += 64, src += 64) STORE_NGO(p, src);
        n -= k; m = 0;
    }
}

static void pattern_init(void) {
    for (int k = 0; k < 8; k++) for (int j = 0; j < 16; j++) regval[k][j] = (float)-(1 + k * 16 + j);   /* never a pattern value */
    for (int t = 0; t < 251; t++) for (int j = 0; j < 16; j++) {
        uint32_t bits;
        pattern[t][j] = (float)(1 + (t * 16 + j) % 251);
        memcpy(&bits, &pattern[t][j], 4);
        prefix[t + 1][j] = prefix[t][j] + bits;
    }
}
static void add_range(uint32_t sum[16], size_t lo, size_t hi, uint32_t times) {
    for (int j = 0; j < 16; j++)
        sum[j] += times * ((uint32_t)(hi / 251) * prefix[251][j] + prefix[hi % 251][j]
                           - (uint32_t)(lo / 251) * prefix[251][j] - prefix[lo % 251][j]);
}

static inline const char *cptr(const Cursor *c) { return base + ((size_t)c->run[c->j].start + c->o) * 64; }
static inline size_t cleft(const Cursor *c) { return c->run[c->j].n - c->o; }
static inline int cadv(Cursor *c, size_t k) {   /* 1 when the cursor wraps to the start of the list */
    c->o += (uint32_t)k;
    if (c->o < c->run[c->j].n) return 0;
    c->o = 0;
    if (++c->j < c->n) return 0;
    c->j = 0;
    return 1;
}
static void cseek(Cursor *c, size_t k) {
    while (k) { size_t s = cleft(c) < k ? cleft(c) : k; cadv(c, s); k -= s; }
}

/* Queue mode (readers): claim CHUNK runs of the class at a time until the stop, or until every run of the
   class has been read `fixed` times. Hints follow the class sequence, also past the end of the chunk. */
static void timed_queue(Worker *w, ReadFn fn, int far, int near) {
    Queue *qu = &queues[w->cls];
    const size_t limit = (size_t)w->fixed * qu->n;
    Sum s; memset(&s, 0, sizeof s);
    w->nlog = 0;
    w->t0 = now();
    for (;;) {
        if (!w->fixed && stop_flag) break;
        const size_t a = __atomic_fetch_add(&qu->next, CHUNK, __ATOMIC_RELAXED);
        if (w->fixed && a >= limit) break;
        size_t left = w->fixed && limit - a < CHUNK ? limit - a : CHUNK;
        if (w->nlog == w->logcap) {
            w->logcap = w->logcap ? w->logcap * 2 : 4096;
            w->log = realloc(w->log, w->logcap * sizeof *w->log);
            if (!w->log) die("claim log");
        }
        w->log[w->nlog++] = a;
        Cursor c = {qu->run, qu->n, a % qu->n, 0}, f = c, q = c;
        if (far) cseek(&f, w->d1);
        if (near) cseek(&q, w->d0);
        while (left) {
            size_t k = cleft(&c);
            if (far && cleft(&f) < k) k = cleft(&f);
            if (near && cleft(&q) < k) k = cleft(&q);
            fn(cptr(&c), k, cptr(&f), cptr(&q), &s);
            if (far) cadv(&f, k);
            if (near) cadv(&q, k);
            cadv(&c, k);
            if (!c.o) left--;
        }
    }
    w->t1 = now();
    uint32_t want[16] = {0};
    w->lines = 0;
    for (size_t i = 0; i < w->nlog; i++) {
        const size_t a = w->log[i], count = w->fixed && limit - a < CHUNK ? limit - a : CHUNK;
        for (size_t j = 0; j < count; j++) {
            const Run r = qu->run[(a + j) % qu->n];
            add_range(want, r.start, (size_t)r.start + r.n, 1);
            w->lines += r.n;
        }
    }
    w->valid = !memcmp(want, &s, 64);
}
static void timed(Worker *w) {
    const int rd = w->role == R_READ, far = rd && w->d1, near = rd && w->d0;
    const ReadFn fn = read_kernels[cfg.far][(far ? 2 : 0) | (near ? 1 : 0)];
    if (w->queue) { timed_queue(w, fn, far, near); return; }
    Cursor c = {w->run, w->nrun, 0, 0}, f = c, q = c;
    Sum s; memset(&s, 0, sizeof s);
    uint64_t passes = 0;
    if (far) cseek(&f, w->d1);
    if (near) cseek(&q, w->d0);
    w->t0 = now();
    /* Fixed work: exactly `fixed` passes over the owned lines. Otherwise until the stop; a writer always
       completes one pass over its lines. */
    while (w->fixed ? passes < (uint64_t)w->fixed : (!stop_flag || (!rd && !passes))) {
        size_t k = cleft(&c);
        if (far && cleft(&f) < k) k = cleft(&f);
        if (near && cleft(&q) < k) k = cleft(&q);
        if (rd) fn(cptr(&c), k, cptr(&f), cptr(&q), &s);
        else if (w->body) write_reg((char *)cptr(&c), k, (size_t)c.run[c.j].start + c.o, w->body == 1 ? 32 : 4);
        else write_ngo((char *)cptr(&c), k, (size_t)c.run[c.j].start + c.o, 0);
        if (far) cadv(&f, k);
        if (near) cadv(&q, k);
        passes += (uint64_t)cadv(&c, k);
    }
    if (!rd) fence();
    w->t1 = now();
    uint32_t want[16] = {0};
    uint64_t total = 0, part = 0;
    for (size_t j = 0; j < w->nrun; j++) {
        const size_t lo = w->run[j].start, n = w->run[j].n, done_here = j < c.j ? n : j == c.j ? c.o : 0;
        total += n; part += done_here;
        if (rd) { add_range(want, lo, lo + n, (uint32_t)passes); add_range(want, lo, lo + done_here, 1); }
    }
    w->lines = passes * total + part;
    w->valid = rd ? !memcmp(want, &s, 64) : passes >= 1;
}
static void *worker(void *arg) {
    Worker *w = arg;
    pin(w->cpu);
    for (;;) {
        pthread_barrier_wait(&gate);
        const int act = action;
        if (act == A_QUIT) break;
        const size_t lo = lines * (size_t)w->id / (size_t)nworkers, hi = lines * ((size_t)w->id + 1) / (size_t)nworkers;
        if (act == A_INIT) for (size_t i = lo; i < hi; i++) memcpy(base + i * 64, pattern[i % 251], 64);
        else if (act == A_CHECK) {
            w->valid = 1;
            for (size_t i = lo; i < hi; i++) if (memcmp(base + i * 64, pattern[i % 251], 64)) { w->valid = 0; break; }
        } else if (act == A_POISON) {   /* a writer that stores nothing or the wrong line then fails the check */
            if (w->role == R_WRITE) {
                for (size_t j = 0; j < w->nrun; j++) write_ngo(base + (size_t)w->run[j].start * 64, w->run[j].n, w->run[j].start, 1);
                fence();
            }
        } else if (act == A_RCHECK) {   /* register writers: every owned line holds its register value; then restore */
            if (w->role == R_WRITE && w->body) {
                w->valid = 1;
                for (size_t j = 0; j < w->nrun; j++) for (size_t i = w->run[j].start; i < (size_t)w->run[j].start + w->run[j].n; i++)
                    if (memcmp(base + i * 64, regval[i % 8], 64)) w->valid = 0;
                for (size_t j = 0; j < w->nrun; j++) write_ngo(base + (size_t)w->run[j].start * 64, w->run[j].n, w->run[j].start, 0);
                fence();
            }
        } else if (w->role != R_IDLE) timed(w);
        pthread_barrier_wait(&done);
    }
    return NULL;
}
static double stop_time;
static void team(int act, double seconds) {
    action = act; stop_flag = 0;
    pthread_barrier_wait(&gate);
    if (act == A_RUN) { nap(seconds); stop_time = now(); stop_flag = 1; }
    pthread_barrier_wait(&done);
}

/* ---- memory, page frames, runs ---- */
#if defined(__linux__)
static sigjmp_buf huge_fault;
static void huge_bus(int signo) { (void)signo; siglongjmp(huge_fault, 1); }
/* Old MPSS hugetlbfs has no fallocate: fault one byte per huge page under a SIGBUS handler. */
static int commit_huge(void *region, size_t bytes) {
    struct sigaction sa, old;
    int okay = 0;
    memset(&sa, 0, sizeof sa); sa.sa_handler = huge_bus; sigemptyset(&sa.sa_mask);
    sigaction(SIGBUS, &sa, &old);
    if (!sigsetjmp(huge_fault, 1)) {
        for (size_t i = 0; i < bytes; i += 2097152) ((volatile char *)region)[i] = 0;
        okay = 1;
    }
    sigaction(SIGBUS, &old, NULL);
    return okay;
}
#endif
static void *map_region(size_t bytes, int huge, int *actual) {
    void *region = MAP_FAILED;
    *actual = 0;
#if defined(__linux__)
    if (huge) {
        char path[] = "/mnt/huge/bwprobe-XXXXXX";
        int fd = mkstemp(path);
        struct statfs fs;
        if (fd >= 0) {
            unlink(path);
            if (!fstatfs(fd, &fs) && (unsigned long)fs.f_type == 0x958458f6UL && !ftruncate(fd, (off_t)bytes)) {
                region = mmap(NULL, bytes, PROT_READ | PROT_WRITE, MAP_SHARED, fd, 0);
                if (region != MAP_FAILED) {
                    if (commit_huge(region, bytes)) *actual = 1;
                    else { munmap(region, bytes); region = MAP_FAILED; }
                }
            }
            close(fd);
        }
    }
#else
    (void)huge;
#endif
    if (region == MAP_FAILED) {
        region = mmap(NULL, bytes, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
        if (region == MAP_FAILED) die("mmap");
#ifdef MADV_NOHUGEPAGE
        madvise(region, bytes, MADV_NOHUGEPAGE);
#endif
        for (size_t i = 0; i < bytes; i += 4096) ((volatile char *)region)[i] = 0;
    }
    return region;
}
/* One frame number per page from /proc/self/pagemap (an existing read-only
   interface; S15-40 stage 0). Returns 0 when any frame is unavailable. */
static int read_pfns(const char *region, size_t pages, size_t page_bytes, uint64_t *out) {
    if (cfg.fake_pfn) { for (size_t i = 0; i < pages; i++) out[i] = 4096 + i * (page_bytes / 4096); return 1; }
    int fd = open("/proc/self/pagemap", O_RDONLY), ok = fd >= 0;
    for (size_t i = 0; ok && i < pages; i++) {
        uint64_t entry = 0;
        const off_t at = (off_t)(((uintptr_t)region + i * page_bytes) / 4096 * 8);
        if (pread(fd, &entry, 8, at) != 8 || !(entry >> 63) || !(entry & ((1ULL << 55) - 1))) ok = 0;
        out[i] = entry & ((1ULL << 55) - 1);
    }
    if (fd >= 0) close(fd);
    return ok;
}
/* A region whose page frames are known: huge pages if their frames can be read, else small pages. */
static char *map_frames(size_t bytes, int huge, int *actual, uint64_t **frames, int *ok) {
    for (;;) {
        char *region = map_region(bytes, huge, actual);
        const size_t page = *actual ? 2097152 : 4096, pages = (bytes + page - 1) / page;
        *frames = realloc(*frames, pages * sizeof **frames);
        if (!*frames) die("frame table");
        *ok = read_pfns(region, pages, page, *frames);
        if (*ok || !*actual) return region;
        munmap(region, bytes); huge = 0;
    }
}
/* The class of a run: its index modulo M, or (wrong-map control) a fixed pseudo-random class. */
static inline unsigned class_of(uint64_t run) {
    return (unsigned)((cfg.shuffle ? (run * 0x9E3779B97F4A7C15ULL) >> 40 : run) % cfg.M);
}
static void build_runs(unsigned G, unsigned phase) {
    nall = 0;
    for (size_t pg = 0; pg < npage; pg++) {
        uint64_t P = pfn[pg] * 64 + G - phase % G;
        size_t i = pg * lpp;
        const size_t end = i + lpp < lines ? i + lpp : lines;
        while (i < end) {
            size_t left = G - P % G;
            if (left > end - i) left = end - i;
            allrun[nall] = (Run){(uint32_t)i, (uint32_t)left};
            allcls[nall++] = (unsigned char)class_of(P / G);
            i += left; P += left;
        }
    }
}

/* ---- ownership ---- */
static void push(Worker *w, Run r) {
    if (w->nrun == w->cap) {
        w->cap = w->cap ? w->cap * 2 : 64;
        w->run = realloc(w->run, w->cap * sizeof(Run));
        if (!w->run) die("run list");
    }
    w->run[w->nrun++] = r;
}
/* Contiguous lines [lo,hi) split evenly over the listed workers, in 4096-line runs. */
static void give_block(const int *th, int n, size_t lo, size_t hi, int role) {
    for (int t = 0; t < n; t++) {
        Worker *w = &workers[th[t]];
        const size_t a = lo + (hi - lo) * (size_t)t / (size_t)n, b = lo + (hi - lo) * ((size_t)t + 1) / (size_t)n;
        w->role = role;
        for (size_t i = a; i < b; i += 4096) push(w, (Run){(uint32_t)i, (uint32_t)(b - i < 4096 ? b - i : 4096)});
    }
}
/* The runs whose class (run index mod M) is in mask, in address order: each
   worker gets a contiguous share (deal 0) or groups of `deal` runs in turn. */
static void give_class(const int *th, int n, uint64_t mask, unsigned deal, int role) {
    size_t total = 0, s = 0;
    if (!n) return;
    for (size_t k = 0; k < nall; k++) if (mask >> allcls[k] & 1) total++;
    for (size_t k = 0; k < nall; k++) if (mask >> allcls[k] & 1) {
        push(&workers[th[deal ? (s / deal) % (size_t)n : s * (size_t)n / total]], allrun[k]);
        s++;
    }
    for (int t = 0; t < n; t++) workers[th[t]].role = workers[th[t]].nrun ? role : R_IDLE;
}
static int starts(const char *s, const char *word, const char **rest) {
    size_t n = strlen(word);
    if (strncmp(s, word, n)) return 0;
    *rest = s + n;
    return 1;
}
/* Case grammar: NAME[@THREADS][~NEAR,FAR][!PASSES][/CHASE]; see the README block in
   docs/research/bandwidth-moonshot-2.md. Returns the chase class mask
   (0 none) through *chase; 0 on a malformed case. */
static int build_case(const char *spec, uint64_t *chase, int *needs_map) {
    char name[64]; const char *rest;
    int act[1024], n = nworkers, half[2][1024], nh[2] = {0, 0};
    size_t d0 = cfg.d0, d1 = cfg.d1;
    const uint64_t all = cfg.M == 64 ? ~0ULL : (1ULL << cfg.M) - 1;
    *chase = 0; *needs_map = 0;
    if (strlen(spec) >= sizeof name) return 0;
    strcpy(name, spec);
    char *p = strchr(name, '/');
    if (p) {
        *p++ = 0;
        if (!strcmp(p, "all")) *chase = all;
        else if (*p == 'c' && atoi(p + 1) < (int)cfg.M) { *chase = 1ULL << atoi(p + 1); *needs_map = 1; }
        else return 0;
    }
    case_fixed = 0;
    if ((p = strchr(name, '!'))) { *p++ = 0; case_fixed = atoi(p); if (case_fixed < 1) return 0; }
    if ((p = strchr(name, '~'))) { *p++ = 0; if (sscanf(p, "%zu,%zu", &d0, &d1) != 2) return 0; }
    if ((p = strchr(name, '@'))) { *p++ = 0; n = atoi(p); }
    if (n < 1 || (n > ncores && n % ncores) || n > nworkers) return 0;
    for (int i = 0; i < n; i++) act[i] = n <= ncores ? (int)((size_t)i * (size_t)ncores / (size_t)n) : i;
    for (int t = 0; t < nworkers; t++) {
        workers[t].role = R_IDLE; workers[t].nrun = 0; workers[t].d0 = d0; workers[t].d1 = d1;
        workers[t].cls = -1; workers[t].fixed = case_fixed; workers[t].queue = 0; workers[t].body = 0;
    }
    for (unsigned c = 0; c < 64; c++) queues[c].n = 0;
    const int cores = n <= ncores ? n : ncores;       /* active cores; worker i sits on core i % cores */
    for (int i = 0; i < n; i++) { const int h = (i % cores) & 1; half[h][nh[h]++] = act[i]; }
    if (!strcmp(name, "idle")) return 1;
    /* S15-36: wext<E>, cext<E>, sext<E>: worker i writes its own E MiB at i x E MiB, with the pattern-load body,
       long register bursts or short register bursts. */
    if ((name[0] == 'w' || name[0] == 'c' || name[0] == 's') && starts(name + 1, "ext", &rest)) {
        const size_t per = (size_t)atoi(rest) * 16384;
        if (!per || per * (size_t)n > lines) return 0;
        for (int i = 0; i < n; i++) {
            give_block(&act[i], 1, per * (size_t)i, per * ((size_t)i + 1), R_WRITE);
            workers[act[i]].body = name[0] == 'c' ? 1 : name[0] == 's' ? 2 : 0;
        }
        return 1;
    }
    if (!strcmp(name, "block")) { give_block(act, n, 0, lines, R_READ); return 1; }
    if (!strcmp(name, "wblock")) { give_block(act, n, 0, lines, R_WRITE); return 1; }
    if (!strcmp(name, "rhalf") || !strcmp(name, "rwmix")) give_block(half[0], nh[0], 0, lines / 2, R_READ);
    if (!strcmp(name, "whalf") || !strcmp(name, "rwmix")) give_block(half[1], nh[1], lines / 2, lines, R_WRITE);
    if (!strcmp(name, "rhalf") || !strcmp(name, "whalf") || !strcmp(name, "rwmix")) return 1;
    *needs_map = 1;
    const uint64_t low = (1ULL << cfg.M / 2) - 1, even = all / 3;     /* classes 0..M/2-1; even classes */
    if (!strcmp(name, "rset") || !strcmp(name, "rwseg")) give_class(half[0], nh[0], low, 0, R_READ);
    if (!strcmp(name, "wset") || !strcmp(name, "rwseg")) give_class(half[1], nh[1], all & ~low, 0, R_WRITE);
    if (!strcmp(name, "rwsegx")) { give_class(half[0], nh[0], even, 0, R_READ); give_class(half[1], nh[1], all & ~even, 0, R_WRITE); }
    if (!strcmp(name, "rset") || !strcmp(name, "wset") || !strcmp(name, "rwseg") || !strcmp(name, "rwsegx")) return 1;
    unsigned k = 0, deal = 0, rot = 0, step = 1;
    int grouped = 0, role = R_READ, queue = 0;
    const char *nm = name;
    if (starts(name, "wconc", &rest) || !strcmp(name, "wcomb")) { role = R_WRITE; nm = name + 1; }
    if (starts(name, "qgrp", &rest) || !strcmp(name, "qcomb")) { queue = 1; nm = name + 1; }
    if (!strcmp(nm, "comb")) k = cfg.M;
    else if (!strcmp(nm, "conc2x")) { k = 2; step = cfg.M / 2; }
    else if (starts(nm, "conc", &rest)) k = (unsigned)atoi(rest);
    else if (starts(nm, "bank", &rest)) { k = 1; deal = (unsigned)atoi(rest); if (!deal) return 0; }
    else if (starts(nm, "grp", &rest)) { k = cfg.M; grouped = 1; rot = (unsigned)atoi(rest); }
    if (!k || k > cfg.M) return 0;
    for (unsigned c = 0; c < k; c++) {          /* workers of class slot c */
        int th[1024], m = 0;
        for (int i = 0; i < n; i++) {
            const unsigned slot = grouped ? (unsigned)((size_t)(i % cores) * k / (size_t)cores) : (unsigned)i % k;
            if (slot == c) th[m++] = act[i];
        }
        const unsigned cls = (c * step + rot) % cfg.M;
        if (queue && m) {       /* the class's runs go to its queue; its workers claim from it */
            Queue *qu = &queues[cls];
            for (size_t j = 0; j < nall; j++) if (allcls[j] == cls) {
                if (qu->n == qu->cap) {
                    qu->cap = qu->cap ? qu->cap * 2 : 4096;
                    qu->run = realloc(qu->run, qu->cap * sizeof(Run));
                    if (!qu->run) die("class queue");
                }
                qu->run[qu->n++] = allrun[j];
            }
            for (int t = 0; t < m; t++) { workers[th[t]].role = qu->n ? R_READ : R_IDLE; workers[th[t]].queue = 1; }
        } else give_class(th, m, 1ULL << cls, deal, role);
        for (int t = 0; t < m; t++) workers[th[t]].cls = (int)cls;
    }
    return 1;
}

/* ---- chase on a reserved core ---- */
#define BATCH 1024
#define CHASE_MAX 32768
static char *chase_map;
static size_t chase_lines, chase_lpp, chase_live;
static uint64_t *chase_pfn, chase_mask;
static int chase_cpu = -1, chase_huge, chase_n;
static volatile int chase_on, chase_quit;
static void *volatile chase_head;
static double chase_t0[CHASE_MAX], chase_t1[CHASE_MAX];
static void chase_build(uint64_t mask) {       /* one random cycle through the lines whose class is in mask */
    uint32_t *order = malloc(chase_lines * sizeof *order);
    size_t n = 0;
    uint64_t x = 0x9e3779b97f4a7c15ULL;
    if (!order) die("chase order");
    for (size_t i = 0; i < chase_lines; i++) {
        const uint64_t P = chase_pfn[i / chase_lpp] * 64 + i % chase_lpp + cfg.G - cfg.phase % cfg.G;
        if (!pfn_ok || (mask >> class_of(P / cfg.G) & 1)) order[n++] = (uint32_t)i;
    }
    if (n < 2) die("chase class is empty");
    for (size_t i = n - 1; i > 0; i--) {
        x ^= x << 13; x ^= x >> 7; x ^= x << 17;
        const size_t j = x % (i + 1); const uint32_t t = order[i]; order[i] = order[j]; order[j] = t;
    }
    for (size_t i = 0; i < n; i++) *(void **)(chase_map + (size_t)order[i] * 64) = chase_map + (size_t)order[(i + 1) % n] * 64;
    chase_head = chase_map + (size_t)order[0] * 64;
    chase_live = n; chase_mask = mask;
    free(order);
}
static void *chaser(void *arg) {
    (void)arg; pin(chase_cpu);
    void *p = NULL;
    while (!chase_quit) {
        if (!chase_on) { p = NULL; nap(0.0002); continue; }
        if (!p) p = chase_head;
        const double t0 = now();
        for (int i = 0; i < BATCH; i++) p = *(void *volatile *)p;
        const double t1 = now();
        const int k = chase_n;
        if (k < CHASE_MAX) { chase_t0[k] = t0; chase_t1[k] = t1; __atomic_store_n(&chase_n, k + 1, __ATOMIC_RELEASE); }
    }
    return NULL;
}
static int cmp(const void *x, const void *y) {
    const double a = *(const double *)x, b = *(const double *)y;
    return (a > b) - (a < b);
}

static double thread_rate[101][1024], finish_spread[101];
static int sample_index;
/* One sample: returns total decimal GB/s over the envelope; fills reader and writer parts. */
static double sample(double seconds, double *rgb, double *wgb, double *tmin, double *tmax, double *lat, int *batches, int *valid) {
    const double lo = now();
    for (unsigned c = 0; c < 64; c++) queues[c].next = 0;
    __atomic_store_n(&chase_n, 0, __ATOMIC_RELEASE);
    chase_on = chase_mask != 0;
    team(A_RUN, seconds);
    chase_on = 0;
    const double hi = now();
    double first = 0, last = 0, last_start = 0, first_finish = 0, bytes[3] = {0, 0, 0};
    int n = 0;
    *tmin = 0; *tmax = 0;
    for (int t = 0; t < nworkers; t++) {
        const Worker *w = &workers[t];
        thread_rate[sample_index][t] = 0;
        if (w->role == R_IDLE) continue;
        const double rate = w->t1 > w->t0 ? (double)w->lines * 64 / (w->t1 - w->t0) / 1e9 : 0;
        thread_rate[sample_index][t] = rate;
        if (!n || w->t1 < first_finish) first_finish = w->t1;
        if (!n || w->t0 < first) first = w->t0;
        if (!n || w->t1 > last) last = w->t1;
        if (!n || w->t0 > last_start) last_start = w->t0;
        if (!n || rate < *tmin) *tmin = rate;
        if (!n || rate > *tmax) *tmax = rate;
        bytes[w->role] += (double)w->lines * 64;
        if (!w->valid) *valid = 0;
        n++;
    }
    const double span = n ? last - first : 1;
    finish_spread[sample_index] = n ? (last - first_finish) / span : 0;
    *rgb = bytes[R_READ] / span / 1e9; *wgb = bytes[R_WRITE] / span / 1e9;
    static double ns[CHASE_MAX];
    const int total = __atomic_load_n(&chase_n, __ATOMIC_ACQUIRE);
    int m = 0;
    /* Batches wholly between the last worker start and the stop (the whole nap for an idle case). */
    for (int i = 0; i < total; i++)
        if (chase_t0[i] >= (n ? last_start : lo) && chase_t1[i] <= (n ? stop_time : hi))
            ns[m++] = (chase_t1[i] - chase_t0[i]) / BATCH * 1e9;
    qsort(ns, (size_t)m, sizeof(double), cmp);
    *lat = m ? ns[m / 2] : 0; *batches = m;
    return *rgb + *wgb;
}
static void print_list(const char *key, const double *v, int n, const char *fmt) {
    printf(",\"%s\":[", key);
    for (int i = 0; i < n; i++) { if (i) putchar(','); printf(fmt, v[i]); }
    putchar(']');
}
/* No line may have two owners; returns the number of owned lines. */
static size_t owned_lines(void) {
    static unsigned char *seen;
    size_t total = 0;
    if (!seen && !(seen = malloc(lines))) die("ownership map");
    memset(seen, 0, lines);
    for (int t = 0; t < nworkers; t++) for (size_t j = 0; j < workers[t].nrun; j++) {
        const Run r = workers[t].run[j];
        if ((size_t)r.start + r.n > lines || memchr(seen + r.start, 1, r.n)) { errno = EINVAL; die("a line has two owners"); }
        memset(seen + r.start, 1, r.n);
        total += r.n;
    }
    for (unsigned c = 0; c < 64; c++) for (size_t j = 0; j < queues[c].n; j++) {
        const Run r = queues[c].run[j];
        if (memchr(seen + r.start, 1, r.n)) { errno = EINVAL; die("a line has two owners"); }
        memset(seen + r.start, 1, r.n);
        total += r.n;
    }
    return total;
}
static int run_case(const char *spec) {
    uint64_t chase;
    int needs_map, valid = 1, nb[101], readers = 0, writers = 0, registers = 0;
    double gb[101], rgb[101], wgb[101], tmin[101], tmax[101], lat[101], nbd[101];
    if (!build_case(spec, &chase, &needs_map)) { printf("{\"kind\":\"skip\",\"name\":\"%s\",\"why\":\"malformed or thread count\"}\n", spec); return 1; }
    if (needs_map && !pfn_ok) { printf("{\"kind\":\"skip\",\"name\":\"%s\",\"why\":\"page frames unavailable\"}\n", spec); return 1; }
    if (chase && chase_cpu < 0) { printf("{\"kind\":\"skip\",\"name\":\"%s\",\"why\":\"no --chase-core\"}\n", spec); return 1; }
    const size_t owned = owned_lines();
    if (chase != chase_mask && chase) chase_build(chase);
    chase_mask = chase;
    for (int t = 0; t < nworkers; t++) {
        readers += workers[t].role == R_READ; writers += workers[t].role == R_WRITE;
        registers += workers[t].role == R_WRITE && workers[t].body;
    }
    if (writers) team(A_POISON, 0);
    for (int r = 0; r < cfg.repeats; r++) {
        sample_index = r;
        gb[r] = sample(case_fixed ? 0 : cfg.seconds, &rgb[r], &wgb[r], &tmin[r], &tmax[r], &lat[r], &nb[r], &valid);
        nbd[r] = nb[r];
    }
    if (registers) {
        team(A_RCHECK, 0);
        for (int t = 0; t < nworkers; t++) if (workers[t].role == R_WRITE && workers[t].body && !workers[t].valid) valid = 0;
    }
    if (writers) {
        team(A_CHECK, 0);
        for (int t = 0; t < nworkers; t++) if (!workers[t].valid) valid = 0;
    }
    printf("{\"kind\":\"case\",\"name\":\"%s\",\"G\":%u,\"M\":%u,\"phase\":%u,\"map_found\":%s,\"readers\":%d,\"writers\":%d,\"owned_lines\":%zu,\"seconds\":%.3f,\"valid\":%s",
           spec, cfg.G, cfg.M, cfg.phase, map_found ? "true" : "false", readers, writers, owned, cfg.seconds, valid ? "true" : "false");
    print_list("gbs", gb, cfg.repeats, "%.4f"); print_list("read_gbs", rgb, cfg.repeats, "%.4f");
    print_list("write_gbs", wgb, cfg.repeats, "%.4f"); print_list("thread_min_gbs", tmin, cfg.repeats, "%.4f");
    print_list("thread_max_gbs", tmax, cfg.repeats, "%.4f");
    printf(",\"fixed_passes\":%d", case_fixed);
    print_list("finish_spread", finish_spread, cfg.repeats, "%.4f");
    for (int field = 0; field < 3; field++) {      /* per active worker: median rate, class, core */
        printf(",\"%s\":[", field == 0 ? "thread_gbs" : field == 1 ? "thread_class" : "thread_core");
        for (int t = 0, first = 1; t < nworkers; t++) if (workers[t].role != R_IDLE) {
            double v[101];
            for (int r = 0; r < cfg.repeats; r++) v[r] = thread_rate[r][t];
            qsort(v, (size_t)cfg.repeats, sizeof(double), cmp);
            if (!first) putchar(',');
            first = 0;
            if (field == 0) printf("%.4f", v[cfg.repeats / 2]);
            else printf("%d", field == 1 ? workers[t].cls : workers[t].core);
        }
        putchar(']');
    }
    if (chase) {
        printf(",\"chase_lines\":%zu,\"chase_page_bytes\":%d", chase_live, chase_huge ? 2097152 : 4096);
        print_list("chase_ns", lat, cfg.repeats, "%.2f"); print_list("chase_batches", nbd, cfg.repeats, "%.0f");
    }
    puts("}");
    return valid;
}
/* Phase scan: one class at 16 fronts; the phase that puts every owned run on
   one channel gives the lowest rate. Picks G, phase; reports the period check. */
static double scan_point(unsigned G, unsigned M, unsigned phase, int threads) {
    char spec[32]; uint64_t chase; int needs, nb, valid = 1;
    double r, w, a, b, lat;
    cfg.G = G; cfg.M = M; cfg.phase = phase;
    build_runs(G, phase);
    snprintf(spec, sizeof spec, "conc1@%d", threads);
    if (!build_case(spec, &chase, &needs)) die("scan case");
    chase_mask = 0; sample_index = 0;
    const double gbs = sample(cfg.scan_seconds, &r, &w, &a, &b, &lat, &nb, &valid);
    printf("{\"kind\":\"scan\",\"G\":%u,\"M\":%u,\"phase\":%u,\"threads\":%d,\"gbs\":%.4f,\"valid\":%s}\n", G, M, phase, threads, gbs, valid ? "true" : "false");
    return gbs;
}
static void scan(void) {
    const unsigned Gs[2] = {62, 64};
    const int threads = ncores < 16 ? ncores : 16;
    double best = 0, best_depth = 0;
    unsigned bg = 62, bp = 0;
    for (int g = 0; g < 2; g++) {
        double lo = 0, hi = 0; unsigned at = 0;
        for (unsigned p = 0; p < Gs[g]; p += 8) {
            const double v = scan_point(Gs[g], 16, p, threads);
            if (!p || v < lo) { lo = v; at = p; }
            if (!p || v > hi) hi = v;
        }
        const int center = (int)at;
        for (int d = -6; d <= 6; d += 2) if (d) {
            const unsigned p = (unsigned)(center + (int)Gs[g] + d) % Gs[g];
            const double v = scan_point(Gs[g], 16, p, threads);
            if (v < lo) { lo = v; at = p; }
        }
        if (lo > 0 && hi / lo > best_depth) { best_depth = hi / lo; best = lo; bg = Gs[g]; bp = at; }
    }
    map_found = best_depth >= 1.5;
    printf("{\"kind\":\"map\",\"G\":%u,\"phase\":%u,\"depth\":%.4f,\"min_gbs\":%.4f,\"map_found\":%s}\n", bg, bp, best_depth, best, map_found ? "true" : "false");
    scan_point(bg, 8, bp, threads); scan_point(bg, 32, bp, threads);
    cfg.G = bg; cfg.M = 16; cfg.phase = bp;
    build_runs(bg, bp);
}

/* ---- request-pool bursts on one core (see the note, "Pool probe") ---- */
enum { C_LD, C_SEQ, C_P0, C_P1, C_P2, C_NTA, C_E0, C_E1, C_MIX01, C_MIXE, C_COUNT };
static const char *class_names[] = {"ld", "seq", "p0", "p1", "p2", "nta", "e0", "e1", "mix01", "mixe"};
static inline void hint(int cls, int i, const char *p) {
    (void)p;
#if NATIVE
    if (cls == C_MIX01) cls = i & 1 ? C_P0 : C_P1;
    if (cls == C_MIXE) cls = i & 1 ? C_P0 : C_E1;
    switch (cls) {
    case C_P0: PF("vprefetch0", p); break;
    case C_P1: PF("vprefetch1", p); break;
    case C_P2: PF("vprefetch2", p); break;
    case C_NTA: PF("vprefetchnta", p); break;
    case C_E0: PF("vprefetche0", p); break;
    case C_E1: PF("vprefetche1", p); break;
    default: break;
    }
#else
    (void)cls; (void)i;
#endif
}
typedef struct { int cpu, id; char *region; size_t n; double hz; uint64_t sink; pthread_barrier_t *go; } Pool;
static void *pool_thread(void *arg) {
    static const int Ks[] = {1, 2, 4, 6, 8, 10, 12, 16, 20, 24, 28, 32, 40, 48, 64, 96};
    Pool *pl = arg;
    const int reps = 300;
    static __thread uint64_t last[300], every[300], settled[300];
    const char *addr[96];
    uint64_t x = 0x2545f4914f6cdd1dULL + (uint64_t)pl->id, at = 0, sink = 0;
    uint32_t *order = malloc(pl->n * sizeof *order);
    pin(pl->cpu);
    if (!order) die("pool order");
    for (size_t i = 0; i < pl->n; i++) order[i] = (uint32_t)i;
    for (size_t i = pl->n - 1; i > 0; i--) {
        x ^= x << 13; x ^= x >> 7; x ^= x << 17;
        const size_t j = x % (i + 1); const uint32_t t = order[i]; order[i] = order[j]; order[j] = t;
    }
    const uint64_t settle = (uint64_t)(pl->hz * 8e-6);
    pthread_barrier_wait(pl->go);
    for (int cls = 0; cls < C_COUNT; cls++) for (size_t ki = 0; ki < sizeof Ks / sizeof *Ks; ki++) {
        const int K = Ks[ki];
        if (cls == C_SEQ && K > 64) continue;
        for (int r = 0; r < 2 * reps; r++) {
            if (cls == C_SEQ) {   /* K consecutive lines from the start of a fresh 4 KiB block */
                const char *page = pl->region + ((size_t)order[at++ % pl->n] & ~(size_t)63) * 64;
                for (int i = 0; i < K; i++) addr[i] = page + i * 64;
            } else for (int i = 0; i < K; i++) addr[i] = pl->region + (size_t)order[at++ % pl->n] * 64;
            const uint64_t t0 = rdtsc();
            for (int i = 0; i < K; i++) hint(cls, i, addr[i]);
            if (r & 1) {          /* settled: let every accepted hint arrive, then time the loads */
                while (rdtsc() - t0 < settle) {}
                const uint64_t t1 = rdtsc();
                for (int i = 0; i < K; i++) sink += *(const uint64_t *)addr[i];
                settled[r / 2] = rdtsc() - t1;
            } else if (cls <= C_SEQ) {   /* no hints: K dependent-free loads in order */
                for (int i = 0; i < K; i++) sink += *(const uint64_t *)addr[i];
                last[r / 2] = 0; every[r / 2] = rdtsc() - t0;
            } else {              /* immediate: the last-issued line first, then the others */
                sink += *(const uint64_t *)addr[K - 1];
                const uint64_t t1 = rdtsc();
                for (int i = K - 2; i >= 0; i--) sink += *(const uint64_t *)addr[i];
                last[r / 2] = t1 - t0; every[r / 2] = rdtsc() - t0;
            }
        }
        double v[3][300];
        for (int r = 0; r < reps; r++) { v[0][r] = last[r] / pl->hz * 1e9; v[1][r] = every[r] / pl->hz * 1e9; v[2][r] = settled[r] / pl->hz * 1e9; }
        for (int k = 0; k < 3; k++) qsort(v[k], reps, sizeof(double), cmp);
        flockfile(stdout);
        printf("{\"kind\":\"pool\",\"thread\":%d,\"class\":\"%s\",\"K\":%d,\"last_ns\":%.1f,\"all_ns\":%.1f,\"settled_ns\":%.1f,\"all_p10_ns\":%.1f,\"all_p90_ns\":%.1f}\n",
               pl->id, class_names[cls], K, v[0][reps / 2], v[1][reps / 2], v[2][reps / 2], v[1][reps / 10], v[1][reps * 9 / 10]);
        funlockfile(stdout);
    }
    pl->sink = sink;
    free(order);
    return NULL;
}
static void pool_mode(void) {
    const size_t bytes = (16u << 20) / (unsigned)cfg.pool;   /* 8 huge pages in all: inside the first-level 2 MiB DTLB */
    int huge;
    Pool pl[2];
    pthread_t th[2];
    pthread_barrier_t go;
    char *region = map_region(bytes * (size_t)cfg.pool, 1, &huge);
    const uint64_t c0 = rdtsc(); const double t0 = now();
    nap(0.05);
    const double hz = (double)(rdtsc() - c0) / (now() - t0);
    printf("{\"kind\":\"pool_config\",\"threads\":%d,\"core\":%d,\"page_bytes\":%d,\"tsc_hz\":%.0f,\"settle_ns\":8000,\"repeats\":300}\n",
           cfg.pool, workers[0].core, huge ? 2097152 : 4096, hz);
    pthread_barrier_init(&go, NULL, (unsigned)cfg.pool);
    for (int t = 0; t < cfg.pool; t++) {
        pl[t] = (Pool){workers[t * ncores].cpu, t, region + (size_t)t * bytes, bytes / 64, hz, 0, &go};
        if (pthread_create(&th[t], NULL, pool_thread, &pl[t])) die("pool thread");
    }
    for (int t = 0; t < cfg.pool; t++) pthread_join(th[t], NULL);
}

/* ---- topology and main ---- */
static int core_of(int cpu) {
    char path[128]; int id = -1;
    const char *fake = getenv("BWPROBE_FAKE_SIBLINGS");
    if (!NATIVE && fake && atoi(fake) > 0) return cpu / atoi(fake);
    snprintf(path, sizeof path, "/sys/devices/system/cpu/cpu%d/topology/core_id", cpu);
    FILE *f = fopen(path, "r");
    if (f) { if (fscanf(f, "%d", &id) != 1) id = -1; fclose(f); }
    if (id < 0 && NATIVE) die("core topology unavailable");
    return id < 0 ? cpu : id;
}
static void topology(void) {
    cpu_set_t mask; CPU_ZERO(&mask);
    int cores[1024], m = 0;
    if (sched_getaffinity(0, sizeof mask, &mask)) die("sched_getaffinity");
    if (!NATIVE && getenv("BWPROBE_FAKE_CPUS")) fake_cpus = atoi(getenv("BWPROBE_FAKE_CPUS"));
    for (int i = 0; i < CPU_SETSIZE && allowed < 1024; i++) if (fake_cpus ? i < fake_cpus : CPU_ISSET(i, &mask)) {
        cpu_list[allowed] = i; core_list[allowed] = core_of(i); rank_list[allowed] = 0;
        for (int j = 0; j < allowed; j++) if (core_list[j] == core_list[allowed]) rank_list[allowed]++;
        if (!rank_list[allowed] && core_list[allowed] != cfg.chase_core) {
            int j = m++;
            for (; j > 0 && cores[j - 1] > core_list[allowed]; j--) cores[j] = cores[j - 1];
            cores[j] = core_list[allowed];
        }
        if (core_list[allowed] == cfg.chase_core && !rank_list[allowed]) chase_cpu = i;
        allowed++;
    }
    if (cfg.chase_core >= 0 && chase_cpu < 0) die("chase core not granted");
    ncores = cfg.cores ? cfg.cores : m;
    if (ncores < 1 || ncores > m) die("more cores requested than granted");
    nworkers = ncores * cfg.siblings;
    for (int r = 0; r < cfg.siblings; r++) for (int c = 0; c < ncores; c++) {
        const int want = cores[(size_t)c * (size_t)m / (size_t)ncores];
        Worker *w = &workers[r * ncores + c];
        w->id = r * ncores + c; w->core = want; w->cpu = -1;
        for (int i = 0; i < allowed; i++) if (core_list[i] == want && rank_list[i] == r) w->cpu = cpu_list[i];
        if (w->cpu < 0) die("a selected core lacks the requested siblings");
    }
}
int main(int argc, char **argv) {
    int first_case = argc, ok = 1;
    for (int i = 1; i < argc; i++) {
        const char *k = argv[i], *v = i + 1 < argc ? argv[i + 1] : "";
        if (!strcmp(k, "--case")) { first_case = i + 1; break; }
        if (!strcmp(k, "--scan")) { cfg.scan = 1; continue; }
        if (!strcmp(k, "--fake-pfn")) { cfg.fake_pfn = 1; continue; }
        if (!strcmp(k, "--shuffle-map")) { cfg.shuffle = 1; continue; }
        if (i + 1 >= argc) die("option needs a value");
        i++;
        if (!strcmp(k, "--mib")) cfg.mib = atoi(v);
        else if (!strcmp(k, "--pages")) cfg.huge = !strcmp(v, "huge");
        else if (!strcmp(k, "--cores")) cfg.cores = atoi(v);
        else if (!strcmp(k, "--siblings")) cfg.siblings = atoi(v);
        else if (!strcmp(k, "--chase-core")) cfg.chase_core = atoi(v);
        else if (!strcmp(k, "--chase-mib")) cfg.chase_mib = atoi(v);
        else if (!strcmp(k, "--repeats")) cfg.repeats = atoi(v);
        else if (!strcmp(k, "--seconds")) cfg.seconds = atof(v);
        else if (!strcmp(k, "--scan-seconds")) cfg.scan_seconds = atof(v);
        else if (!strcmp(k, "--run")) cfg.G = (unsigned)atoi(v);
        else if (!strcmp(k, "--period")) cfg.M = (unsigned)atoi(v);
        else if (!strcmp(k, "--phase")) { cfg.phase = (unsigned)atoi(v); map_found = 1; }
        else if (!strcmp(k, "--pf0")) cfg.d0 = (size_t)atoi(v);
        else if (!strcmp(k, "--pf1")) cfg.d1 = (size_t)atoi(v);
        else if (!strcmp(k, "--alarm")) cfg.alarm = atoi(v);
        else if (!strcmp(k, "--pool")) cfg.pool = atoi(v);
        else if (!strcmp(k, "--far")) cfg.far = !strcmp(v, "p2") ? 1 : !strcmp(v, "e1") ? 2 : !strcmp(v, "p1") ? 0 : 99;
        else die("unknown option");
    }
    if (cfg.mib < 1 || cfg.mib > 8192 || cfg.siblings < 1 || cfg.siblings > 4 || cfg.repeats < 1 || cfg.repeats > 101
        || cfg.G < 8 || cfg.M < 1 || cfg.M > 64 || cfg.seconds <= 0 || cfg.alarm < 1 || cfg.pool < 0 || cfg.pool > 2
        || cfg.chase_mib < 1 || cfg.far > 2) { errno = EINVAL; die("invalid option value"); }
    signal(SIGALRM, SIG_DFL);
    { sigset_t only; sigemptyset(&only); sigaddset(&only, SIGALRM); sigprocmask(SIG_UNBLOCK, &only, NULL); }
    setvbuf(stdout, NULL, _IOLBF, 0);
    alarm((unsigned)cfg.alarm);
    if (cfg.pool) cfg.siblings = cfg.pool;
    if (!NATIVE && getenv("BWPROBE_DROP_LINE")) drop_line = atol(getenv("BWPROBE_DROP_LINE"));
    topology();
    pattern_init();
    if (cfg.pool) { pool_mode(); puts("{\"kind\":\"end\",\"valid\":true}"); return 0; }
    lines = (size_t)cfg.mib * 16384;
    base = map_frames(lines * 64, cfg.huge, &actual_huge, &pfn, &pfn_ok);
    lpp = (actual_huge ? 2097152 : 4096) / 64; npage = (lines + lpp - 1) / lpp;
    const size_t cap = lines / (cfg.G < 62 ? cfg.G : 62) + 2 * npage + 2;
    allrun = malloc(cap * sizeof *allrun);
    allcls = malloc(cap);
    if (!allrun || !allcls) die("tables");
    if (chase_cpu >= 0) {
        pthread_t th;
        int frames_ok;
        chase_lines = (size_t)cfg.chase_mib * 16384;
        chase_map = map_frames(chase_lines * 64, 1, &chase_huge, &chase_pfn, &frames_ok);
        chase_lpp = (chase_huge ? 2097152 : 4096) / 64;
        if (!frames_ok) pfn_ok = 0;
        if (pthread_create(&th, NULL, chaser, NULL)) die("chase thread");
    }
    puts("{\"kind\":\"progress\",\"stage\":\"allocated\"}");
    if (pthread_barrier_init(&gate, NULL, (unsigned)nworkers + 1) || pthread_barrier_init(&done, NULL, (unsigned)nworkers + 1)) die("barrier");
    for (int t = 0; t < nworkers; t++) if (pthread_create(&workers[t].thread, NULL, worker, &workers[t])) die("pthread_create");
    team(A_INIT, 0);
    printf("{\"kind\":\"config\",\"native\":%s,\"mib\":%d,\"page_bytes\":%d,\"cores\":%d,\"siblings\":%d,\"threads\":%d,\"allowed_cpus\":%d,\"chase_core\":%d,\"pfn_ok\":%s,\"first_pfn\":%llu,\"pf0\":%zu,\"pf1\":%zu,\"far\":\"%s\",\"map\":\"%s\",\"G\":%u,\"M\":%u,\"phase\":%u,\"counting\":\"decimal GB/s of 64-byte lines completed inside the earliest-start to latest-finish envelope\"}\n",
           NATIVE ? "true" : "false", cfg.mib, actual_huge ? 2097152 : 4096, ncores, cfg.siblings, nworkers, allowed, cfg.chase_core,
           pfn_ok ? "true" : "false", (unsigned long long)pfn[0], cfg.d0, cfg.d1, far_names[cfg.far], cfg.shuffle ? "shuffle" : "modulo", cfg.G, cfg.M, cfg.phase);
    if (cfg.scan && pfn_ok) scan();
    else if (pfn_ok) build_runs(cfg.G, cfg.phase);
    for (int i = first_case; i < argc; i++) ok &= run_case(argv[i]);
    team(A_CHECK, 0);
    for (int t = 0; t < nworkers; t++) if (!workers[t].valid) ok = 0;
    chase_quit = 1;
    action = A_QUIT;
    pthread_barrier_wait(&gate);
    for (int t = 0; t < nworkers; t++) pthread_join(workers[t].thread, NULL);
    printf("{\"kind\":\"end\",\"valid\":%s}\n", ok ? "true" : "false");
    return ok ? 0 : 1;
}
