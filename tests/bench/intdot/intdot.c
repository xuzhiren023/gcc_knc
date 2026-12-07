/* S15-67 integer dot-product baseline harness.
   Times the loops in loops.c (built with the option under test) and checks every
   call's result against ref.c (built at -O0).  Integer results must equal the int64
   reference, and the reference must show no sequential prefix outside int32 (else the
   data would make the loop undefined).  The block-scaled float result must have the
   same bit pattern as the -O0 reference.  With --threads T the array is cut into T
   contiguous slices, one pinned worker per distinct core, and slice results are
   combined in slice order by this file for both the loop and the reference.
   Data: signed int8 spans -128..127 (s8x), int16 spans beyond int8 (s16v, range chosen
   from n so the int32 sum stays safe, plus paired +-32767/-32768 values).
   --check runs, untimed, every loop on lengths that are not multiples of 16 or 32 (each
   loop's own rule on n) and on pointers offset from 64-byte alignment, against ref.c.
   Usage: intdot [--size l1|stream] [--elements N] [--loop NAME] [--threads T]
                 [--seconds S] [--samples K] [--plant-wrong] [--check]
   Exit 0 all checks ok, 1 a wrong result, 2 usage or setup failure. */
#define _GNU_SOURCE
#include <errno.h>
#include <pthread.h>
#include <sched.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <time.h>

int32_t dot_s8s8(const int8_t *, const int8_t *, long);
int32_t dot_u8s8(const uint8_t *, const int8_t *, long);
int32_t dot_s16s16(const int16_t *, const int16_t *, long);
int32_t dot_q4s8(const uint8_t *, const int8_t *, long);
float dot_blk32(const int8_t *, const int8_t *, const float *, long);
int64_t ref_s8s8(const int8_t *, const int8_t *, long, int64_t *);
int64_t ref_u8s8(const uint8_t *, const int8_t *, long, int64_t *);
int64_t ref_s16s16(const int16_t *, const int16_t *, long, int64_t *);
int64_t ref_q4s8(const uint8_t *, const int8_t *, long, int64_t *);
float ref_blk32(const int8_t *, const int8_t *, const float *, long, int64_t *);

enum { S8S8, U8S8, S16S16, Q4S8, BLK32, NLOOPS };
static const struct {
    const char *name;
    int a_bits2;  /* bytes of a per two elements */
    int b_bytes;  /* bytes of b per element */
} loops[NLOOPS] = {
    [S8S8] = {"s8s8", 2, 1}, [U8S8] = {"u8s8", 2, 1}, [S16S16] = {"s16s16", 4, 2},
    [Q4S8] = {"q4s8", 1, 1}, [BLK32] = {"blk32", 2, 1},
};

#define MAXT 256
static int loop, nthreads = 1, plant, check;
static long n, reps;
static void *A, *B;
static float *scale;
static pthread_barrier_t bar;
static int cpus[MAXT];
static int32_t iresult[MAXT];
static float fresult[MAXT];
static int bad_call[MAXT];

static void die(const char *m)
{
    fprintf(stderr, "intdot: %s (errno=%d)\n", m, errno);
    exit(2);
}

static uint64_t rdticks(void)
{
#if defined(__x86_64__) || defined(__k1om__) || defined(__KNC__)
    uint32_t lo, hi;
    __asm__ volatile("rdtsc" : "=a"(lo), "=d"(hi));
    return ((uint64_t)hi << 32) | lo;
#else
    return 0;
#endif
}

static double now(void)
{
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return t.tv_sec * 1e9 + t.tv_nsec;
}

static uint64_t rng = 0x9e3779b97f4a7c15ull;
static uint32_t next(void)
{
    rng = rng * 6364136223846793005ull + 1442695040888963407ull;
    return (uint32_t)(rng >> 33);
}
/* Signed int8 over -128..127 with mean -1/257: 257 outcomes, -127..127 once each, -128
   once and 127 once more, so u8s8's sum does not drift with n (uniform -128..127 would
   drift by -64 per element and overflow int32 at 256 Mi elements). */
static int s8x(void)
{
    int r = (int)(next() % 257);
    return r < 255 ? r - 127 : r == 255 ? -128 : 127;
}
/* int16 over -R..R with R beyond int8, chosen from n so that five standard deviations
   of the int32 sum (sqrt(n) R^2 / 3) stay below 2^31: R = 4487 at n = 4096, 280 at
   256 Mi; never below 255. */
static double root(double x) /* Newton; no libm needed on the card */
{
    double r = x > 1 ? x : 1;
    for (int i = 0; i < 200; i++) r = 0.5 * (r + x / r);
    return r;
}
static int s16_range(long n)
{
    long R = (long)root(3.0 * 2147483648.0 / (5.0 * root((double)n)));
    return R > 32767 ? 32767 : R < 255 ? 255 : (int)R;
}
static int s16v(int R) { return (int)(next() % (2u * R + 1)) - R; }

/* Fill a/b for loop l over n elements (A holds n*a_bits2/2 bytes, B n*b_bytes). */
static void fill(int l, void *a, void *b, float *sc, long n)
{
    size_t na = (size_t)n * loops[l].a_bits2 / 2;
    rng = 0x9e3779b97f4a7c15ull + (uint64_t)l;
    if (l == S16S16) {
        int R = s16_range(n);
        int16_t *x = a, *y = b;
        for (long i = 0; i < n; i++) {
            x[i] = (int16_t)s16v(R);
            y[i] = (int16_t)s16v(R);
            /* Extremes in sign-paired positions: their products cancel in the sum. The
               x and y extremes sit far apart (>= 299 elements), so --check's offsets up
               to 32 pair an extreme with an ordinary value, never with another extreme. */
            switch (i % 1024) {
            case 100: x[i] = -32768; y[i] = 1; break;
            case 101: x[i] = -32768; y[i] = -1; break;
            case 300: x[i] = 32767; y[i] = 1; break;
            case 301: x[i] = 32767; y[i] = -1; break;
            case 600: x[i] = 1; y[i] = -32768; break;
            case 601: x[i] = -1; y[i] = -32768; break;
            }
        }
    } else {
        for (size_t i = 0; i < na; i++)
            ((uint8_t *)a)[i] = l == S8S8 || l == BLK32 ? (uint8_t)(int8_t)s8x() : (uint8_t)next();
        for (long i = 0; i < n; i++) ((int8_t *)b)[i] = (int8_t)s8x();
    }
    for (long k = 0; sc && k < n / 32; k++)
        sc[k] = (float)((int)(next() % 2001) - 1000) / 4096.0f;
}

static void *buffer(size_t bytes)
{
    void *p;
    size_t align = bytes >= (4u << 20) ? (2u << 20) : 64;
    if (posix_memalign(&p, align, bytes + 64)) die("posix_memalign");
#ifdef MADV_HUGEPAGE
    if (align > 64) madvise(p, bytes, MADV_HUGEPAGE);
#endif
    return p;
}

/* Slice t of the T-way cut: whole 32-element blocks, so every loop's n rules hold. */
static void slice(int t, long *off, long *len)
{
    long blocks = n / 32, b0 = blocks * t / nthreads, b1 = blocks * (t + 1) / nthreads;
    *off = b0 * 32;
    *len = (b1 - b0) * 32;
}

static void call(int t, int32_t *ir, float *fr)
{
    long off, len;
    slice(t, &off, &len);
    switch (loop) {
    case S8S8: *ir = dot_s8s8((int8_t *)A + off, (int8_t *)B + off, len); break;
    case U8S8: *ir = dot_u8s8((uint8_t *)A + off, (int8_t *)B + off, len); break;
    case S16S16: *ir = dot_s16s16((int16_t *)A + off, (int16_t *)B + off, len); break;
    case Q4S8: *ir = dot_q4s8((uint8_t *)A + off / 2, (int8_t *)B + off, len); break;
    case BLK32: *fr = dot_blk32((int8_t *)A + off, (int8_t *)B + off, scale + off / 32, len); break;
    }
}

static int64_t ref_int[MAXT];
static float ref_flt[MAXT];

static void *worker(void *arg)
{
    int t = (int)(long)arg;
    if (cpus[t] >= 0) {
        cpu_set_t set;
        CPU_ZERO(&set);
        CPU_SET(cpus[t], &set);
        int e = pthread_setaffinity_np(pthread_self(), sizeof(set), &set);
        if (e) { errno = e; die("pthread_setaffinity_np"); }
    }
    for (;;) {
        pthread_barrier_wait(&bar);
        long r = reps;
        if (r < 0) return NULL;
        for (long i = 0; i < r; i++) {
            int32_t ir = 0;
            float fr = 0;
            call(t, &ir, &fr);
            if (loop == BLK32 ? memcmp(&fr, &ref_flt[t], sizeof fr) : (int64_t)ir != ref_int[t])
                bad_call[t]++;
            iresult[t] = ir;
            fresult[t] = fr;
        }
        pthread_barrier_wait(&bar);
    }
}

static int core_of(int cpu)
{
    char path[128];
    int id = -1;
    snprintf(path, sizeof path, "/sys/devices/system/cpu/cpu%d/topology/core_id", cpu);
    FILE *f = fopen(path, "r");
    if (f) {
        if (fscanf(f, "%d", &id) != 1) id = -1;
        fclose(f);
    }
    return id;
}

/* One worker per distinct granted core (lowest core ids first, lowest sibling). */
static void place(void)
{
    cpu_set_t mask;
    CPU_ZERO(&mask);
    if (sched_getaffinity(0, sizeof mask, &mask)) die("sched_getaffinity");
    int cpu_list[CPU_SETSIZE], core_list[CPU_SETSIZE], m = 0;
    for (int c = 0; c < CPU_SETSIZE; c++)
        if (CPU_ISSET(c, &mask)) {
            int core = core_of(c), seen = 0;
            for (int j = 0; j < m; j++)
                if (core >= 0 && core_list[j] == core) seen = 1;
            if (seen) continue;
            int j = m++;
            for (; j > 0 && core_list[j - 1] > core; j--) {
                core_list[j] = core_list[j - 1];
                cpu_list[j] = cpu_list[j - 1];
            }
            core_list[j] = core;
            cpu_list[j] = c;
        }
    if (nthreads > m) die("more threads than distinct granted cores");
    for (int t = 0; t < nthreads; t++) cpus[t] = cpu_list[t];
    printf("place threads=%d granted_cores=%d cpus=", nthreads, m);
    for (int t = 0; t < nthreads; t++) printf(t ? ",%d" : "%d", cpus[t]);
    printf("\n");
}

static double bytes_per_call(void)
{
    double b = (double)n * loops[loop].a_bits2 / 2 + (double)n * loops[loop].b_bytes;
    return loop == BLK32 ? b + 4.0 * (n / 32) : b;
}

static int cmp(const void *x, const void *y)
{
    double a = *(const double *)x, b = *(const double *)y;
    return (a > b) - (a < b);
}

static int run_loop(double seconds, int samples, const char *size)
{
    size_t na = (size_t)n * loops[loop].a_bits2 / 2, nb = (size_t)n * loops[loop].b_bytes;
    A = buffer(na);
    B = buffer(nb);
    scale = loop == BLK32 ? buffer(sizeof(float) * (n / 32)) : NULL;
    fill(loop, A, B, scale, n);

    int64_t peak = 0, total = 0;
    float ftotal = 0;
    for (int t = 0; t < nthreads; t++) {
        long off, len;
        slice(t, &off, &len);
        switch (loop) {
        case S8S8: ref_int[t] = ref_s8s8((int8_t *)A + off, (int8_t *)B + off, len, &peak); break;
        case U8S8: ref_int[t] = ref_u8s8((uint8_t *)A + off, (int8_t *)B + off, len, &peak); break;
        case S16S16: ref_int[t] = ref_s16s16((int16_t *)A + off, (int16_t *)B + off, len, &peak); break;
        case Q4S8: ref_int[t] = ref_q4s8((uint8_t *)A + off / 2, (int8_t *)B + off, len, &peak); break;
        case BLK32: ref_flt[t] = ref_blk32((int8_t *)A + off, (int8_t *)B + off, scale + off / 32, len, &peak); break;
        }
        total += ref_int[t];
        ftotal += ref_flt[t];
    }
    if (peak > INT32_MAX) {
        printf("intdot loop=%s check=UNSAFE peak=%lld\n", loops[loop].name, (long long)peak);
        return 2;
    }
    if (plant) { /* the check below must reject this */
        if (loop == BLK32) {
            uint32_t bits;
            memcpy(&bits, &ref_flt[0], 4);
            bits ^= 1;
            memcpy(&ref_flt[0], &bits, 4);
        } else ref_int[0] += 1;
    }

    double ns[1024];
    uint64_t tk[1024];
    if (samples > 1024) samples = 1024;
    reps = 1;
    memset(bad_call, 0, sizeof bad_call);
    pthread_t th[MAXT];
    for (int t = 1; t < nthreads; t++)
        if (pthread_create(&th[t], NULL, worker, (void *)(long)t)) die("pthread_create");
    if (cpus[0] >= 0) {
        cpu_set_t set;
        CPU_ZERO(&set);
        CPU_SET(cpus[0], &set);
        int e = pthread_setaffinity_np(pthread_self(), sizeof set, &set);
        if (e) { errno = e; die("pthread_setaffinity_np"); }
    }
    /* Worker 0 is this thread: run one round in place of a worker. */
    for (int s = -1; s < samples; s++) {
        double t0 = now();
        uint64_t k0 = rdticks();
        pthread_barrier_wait(&bar);
        for (long i = 0; i < reps; i++) {
            int32_t ir = 0;
            float fr = 0;
            call(0, &ir, &fr);
            if (loop == BLK32 ? memcmp(&fr, &ref_flt[0], sizeof fr) : (int64_t)ir != ref_int[0])
                bad_call[0]++;
            iresult[0] = ir;
            fresult[0] = fr;
        }
        pthread_barrier_wait(&bar);
        uint64_t k1 = rdticks();
        double t1 = now();
        if (s < 0) { /* calibration: grow reps until one sample takes the target time */
            if (t1 - t0 < seconds * 1e9 && reps < (1L << 30)) {
                reps *= 2;
                s = -2;
            }
            continue;
        }
        ns[s] = t1 - t0;
        tk[s] = k1 - k0;
    }
    long used = reps;
    reps = -1;
    pthread_barrier_wait(&bar);
    for (int t = 1; t < nthreads; t++) pthread_join(th[t], NULL);

    int bad = 0;
    int64_t got = 0;
    float fgot = 0;
    for (int t = 0; t < nthreads; t++) {
        bad += bad_call[t];
        got += iresult[t];
        fgot += fresult[t];
    }
    double sorted[1024], tsorted[1024];
    memcpy(sorted, ns, sizeof(double) * samples);
    for (int s = 0; s < samples; s++) tsorted[s] = (double)tk[s];
    qsort(sorted, samples, sizeof(double), cmp);
    qsort(tsorted, samples, sizeof(double), cmp);
    double med = sorted[samples / 2] / used, tmed = tsorted[samples / 2] / used;
    double spread = (sorted[samples - 1] - sorted[0]) / sorted[samples / 2];
    for (int s = 0; s < samples; s++)
        printf("sample loop=%s size=%s %d ns=%.0f ticks=%llu reps=%ld\n", loops[loop].name, size, s,
               ns[s], (unsigned long long)tk[s], used);
    uint32_t gbits, rbits;
    memcpy(&gbits, &fgot, 4);
    memcpy(&rbits, &ftotal, 4);
    printf("intdot loop=%s size=%s n=%ld threads=%d reps=%ld samples=%d check=%s result=", loops[loop].name,
           size, n, nthreads, used, samples, bad ? "WRONG" : "ok");
    if (loop == BLK32) printf("0x%08x ref=0x%08x", gbits, rbits);
    else printf("%lld ref=%lld", (long long)got, (long long)total);
    printf(" bad_calls=%d peak=%lld ns_per_call=%.1f ticks_per_call=%.1f gmac_per_s=%.4f"
           " mac_per_tick_per_core=%.4f gbyte_per_s=%.3f spread=%.4f\n",
           bad, (long long)peak, med, tmed, n / med, tmed > 0 ? n / tmed / nthreads : 0.0,
           bytes_per_call() / med, spread);
    free(A);
    free(B);
    free(scale);
    return bad ? 1 : 0;
}

/* Untimed correctness pass: lengths off the vector widths and offset pointers, so the
   peeled, versioned, scalar-fallback and tail paths all run. Lengths follow each loop's
   rule on n (any; even for q4s8; a multiple of 32 for blk32). Offsets are in elements
   of each array (bytes of q for q4s8); blk32 also offsets its scale array. */
static int check_pass(int l)
{
    static const long any[] = {0, 1, 7, 15, 16, 17, 31, 33, 63, 65, 100, 255, 257, 1023,
                               4079, 4080, 4081, 4095, 4097, 8175, 8191, 8193, 8209, 12345};
    static const long even[] = {0, 2, 14, 16, 18, 30, 34, 62, 66, 254, 258, 4094, 4098,
                                8194, 12346};
    static const long blocks[] = {1, 2, 3, 5, 31, 127, 129, 255, 257, 385};
    static const int offs[][2] = {{0, 0}, {1, 0}, {0, 1}, {3, 5}, {7, 2}, {0, 16}, {16, 32}};
    const long *len = l == Q4S8 ? even : l == BLK32 ? blocks : any;
    int nlen = l == Q4S8 ? (int)(sizeof even / sizeof *even)
             : l == BLK32 ? (int)(sizeof blocks / sizeof *blocks) : (int)(sizeof any / sizeof *any);
    long maxn = 32 * 385 + 64;
    void *a = buffer((size_t)maxn * 2), *b = buffer((size_t)maxn * 2);
    float *sc = buffer(sizeof(float) * (maxn / 32 + 2));
    fill(l, a, b, sc, maxn);
    int cases = 0, wrong = 0;
    int64_t peak = 0;
    char first[96] = "none";
    for (int i = 0; i < nlen; i++)
        for (size_t o = 0; o < sizeof offs / sizeof *offs; o++) {
            long m = l == BLK32 ? 32 * len[i] : len[i];
            int ao = offs[o][0], bo = offs[o][1], so = (ao + bo) & 1;
            int64_t want = 0, got = 0;
            float fwant = 0, fgot = 0;
            switch (l) {
            case S8S8:
                want = ref_s8s8((int8_t *)a + ao, (int8_t *)b + bo, m, &peak);
                got = dot_s8s8((int8_t *)a + ao, (int8_t *)b + bo, m);
                break;
            case U8S8:
                want = ref_u8s8((uint8_t *)a + ao, (int8_t *)b + bo, m, &peak);
                got = dot_u8s8((uint8_t *)a + ao, (int8_t *)b + bo, m);
                break;
            case S16S16:
                want = ref_s16s16((int16_t *)a + ao, (int16_t *)b + bo, m, &peak);
                got = dot_s16s16((int16_t *)a + ao, (int16_t *)b + bo, m);
                break;
            case Q4S8:
                want = ref_q4s8((uint8_t *)a + ao, (int8_t *)b + bo, m, &peak);
                got = dot_q4s8((uint8_t *)a + ao, (int8_t *)b + bo, m);
                break;
            case BLK32:
                fwant = ref_blk32((int8_t *)a + ao, (int8_t *)b + bo, sc + so, m, &peak);
                fgot = dot_blk32((int8_t *)a + ao, (int8_t *)b + bo, sc + so, m);
                break;
            }
            if (plant && cases == 0) { /* the comparison below must reject this */
                if (l == BLK32) {
                    uint32_t bits;
                    memcpy(&bits, &fwant, 4);
                    bits ^= 1;
                    memcpy(&fwant, &bits, 4);
                } else want += 1;
            }
            cases++;
            if (l == BLK32 ? memcmp(&fgot, &fwant, sizeof fgot) != 0 : got != want) {
                if (!wrong) snprintf(first, sizeof first, "n=%ld,a+%d,b+%d", m, ao, bo);
                wrong++;
            }
        }
    free(a);
    free(b);
    free(sc);
    if (peak > INT32_MAX) {
        printf("intdot-check loop=%s check=UNSAFE peak=%lld\n", loops[l].name, (long long)peak);
        return 2;
    }
    printf("intdot-check loop=%s cases=%d wrong=%d first_wrong=%s peak=%lld check=%s\n", loops[l].name,
           cases, wrong, first, (long long)peak, wrong ? "WRONG" : "ok");
    return wrong ? 1 : 0;
}

int main(int argc, char **argv)
{
    const char *size = "l1", *only = NULL;
    double seconds = 0.5;
    int samples = 7;
    long elements = 0;
    setvbuf(stdout, NULL, _IOLBF, 0);
    for (int i = 1; i < argc; i++) {
        const char *o = argv[i], *v = i + 1 < argc ? argv[i + 1] : NULL;
        char *end = NULL;
        if (!strcmp(o, "--plant-wrong")) { plant = 1; continue; }
        if (!strcmp(o, "--check")) { check = 1; continue; }
        if (!v) die("missing option value");
        i++;
        if (!strcmp(o, "--size")) size = v;
        else if (!strcmp(o, "--loop")) only = v;
        else if (!strcmp(o, "--elements")) elements = strtol(v, &end, 10);
        else if (!strcmp(o, "--threads")) nthreads = (int)strtol(v, &end, 10);
        else if (!strcmp(o, "--seconds")) seconds = strtod(v, &end);
        else if (!strcmp(o, "--samples")) samples = (int)strtol(v, &end, 10);
        else die("unknown option");
        if (end && *end) die("bad number");
    }
    if (check) {
        int status = 0, found = 0;
        for (int l = 0; l < NLOOPS; l++) {
            if (only && strcmp(only, loops[l].name)) continue;
            found = 1;
            int r = check_pass(l);
            if (r > status) status = r;
        }
        if (!found) die("unknown --loop");
        return status;
    }
    if (strcmp(size, "l1") && strcmp(size, "stream")) die("--size is l1 or stream");
    n = elements ? elements : !strcmp(size, "l1") ? 4096 : 256L << 20;
    if (n <= 0 || n % 32 || nthreads < 1 || nthreads > MAXT || samples < 1 || seconds < 0 ||
        n / 32 < nthreads)
        die("bad --elements, --threads, --samples or --seconds");
    place();
    if (pthread_barrier_init(&bar, NULL, (unsigned)nthreads)) die("pthread_barrier_init");
    int status = 0, found = 0;
    for (loop = 0; loop < NLOOPS; loop++) {
        if (only && strcmp(only, loops[loop].name)) continue;
        found = 1;
        int r = run_loop(seconds, samples, size);
        if (r > status) status = r;
    }
    if (!found) die("unknown --loop");
    return status;
}
