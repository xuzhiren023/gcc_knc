"""Host workload coverage for remaining caller nominations. Run from the ticket root."""
import argparse
import csv
import os
import re
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

from repeat_inputs import BASE, ROOT, SCRATCH, SHARED, change, header, run, s10
from repeat_static import cmake_flags


def nominations(program, seed):
    with seed.open() as stream:
        rows = csv.DictReader(stream, delimiter="\t")
        groups = {}
        for row in rows:
            if (row["program"], row["form"]) == (program, "c"):
                groups.setdefault(SHARED / row["file"], []).append(int(row["line"]))
    return groups


def counters(work, groups):
    # This object is linked explicitly even when the selected code never runs.
    sites = [n for lines in groups.values() for n in lines]
    if len(sites) != len(set(sites)):
        raise ValueError("line numbers must be distinct within this workload")
    (work / "counts.c").write_text(f"""
#include <stdio.h>
static unsigned long counts[{max(sites)+1}];
void hit_(const int *n) {{ ++counts[*n]; }}
void hit(int n) {{ ++counts[n]; }}
static void __attribute__((destructor)) report(void) {{
    const int sites[] = {{{','.join(map(str, sites))}}};
    for (unsigned i=0; i<sizeof(sites)/sizeof(*sites); ++i)
        fprintf(stderr, "COUNT %d %lu\\n", sites[i], counts[sites[i]]);
}}
""")
    run(["gcc", "-c", "counts.c"], work)


def patched(work, path, lines, program):
    body = path.read_text().splitlines(True)
    for n in sorted(lines, reverse=True):
        if program == "S3":
            assert body[n-1].lstrip().startswith("call ")
            body.insert(n-1, f"    call hit({n})\n")
        elif program == "S6" and n in (2570, 2609, 2638):
            assert "node.index()" in body[n-1]
            body[n-1] = body[n-1].replace("node.index()", f"(hit({n}), node.index())")
        else:
            # Including a statement immediately before these statements is safe:
            # each is inside a compound block, with no unbraced control header.
            body.insert(n-1, f"    hit({n});\n")
    if program != "S3":
        body.insert(0, 'extern "C" void hit(int);\n')
    out = work / path.name
    out.write_text("".join(body))
    return out


def phantom(work, groups):
    build = BASE / "S3"
    src = build / "build/source"
    patched_files = {p.name: patched(work, p, ns, "S3") for p, ns in groups.items()}
    # The archived recipe lists module producers before users. Reuse that order,
    # preprocessing definitions, object sets and libraries for BOTH entry points.
    with (build / "build.log").open(errors="replace") as log:
        for line in log:
            if line.startswith("ar rcs ../bin/"):
                run(shlex.split(line.replace("../bin/", "")), work)
            elif re.match(r"^/\S+/k1om-mpss-linux-gfortran ", line):
                args = [a for a in shlex.split(line)[1:] if a not in (
                    "-march=knc", "-ftree-parallelize-loops=60", "-fopt-info-loop-optimized")]
                if "-o" not in args:
                    continue
                for i, a in enumerate(args):
                    if a.startswith("../src/"):
                        args[i] = patched_files.get(Path(a).name, src / a[3:])
                    elif a.startswith("../bin/"):
                        args[i] = Path(a).name
                if "-c" not in args:
                    args.append("counts.o")
                run(["gfortran", *args], work)
    shutil.copyfile(SHARED / "S16-129/card/S3/sedov.setup", work / "sedov.setup")
    run(["./phantomsetup", "sedov"], work)
    cfg = work / "sedov.in"
    text, count = re.subn(r"(?m)^\s*tmax\s*=.*", "tmax = 0.01", cfg.read_text())
    assert count == 1
    cfg.write_text(text)
    run(["./phantom", "sedov.in"], work)


def compile_objects(work, units, jobs):
    # Separate archive members permit the normal linker to select live objects.
    rules, objects = [], []
    for i, (src, flags) in enumerate(units):
        obj = f"unit{i}.o"
        cc = "gcc" if src.suffix == ".c" else "g++"
        cmd = shlex.join(map(str, [cc, "-O0", "-g0", *flags, "-c", src, "-o", obj]))
        rules.append(f"{obj}: {src}\n\t{cmd}\n")
        objects.append(obj)
    (work / "Makefile").write_text("all: " + " ".join(objects) + "\n" + "".join(rules))
    run(["make", f"-j{jobs}"], work)
    run(["ar", "rcs", "libwork.a", *objects], work)


def mfem(work, groups, jobs):
    build = BASE / "S6"
    src = build / "build/source"
    edited = {p: patched(work, p, ns, "S6") for p, ns in groups.items()}
    # MFEM imports newlib's non-constexpr ::infinity on Cygwin. Use the
    # same numeric_limits constant MFEM uses on the original platform.
    grid = src / "fem/gridfunc.cpp"
    edited[grid] = work / grid.name
    edited[grid].write_text(grid.read_text().replace("constexpr real_t signal = -infinity()",
                                      "constexpr real_t signal = -std::numeric_limits<real_t>::infinity()"))
    units = []
    for line in (build / "build.log").read_text(errors="replace").splitlines():
        m = re.match(r"^/\S+/k1om-mpss-linux-g\+\+ .* -c (\S+\.cpp) -o ", line)
        if m:
            p = src / m[1]
            units.append((edited.get(p, p), ["-I", p.parent]))
    if not set(edited.values()).issubset(p for p, _ in units):
        raise ValueError("missing instrumented unit")
    compile_objects(work, units, jobs)
    mesh_examples(work, src, [])


def mesh_examples(work, src, objects):
    for ex, mesh in [("ex1", "square-disc.mesh"), ("ex2", "beam-tri.mesh")]:
        run(["g++", "-I", src, src / f"examples/{ex}.cpp", *objects, "libwork.a", "counts.o",
             "-o", ex], work)
        print(ex, flush=True)
        run(["./" + ex, "-m", SHARED / f"S16-129/card/S6-{ex}" / mesh, "-no-vis"], work)


def mesh_edges(work):
    src = BASE / "S6/build/source"
    code = (src / "mesh/mesh.cpp").read_text()
    # Only the triangle branch in UniformRefinement2D_base. A shared geometric
    # edge may present its vertices in reverse order at the next element.
    expr = "AverageVertices(vv, 2, oedge+e[ei]);"
    pos = code.index(expr, code.index("void Mesh::UniformRefinement2D_base"))
    header(work / "edges.cpp", code[:pos] + '''
            static struct repeat_site site = {.name="S6:10263"};
            struct sample key;
            uint64_t a=stamp(); key.size=0;
            if (spaceDim!=2) abort();
            for (int idx : vv) add_bytes(&key, GetVertex(idx), 2*sizeof(real_t));
            uint64_t b=stamp();
            ''' + expr + '''
            uint64_t c=stamp();
            observe(&site,&key,GetVertex(oedge+e[ei]),2*sizeof(real_t),b-a,c-b);
''' + code[pos+len(expr):])
    run(["g++", "-O2", "-I", src / "mesh", "-c", "edges.cpp", "-o", "edges.o"], work)
    mesh_examples(work, src, ["edges.o"])


def cpp_workload(work, groups, jobs, program):
    path, lines = next(iter(groups.items()))
    probe = patched(work, path, lines, program)
    units = []
    if program == "C5":
        build = BASE / "C5/build"
        targets = [build / "dlib_build/CMakeFiles/dlib.dir"]
        # All instantiations of the inline decoder must see the same definition.
        overlay = ["-I", path.parent, "-include", probe]
    else:
        build = SHARED / "S16-131/corpus/serial/C6/build"
        targets = [build / f"CMakeFiles/{name}.dir" for name in ("lightgbm", "lightgbm_objs")]
        targets.append(build / "external_libs/nanoarrow/CMakeFiles/nanoarrow_static.dir")
        overlay = []
    for target in targets:
        language = "C" if target.name == "nanoarrow_static.dir" else "CXX"
        flags = [f for f in cmake_flags(target / "flags.make", language) if
                 f.startswith(("-I", "-D", "-std="))]
        for line in (target / "build.make").read_text().splitlines():
            source = re.match(r"^\S+\.o: (C:/\S+\.(?:cpp|cc|c))$", line)
            if source:
                src = Path(source[1].replace("C:/", "/cygdrive/c/"))
                extra = overlay if src.suffix != ".c" else []
                units.append((probe if src == path else src, [*flags, *extra]))
    compile_objects(work, units, jobs)
    if program == "C5":
        run(["g++", "-O2", "-DDLIB_NO_GUI_SUPPORT", "-I", path.parents[2], *overlay,
             ROOT / "tools/devcorpus/dlib_inference.cpp", "libwork.a", "counts.o",
             "-pthread", "-o", "inference"], work)
        labels = subprocess.check_output(["./inference"], cwd=work).splitlines()
        assert len(labels) == 256 and all(int(x) in range(4) for x in labels)
        print("inference completed, 256 labels")
    else:
        run(["g++", "-o", "lightgbm", "libwork.a", "counts.o", "-pthread"], work)
        data = SHARED / "S16-131/card/C6/training.tsv"
        run(["./lightgbm", "task=train", "objective=binary", f"data={data}",
             "output_model=model.txt", "num_iterations=16", "num_threads=1", "seed=131",
             "deterministic=true", "force_col_wise=true", "verbosity=-1"], work)
        run(["./lightgbm", "task=predict", f"data={data}", "input_model=model.txt",
             "output_result=predictions.out", "num_threads=1", "verbosity=-1"], work)
        print("predictions", len((work / "predictions.out").read_text().splitlines()))


def blis(work, groups, jobs):
    # H1 has only a built archive. Use the upstream GEMM driver at one size.
    src = next((SHARED / "S16-126/src/blis").glob("*/*/configure")).parent
    dst = work / "src"
    if not dst.exists():
        shutil.copytree(src, dst, ignore=shutil.ignore_patterns(".git", "vendor", "docs"))
    rel = Path("frame/thread/bli_thrinfo.c")
    body = (src / rel).read_text()
    for n, token in [(124, "bli_thrinfo_free( thrinfo_sub_node )"),
                     (283, "bli_thrinfo_print_sub( bli_thrinfo_sub_node( i, thread ), level+1 )")]:
        line = body.splitlines()[n-1].strip()
        assert line == token + ";"
        arg = "thrinfo_sub_node" if n == 124 else "bli_thrinfo_sub_node( i, thread )"
        body = change(body, line, f'(fprintf(stderr,"EDGE {n} %p\\n",(void*){arg}), {token});')
    (dst / rel).write_text(body)
    run(["bash", "./configure", "--disable-threading", "--disable-shared", "generic"], dst,
        env={**os.environ, "PYTHON": sys.executable})
    run(["make", f"-j{jobs}"], dst)
    test = (src / "test/test_gemm.c").read_text()
    test = change(change(test, "p_begin = 200;", "p_begin = 512;"),
                  "p_end   = 2000;", "p_end   = 512;")
    (work / "gemm.c").write_text(test)
    run(["gcc", "-O2", "-DBLIS", "-I", dst / "include/generic", "gemm.c",
         dst / "lib/generic/libblis.a", "-lm", "-lpthread", "-o", "gemm"], work)
    result = subprocess.run(["./gemm"], cwd=work, check=True, stderr=subprocess.PIPE, text=True)
    for n in next(iter(groups.values())):
        keys = [row.split()[2] for row in result.stderr.splitlines() if row.startswith(f"EDGE {n} ")]
        hits = sum(k in keys[max(0, i-32):i] for i, k in enumerate(keys))
        print(f"H1:{n} calls={len(keys)} previous={sum(a==b for a,b in zip(keys,keys[1:]))} "
              f"pointer_hits={hits}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("program", choices=["S3", "S6", "S6-edges", "S10", "H1", "C5", "C6"])
    parser.add_argument("--seed", type=Path, default=ROOT / "../S16-184/.scratch/sites.tsv")
    parser.add_argument("--jobs", type=int, default=12)
    args = parser.parse_args()
    if args.program == "S6-edges":
        mesh_edges(SCRATCH / "S6")
        sys.exit(0)
    work = SCRATCH / args.program
    work.mkdir(parents=True, exist_ok=True)
    groups = nominations(args.program, args.seed)
    if args.program == "S10":
        s10(work, coarse_keys=True, seed=args.seed)
        sys.exit(0)
    counters(work, groups)
    if args.program == "S3":
        phantom(work, groups)
    elif args.program == "S6":
        mfem(work, groups, args.jobs)
    elif args.program == "H1":
        blis(work, groups, args.jobs)
    else:
        cpp_workload(work, groups, args.jobs, args.program)
