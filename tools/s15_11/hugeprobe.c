/* S15-11: 2 MiB pages for data on the card.  Linux public interfaces only; changes no OS setting.

   hugeprobe.mic facts             card facts: THP and hugetlb settings, and which allocations actually get 2 MiB pages
   hugeprobe.mic column  [SOURCE]  serial strided column walk (PolyBench init shape), 4 KiB vs 2 MiB pages
   hugeprobe.mic streams [SOURCE]  many-stream kernel on every granted core at 1/2/4 threads per core, 4 KiB vs 2 MiB

   SOURCE = auto (MAP_HUGETLB, then THP with MADV_HUGEPAGE), hugetlb or thp.  A 2 MiB cell counts only when
   /proc/self/smaps shows the whole region backed by 2 MiB pages; otherwise it is printed INVALID, never replaced
   by small pages.  4 KiB regions get MADV_NOHUGEPAGE and must show AnonHugePages 0. */
#define _GNU_SOURCE
#include <errno.h>
#include <pthread.h>
#include <sched.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/resource.h>
#include <sys/utsname.h>
#include <time.h>
#include <unistd.h>

#ifndef MAP_HUGETLB
#define MAP_HUGETLB 0x40000
#endif
#ifndef MADV_HUGEPAGE
#define MADV_HUGEPAGE 14
#endif
#ifndef MADV_NOHUGEPAGE
#define MADV_NOHUGEPAGE 15
#endif
#define HUGE ((size_t)2 << 20)
#define SMALL ((size_t)4096)
#define REPS 3

typedef double v8d __attribute__((vector_size(64)));

static void die(const char *what) { fprintf(stderr, "FAIL %s errno=%d %s\n", what, errno, strerror(errno)); exit(1); }
static void require(int ok, const char *what) { if (!ok) die(what); }

static inline uint64_t tsc(void)
{
    unsigned lo, hi;
    __asm__ volatile("rdtsc" : "=a"(lo), "=d"(hi));
    return ((uint64_t)hi << 32) | lo;
}

static double now(void)
{
    struct timespec t;
    require(clock_gettime(CLOCK_MONOTONIC_RAW, &t) == 0, "clock");
    return t.tv_sec + t.tv_nsec * 1e-9;
}

static void dump(const char *path)
{
    char buf[512];
    FILE *f = fopen(path, "r");
    if (!f) { printf("FILE %s UNAVAILABLE errno=%d\n", path, errno); return; }
    while (fgets(buf, sizeof buf, f)) printf("FILE %s: %s", path, buf);
    fclose(f);
}

static void dump_lines(const char *path, const char *needle)
{
    char buf[512];
    FILE *f = fopen(path, "r");
    if (!f) { printf("FILE %s UNAVAILABLE errno=%d\n", path, errno); return; }
    while (fgets(buf, sizeof buf, f))
        if (!needle || strstr(buf, needle)) printf("FILE %s: %s", path, buf);
    fclose(f);
}

/* ---- backing from /proc/self/smaps ------------------------------------------------------------------- */

struct backing { long size_kb, rss_kb, anonhuge_kb, kps_min, kps_max; int vmas; };

static struct backing backing_of(const void *p, size_t len)
{
    struct backing b = {0, 0, 0, 1L << 30, 0, 0};
    uintptr_t lo = (uintptr_t)p, hi = lo + len;
    char line[512];
    int in = 0;
    FILE *f = fopen("/proc/self/smaps", "r");
    require(f != NULL, "open smaps");
    while (fgets(line, sizeof line, f)) {
        unsigned long s, e;
        long v;
        if (sscanf(line, "%lx-%lx ", &s, &e) == 2 && strchr(line, '-') < strchr(line, ' ')) {
            in = s < hi && e > lo;
            b.vmas += in;
            continue;
        }
        if (!in) continue;
        if (sscanf(line, "Size: %ld kB", &v) == 1) b.size_kb += v;
        else if (sscanf(line, "Rss: %ld kB", &v) == 1) b.rss_kb += v;
        else if (sscanf(line, "AnonHugePages: %ld kB", &v) == 1) b.anonhuge_kb += v;
        else if (sscanf(line, "KernelPageSize: %ld kB", &v) == 1) {
            if (v < b.kps_min) b.kps_min = v;
            if (v > b.kps_max) b.kps_max = v;
        }
    }
    fclose(f);
    if (!b.vmas) b.kps_min = 0;
    return b;
}

static long minflt(void)
{
    struct rusage r;
    require(getrusage(RUSAGE_SELF, &r) == 0, "rusage");
    return r.ru_minflt;
}

static void touch(void *p, size_t len)
{
    for (size_t o = 0; o < len; o += SMALL) ((volatile char *)p)[o] = 0;
}

static void report(const char *tag, const void *p, size_t len, long faults)
{
    struct backing b = backing_of(p, len);
    printf("BACKING %s addr=%p bytes=%zu aligned2m=%d vmas=%d vma_kb=%ld rss_kb=%ld anonhuge_kb=%ld "
           "kernelpagesize_kb=%ld..%ld minflt=%ld\n", tag, p, len, ((uintptr_t)p % HUGE) == 0, b.vmas, b.size_kb,
           b.rss_kb, b.anonhuge_kb, b.kps_min, b.kps_max, faults);
}

/* ---- regions with a stated page size ------------------------------------------------------------------ */

struct region { char *p; size_t len; int huge; int valid; char how[96]; };

static struct region small_region(size_t len)
{
    struct region r = {0};
    r.len = len;
    r.p = mmap(NULL, len, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
    require(r.p != MAP_FAILED, "mmap small");
    errno = 0;
    int rc = madvise(r.p, len, MADV_NOHUGEPAGE);
    long f0 = minflt();
    touch(r.p, len);
    struct backing b = backing_of(r.p, len);
    r.valid = b.anonhuge_kb == 0 && b.kps_max == 4;
    snprintf(r.how, sizeof r.how, "4k nohugepage_rc=%d errno=%d", rc, rc ? errno : 0);
    report(r.valid ? "4k-verified" : "4k-NOT-VERIFIED", r.p, len, minflt() - f0);
    return r;
}

/* len is a multiple of 2 MiB.  Returns valid=0 (and says why) when 2 MiB backing cannot be shown. */
static struct region huge_region(size_t len, const char *source)
{
    struct region r = {0};
    r.len = len;
    r.huge = 1;
    if (strcmp(source, "thp") != 0) {
        void *p = mmap(NULL, len, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS | MAP_HUGETLB, -1, 0);
        if (p != MAP_FAILED) {
            long f0 = minflt();
            touch(p, len);
            struct backing b = backing_of(p, len);
            r.p = p;
            r.valid = b.kps_min == 2048 && b.kps_max == 2048;
            snprintf(r.how, sizeof r.how, "hugetlb");
            report(r.valid ? "2m-hugetlb-verified" : "2m-hugetlb-NOT-VERIFIED", p, len, minflt() - f0);
            return r;
        }
        printf("HUGETLB UNAVAILABLE bytes=%zu errno=%d %s\n", len, errno, strerror(errno));
        if (strcmp(source, "hugetlb") == 0) { snprintf(r.how, sizeof r.how, "hugetlb unavailable"); return r; }
    }
    char *raw = mmap(NULL, len + HUGE, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
    require(raw != MAP_FAILED, "mmap thp");
    char *p = (char *)(((uintptr_t)raw + HUGE - 1) & ~(uintptr_t)(HUGE - 1));
    if (p > raw) munmap(raw, p - raw);
    if (raw + len + HUGE > p + len) munmap(p + len, raw + len + HUGE - (p + len));
    errno = 0;
    int rc = madvise(p, len, MADV_HUGEPAGE);
    int err = rc ? errno : 0;
    long f0 = minflt();
    touch(p, len);
    struct backing b = backing_of(p, len);
    r.p = p;
    r.valid = (size_t)b.anonhuge_kb * 1024 >= len;
    snprintf(r.how, sizeof r.how, "thp madvise_rc=%d errno=%d huge_share=%.3f", rc, err,
             (double)b.anonhuge_kb * 1024 / (double)len);
    report(r.valid ? "2m-thp-verified" : "2m-thp-NOT-VERIFIED", p, len, minflt() - f0);
    return r;
}

/* ---- affinity and topology ------------------------------------------------------------------------------ */

static int cpus[CPU_SETSIZE], ncpu, rank_of[CPU_SETSIZE];

static void affinity(void)
{
    cpu_set_t s;
    require(sched_getaffinity(0, sizeof s, &s) == 0, "getaffinity");
    ncpu = 0;
    printf("AFFINITY");
    for (int i = 0; i < CPU_SETSIZE; i++)
        if (CPU_ISSET(i, &s)) { cpus[ncpu++] = i; printf(" %d", i); }
    printf("\n");
    require(ncpu > 0, "empty affinity");
    /* rank of each CPU among its core's siblings, from thread_siblings_list ("a,b,c,d" or "a-d") */
    for (int i = 0; i < ncpu; i++) {
        char path[128], buf[128];
        int list[16], n = 0;
        snprintf(path, sizeof path, "/sys/devices/system/cpu/cpu%d/topology/thread_siblings_list", cpus[i]);
        FILE *f = fopen(path, "r");
        rank_of[cpus[i]] = 0;
        if (!f || !fgets(buf, sizeof buf, f)) { if (f) fclose(f); printf("TOPOLOGY cpu=%d UNAVAILABLE\n", cpus[i]); continue; }
        fclose(f);
        for (char *t = strtok(buf, ",\n"); t && n < 16; t = strtok(NULL, ",\n")) {
            int a, b;
            if (sscanf(t, "%d-%d", &a, &b) == 2) for (int c = a; c <= b && n < 16; c++) list[n++] = c;
            else if (sscanf(t, "%d", &a) == 1) list[n++] = a;
        }
        for (int k = 0; k < n; k++) if (list[k] == cpus[i]) rank_of[cpus[i]] = k;
    }
}

static void pin(int cpu)
{
    cpu_set_t s;
    CPU_ZERO(&s);
    CPU_SET(cpu, &s);
    require(sched_setaffinity(0, sizeof s, &s) == 0, "pin");
}

static void header(const char *job)
{
    struct utsname u;
    setvbuf(stdout, NULL, _IOLBF, 0);
    printf("JOB S15-11 %s\n", job);
    if (uname(&u) == 0) printf("UNAME %s %s %s\n", u.sysname, u.release, u.machine);
    affinity();
    dump("/sys/kernel/mm/transparent_hugepage/enabled");
    dump("/sys/kernel/mm/transparent_hugepage/defrag");
    dump_lines("/proc/meminfo", "Huge");
    dump_lines("/proc/meminfo", "MemFree");
    dump("/proc/sys/vm/nr_hugepages");
    dump("/proc/sys/vm/nr_overcommit_hugepages");
}

/* ---- facts ---------------------------------------------------------------------------------------------- */

static char bss_block[64 << 20] __attribute__((aligned(4096)));

/* a PROT_NONE page between test mappings keeps the kernel from merging them into one VMA */
static void guard(void)
{
    require(mmap(NULL, SMALL, PROT_NONE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0) != MAP_FAILED, "guard");
}

static int facts(void)
{
    const size_t big = (size_t)64 << 20;
    static const char *files[] = {
        "/proc/version", "/proc/cmdline",
        "/sys/kernel/mm/transparent_hugepage/khugepaged/defrag",
        "/sys/kernel/mm/transparent_hugepage/khugepaged/pages_to_scan",
        "/sys/kernel/mm/transparent_hugepage/khugepaged/scan_sleep_millisecs",
        "/sys/kernel/mm/transparent_hugepage/khugepaged/full_scans",
        "/sys/kernel/mm/transparent_hugepage/khugepaged/pages_collapsed",
        "/proc/sys/vm/hugetlb_shm_group",
        "/sys/kernel/mm/hugepages/hugepages-2048kB/nr_hugepages",
        "/sys/kernel/mm/hugepages/hugepages-2048kB/free_hugepages",
        "/sys/kernel/mm/hugepages/hugepages-2048kB/nr_overcommit_hugepages",
        "/sys/kernel/mm/hugepages/hugepages-2048kB/surplus_hugepages",
        "/proc/self/limits",
    };
    header("facts");
    for (size_t i = 0; i < sizeof files / sizeof *files; i++) dump(files[i]);
    dump_lines("/proc/meminfo", NULL);
    dump_lines("/proc/mounts", "huge");
    dump_lines("/proc/filesystems", "huge");

    long f0;
    guard();
    /* F1 malloc of a large block (glibc serves it with mmap; gfortran ALLOCATE goes through malloc) */
    f0 = minflt();
    char *m = malloc(big);
    require(m != NULL, "malloc");
    touch(m, big);
    report("F1-malloc-64M", m, big, minflt() - f0);
    guard();
    /* F2 the PolyBench allocation: posix_memalign(4096) of one 512x512 double matrix */
    void *pm = NULL;
    require(posix_memalign(&pm, 4096, HUGE) == 0, "posix_memalign");
    f0 = minflt();
    touch(pm, HUGE);
    report("F2-posix_memalign-4k-2M", pm, HUGE, minflt() - f0);
    guard();
    /* F3 plain anonymous mmap as the kernel places it, no advice */
    char *a = mmap(NULL, big, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
    require(a != MAP_FAILED, "mmap F3");
    f0 = minflt();
    touch(a, big);
    report("F3-mmap-64M", a, big, minflt() - f0);
    guard();
    /* F4 2 MiB-aligned anonymous mmap, no advice: what THP 'always' gives at fault time */
    char *raw = mmap(NULL, big + HUGE, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
    require(raw != MAP_FAILED, "mmap F4");
    char *al = (char *)(((uintptr_t)raw + HUGE - 1) & ~(uintptr_t)(HUGE - 1));
    f0 = minflt();
    touch(al, big);
    report("F4-mmap-aligned-64M", al, big, minflt() - f0);
    guard();
    /* F5 aligned plus MADV_HUGEPAGE; F6 explicit MAP_HUGETLB (4 MiB); both via the timed jobs' allocator */
    struct region h5 = huge_region(big, "thp");
    printf("FACT F5 thp_madvise %s valid=%d\n", h5.how, h5.valid);
    struct region h6 = huge_region(2 * HUGE, "hugetlb");
    printf("FACT F6 hugetlb %s valid=%d\n", h6.how, h6.valid);
    /* F7 static .bss array (STREAM, NPB keep their arrays here) */
    f0 = minflt();
    touch(bss_block, sizeof bss_block);
    report("F7-bss-64M", bss_block, sizeof bss_block, minflt() - f0);
    /* khugepaged may collapse later; look again after 12 s (default scan period is 10 s) */
    sleep(12);
    report("F1-malloc-64M-after12s", m, big, 0);
    report("F3-mmap-64M-after12s", a, big, 0);
    report("F7-bss-64M-after12s", bss_block, sizeof bss_block, 0);
    dump("/sys/kernel/mm/transparent_hugepage/khugepaged/pages_collapsed");
    struct backing b1 = backing_of(m, big), b4 = backing_of(al, big), b7 = backing_of(bss_block, sizeof bss_block);
    printf("SUMMARY facts thp_fault_aligned=%s thp_madvise=%s hugetlb=%s malloc_64M_huge_share=%.3f "
           "bss_64M_huge_share=%.3f\n",
           (size_t)b4.anonhuge_kb * 1024 >= big ? "YES" : b4.anonhuge_kb ? "PARTIAL" : "NO",
           h5.valid ? "YES" : "NO", h6.valid ? "YES" : "NO",
           (double)b1.anonhuge_kb * 1024 / big, (double)b7.anonhuge_kb * 1024 / sizeof bss_block);
    printf("RESULT facts PASS\n");
    return 0;
}

/* ---- column (serial) ------------------------------------------------------------------------------------- */

#define COLN 512
#define TSTEPS 16
void column_pf(int n, int t0, int t1, double (*restrict a)[COLN], double (*restrict b)[COLN]);
void column_nopf(int n, int t0, int t1, double (*restrict a)[COLN], double (*restrict b)[COLN]);

static void col_init(double (*a)[COLN], double (*b)[COLN])
{
    for (int i = 0; i < COLN; i++)
        for (int j = 0; j < COLN; j++) {
            a[i][j] = (double)((i * 7 + j * 3) % 64) / 64.0 + 1.0;
            b[i][j] = 0.0;
        }
}

static double col_sum(double (*b)[COLN])
{
    double s = 0;
    for (int i = 0; i < COLN; i++) for (int j = 0; j < COLN; j++) s += b[i][j] * (1 + (i + j) % 3);
    return s;
}

static int column(const char *source)
{
    header("column");
    pin(cpus[0]);
    printf("PIN cpu=%d (serial, as the M5 units are scored)\n", cpus[0]);
    struct region r4 = small_region(2 * HUGE), r2 = huge_region(2 * HUGE, source);
    struct region *rg[2] = {&r4, &r2};
    const char *pname[2] = {"4k", "2m"};
    void (*fn[2])(int, int, int, double (*)[COLN], double (*)[COLN]) = {column_pf, column_nopf};
    const char *fname[2] = {"pf", "nopf"};
    double best[2][2] = {{0}}, ref[2] = {0, 0};
    int bad = 0;
    for (int rep = 0; rep < REPS; rep++)
        for (int v = 0; v < 2; v++)
            for (int k = 0; k < 2; k++) {
                int pg = (k + rep + v) & 1;  /* rotate the page order */
                struct region *r = rg[pg];
                double (*a)[COLN] = (double (*)[COLN])r->p, (*b)[COLN] = (double (*)[COLN])(r->p + HUGE);
                if (!r->valid) { printf("CELL column variant=%s page=%s rep=%d INVALID %s\n", fname[v], pname[pg], rep, r->how); continue; }
                col_init(a, b);
                fn[v](COLN, 0, 1, a, b);  /* warm: one t step, untimed */
                uint64_t t0 = tsc();
                double w0 = now();
                fn[v](COLN, 1, 1 + TSTEPS, a, b);
                double w1 = now();
                uint64_t t1 = tsc();
                double sum = col_sum(b);
                if (ref[v] == 0) ref[v] = sum;
                if (sum != ref[v]) bad++;
                double per = (double)(t1 - t0) / ((double)COLN * COLN * TSTEPS);
                if (best[v][pg] == 0 || per < best[v][pg]) best[v][pg] = per;
                printf("CELL column variant=%s page=%s source=%s rep=%d ticks_per_iter=%.3f seconds=%.6f check=%.17g\n",
                       fname[v], pname[pg], r->how, rep, per, w1 - w0, sum);
            }
    for (int v = 0; v < 2; v++) {
        if (best[v][0] > 0 && best[v][1] > 0)
            printf("SUMMARY column variant=%s ticks_4k=%.3f ticks_2m=%.3f saving_per_access=%.3f ratio=%.4f\n",
                   fname[v], best[v][0], best[v][1], best[v][0] - best[v][1], best[v][0] / best[v][1]);
        else
            printf("SUMMARY column variant=%s ticks_4k=%.3f 2m=UNAVAILABLE\n", fname[v], best[v][0]);
    }
    printf("RESULT column %s\n", bad ? "FAIL (4k and 2m results differ)" : "PASS");
    return bad != 0;
}

/* ---- streams (every granted core, T threads per core) ---------------------------------------------------- */

#define SMAX 29
struct regime { const char *name; long lines; long sweeps; size_t pitch; int prefetch; };
static const struct regime regimes[2] = {
    {"l2", 32, 20000, 8192, 0},             /* 2 KiB per stream: 29 streams x 4 threads stay in the 512 KiB L2 */
    {"mem", 1024, 100, 68 * 1024, 1},       /* 64 KiB per stream: 7.4 MiB per core at 4 threads, from memory */
};

struct cell { const struct regime *g; int streams, tpc; char *slots; int slot; uint64_t ticks; double sec; double out; };
static pthread_barrier_t bar;

static void sweep(double *const *p, int s, long lines, int prefetch)
{
    static const double c[SMAX] = {
        1.0, 0.5, 0.25, 0.125, 1.0, 0.5, 0.25, 0.125, 1.0, 0.5, 0.25, 0.125, 1.0, 0.5, 0.25,
        0.125, 1.0, 0.5, 0.25, 0.125, 1.0, 0.5, 0.25, 0.125, 1.0, 0.5, 0.25, 0.125, 1.0};
    v8d *out = (v8d *)p[s - 1];
    for (long i = 0; i < lines; i++) {
        v8d acc = {0, 0, 0, 0, 0, 0, 0, 0};
        for (int k = 0; k < s - 1; k++) {
            const v8d *x = (const v8d *)p[k];
            if (prefetch) {
                __builtin_prefetch(x + i + 8, 0, 3);   /* near: 8 lines */
                __builtin_prefetch(x + i + 32, 0, 2);  /* far: 32 lines */
            }
            acc += x[i] * c[k];
        }
        out[i] = acc;
    }
}

static void *worker(void *arg)
{
    struct cell *w = arg;
    const struct regime *g = w->g;
    double *p[SMAX];
    char *base = w->slots + (size_t)w->slot * HUGE;
    /* read streams 0..streams-2; the output is always stream SMAX-1, so read data stays 1.0 in every cell */
    for (int k = 0; k < w->streams; k++) {
        int q = k == w->streams - 1 ? SMAX - 1 : k;
        p[k] = (double *)(base + q * g->pitch + ((q * 17) % 64) * 64);
    }
    sweep(p, w->streams, g->lines, g->prefetch);  /* warm, untimed */
    pthread_barrier_wait(&bar);
    double w0 = now();
    uint64_t t0 = tsc();
    for (long r = 0; r < g->sweeps; r++) sweep(p, w->streams, g->lines, g->prefetch);
    w->ticks = tsc() - t0;
    w->sec = now() - w0;
    w->out = p[w->streams - 1][0];
    return NULL;
}

static int cmp_u64(const void *a, const void *b)
{
    uint64_t x = *(const uint64_t *)a, y = *(const uint64_t *)b;
    return x < y ? -1 : x > y;
}

static int run_cell(const struct regime *g, int streams, int tpc, struct region *r, const char *pname, int rep)
{
    static struct cell cells[CPU_SETSIZE];
    static pthread_t th[CPU_SETSIZE];
    static uint64_t ticks[CPU_SETSIZE];
    int n = 0, cores = 0;
    if (!r->valid) {
        printf("CELL streams regime=%s streams=%d tpc=%d page=%s rep=%d INVALID %s\n", g->name, streams, tpc, pname, rep, r->how);
        return 0;
    }
    for (int i = 0; i < ncpu; i++) {
        int rk = rank_of[cpus[i]];
        if (rk >= tpc) continue;
        cores += rk == 0;
        cells[n] = (struct cell){g, streams, tpc, r->p, i, 0, 0, 0};
        n++;
    }
    require(pthread_barrier_init(&bar, NULL, n) == 0, "barrier");
    for (int i = 0, j = 0; i < ncpu; i++) {
        if (rank_of[cpus[i]] >= tpc) continue;
        pthread_attr_t at;
        cpu_set_t s;
        CPU_ZERO(&s);
        CPU_SET(cpus[i], &s);
        pthread_attr_init(&at);
        require(pthread_attr_setaffinity_np(&at, sizeof s, &s) == 0, "attr affinity");
        require(pthread_create(&th[j], &at, worker, &cells[j]) == 0, "create");
        pthread_attr_destroy(&at);
        j++;
    }
    double maxsec = 0, expect = 0;
    int bad = 0;
    for (int j = 0; j < n; j++) {
        pthread_join(th[j], NULL);
        ticks[j] = cells[j].ticks;
        if (cells[j].sec > maxsec) maxsec = cells[j].sec;
    }
    /* every stream element was set to 1.0, so each output is the sum of the first streams-1 weights */
    static const double c4[4] = {1.0, 0.5, 0.25, 0.125};
    for (int k = 0; k < streams - 1; k++) expect += c4[k % 4];
    for (int j = 0; j < n; j++) bad += cells[j].out != expect;
    pthread_barrier_destroy(&bar);
    qsort(ticks, n, sizeof *ticks, cmp_u64);
    double iters = (double)g->sweeps * g->lines;
    double bytes = (double)n * iters * streams * 64.0;
    printf("CELL streams regime=%s streams=%d tpc=%d page=%s source=%s rep=%d threads=%d cores=%d "
           "ticks_per_iter_median=%.3f ticks_per_iter_max=%.3f seconds_max=%.6f GBps=%.3f check=%s\n",
           g->name, streams, tpc, pname, r->how, rep, n, cores, ticks[n / 2] / iters, ticks[n - 1] / iters, maxsec,
           bytes / maxsec / 1e9, bad ? "FAIL" : "ok");
    return bad;
}

static int streams_job(const char *source)
{
    header("streams");
    size_t len = (size_t)ncpu * HUGE;
    struct region r4 = small_region(len), r2 = huge_region(len, source);
    /* every stream element 1.0 (outputs are overwritten each sweep with the same value) */
    for (struct region *r = &r4; r; r = r == &r4 ? &r2 : NULL)
        if (r->p) for (size_t i = 0; i < len / sizeof(double); i++) ((double *)r->p)[i] = 1.0;
    struct region *rg[2] = {&r4, &r2};
    const char *pname[2] = {"4k", "2m"};
    static const int S[2] = {29, 8}, T[3] = {1, 2, 4};
    int bad = 0;
    for (int rep = 0; rep < REPS; rep++)
        for (int gi = 0; gi < 2; gi++)
            for (int si = 0; si < 2; si++)
                for (int ti = 0; ti < 3; ti++)
                    for (int k = 0; k < 2; k++) {
                        int pg = (k + rep) & 1;
                        bad += run_cell(&regimes[gi], S[si], T[ti], rg[pg], pname[pg], rep);
                    }
    printf("RESULT streams %s\n", bad ? "FAIL" : "PASS");
    return bad != 0;
}

int main(int argc, char **argv)
{
    const char *job = argc > 1 ? argv[1] : "";
    const char *source = argc > 2 ? argv[2] : "auto";
    if (strcmp(source, "auto") && strcmp(source, "hugetlb") && strcmp(source, "thp")) {
        fprintf(stderr, "usage: hugeprobe.mic facts|column|streams [auto|hugetlb|thp]\n");
        return 2;
    }
    if (!strcmp(job, "facts")) return facts();
    if (!strcmp(job, "column")) return column(source);
    if (!strcmp(job, "streams")) return streams_job(source);
    fprintf(stderr, "usage: hugeprobe.mic facts|column|streams [auto|hugetlb|thp]\n");
    return 2;
}
