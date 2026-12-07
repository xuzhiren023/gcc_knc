/* S15-03 G07: branch cost by predictability, at 1 or 4 threads of one core.
 * Source: S12-12 g07.c, plus a threads-per-core argument, rdtsc ticks and a fourth pattern.
 * There is no miss-rate counter: the G06 PMU access never ran, so the miss rate behind a
 * time difference is assumed (0 for a constant outcome, 1/2 for a random bit), not measured. */
#include "common.h"
extern unsigned branches_0_0(const unsigned char*);
extern unsigned branches_0_16(const unsigned char*);
extern unsigned branches_64_0(const unsigned char*);
extern unsigned branches_64_16(const unsigned char*);
extern unsigned branches_1024_0(const unsigned char*);
extern unsigned branches_1024_16(const unsigned char*);
#define BLOCKS 512u   /* 32 KiB of outcome bytes per thread: all four threads fit the 512 KiB L2 */
#define PASSES 16u
#define PATTERNS 4u
#define REPS 3u
#define NV 6u
static const char *pname[PATTERNS] = {"constant", "alternate_by_site", "pseudorandom", "alternate_by_call"};
static unsigned (*fs[NV])(const unsigned char*) = {branches_0_0, branches_0_16, branches_64_0,
    branches_64_16, branches_1024_0, branches_1024_16};
static const unsigned gaps[NV] = {0, 0, 64, 64, 1024, 1024};
static int nthreads;
static pthread_barrier_t bar;
static uint64_t res[4][PATTERNS][NV][REPS];
static volatile unsigned bad;

static void *worker(void *arg) {
    int tid = (int)(intptr_t)arg;
    unsigned char *data = alloc(BLOCKS * 64);
    pin(sib[tid]);
    for (unsigned pattern = 0; pattern < PATTERNS; pattern++) {
        uint32_t rng = 42 + tid; unsigned expected = 0;
        for (unsigned i = 0; i < BLOCKS * 64; i++) {
            rng = rng * 1664525u + 1013904223u;
            data[i] = pattern == 0 ? 1 : pattern == 1 ? (i & 1) : pattern == 2 ? (rng >> 31) : ((i >> 6) & 1);
            expected += data[i];
        }
        for (unsigned rep = 0; rep < REPS; rep++) for (unsigned k = 0; k < NV; k++) {
            unsigned v = (k + rep) % NV, s = 0; uint64_t t;
            pthread_barrier_wait(&bar);
            t = ticks();
            for (unsigned pass = 0; pass < PASSES; pass++)
                for (unsigned i = 0; i < BLOCKS; i++) s += fs[v](data + i * 64);
            t = ticks() - t;
            if (s != expected * PASSES) bad = 1; /* independent population count */
            res[tid][pattern][v][rep] = t;
        }
    }
    munmap(data, BLOCKS * 64);
    return NULL;
}

int main(int argc, char **argv) {
    const double nb = (double)PASSES * BLOCKS * 64;
    pthread_t th[4];
    nthreads = argc > 1 ? atoi(argv[1]) : 1;
    require(nthreads == 1 || nthreads == 4, "usage: diag.mic 1|4 (threads per core)");
    start(nthreads == 1 ? "G07 t1" : "G07 t4", 0);
    printf("MODE threads_per_core=%d blocks=%u passes=%u branches_per_run=%.0f clock=rdtsc\n",
           nthreads, BLOCKS, PASSES, nb);
    printf("NOTE no miss-rate counter: G06 PMU access never ran; miss rate is assumed 0 (constant) and 0.5 (random)\n");
    require(siblings(nthreads) >= nthreads, "not enough sibling CPUs");
    require(!pthread_barrier_init(&bar, NULL, nthreads), "barrier");
    for (int t = 1; t < nthreads; t++) require(!pthread_create(&th[t], NULL, worker, (void *)(intptr_t)t), "thread");
    worker(NULL);
    for (int t = 1; t < nthreads; t++) pthread_join(th[t], NULL);
    require(!bad, "branch independent population count");
    for (unsigned p = 0; p < PATTERNS; p++) for (unsigned v = 0; v < NV; v++) {
        double sum = 0, best = 1e30;
        for (int t = 0; t < nthreads; t++) {
            uint64_t m = res[t][p][v][0];
            for (unsigned r = 0; r < REPS; r++) {
                printf("TIME branch threads=%d tid=%d pattern=%s spacing=%u entry_offset=%u rep=%u branches=%.0f ticks=%llu ticks_per_branch=%.4f\n",
                       nthreads, t, pname[p], gaps[v], (v % 2) * 16, r, nb, (unsigned long long)res[t][p][v][r], res[t][p][v][r] / nb);
                if (res[t][p][v][r] < m) m = res[t][p][v][r];
            }
            sum += m / nb;
        }
        best = sum / nthreads;
        printf("BEST branch threads=%d pattern=%s spacing=%u entry_offset=%u ticks_per_branch=%.4f (min of %u reps, mean of threads)\n",
               nthreads, pname[p], gaps[v], (v % 2) * 16, best, REPS);
    }
    /* Decision numbers: random minus constant, per assumed 0.5 miss rate. */
    for (unsigned v = 0; v < NV; v++) {
        double c = 1e30, r = 1e30, a = 1e30, s = 1e30;
        for (int t = 0; t < nthreads; t++) for (unsigned k = 0; k < REPS; k++) {
            double x;
            x = res[t][0][v][k] / nb; if (x < c) c = x;
            x = res[t][2][v][k] / nb; if (x < r) r = x;
            x = res[t][3][v][k] / nb; if (x < a) a = x;
            x = res[t][1][v][k] / nb; if (x < s) s = x;
        }
        printf("DELTA threads=%d spacing=%u entry_offset=%u random_minus_constant=%.4f alt_by_call_minus_constant=%.4f alt_by_site_minus_constant=%.4f penalty_per_miss_if_half_miss=%.3f ticks\n",
               nthreads, gaps[v], (v % 2) * 16, r - c, a - c, s - c, 2 * (r - c));
    }
    result("G07", "PASS"); return 0;
}
