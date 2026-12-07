/* Host-only, serial instrumentation. Each site owns its history. Always run the body. */
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <x86intrin.h>

enum { history = 32, max_bytes = 2048 };
struct sample {
    uint64_t hash;
    size_t size, written;
    unsigned char key[max_bytes], result[max_bytes];
};
struct repeat_site {
    const char *name;
    unsigned long calls, previous, hits;
    uint64_t work, hit_work, lookup, save;
    size_t key_min, key_max, out_min, out_max;
    struct sample ring[history];
};
static struct repeat_site *sites[16];
static unsigned nsites;
static uint64_t initial_tick, timer_cost;
static struct timespec initial_time;

static inline uint64_t stamp(void) {
    _mm_lfence();
    uint64_t t = __rdtsc();
    _mm_lfence();
    return t;
}
static double ns_between(struct timespec a, struct timespec b) {
    return (b.tv_sec - a.tv_sec) * 1e9 + b.tv_nsec - a.tv_nsec;
}
static double adjusted(uint64_t ticks, unsigned long calls, double ns) {
    double corrected = (double)ticks - (double)calls * timer_cost;
    return corrected > 0 ? corrected * ns : 0;
}
static void report_repeat(void) {
    struct timespec now;
    uint64_t end = stamp();
    clock_gettime(CLOCK_MONOTONIC, &now);
    double ns = ns_between(initial_time, now) / (end - initial_tick);
    fprintf(stderr, "TSC ns/tick %.6f empty bracket %llu ticks\n", ns,
            (unsigned long long)timer_cost);
    for (unsigned i = 0; i < nsites; ++i) {
        struct repeat_site *s = sites[i];
        fprintf(stderr, "REPEAT %s calls=%lu prev=%lu hits=%lu in=%zu..%zu out=%zu..%zu "
                "work_ns=%.0f hit_work_ns=%.0f lookup_ns=%.0f store_ns=%.0f\n",
                s->name, s->calls, s->previous, s->hits, s->key_min, s->key_max,
                s->out_min, s->out_max, adjusted(s->work, s->calls, ns),
                adjusted(s->hit_work, s->hits, ns), adjusted(s->lookup, s->calls, ns),
                adjusted(s->save, s->calls, ns));
    }
}
static void register_site(struct repeat_site *s) {
    if (!nsites) {
        timer_cost = UINT64_MAX;
        for (int i = 0; i < 256; ++i) {
            uint64_t a = stamp(), b = stamp();
            if (b - a < timer_cost) timer_cost = b - a;
        }
        clock_gettime(CLOCK_MONOTONIC, &initial_time);
        initial_tick = stamp();
        atexit(report_repeat);
    }
    if (nsites == sizeof(sites) / sizeof(*sites)) abort();
    sites[nsites++] = s;
    s->key_min = s->out_min = SIZE_MAX;
}
static inline void add_bytes(struct sample *p, const void *src, size_t n) {
    if (n > sizeof(p->key) - p->size) abort();
    memcpy(p->key + p->size, src, n);
    p->size += n;
}
/* The length and bytes determine equality. Fixed per-site shapes or explicit
   lengths distinguish fields. Never compare struct padding or pointer addresses. */
static uint64_t input_hash(const unsigned char *p, size_t n) {
    uint64_t h = n;
    while (n >= 8) {
        uint64_t word;
        memcpy(&word, p, 8);
        h = (h ^ word) * UINT64_C(0x9e3779b185ebca87);
        p += 8;
        n -= 8;
    }
    while (n--) h = (h ^ *p++) * UINT64_C(0x100000001b3);
    return h;
}
static void observe(struct repeat_site *s, struct sample *p, const void *result,
                    size_t written, uint64_t pack, uint64_t work) {
    if (written > sizeof(p->result)) abort();
    if (!s->calls) register_site(s);
    uint64_t start = stamp();
    p->hash = input_hash(p->key, p->size);
    struct sample *hit = NULL;
    unsigned long count = s->calls < history ? s->calls : history;
    for (unsigned long back = 1; back <= count; ++back) {
        struct sample *old = &s->ring[(s->calls - back) % history];
        if (old->hash == p->hash && old->size == p->size &&
            !memcmp(old->key, p->key, p->size)) {
            hit = old;
            s->previous += back == 1;
            break;
        }
    }
    s->lookup += stamp() - start + (pack > timer_cost ? pack - timer_cost : 0);
    if (hit) {
        ++s->hits;
        s->hit_work += work;
        if (hit->written != written || memcmp(hit->result, result, written)) abort();
    }
    start = stamp();
    struct sample *slot = &s->ring[s->calls % history];
    slot->hash = p->hash;
    slot->size = p->size;
    slot->written = written;
    memcpy(slot->key, p->key, p->size);
    memcpy(slot->result, result, written);
    s->save += stamp() - start;
    s->work += work;
    ++s->calls;
    if (p->size < s->key_min) s->key_min = p->size;
    if (p->size > s->key_max) s->key_max = p->size;
    if (written < s->out_min) s->out_min = written;
    if (written > s->out_max) s->out_max = written;
}
