/* Observe the actual team in GCC's outlined parloops region. */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <stdio.h>
#include <stdlib.h>

typedef void (*body)(void *);
struct region {
    body run;
    void *data;
    int (*size)(void);
    int (*id)(void);
};

static unsigned long teams[241];

static void observe(void *data)
{
    struct region *region = data;
    if (region->id() == 0) {
        int size = region->size();
        if (size < 1 || size > 240)
            abort();
        __atomic_fetch_add(&teams[size], 1, __ATOMIC_RELAXED);
    }
    region->run(region->data);
}

void GOMP_parallel(body run, void *data, unsigned threads, unsigned flags)
{
    void (*dispatch)(body, void *, unsigned, unsigned) = dlsym(RTLD_NEXT, "GOMP_parallel");
    struct region region = {run, data, dlsym(RTLD_NEXT, "omp_get_num_threads"),
                            dlsym(RTLD_NEXT, "omp_get_thread_num")};
    if (!dispatch || !region.size || !region.id)
        abort();
    dispatch(observe, &region, threads, flags);
}

__attribute__((destructor)) static void report(void)
{
    fputs("GOMP loaded\n", stderr);
    for (int size = 1; size <= 240; ++size)
        if (teams[size])
            fprintf(stderr, "GOMP %d %lu\n", size, teams[size]);
}
