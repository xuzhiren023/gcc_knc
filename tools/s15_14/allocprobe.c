/* S15-14 card probe: the large-allocation runtime (-mknc-huge-alloc) on the card.  Built with
   -mknc-huge-alloc by tools/s15_14/stage.py; reuses S15-11's probe (tools/s15_11/hugeprobe.c).

   allocprobe.mic streams          S15-11's many-stream kernel with three page sources per cell: 4k (plain
                                   mmap), 2m (hand MAP_HUGETLB, as S15-11) and 2m-alloc (one malloc of the
                                   same size, placed by the runtime); counts only when smaps shows the
                                   whole region at KernelPageSize 2048 kB
   allocprobe.mic blocks           every entry point at 2 MiB and 5 MiB + 3: smaps 2048 kB, alignment,
                                   offset inside the first page, malloc_usable_size, realloc across sizes
   allocprobe.mic fallback         a 2 MiB request under an address-space limit that admits glibc's mapping
                                   but not the 4 MiB huge one: served on 4 KiB pages, no error
   allocprobe.mic pool             one request larger than the free hugetlb pool plus the overcommit left
                                   (from /proc/meminfo): served by glibc or NULL, no error.  The kernel takes
                                   surplus pages one by one before it refuses, so this briefly uses the card's
                                   free memory: run it only on an otherwise idle card
   allocprobe.mic pairs N A B      N alternating launches of programs A and B (A first, then B first), each
                                   timed launch to exit (CLOCK_MONOTONIC_RAW); arrays.bin of every launch
                                   must equal A's first one

   Run with KNC_HUGE_ALLOC_REPORT=1: the runtime prints one KNC_HUGE_ALLOC line at exit. */
#define main hugeprobe_main
#include "../s15_11/hugeprobe.c"
#undef main

#include <malloc.h>
#include <sys/wait.h>

/* ---- streams: 4k, hand 2m, runtime 2m --------------------------------------------------------------- */

static struct region alloc_region(size_t len)
{
    struct region r = {0};
    r.len = len;
    r.huge = 1;
    r.p = malloc(len);
    require(r.p != NULL, "malloc streams region");
    long f0 = minflt();
    touch(r.p, len);
    struct backing b = backing_of(r.p, len);
    r.valid = b.kps_min == 2048 && b.kps_max == 2048;
    snprintf(r.how, sizeof r.how, "alloc offset=%zu", (size_t)((uintptr_t)r.p % HUGE));
    report(r.valid ? "2m-alloc-verified" : "2m-alloc-NOT-VERIFIED", r.p, len, minflt() - f0);
    return r;
}

static int streams3(void)
{
    header("streams3");
    printf("JOB S15-14 streams3\n");
    size_t len = (size_t)ncpu * HUGE;
    struct region rg[3] = {small_region(len), huge_region(len, "hugetlb"), alloc_region(len)};
    static const char *pname[3] = {"4k", "2m", "2m-alloc"};
    for (int i = 0; i < 3; i++)
        if (rg[i].p) for (size_t k = 0; k < len / sizeof(double); k++) ((double *)rg[i].p)[k] = 1.0;
    static const int S[2] = {29, 8}, T[3] = {1, 2, 4};
    int bad = 0;
    for (int rep = 0; rep < REPS; rep++)
        for (int gi = 0; gi < 2; gi++)
            for (int si = 0; si < 2; si++)
                for (int ti = 0; ti < 3; ti++)
                    for (int k = 0; k < 3; k++) {
                        int pg = (k + rep) % 3;
                        bad += run_cell(&regimes[gi], S[si], T[ti], &rg[pg], pname[pg], rep);
                    }
    printf("RESULT streams3 %s\n", bad ? "FAIL" : "PASS");
    return bad != 0;
}

/* ---- blocks: every entry point ---------------------------------------------------------------------- */

static int bad_blocks;

static void block(const char *how, void *p, size_t size, size_t align, int want_huge)
{
    int ok = p != NULL;
    struct backing b = {0};
    if (ok) {
        touch(p, size);
        ((volatile char *)p)[size - 1] = 1;
        b = backing_of(p, size);
        ok = (want_huge ? b.kps_min == 2048 && b.kps_max == 2048 : b.kps_max == 4)
             && (uintptr_t)p % (align ? align : 16) == 0 && malloc_usable_size(p) >= size;
    }
    printf("BLOCK %s size=%zu align=%zu addr=%p offset_in_2m=%zu kernelpagesize_kb=%ld..%ld usable=%zu %s\n", how,
           size, align, p, (size_t)((uintptr_t)p % HUGE), b.kps_min, b.kps_max, p ? malloc_usable_size(p) : 0,
           ok ? "ok" : "FAIL");
    bad_blocks += !ok;
}

static int blocks(void)
{
    /* S15_14_EXPECT=4k: every block from glibc (a build without -mknc-huge-alloc) */
    const char *expect = getenv("S15_14_EXPECT");
    int h = !(expect && !strcmp(expect, "4k"));
    header("blocks");
    printf("JOB S15-14 blocks expect=%s\n", h ? "2m" : "4k");
    static const size_t sizes[2] = {(size_t)2 << 20, ((size_t)5 << 20) + 3};
    for (int i = 0; i < 2; i++) {
        size_t n = sizes[i];
        void *p, *q;
        p = malloc(n); block("malloc", p, n, h ? 64 : 16, h); free(p);
        p = calloc(1, n);
        int zero = 1;
        for (size_t k = 0; p && k < n; k += 4096) zero &= ((char *)p)[k] == 0;
        if (!zero) { printf("BLOCK calloc not zero FAIL\n"); bad_blocks++; }
        block("calloc", p, n, h ? 64 : 16, h); free(p);
        p = realloc(NULL, n); block("realloc-null", p, n, h ? 64 : 16, h); free(p);
        p = malloc(1000);
        memset(p, 7, 1000);
        q = realloc(p, n);
        if (q && ((char *)q)[999] != 7) { printf("BLOCK realloc lost data FAIL\n"); bad_blocks++; }
        block("realloc-grow", q, n, h ? 64 : 16, h);
        p = realloc(q, 3000);
        if (p && ((char *)p)[999] != 7) { printf("BLOCK realloc-shrink lost data FAIL\n"); bad_blocks++; }
        free(p);
        p = NULL;
        int rc = posix_memalign(&p, 4096, n); block("posix_memalign", rc ? NULL : p, n, 4096, h); free(p);
        p = aligned_alloc(64, n); block("aligned_alloc", p, n, h ? 64 : 16, h); free(p);
        p = memalign(3000, n); block("memalign-3000", p, n, 4096, h); free(p);
    }
    void *s = malloc((size_t)1 << 20);
    block("malloc-1MiB-glibc", s, (size_t)1 << 20, 16, 0);
    free(s);
    printf("RESULT blocks %s\n", bad_blocks ? "FAIL" : "PASS");
    return bad_blocks != 0;
}

/* ---- fallback ------------------------------------------------------------------------------------- */

static long status_kb(const char *field)
{
    char line[256];
    long v = -1;
    size_t n = strlen(field);
    FILE *f = fopen("/proc/self/status", "r");
    require(f != NULL, "open status");
    while (fgets(line, sizeof line, f))
        if (!strncmp(line, field, n) && line[n] == ':') v = strtol(line + n + 1, NULL, 10);
    fclose(f);
    return v;
}

static int fallback(void)
{
    header("fallback");
    printf("JOB S15-14 fallback\n");
    const size_t n = (size_t)2 << 20;
    struct rlimit old, lim;
    require(getrlimit(RLIMIT_AS, &old) == 0, "getrlimit");
    /* glibc maps 2 MiB + 4 KiB; the runtime would map 4 MiB (header and stagger round up to two pages) */
    long vm = status_kb("VmSize");
    lim = old;
    lim.rlim_cur = (rlim_t)vm * 1024 + ((size_t)3 << 20);
    require(setrlimit(RLIMIT_AS, &lim) == 0, "setrlimit");
    errno = 0;
    void *p = malloc(n);
    int err = errno;
    require(setrlimit(RLIMIT_AS, &old) == 0, "restore rlimit");
    printf("FALLBACK VmSize_kb=%ld limit_kb=%ld errno_after=%d\n", vm, (long)(lim.rlim_cur / 1024), err);
    block("malloc-under-limit-glibc", p, n, 16, 0);
    free(p);
    void *q = malloc(n);
    block("malloc-after-limit", q, n, 64, 1);
    free(q);
    printf("RESULT fallback %s\n", bad_blocks ? "FAIL" : "PASS");
    return bad_blocks != 0;
}

static long meminfo(const char *field)
{
    char line[256];
    long v = -1;
    size_t n = strlen(field);
    FILE *f = fopen("/proc/meminfo", "r");
    require(f != NULL, "open meminfo");
    while (fgets(line, sizeof line, f))
        if (!strncmp(line, field, n) && line[n] == ':') v = strtol(line + n + 1, NULL, 10);
    fclose(f);
    return v;
}

static long proc_long(const char *path)
{
    long v = -1;
    FILE *f = fopen(path, "r");
    if (f && fscanf(f, "%ld", &v) != 1) v = -1;
    if (f) fclose(f);
    return v;
}

static int pool(void)
{
    header("pool");
    printf("JOB S15-14 pool\n");
    long free_pages = meminfo("HugePages_Free"), surp = meminfo("HugePages_Surp"),
         over = proc_long("/proc/sys/vm/nr_overcommit_hugepages");
    require(free_pages >= 0 && surp >= 0 && over >= 0, "pool facts");
    size_t pages = (size_t)(free_pages + over - surp + 1);
    size_t n = pages * HUGE;
    double t0 = now();
    errno = 0;
    void *p = malloc(n);
    double sec = now() - t0;
    printf("POOL free=%ld surplus=%ld overcommit=%ld request_pages=%zu bytes=%zu ptr=%p errno=%d seconds=%.3f\n",
           free_pages, surp, over, pages, n, p, errno, sec);
    if (p) {
        struct backing b = backing_of(p, n);
        printf("POOL served kernelpagesize_kb=%ld..%ld (4 = glibc fallback)\n", b.kps_min, b.kps_max);
        bad_blocks += b.kps_max != 4;
        free(p);
    }
    dump_lines("/proc/meminfo", "Huge");
    void *q = malloc(HUGE);
    block("malloc-after-pool", q, HUGE, 64, 1);
    free(q);
    printf("RESULT pool %s\n", bad_blocks ? "FAIL" : "PASS");
    return bad_blocks != 0;
}

/* ---- pairs ---------------------------------------------------------------------------------------- */

static double launch(const char *prog)
{
    double t0 = now();
    pid_t pid = fork();
    require(pid >= 0, "fork");
    if (pid == 0) {
        execl(prog, prog, (char *)NULL);
        _exit(127);
    }
    int st;
    require(waitpid(pid, &st, 0) == pid, "waitpid");
    double sec = now() - t0;
    require(WIFEXITED(st) && WEXITSTATUS(st) == 0, prog);
    return sec;
}

static int same_file(const char *a, const char *b)
{
    FILE *f = fopen(a, "rb"), *g = fopen(b, "rb");
    int same = f && g;
    while (same) {
        int x = getc(f), y = getc(g);
        same = x == y;
        if (x == EOF || y == EOF) break;
    }
    if (f) fclose(f);
    if (g) fclose(g);
    return same;
}

static int pairs(int n, const char *a, const char *b)
{
    setvbuf(stdout, NULL, _IOLBF, 0);
    printf("JOB S15-14 pairs %d %s %s\n", n, a, b);
    int bad = 0;
    const char *prog[2] = {a, b};
    for (int i = 0; i < n; i++)
        for (int k = 0; k < 2; k++) {
            int which = (k + i) & 1;
            double sec = launch(prog[which]);
            int match = 1;
            if (i == 0 && k == 0) require(rename("arrays.bin", "arrays.first") == 0, "keep arrays.bin");
            else match = same_file("arrays.bin", "arrays.first");
            bad += !match;
            printf("PAIR pair=%d program=%s seconds=%.6f arrays=%s\n", i, prog[which], sec,
                   match ? "same" : "DIFFERENT");
        }
    printf("RESULT pairs %s\n", bad ? "FAIL" : "PASS");
    return bad != 0;
}

int main(int argc, char **argv)
{
    const char *job = argc > 1 ? argv[1] : "";
    if (!strcmp(job, "streams")) return streams3();
    if (!strcmp(job, "blocks")) return blocks();
    if (!strcmp(job, "fallback")) return fallback();
    if (!strcmp(job, "pool")) return pool();
    if (!strcmp(job, "pairs") && argc == 5) return pairs(atoi(argv[2]), argv[3], argv[4]);
    if (!strcmp(job, "s15-11")) return hugeprobe_main(argc - 1, argv + 1);
    fprintf(stderr, "usage: allocprobe.mic streams|blocks|fallback|pool|pairs N A B|s15-11 JOB\n");
    return 2;
}
