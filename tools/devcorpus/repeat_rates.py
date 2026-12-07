"""Trace the generated five-day solver and price rate-table reuse on the host."""
import re

from repeat_inputs import BASE, SCRATCH, header, host_build, run


def main():
    work = SCRATCH / "rates"
    work.mkdir(parents=True, exist_ok=True)
    src = BASE / "G2/build/source"
    path = src / "corpus_Integrator.c"
    code = path.read_text()
    for line in [1332, 1310]:
        lines = code.splitlines(True)
        assert lines[line-1].strip() == "Update_RCONST();"
        lines[line-1] = f"   trace_rates({line});\n"
        code = "".join(lines)
    (work / path.name).write_text("void trace_rates(int);\n" + code)
    rates = (src / "corpus_Rates.c").read_text()
    # Verify that the generated partial routine writes exactly the SUN slots
    # with the original expressions. Compare outputs on the actual trace too.
    full, partial = rates.split("void Update_PHOTO(")
    assignments = r"RCONST\[(\d+)\]\s*=\s*([^;]+);"
    solar = {i: e for i, e in re.findall(assignments, full) if "SUN" in e}
    assert solar == dict(re.findall(assignments, partial))
    print("sun-dependent slots", len(solar), flush=True)
    header(work / "trace.c", r'''
#include <fenv.h>
#include <errno.h>
#include "corpus_Parameters.h"
#include "corpus_Global.h"
void Update_RCONST(void);
void Update_PHOTO(void);
struct key { double temp, factor, sun; };
static struct key *trace;
static size_t n, capacity;
static double first[NREACT], last[NREACT];
static struct repeat_site edges[2] = {{.name="G2:1310"},{.name="G2:1332"}};
enum policy { full, whole, partial };

static double replay(enum policy policy, int check) {
    struct key old = {0};
    unsigned long slow_changes=0, full_hits=0, effect_diff=0;
    int saved_errno = errno;
    fenv_t env;
    feholdexcept(&env);
    memcpy(RCONST,first,sizeof(first));
    struct timespec a,b;
    clock_gettime(CLOCK_MONOTONIC,&a);
    for (size_t i=0; i<n; ++i) {
        struct key k=trace[i];
        TEMP=k.temp; CFACTOR=k.factor; SUN=k.sun;
        int slow=i==0 || memcmp(&old.temp,&k.temp,sizeof(double)) ||
                         memcmp(&old.factor,&k.factor,sizeof(double));
        int same=!slow && !memcmp(&old.sun,&k.sun,sizeof(double));
        if (check) { feclearexcept(FE_ALL_EXCEPT); errno=0; }
        if (policy==full || slow || (policy==whole && !same)) Update_RCONST();
        else if (!same) Update_PHOTO();
        if (check) {
            int flags=fetestexcept(FE_ALL_EXCEPT), err=errno;
            double candidate[NREACT];
            memcpy(candidate,RCONST,sizeof(candidate));
            feclearexcept(FE_ALL_EXCEPT); errno=0;
            Update_RCONST();
            effect_diff += flags!=fetestexcept(FE_ALL_EXCEPT) || err!=errno;
            if (memcmp(candidate,RCONST,sizeof(candidate))) abort();
        }
        slow_changes+=slow; full_hits+=same;
        old=k;
    }
    clock_gettime(CLOCK_MONOTONIC,&b);
    if (memcmp(last,RCONST,sizeof(last))) abort();
    if (check) printf("policy %d calls %zu slow refreshes %lu last-key hits %lu "
                      "flags-or-errno differences %lu\n",policy,n,slow_changes,full_hits,effect_diff);
    fesetenv(&env); errno=saved_errno;
    return ns_between(a,b)*1e-9;
}
static void finish(void) {
    for (int policy=whole; policy<=partial; ++policy) replay(policy,1);
    for (int pair=0; pair<4; ++pair) {
        double secs[3];
        for (int j=0; j<3; ++j) {
            int p=pair%2 ? 2-j : j;
            secs[p]=replay(p,0);
        }
        printf("RATE_PAIR %d full %.9f whole %.9f partial %.9f\n",
               pair,secs[0],secs[1],secs[2]);
    }
    free(trace);
}
void trace_rates(int line) {
    if (!n) { memcpy(first,RCONST,sizeof(first)); atexit(finish); }
    else if (memcmp(last,RCONST,sizeof(last))) abort();
    if (n==capacity) {
        capacity=capacity ? 2*capacity : 1024;
        trace=realloc(trace,capacity*sizeof(*trace));
        if (!trace) abort();
    }
    trace[n++]=(struct key){TEMP,CFACTOR,SUN};
    struct sample p;
    uint64_t a=stamp(); p.size=0;
    add_bytes(&p,&TEMP,sizeof(TEMP)); add_bytes(&p,&CFACTOR,sizeof(CFACTOR));
    add_bytes(&p,&SUN,sizeof(SUN));
    uint64_t b=stamp();
    Update_RCONST();
    uint64_t c=stamp();
    memcpy(last,RCONST,sizeof(last));
    observe(&edges[line==1332],&p,last,sizeof(last),b-a,c-b);
}
''')
    sources = [file for file in sorted(src.glob("corpus_*.c"))
               if file != path and "_mex_" not in file.name]
    host_build(work, [path.name, "trace.c", *sources], "-I", src)
    run(["./probe"], work)


if __name__ == "__main__":
    main()
