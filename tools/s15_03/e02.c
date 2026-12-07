/* S15-03 E02: pairing by encoding. One invocation = one case (argv[1]): every order and encoding of that
 * case plus three reference pairs (ctl_alu, ctl_vec, ctl_dep), at densities 1/2/4 and with idle, scalar-loaded
 * and x87-loaded siblings, on the four threads of one core.  Pair bodies are K1OM assembly (gen.py).
 * Time = rdtsc ticks of thread 0 per pair; siblings are pinned to the other logical CPUs of the same core. */
#include "common.h"
#include "e02_table.h"

#define ITERS 200000ul      /* loop trips of 32 pairs */
#define CHUNK 2000ul        /* sibling work between stop-flag checks */
#define REPS 3
#define PAIRS_PER_ITER 32.0
#define BUF (32 * 1024)

enum { LOAD_SAME, LOAD_SCALAR, LOAD_X87 };
struct config { const char *name; int threads; int load; };
static const struct config configs[] = {
    {"d1_idle", 1, LOAD_SAME}, {"d2_same", 2, LOAD_SAME}, {"d4_same", 4, LOAD_SAME},
    {"d4_scalar_load", 4, LOAD_SCALAR}, {"d4_x87_load", 4, LOAD_X87},
};
#define NCONF ((int)(sizeof configs / sizeof configs[0]))
#define NENT ((int)(sizeof e02_table / sizeof e02_table[0]))

static pthread_barrier_t bar;
static volatile int stop;
static e02_fn sibling_fn;
static char *bufs[4];

static void *sibling(void *arg) {
    int tid = (int)(intptr_t)arg;
    pin(sib[tid]);
    pthread_barrier_wait(&bar);
    while (!stop) sibling_fn(CHUNK, bufs[tid]);
    return NULL;
}

static const struct e02_entry *find(const char *c, const char *o, const char *e) {
    for (int i = 0; i < NENT; i++)
        if (!strcmp(e02_table[i].c, c) && !strcmp(e02_table[i].o, o) && !strcmp(e02_table[i].e, e)) return &e02_table[i];
    require(0, "table entry"); return NULL;
}

/* One timed run of ENT on thread 0 with the sibling load of CFG. Returns thread-0 ticks. */
static uint64_t run(const struct e02_entry *ent, const struct config *cfg, double *seconds) {
    pthread_t th[4]; uint64_t t; double s;
    stop = 0;
    sibling_fn = cfg->load == LOAD_SCALAR ? find("ctl_alu", "AB", "ok")->f
               : cfg->load == LOAD_X87 ? find("c4_x87_sc", "AA", "ok")->f : ent->f;
    require(!pthread_barrier_init(&bar, NULL, cfg->threads), "barrier");
    for (int i = 1; i < cfg->threads; i++) require(!pthread_create(&th[i], NULL, sibling, (void *)(intptr_t)i), "thread");
    ent->f(2000, bufs[0]); /* warm the code and the lines */
    pthread_barrier_wait(&bar);
    s = now(); t = ticks();
    ent->f(ITERS, bufs[0]);
    t = ticks() - t; s = now() - s;
    stop = 1;
    for (int i = 1; i < cfg->threads; i++) pthread_join(th[i], NULL);
    pthread_barrier_destroy(&bar);
    *seconds = s; return t;
}

static double best[64][8]; /* min ticks per pair, [entry slot][config] */

int main(int argc, char **argv) {
    const char *want = argc > 1 ? argv[1] : "";
    int known = 0;
    for (size_t i = 0; i < sizeof e02_cases / sizeof *e02_cases; i++) known |= !strcmp(want, e02_cases[i]);
    require(known, "usage: diag.mic <case>");
    start("E02", 0);
    require(siblings(4) >= 4, "need four sibling CPUs");
    pin(sib[0]);
    for (int i = 0; i < 4; i++) { bufs[i] = alloc(BUF); memset(bufs[i], 0, BUF); }
    printf("MODE case=%s iters=%lu pairs_per_iter=%.0f reps=%d clock=rdtsc thread0_timed\n", want, ITERS, PAIRS_PER_ITER, REPS);
    /* run list: references first, then this case (skip entries already listed) */
    int list[64], n = 0;
    const char *ref[3][3] = {{"ctl_alu", "AB", "ok"}, {"ctl_vec", "AB", "ok"}, {"ctl_dep", "AB", "ok"}};
    for (int r = 0; r < 3; r++) list[n++] = (int)(find(ref[r][0], ref[r][1], ref[r][2]) - e02_table);
    for (int i = 0; i < NENT; i++) {
        int dup = 0;
        if (strcmp(e02_table[i].c, want)) continue;
        for (int k = 0; k < n; k++) dup |= list[k] == i;
        if (!dup) list[n++] = i;
    }
    for (int c = 0; c < NCONF; c++) {
        for (int k = 0; k < n; k++) {
            const struct e02_entry *e = &e02_table[list[k]];
            double m = 1e30;
            for (int rep = 0; rep < REPS; rep++) {
                double s; uint64_t t = run(e, &configs[c], &s);
                double tpp = t / (ITERS * PAIRS_PER_ITER);
                printf("E02 case=%s order=%s enc=%s config=%s rep=%d ticks=%llu ticks_per_pair=%.4f seconds=%.6f\n",
                       e->c, e->o, e->e, configs[c].name, rep, (unsigned long long)t, tpp, s);
                if (tpp < m) m = tpp;
            }
            best[k][c] = m;
        }
        {
            /* slot fraction f = (p - alu) / (vec - alu): 0 pairs like two ALU ops, 1 costs like two non-pairing vector ops */
            double alu = best[0][c], vec = best[1][c], dep = best[2][c];
            printf("REF config=%s ctl_alu_AB=%.4f ctl_vec_AB=%.4f ctl_dep_AB=%.4f vec_over_alu=%.3f dep_over_alu=%.3f\n",
                   configs[c].name, alu, vec, dep, vec / alu, dep / alu);
            for (int k = 3; k < n; k++) {
                const struct e02_entry *e = &e02_table[list[k]];
                printf("SUMMARY case=%s order=%s enc=%s config=%s ticks_per_pair=%.4f f=%.3f over_alu=%.3f\n",
                       e->c, e->o, e->e, configs[c].name, best[k][c], (best[k][c] - alu) / (vec - alu), best[k][c] / alu);
            }
        }
    }
    result("E02", "PASS");
    return 0;
}
