/* S15-08 probe: k1om glibc memcpy/memset against hand-written IMCI copy and fill loops, 64 B to 1 MiB,
   with 1 and 4 threads on one core. Original code; no vendor implementation.
   Instruction interfaces only, from R27 (Intel 327364-001): VLOADUNPACKLD/HD pp.349-363 (dword
   element alignment, always touches 64 bytes), VPACKSTORELD/HD pp.405-419 (stream mapped at mt-64,
   also for uint8 down-conversion), VMOVNRNGOAPS p.396 (weakly ordered, fence afterwards),
   VPREFETCH0/1 pp.641-643 (hints, never fault).

   Each row times back-to-back calls of one size on the same buffers (L1/L2 hot below the cache sizes,
   memory above them) and prints ticks per call per thread and the core's bytes per TSC tick.
   After timing, one call is checked against the expected bytes and 64 guard bytes on both sides.
   Usage on the card: memprobe            (all rows; one core with four logical CPUs)
                      memprobe --small    (lengths 0-63 B: glibc against masked uint8 chunks)
                      memprobe --quick    (fewer calls per row; smoke only) */
#define _GNU_SOURCE
#include <pthread.h>
#include <sched.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

typedef int Vec __attribute__((vector_size(64)));

static inline uint64_t tsc(void) {
    uint32_t lo, hi;
    __asm__ volatile("rdtsc" : "=a"(lo), "=d"(hi));
    return ((uint64_t)hi << 32) | lo;
}

/* ---- the routines under test; n is a multiple of 64 (16 for copy_u8) ---- */
static void *(*volatile glibc_memcpy)(void *, const void *, size_t) = memcpy;
static void *(*volatile glibc_memset)(void *, int, size_t) = memset;

static void copy_glibc(char *d, const char *s, size_t n) { glibc_memcpy(d, s, n); }
static void set_glibc(char *d, int c, size_t n) { glibc_memset(d, c, n); }

/* Unaligned (dword-aligned) load and store pair, no prefetch. */
static void copy_u(char *d, const char *s, size_t n) {
    Vec t;
    __asm__ volatile("1:\n\t"
                     "vloadunpackld (%1), %g3\n\t"
                     "vloadunpackhd 64(%1), %g3\n\t"
                     "vpackstoreld %g3, (%0)\n\t"
                     "vpackstorehd %g3, 64(%0)\n\t"
                     "addq $64, %1\n\t"
                     "addq $64, %0\n\t"
                     "subq $64, %2\n\t"
                     "jnz 1b"
                     : "+r"(d), "+r"(s), "+r"(n), "=&YJ"(t) : : "memory", "cc");
}

/* Same pair with the vectorizer's prefetches (L2 2 KiB and L1 1 KiB ahead on both streams, as
   gcc-knc-16.2.0-4 emits for a dword copy loop). */
static void copy_up(char *d, const char *s, size_t n) {
    Vec t;
    __asm__ volatile("1:\n\t"
                     "vloadunpackld (%1), %g3\n\t"
                     "vloadunpackhd 64(%1), %g3\n\t"
                     "vprefetch1 2048(%1)\n\t"
                     "vprefetch0 1024(%1)\n\t"
                     "vprefetch1 2048(%0)\n\t"
                     "vprefetch0 1024(%0)\n\t"
                     "vpackstoreld %g3, (%0)\n\t"
                     "vpackstorehd %g3, 64(%0)\n\t"
                     "addq $64, %1\n\t"
                     "addq $64, %0\n\t"
                     "subq $64, %2\n\t"
                     "jnz 1b"
                     : "+r"(d), "+r"(s), "+r"(n), "=&YJ"(t) : : "memory", "cc");
}

/* Both 64-byte aligned: one load, one store; source prefetched, destination prefetched exclusive. */
static void copy_a(char *d, const char *s, size_t n) {
    Vec t;
    __asm__ volatile("1:\n\t"
                     "vprefetch1 2048(%1)\n\t"
                     "vprefetch0 1024(%1)\n\t"
                     "vprefetche1 2048(%0)\n\t"
                     "vprefetche0 1024(%0)\n\t"
                     "vmovaps (%1), %g3\n\t"
                     "vmovaps %g3, (%0)\n\t"
                     "addq $64, %1\n\t"
                     "addq $64, %0\n\t"
                     "subq $64, %2\n\t"
                     "jnz 1b"
                     : "+r"(d), "+r"(s), "+r"(n), "=&YJ"(t) : : "memory", "cc");
}

/* Both aligned, no-read non-globally-ordered stores, one fence at the end (R27 p.396). */
static void copy_nr(char *d, const char *s, size_t n) {
    Vec t;
    __asm__ volatile("1:\n\t"
                     "vprefetch1 2048(%1)\n\t"
                     "vprefetch0 1024(%1)\n\t"
                     "vmovaps (%1), %g3\n\t"
                     "vmovnrngoaps %g3, (%0)\n\t"
                     "addq $64, %1\n\t"
                     "addq $64, %0\n\t"
                     "subq $64, %2\n\t"
                     "jnz 1b\n\t"
                     "lock; addl $0, (%%rsp)"
                     : "+r"(d), "+r"(s), "+r"(n), "=&YJ"(t) : : "memory", "cc");
}

/* Any byte alignment: 16 bytes per step through uint8 up- and down-conversion. */
static void copy_u8(char *d, const char *s, size_t n) {
    Vec t;
    __asm__ volatile("1:\n\t"
                     "vloadunpackld (%1)%{uint8%}, %g3\n\t"
                     "vloadunpackhd 64(%1)%{uint8%}, %g3\n\t"
                     "vpackstoreld %g3%{uint8%}, (%0)\n\t"
                     "vpackstorehd %g3%{uint8%}, 64(%0)\n\t"
                     "addq $16, %1\n\t"
                     "addq $16, %0\n\t"
                     "subq $16, %2\n\t"
                     "jnz 1b"
                     : "+r"(d), "+r"(s), "+r"(n), "=&YJ"(t) : : "memory", "cc");
}

/* Short copies (any length, any byte offset): 16-byte chunks through uint8 conversion under a mask of
   the chunk length. The high half is issued only when the chunk crosses a 64-byte line, so no access
   touches a line outside the operands (the unpack/pack pair always touches 64 bytes, R27 p.361). */
static void copy_k8(char *d, const char *s, size_t n) {
    while (n) {
        size_t c = n < 16 ? n : 16;
        unsigned short m = (unsigned short)((1u << c) - 1);
        Vec t;
        if (((uintptr_t)s & 63) + c > 64)
            __asm__ volatile("vloadunpackld (%1)%{uint8%}, %g0%{%2%}\n\t"
                             "vloadunpackhd 64(%1)%{uint8%}, %g0%{%2%}"
                             : "=&YJ"(t) : "r"(s), "YL"(m), "m"(*(const char (*)[16])s));
        else
            __asm__ volatile("vloadunpackld (%1)%{uint8%}, %g0%{%2%}"
                             : "=&YJ"(t) : "r"(s), "YL"(m), "m"(*(const char (*)[16])s));
        if (((uintptr_t)d & 63) + c > 64)
            __asm__ volatile("vpackstoreld %g1%{uint8%}, (%0)%{%2%}\n\t"
                             "vpackstorehd %g1%{uint8%}, 64(%0)%{%2%}"
                             : : "r"(d), "YJ"(t), "YL"(m) : "memory");
        else
            __asm__ volatile("vpackstoreld %g1%{uint8%}, (%0)%{%2%}" : : "r"(d), "YJ"(t), "YL"(m) : "memory");
        d += c;
        s += c;
        n -= c;
    }
}

static void set_k8(char *d, int c, size_t n) {
    /* one byte value per dword: in range for the uint8 down-conversion whether it truncates or saturates */
    uint32_t w = (unsigned char)c;
    Vec v;
    __asm__ volatile("vbroadcastss %1, %g0" : "=YJ"(v) : "m"(w));
    while (n) {
        size_t k = n < 16 ? n : 16;
        unsigned short m = (unsigned short)((1u << k) - 1);
        if (((uintptr_t)d & 63) + k > 64)
            __asm__ volatile("vpackstoreld %g1%{uint8%}, (%0)%{%2%}\n\t"
                             "vpackstorehd %g1%{uint8%}, 64(%0)%{%2%}"
                             : : "r"(d), "YJ"(v), "YL"(m) : "memory");
        else
            __asm__ volatile("vpackstoreld %g1%{uint8%}, (%0)%{%2%}" : : "r"(d), "YJ"(v), "YL"(m) : "memory");
        d += k;
        n -= k;
    }
}

static inline Vec splat(int c) {
    uint32_t w = (uint32_t)(unsigned char)c * 0x01010101u;
    Vec v;
    __asm__ volatile("vbroadcastss %1, %g0" : "=YJ"(v) : "m"(w));
    return v;
}

static void set_u(char *d, int c, size_t n) {
    Vec v = splat(c);
    __asm__ volatile("1:\n\t"
                     "vpackstoreld %g2, (%0)\n\t"
                     "vpackstorehd %g2, 64(%0)\n\t"
                     "addq $64, %0\n\t"
                     "subq $64, %1\n\t"
                     "jnz 1b"
                     : "+r"(d), "+r"(n) : "YJ"(v) : "memory", "cc");
}

static void set_a(char *d, int c, size_t n) {
    Vec v = splat(c);
    __asm__ volatile("1:\n\t"
                     "vprefetche1 2048(%0)\n\t"
                     "vprefetche0 1024(%0)\n\t"
                     "vmovaps %g2, (%0)\n\t"
                     "addq $64, %0\n\t"
                     "subq $64, %1\n\t"
                     "jnz 1b"
                     : "+r"(d), "+r"(n) : "YJ"(v) : "memory", "cc");
}

static void set_nr(char *d, int c, size_t n) {
    Vec v = splat(c);
    __asm__ volatile("1:\n\t"
                     "vmovnrngoaps %g2, (%0)\n\t"
                     "addq $64, %0\n\t"
                     "subq $64, %1\n\t"
                     "jnz 1b\n\t"
                     "lock; addl $0, (%%rsp)"
                     : "+r"(d), "+r"(n) : "YJ"(v) : "memory", "cc");
}

/* ---- rows ---- */
typedef struct {
    const char *op, *var, *align;
    int doff, soff, unit;  /* destination and source offsets from 64-byte alignment; size granule */
    void (*copy)(char *, const char *, size_t);
    void (*set)(char *, int, size_t);
} Row;

static const Row rows[] = {
    {"copy", "glibc", "al", 0, 0, 1, copy_glibc, 0},
    {"copy", "u", "al", 0, 0, 64, copy_u, 0},
    {"copy", "up", "al", 0, 0, 64, copy_up, 0},
    {"copy", "a", "al", 0, 0, 64, copy_a, 0},
    {"copy", "nr", "al", 0, 0, 64, copy_nr, 0},
    {"copy", "glibc", "m8", 0, 8, 1, copy_glibc, 0},
    {"copy", "u", "m8", 0, 8, 64, copy_u, 0},
    {"copy", "up", "m8", 0, 8, 64, copy_up, 0},
    {"copy", "glibc", "m4", 0, 4, 1, copy_glibc, 0},
    {"copy", "u", "m4", 0, 4, 64, copy_u, 0},
    {"copy", "up", "m4", 0, 4, 64, copy_up, 0},
    {"copy", "glibc", "m3", 0, 3, 1, copy_glibc, 0},
    {"copy", "u8", "m3", 0, 3, 16, copy_u8, 0},
    {"set", "glibc", "al", 0, 0, 1, 0, set_glibc},
    {"set", "u", "al", 0, 0, 64, 0, set_u},
    {"set", "a", "al", 0, 0, 64, 0, set_a},
    {"set", "nr", "al", 0, 0, 64, 0, set_nr},
    {"set", "glibc", "m8", 8, 0, 1, 0, set_glibc},
    {"set", "u", "m8", 8, 0, 64, 0, set_u},
    {"set", "glibc", "m3", 3, 0, 1, 0, set_glibc},
};
#define NROWS (int)(sizeof rows / sizeof rows[0])
/* --small: lengths below one vector, where the call's fixed cost dominates */
static const Row small_rows[] = {
    {"copy", "glibc", "al", 0, 0, 1, copy_glibc, 0},
    {"copy", "k8", "al", 0, 0, 1, copy_k8, 0},
    {"copy", "glibc", "m3", 0, 3, 1, copy_glibc, 0},
    {"copy", "k8", "m3", 0, 3, 1, copy_k8, 0},
    {"copy", "glibc", "x60", 60, 61, 1, copy_glibc, 0},
    {"copy", "k8", "x60", 60, 61, 1, copy_k8, 0},
    {"set", "glibc", "al", 0, 0, 1, 0, set_glibc},
    {"set", "k8", "al", 0, 0, 1, 0, set_k8},
    {"set", "glibc", "m3", 3, 0, 1, 0, set_glibc},
    {"set", "k8", "m3", 3, 0, 1, 0, set_k8},
    {"set", "glibc", "x60", 60, 0, 1, 0, set_glibc},
    {"set", "k8", "x60", 60, 0, 1, 0, set_k8},
};
static const size_t small_sizes[] = {0, 4, 8, 12, 16, 24, 32, 48, 63};
#define NSMALL (int)(sizeof small_sizes / sizeof small_sizes[0])
#define MAXSIZE (1u << 20)
#define PAD 4096
#define REPS 5

static int ncpu, cpus[CPU_SETSIZE], active, quick, small;
static pthread_barrier_t bar;
static const Row *cur;
static size_t cur_size, cur_calls;
static uint64_t ticks[4][REPS];
static int bad;

typedef struct { int id; char *src, *dst; } Worker;
static Worker workers[4];

static void run_row(Worker *w) {
    char *d = w->dst + PAD + cur->doff;
    const char *s = w->src + PAD + cur->soff;
    for (int r = 0; r < REPS; r++) {
        pthread_barrier_wait(&bar);
        uint64_t t0 = tsc();
        if (cur->copy)
            for (size_t i = 0; i < cur_calls; i++) cur->copy(d, s, cur_size);
        else
            for (size_t i = 0; i < cur_calls; i++) cur->set(d, 0x5a, cur_size);
        ticks[w->id][r] = tsc() - t0;
    }
    pthread_barrier_wait(&bar);
    /* correctness of one call: expected bytes inside, 64 guard bytes untouched on both sides */
    memset(d - 64, 0xee, cur_size + 128);
    if (cur->copy) cur->copy(d, s, cur_size); else cur->set(d, 0x5a, cur_size);
    for (size_t i = 0; i < cur_size + 128; i++) {
        unsigned char want = i < 64 || i >= cur_size + 64 ? 0xee
                             : cur->copy ? (unsigned char)s[i - 64] : 0x5a;
        if ((unsigned char)d[i - 64] != want) { __atomic_store_n(&bad, 1, __ATOMIC_RELAXED); break; }
    }
    pthread_barrier_wait(&bar);  /* checks done */
}

static int phase_done;
static void *worker_main(void *arg) {
    Worker *w = arg;
    cpu_set_t set;
    CPU_ZERO(&set);
    CPU_SET(cpus[w->id], &set);
    if (sched_setaffinity(0, sizeof set, &set)) { perror("sched_setaffinity"); exit(2); }
    for (;;) {
        pthread_barrier_wait(&bar);  /* row start (or quit) */
        if (!cur) return 0;
        run_row(w);
    }
}

static double now(void) {
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return t.tv_sec + t.tv_nsec * 1e-9;
}

static int cmp_u64(const void *a, const void *b) {
    uint64_t x = *(const uint64_t *)a, y = *(const uint64_t *)b;
    return x < y ? -1 : x > y;
}

int main(int argc, char **argv) {
    quick = argc > 1 && !strcmp(argv[1], "--quick");
    small = argc > 1 && !strcmp(argv[1], "--small");
    const Row *table = small ? small_rows : rows;
    int nrows = small ? (int)(sizeof small_rows / sizeof small_rows[0]) : NROWS;
    int nsizes = small ? NSMALL : 15;
    cpu_set_t set;
    if (sched_getaffinity(0, sizeof set, &set)) { perror("sched_getaffinity"); return 2; }
    for (int c = 0; c < CPU_SETSIZE; c++) if (CPU_ISSET(c, &set)) cpus[ncpu++] = c;
    double w0 = now();
    uint64_t c0 = tsc();
    for (int i = 0; i < 4; i++) {
        workers[i].id = i;
        if (posix_memalign((void **)&workers[i].src, 4096, MAXSIZE + 2 * PAD) ||
            posix_memalign((void **)&workers[i].dst, 4096, MAXSIZE + 2 * PAD)) { perror("memalign"); return 2; }
        for (size_t j = 0; j < MAXSIZE + 2 * PAD; j++) workers[i].src[j] = (char)(j * 7 + 1 + i);
        memset(workers[i].dst, 0, MAXSIZE + 2 * PAD);
    }
    printf("PROBE_BEGIN cpus=%d first_cpu=%d rows=%d sizes=64..%u reps=%d quick=%d\n",
           ncpu, ncpu ? cpus[0] : -1, NROWS, MAXSIZE, REPS, quick);
    int modes[2] = {1, 4};
    for (int m = 0; m < 2; m++) {
        int t = modes[m];
        if (t > ncpu) { printf("NOTE threads=%d skipped: only %d CPUs in the affinity set\n", t, ncpu); continue; }
        /* one core: card_run grants whole cores, CPUs listed in core order (docs/card-run.md) */
        active = t;
        pthread_barrier_init(&bar, 0, t + 1);
        pthread_t th[4];
        for (int i = 0; i < t; i++) pthread_create(&th[i], 0, worker_main, &workers[i]);
        for (int r = 0; r < nrows; r++) {
            for (int z = 0; z < nsizes; z++) {
                size_t size = small ? small_sizes[z] : (size_t)64 << z;
                cur = &table[r];
                cur_size = size;
                size_t target = quick ? (256u << 10) : (4u << 20);  /* bytes per thread per repetition */
                cur_calls = small ? 65536 : target / size < 8 ? 8 : target / size;
                bad = 0;
                pthread_barrier_wait(&bar);              /* row start */
                for (int k = 0; k < REPS; k++) pthread_barrier_wait(&bar);  /* repetition starts */
                pthread_barrier_wait(&bar);              /* timing done; workers check one call */
                pthread_barrier_wait(&bar);              /* checks done */
                uint64_t core[REPS];
                for (int k = 0; k < REPS; k++) {  /* a repetition ends when its slowest thread ends */
                    core[k] = 0;
                    for (int i = 0; i < t; i++) if (ticks[i][k] > core[k]) core[k] = ticks[i][k];
                }
                qsort(core, REPS, sizeof core[0], cmp_u64);
                double med = (double)core[REPS / 2] / cur_calls, best = (double)core[0] / cur_calls;
                printf("PROBE op=%s var=%s align=%s size=%zu threads=%d calls=%zu ticks_per_call_med=%.1f "
                       "ticks_per_call_min=%.1f core_bytes_per_tick=%.3f check=%s\n",
                       cur->op, cur->var, cur->align, size, t, cur_calls, med, best,
                       t * (double)size / med, bad ? "FAIL" : "ok");
                fflush(stdout);
                if (bad) phase_done = 1;
            }
        }
        cur = 0;
        pthread_barrier_wait(&bar);  /* quit */
        for (int i = 0; i < t; i++) pthread_join(th[i], 0);
        pthread_barrier_destroy(&bar);
    }
    double secs = now() - w0;
    printf("PROBE_END seconds=%.1f tsc_ghz=%.4f failures=%s\n", secs, (tsc() - c0) / secs * 1e-9,
           phase_done ? "yes" : "none");
    return phase_done ? 1 : 0;
}
