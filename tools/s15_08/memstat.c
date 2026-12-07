/* S15-08: LD_PRELOAD interposer for a serial program's memcpy, memmove, memset, mempcpy and bzero
   calls (calls through the PLT; libc's own internal copies are not seen). Per function it counts
   calls, bytes and TSC ticks inside the call by power-of-two size class, how many calls had a
   64-byte-aligned destination and a source at the same offset in its line, and the hottest call
   sites (return address, size range). At exit it prints MEMSTAT lines on stderr, including the
   executable mappings so host tools can name the sites. Original code.

   Timing: two rdtsc reads around the real call; the cost of one read pair, calibrated at load, is
   printed so the reader can subtract it. Not thread-safe: for serial programs only. */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <fcntl.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <unistd.h>

enum { F_MEMCPY, F_MEMMOVE, F_MEMSET, F_MEMPCPY, F_BZERO, NF };
static const char *const fname[NF] = {"memcpy", "memmove", "memset", "mempcpy", "bzero"};
#define NB 23 /* class 0: size 0; class k: 2^(k-1) <= size < 2^k; class 22: size >= 2^21 */
#define NS 4096
#define PROBE 32

struct bucket { uint64_t calls, bytes, ticks; };
struct site { uintptr_t ra; int f; uint64_t calls, bytes, ticks; size_t lo, hi; };
static struct bucket hist[NF][NB];
static uint64_t dst64[NF], same_off[NF], lost_sites;
static struct site sites[NS];
static uint64_t t_begin, pair_min, pair_avg_x16;
static int resolving, reported;

static void *(*real_memcpy)(void *, const void *, size_t);
static void *(*real_memmove)(void *, const void *, size_t);
static void *(*real_memset)(void *, int, size_t);
static void *(*real_mempcpy)(void *, const void *, size_t);
static void (*real_bzero)(void *, size_t);

static inline uint64_t tsc(void) {
    uint32_t lo, hi;
    __asm__ volatile("rdtsc" : "=a"(lo), "=d"(hi));
    return ((uint64_t)hi << 32) | lo;
}

/* Used only while dlsym itself copies, before the real functions are known. */
static void slow_move(void *d, const void *s, size_t n) {
    volatile unsigned char *dp = d;
    const volatile unsigned char *sp = s;
    if (dp < sp) for (size_t i = 0; i < n; i++) dp[i] = sp[i];
    else for (size_t i = n; i-- > 0;) dp[i] = sp[i];
}
static void slow_set(void *d, int c, size_t n) {
    volatile unsigned char *dp = d;
    for (size_t i = 0; i < n; i++) dp[i] = (unsigned char)c;
}

static void resolve(void) {
    if (resolving || real_bzero) return;
    resolving = 1;
    real_memcpy = (void *(*)(void *, const void *, size_t))dlsym(RTLD_NEXT, "memcpy");
    real_memmove = (void *(*)(void *, const void *, size_t))dlsym(RTLD_NEXT, "memmove");
    real_memset = (void *(*)(void *, int, size_t))dlsym(RTLD_NEXT, "memset");
    real_mempcpy = (void *(*)(void *, const void *, size_t))dlsym(RTLD_NEXT, "mempcpy");
    real_bzero = (void (*)(void *, size_t))dlsym(RTLD_NEXT, "bzero");
    resolving = 0;
}

static inline int size_class(size_t n) {
    if (!n) return 0;
    int k = 64 - __builtin_clzll((unsigned long long)n);
    return k < NB - 1 ? k : NB - 1;
}

static void record(int f, uintptr_t ra, const void *d, const void *s, size_t n, uint64_t t) {
    struct bucket *b = &hist[f][size_class(n)];
    b->calls++;
    b->bytes += n;
    b->ticks += t;
    if (!((uintptr_t)d & 63)) dst64[f]++;
    if (s && !(((uintptr_t)d ^ (uintptr_t)s) & 63)) same_off[f]++;
    size_t h = (size_t)((ra >> 1) * 0x9e3779b97f4a7c15ull >> 52) & (NS - 1);
    for (int i = 0; i < PROBE; i++) {
        struct site *e = &sites[(h + i) & (NS - 1)];
        if (e->ra == ra && e->f == f) goto hit;
        if (!e->ra) {
            e->ra = ra;
            e->f = f;
            e->lo = e->hi = n;
            goto hit;
        }
        continue;
    hit:
        e->calls++;
        e->bytes += n;
        e->ticks += t;
        if (n < e->lo) e->lo = n;
        if (n > e->hi) e->hi = n;
        return;
    }
    lost_sites++;
}

#define RA ((uintptr_t)__builtin_return_address(0))

void *memcpy(void *d, const void *s, size_t n) {
    if (!real_memcpy) { resolve(); if (!real_memcpy) { slow_move(d, s, n); return d; } }
    uint64_t t0 = tsc();
    void *r = real_memcpy(d, s, n);
    uint64_t t1 = tsc();
    record(F_MEMCPY, RA, d, s, n, t1 - t0);
    return r;
}

void *memmove(void *d, const void *s, size_t n) {
    if (!real_memmove) { resolve(); if (!real_memmove) { slow_move(d, s, n); return d; } }
    uint64_t t0 = tsc();
    void *r = real_memmove(d, s, n);
    uint64_t t1 = tsc();
    record(F_MEMMOVE, RA, d, s, n, t1 - t0);
    return r;
}

void *memset(void *d, int c, size_t n) {
    if (!real_memset) { resolve(); if (!real_memset) { slow_set(d, c, n); return d; } }
    uint64_t t0 = tsc();
    void *r = real_memset(d, c, n);
    uint64_t t1 = tsc();
    record(F_MEMSET, RA, d, 0, n, t1 - t0);
    return r;
}

void *mempcpy(void *d, const void *s, size_t n) {
    if (!real_mempcpy) { resolve(); if (!real_mempcpy) { slow_move(d, s, n); return (char *)d + n; } }
    uint64_t t0 = tsc();
    void *r = real_mempcpy(d, s, n);
    uint64_t t1 = tsc();
    record(F_MEMPCPY, RA, d, s, n, t1 - t0);
    return r;
}

void bzero(void *d, size_t n) {
    if (!real_bzero) { resolve(); if (!real_bzero) { slow_set(d, 0, n); return; } }
    uint64_t t0 = tsc();
    real_bzero(d, n);
    uint64_t t1 = tsc();
    record(F_BZERO, RA, d, 0, n, t1 - t0);
}

__attribute__((constructor)) static void memstat_init(void) {
    resolve();
    uint64_t lo = ~0ull, sum = 0;
    for (int i = 0; i < 4096; i++) {
        uint64_t a = tsc(), b = tsc();
        if (b - a < lo) lo = b - a;
        sum += b - a;
    }
    pair_min = lo;
    pair_avg_x16 = sum / 256;
    t_begin = tsc();
}

static char out[1 << 16];
static size_t used;
static void emit(const char *fmt, ...) __attribute__((format(printf, 1, 2)));
#include <stdarg.h>
static void emit(const char *fmt, ...) {
    va_list ap;
    va_start(ap, fmt);
    int k = vsnprintf(out + used, sizeof out - used, fmt, ap);
    va_end(ap);
    if (k > 0) used += (size_t)k < sizeof out - used ? (size_t)k : sizeof out - used - 1;
    if (used > sizeof out - 512) { (void)!write(2, out, used); used = 0; }
}

__attribute__((destructor)) static void memstat_report(void) {
    if (reported) return;
    reported = 1;
    uint64_t total = tsc() - t_begin, in_calls = 0, calls = 0;
    for (int f = 0; f < NF; f++)
        for (int k = 0; k < NB; k++) { in_calls += hist[f][k].ticks; calls += hist[f][k].calls; }
    emit("MEMSTAT begin pid=%d total_ticks=%llu calls=%llu in_call_ticks=%llu rdtsc_pair_min=%llu "
         "rdtsc_pair_avg=%.2f lost_sites=%llu\n", (int)getpid(), (unsigned long long)total,
         (unsigned long long)calls, (unsigned long long)in_calls, (unsigned long long)pair_min,
         pair_avg_x16 / 16.0, (unsigned long long)lost_sites);
    for (int f = 0; f < NF; f++) {
        uint64_t c = 0, by = 0, ti = 0;
        for (int k = 0; k < NB; k++) { c += hist[f][k].calls; by += hist[f][k].bytes; ti += hist[f][k].ticks; }
        if (!c) continue;
        emit("MEMSTAT func=%s calls=%llu bytes=%llu ticks=%llu dst64=%llu same_offset=%llu\n", fname[f],
             (unsigned long long)c, (unsigned long long)by, (unsigned long long)ti,
             (unsigned long long)dst64[f], (unsigned long long)same_off[f]);
        for (int k = 0; k < NB; k++) {
            struct bucket *b = &hist[f][k];
            if (!b->calls) continue;
            unsigned long long lo = k ? 1ull << (k - 1) : 0, hi = k ? (k == NB - 1 ? 0 : (1ull << k) - 1) : 0;
            emit("MEMSTAT hist func=%s lo=%llu hi=%llu calls=%llu bytes=%llu ticks=%llu\n", fname[f], lo, hi,
                 (unsigned long long)b->calls, (unsigned long long)b->bytes, (unsigned long long)b->ticks);
        }
    }
    /* the 24 sites with the most ticks inside the call (selection by repeated scan; NS is small) */
    static unsigned char taken[NS];
    for (int rank = 0; rank < 24; rank++) {
        int best = -1;
        for (int i = 0; i < NS; i++)
            if (sites[i].ra && !taken[i] && (best < 0 || sites[i].ticks > sites[best].ticks)) best = i;
        if (best < 0) break;
        taken[best] = 1;
        struct site *e = &sites[best];
        emit("MEMSTAT site rank=%d func=%s ra=0x%llx calls=%llu bytes=%llu ticks=%llu min=%llu max=%llu\n", rank,
             fname[e->f], (unsigned long long)e->ra, (unsigned long long)e->calls, (unsigned long long)e->bytes,
             (unsigned long long)e->ticks, (unsigned long long)e->lo, (unsigned long long)e->hi);
    }
    int fd = open("/proc/self/maps", O_RDONLY);
    if (fd >= 0) {
        static char maps[1 << 15];
        ssize_t n = read(fd, maps, sizeof maps - 1);
        close(fd);
        if (n > 0) {
            maps[n] = 0;
            for (char *line = maps, *next; *line; line = next) {
                for (next = line; *next && *next != '\n'; next++) {}
                if (*next) *next++ = 0;
                char *p = line;
                while (*p && *p != ' ') p++;
                if (p[0] == ' ' && p[3] == 'x') emit("MEMSTAT map %s\n", line);
            }
        }
    }
    emit("MEMSTAT end\n");
    (void)!write(2, out, used);
    used = 0;
}
