"""Build serial host probes from development sources. All generated files stay in .scratch."""
import argparse
import csv
import re
import subprocess
import wave
from pathlib import Path


ROOT = Path.cwd()
SHARED = (ROOT / "../_shared").resolve()
BASE = SHARED / "S16-126/corpus/parallel"
SCRATCH = ROOT / ".scratch"
HEADER = ROOT / "tools/devcorpus/repeat_probe.h"


def run(args, cwd, **kwargs):
    subprocess.run(args, cwd=cwd, check=True, **kwargs)


def change(source, old, new):
    if source.count(old) != 1:
        raise ValueError(f"ambiguous or missing anchor {old!r}")
    return source.replace(old, new)


def host_build(work, sources, *flags):
    run(["gcc", "-O2", "-std=gnu17", *flags, *sources, "-lm", "-o", "probe"], work)


def header(path, source):
    path.write_text(f'#include "{HEADER}"\n' + source)


def n10(work):
    src = SHARED / "S16-129/corpus/serial/N10/build/source"
    # Instrument each complete ordered dot, including the bias, before activation.
    lines = (src / "genann.c").read_text().splitlines(True)
    for start, end, bound in [(265, 269, "hidden"), (239, 243, "inputs")]:
        assert "double sum" in lines[start - 1] and "activation" in lines[end - 1]
        lines.insert(end - 1, '''
            __asm__ volatile ("" : "+m"(sum));
            uint64_t t2 = stamp();
            observe(&site, &p, &sum, sizeof(sum), t1-t0, t2-t1);
''')
        lines.insert(start - 1, f'''
            static struct repeat_site site = {{.name="N10:{start}"}};
            struct sample p;
            uint64_t t0 = stamp();
            p.size = 0;
            add_bytes(&p, &ann->{bound}, sizeof(int));
            add_bytes(&p, w, (1 + ann->{bound}) * sizeof(*w));
            add_bytes(&p, i, ann->{bound} * sizeof(*i));
            uint64_t t1 = stamp();
''')
    header(work / "genann.c", "".join(lines))
    host_build(work, ["genann.c", src / "example4.c"], "-I", src)
    (work / "example").mkdir(exist_ok=True)
    (work / "example/iris.data").write_bytes((SHARED / "S16-129/card/N10/iris.data").read_bytes())
    run(["./probe"], work)


def g2(work):
    src = BASE / "G2/build/source"
    name = "corpus_Integrator.c"
    code = (src / name).read_text()
    # Preserve the original call and its loop-body scope (the loop has no braces).
    for coeff, dst, line in [("M", "Ynew", 627), ("E", "Yerr", 632)]:
        expr = f"WAXPY(74,ros_{coeff}[j-1],&K[74*(j-1)],1,{dst},1);"
        code = change(code, expr, f'''{{
        static struct repeat_site site = {{.name="G2:{line}"}};
        struct sample p;
        uint64_t t0 = stamp();
        p.size = 0;
        double alpha = ros_{coeff}[j-1];
        add_bytes(&p, &alpha, sizeof(alpha));
        if (alpha != 0) {{
            add_bytes(&p, &K[74*(j-1)], 74*sizeof(double));
            add_bytes(&p, {dst}, 74*sizeof(double));
        }}
        uint64_t t1 = stamp();
        {expr}
        uint64_t t2 = stamp();
        observe(&site, &p, {dst}, alpha == 0 ? 0 : 74*sizeof(double), t1-t0, t2-t1);
        }}''')
    header(work / name, code)
    sources = [p for p in sorted(src.glob("corpus_*.c"))
               if "_mex_" not in p.name and p.name != name]
    host_build(work, [name, *sources], "-I", src)
    with (work / "console").open("w") as out:
        run(["./probe"], work, stdout=out)


def n6_source():
    # Replay actual list construction on the two staged axes; pixel values are
    # never read by this region. Extract source only into the private build.
    src = BASE / "N6/build/source/editor/pamscale.c"
    lines = src.read_text().splitlines(True)
    def span(first, last):
        return "".join(lines[first-1:last])
    code = '''
#include <assert.h>
#include <math.h>
#define MIN(a,b) ((a)<(b)?(a):(b))
#define MAX(a,b) ((a)>(b)?(a):(b))
#define MALLOCARRAY(p,n) ((p)=malloc((n)*sizeof(*(p))))
#define pm_error(...) abort()
'''
    code += "".join(span(a, b) for a, b in
                    [(53, 53), (203, 213), (337, 345), (384, 384),
                     (850, 912), (948, 972), (993, 1124), (1182, 1243)])
    with (SHARED / "S16-129/card/N6/blur.pgm").open("rb") as pgm:
        assert pgm.readline().strip() == b"P5" and pgm.readline().split() == [b"4096"] * 2
    return code


TAP = "weight = filter.basicFunction(filter.horizontalScaler * dist);"


def n6(work):
    code = change(n6_source(), TAP, '''
        static struct repeat_site site = {.name="N6:1100"};
        struct sample p;
        double x = filter.horizontalScaler * dist;
        uint64_t t0 = stamp();
        p.size = 0;
        add_bytes(&p, &x, sizeof(x));
        uint64_t t1 = stamp();
        weight = filter.basicFunction(x);
        __asm__ volatile ("" : "+m"(weight));
        uint64_t t2 = stamp();
        observe(&site, &p, &weight, sizeof(weight), t1-t0, t2-t1);''')
    code += '''
int main(void) {
    struct filterFunction f = makeFilterFunction(0.25, filter_lanczos, 3, NULL);
    for (int axis=0; axis<2; ++axis)
        for (unsigned pos=0; pos<1024; ++pos) {
            WLIST list;
            createWeightList(pos, 4096, 0.25, f, &list);
            free(list.Weight);
        }
}
'''
    header(work / "probe.c", code)
    host_build(work, ["probe.c"])
    run(["./probe"], work)


def price_n6(work):
    code = n6_source()
    start = code.index("static void\ncreateWeightList(")
    stop = code.index("static struct filterFunction\nmakeFilterFunction", start)
    cached = code[start:stop].replace("createWeightList(", "cachedList(")
    code += '''
static struct slot { uint64_t key; double weight; int valid; } cache[64];
static double lookup(basicFunction_t fun, double x) {
    uint64_t bits;
    memcpy(&bits, &x, sizeof(bits));
    uint64_t h = bits ^ (bits >> 33);
    struct slot *s = &cache[(h * UINT64_C(0xff51afd7ed558ccd)) >> 58];
    if (s->valid && s->key == bits) return s->weight;
    s->valid = 1; s->key = bits;
    return s->weight = fun(x);
}
''' + change(cached, TAP, "weight = lookup(filter.basicFunction, filter.horizontalScaler * dist);")
    code += '''
static double trial(int arm, int verify) {
    struct filterFunction f = makeFilterFunction(0.25, filter_lanczos, 3, NULL);
    struct timespec begin, end;
    clock_gettime(CLOCK_MONOTONIC, &begin);
    memset(cache, 0, sizeof(cache));
    for (int axis=0; axis<2; ++axis) for (unsigned pos=0; pos<1024; ++pos) {
        WLIST list, ref;
        if (arm) cachedList(pos,4096,0.25,f,&list);
        else createWeightList(pos,4096,0.25,f,&list);
        if (verify) {
            createWeightList(pos,4096,0.25,f,&ref);
            if (ref.nWeight != list.nWeight) abort();
            for (unsigned j=0;j<ref.nWeight;++j)
                if (ref.Weight[j].position!=list.Weight[j].position ||
                    memcmp(&ref.Weight[j].weight,&list.Weight[j].weight,sizeof(double))) abort();
            free(ref.Weight);
        }
        __asm__ volatile ("" : : "r"(list.Weight) : "memory");
        free(list.Weight);
    }
    clock_gettime(CLOCK_MONOTONIC, &end);
    return ns_between(begin,end)*1e-9;
}
int main(void) {
    trial(1,1);
    for (int pair=0; pair<4; ++pair)
        for (int order=0; order<2; ++order) {
            int arm=(order+pair)%2;
            printf("N6 pair=%d cached=%d seconds=%.8f\\n",pair,arm,trial(arm,0));
        }
}
'''
    header(work / "price.c", code)
    host_build(work, ["price.c"])
    run(["./probe"], work)


def h8(work):
    src, = (SHARED / "S16-126/src/opus").glob("*/*/silk/encode_pulses.c")
    code = src.read_text()
    # The original helper can fail after an arbitrary output prefix. Keep the
    # first failing input pair in the key and exclude its unwritten output slot.
    begin = code.index("static OPUS_INLINE opus_int combine_and_check")
    end = code.index("void silk_encode_pulses", begin)
    helper = code[begin:end]
    helper = change(helper, "opus_int k, sum;", "opus_int k, sum; *written = len;")
    helper = change(helper, "return 1;", "*written = k; return 1;")
    helper = change(helper, "opus_int         len", "int *written, opus_int len")
    wrapper = '''
static opus_int record(struct repeat_site *site, opus_int *out, const opus_int *in,
                       opus_int limit, opus_int len) {
    struct sample p;
    uint64_t t0 = stamp();
    p.size = 0;
    add_bytes(&p, &limit, sizeof(limit));
    add_bytes(&p, in, 2*len*sizeof(*in));
    uint64_t t1 = stamp();
    int written;
    opus_int ret = combine_and_check(out, in, limit, &written, len);
    __asm__ volatile ("" : "+r"(ret) : : "memory");
    uint64_t t2 = stamp();
    p.size = sizeof(limit) + 2*(written + (ret != 0))*sizeof(*in);
    opus_int result[9];
    result[0] = ret;
    memcpy(result+1, out, written*sizeof(*out));
    observe(site, &p, result, (written+1)*sizeof(*out), t1-t0, t2-t1);
    return ret;
}
'''
    body = code[end:]
    for i, line in enumerate([113, 115, 117, 119]):
        body = re.sub(r"combine_and_check\(", f"record(&stages[{i}],", body, count=1)
    assert "combine_and_check(" not in body
    stages = ", ".join(f'{{.name="H8:{n}"}}' for n in [113, 115, 117, 119])
    (work / "silk").mkdir(exist_ok=True)
    header(work / "silk/encode_pulses.c", code[:begin] + helper + wrapper +
           "static struct repeat_site stages[] = {" + stages + "};\n" + body)
    if not (work / "libtool").exists():
        run(["bash", src.parents[1] / "configure", "--disable-asm", "--disable-rtcd",
             "--disable-intrinsics", "--disable-doc", "--disable-shared",
             "--disable-dependency-tracking", "CFLAGS=-O2"], work)
    run(["make", "-j12", "opus_demo.exe"], work)
    with wave.open(str(SHARED / "S16-129/card/N12/tone.wav"), "rb") as wav:
        assert (wav.getframerate(), wav.getnchannels(), wav.getsampwidth()) == (48000, 1, 2)
        (work / "tone.pcm").write_bytes(wav.readframes(wav.getnframes()))
    run(["./opus_demo", "-e", "voip", "48000", "1", "12000", "-bandwidth", "WB",
         "tone.pcm", "tone.opus"], work)


def s10(work, coarse_keys=False, seed=ROOT / "../S16-184/.scratch/sites.tsv"):
    src = BASE / "S10/build/source"
    by_file = {}
    with seed.open() as data:
        for row in csv.DictReader(data, delimiter="\t"):
            if (row["program"], row["form"]) == ("S10", "c"):
                by_file.setdefault(SHARED / row["file"], []).append(int(row["line"]))
    numbers = sorted(n for group in by_file.values() for n in group)
    for path, locs in by_file.items():
        lines = path.read_text().splitlines(True)
        for n in sorted(locs, reverse=True):
            assert lines[n-1].lstrip().startswith("call ")
            if coarse_keys and path.name == "refine_utils.f90":
                assert "make_grid_coarse(ind,ibound,boundary_region)" in lines[n-1]
                lines.insert(n-1, f"      write(0,*) 'COARSE', {n}, ind, ibound, headf\n")
            lines.insert(n-1, f"      call record_count({numbers.index(n)+1})\n")
        code = "".join(lines)
        if path.name == "interpol_hydro.f90":
            code = change(code, "if(interpol_type==2)call compute_limiter_central(a,w,nn)",
                          """if(interpol_type==2)then
           call limiter_start(a,nn)
           call compute_limiter_central(a,w,nn)
           call limiter_end(w,nn)
        endif""")
        (work / path.name).write_text(code)
    header(work / "count.c", '''
static const int lines[] = {''' + ",".join(map(str, numbers)) + '''};
static unsigned long counts[sizeof(lines)/sizeof(lines[0])];
static void __attribute__((destructor)) count_report(void) {
    for (unsigned i=0; i<sizeof(lines)/sizeof(lines[0]); ++i)
        fprintf(stderr,"COUNT S10:%d %lu\\n", lines[i], counts[i]);
}
void record_count_(const int *id) { ++counts[*id-1]; }
static struct repeat_site site = {.name="S10:363"};
static struct sample sample;
static uint64_t t0, t1;
void limiter_start_(const double *a, const int *nn) {
    if (*nn<0 || *nn>32) abort();
    t0=stamp();
    sample.size=0;
    add_bytes(&sample,nn,sizeof(*nn));
    for (int j=0;j<5;++j) add_bytes(&sample,a+32*j,*nn*sizeof(double));
    t1=stamp();
}
void limiter_end_(const double *w, const int *nn) {
    uint64_t t2=stamp();
    double result[64];
    for (int j=0;j<2;++j) memcpy(result+*nn*j,w+32*j,*nn*sizeof(double));
    observe(&site,&sample,result,2*(*nn)*sizeof(double),t1-t0,t2-t1);
}
''')
    run(["gcc", "-O2", "-c", "count.c"], work)
    makefile = (src / "bin/Makefile").read_text().replace("../", str(src) + "/")
    # Upstream orders modules by listing; its makefile lacks .mod dependency edges.
    (work / "Makefile").write_text(".NOTPARALLEL:\n" + makefile)
    run(["make", "-j12", "ramses", "MPI=0", "NDIM=2", "FFLAGS_OPT=-O2 -fno-tree-vectorize",
         "LDFLAGS=", "LIBS=count.o", "GITBRANCH=archive", "GITREPO=archive",
         "GITHASH=archive", "GITREMOTE=archive"], work)
    sedov(work)


def sedov(work):
    (work / "sedov2d.nml").write_bytes((SHARED / "S16-129/card/S10/sedov2d.nml").read_bytes())
    with (work / "console").open("w") as out:
        run(["./ramses2d", "sedov2d.nml"], work, stdout=out)
    if "Run completed" not in (work / "console").read_text():
        raise RuntimeError("RAMSES exited before completing the Sedov run")


def b2(work):
    src = BASE / "B2/build/source/c"
    code = (src / "blake3.c").read_text()
    at = code.index("  return compress_parents_parallel(cv_array, num_chaining_values")
    end = code.index(";", at)
    call = code[at:end].strip().removeprefix("return ")
    header(work / "blake3.c", code[:at] + '''
    static struct repeat_site site = {.name="B2:335"};
    struct sample p;
    uint64_t t0=stamp();
    p.size=0;
    add_bytes(&p,&num_chaining_values,sizeof(num_chaining_values));
    add_bytes(&p,&flags,sizeof(flags));
    add_bytes(&p,key,8*sizeof(*key));
    add_bytes(&p,cv_array,num_chaining_values*BLAKE3_OUT_LEN);
    uint64_t t1=stamp();
    size_t n=''' + call + ''';
    uint64_t t2=stamp();
    unsigned char result[sizeof(n)+MAX_SIMD_DEGREE_OR_2*BLAKE3_OUT_LEN];
    memcpy(result,&n,sizeof(n)); memcpy(result+sizeof(n),out,n*BLAKE3_OUT_LEN);
    observe(&site,&p,result,sizeof(n)+n*BLAKE3_OUT_LEN,t1-t0,t2-t1);
    return n''' + code[end:])
    host_build(work, ["blake3.c", src / "blake3_dispatch.c", src / "blake3_portable.c",
                      ROOT / "tools/devcorpus/branch.c"], "-I", src, "-DBLAKE3_WORKLOAD",
               "-DBLAKE3_NO_SSE2", "-DBLAKE3_NO_SSE41", "-DBLAKE3_NO_AVX2", "-DBLAKE3_NO_AVX512")
    with (SHARED / "S16-131/card/B2/records.tsv").open("rb") as data:
        run(["./probe"], work, stdin=data, stdout=subprocess.DEVNULL)


def c8(work):
    inc = SHARED / "S16-126/src/nlohmann-json/json/json/include"
    rel = Path("nlohmann/detail/output/serializer.hpp")
    dest = work / rel
    dest.parent.mkdir(parents=True, exist_ok=True)
    body = '''
            static struct repeat_site site = {.name="C8:405"};
            struct sample p;
            uint64_t t0=stamp();
            p.size=0;
            add_bytes(&p,&byte,1); add_bytes(&p,&state,1);
            if (state!=UTF8_ACCEPT) add_bytes(&p,&codepoint,sizeof(codepoint));
            uint64_t t1=stamp();
            auto next=decode(state,codepoint,byte);
            __asm__ volatile ("" : "+m"(state), "+m"(codepoint));
            uint64_t t2=stamp();
            unsigned char result[5]={state};
            memcpy(result+1,&codepoint,4);
            observe(&site,&p,result,5,t1-t0,t2-t1);
            switch (next)'''
    header(dest, change((inc / rel).read_text(), "switch (decode(state, codepoint, byte))", body))
    run(["g++", "-O2", "-std=gnu++17", "-I.", "-I", inc, ROOT / "tools/devcorpus/json.cpp",
         "-o", "probe"], work)
    with (SHARED / "S16-131/card/C8/records.json").open("rb") as data:
        run(["./probe"], work, stdin=data, stdout=subprocess.DEVNULL)


if __name__ == "__main__":
    profiles = {"N6": n6, "N6-price": price_n6, "N10": n10, "S10": s10,
                "H8": h8, "C8": c8, "G2": g2, "B2": b2}
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("profile", choices=profiles)
    args = parser.parse_args()
    work = SCRATCH / ("opus" if args.profile == "H8" else args.profile)
    work.mkdir(parents=True, exist_ok=True)
    profiles[args.profile](work)
