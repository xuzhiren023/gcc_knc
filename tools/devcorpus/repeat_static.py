"""Match S16-184 caller nominations to final GCC-KNC blocks and inline reports."""
import csv
import re
import shlex
import subprocess
import sys
from collections import defaultdict
from pathlib import Path

from repeat_inputs import BASE, ROOT, SCRATCH, SHARED


def cmake_flags(path, language="CXX"):
    flags = []
    for row in path.read_text().splitlines():
        if row.startswith(tuple(f"{language}_{key} =" for key in ("DEFINES", "INCLUDES", "FLAGS"))):
            flags.extend(shlex.split(row.split("=", 1)[1].replace("C:/", "/cygdrive/c/")))
    return [f for f in flags if not f.startswith("-fopt-info")]


def compile_args(program, src, tmp):
    build = BASE / program / "build"
    flags = []
    compiler = "gcc"
    if src.suffix == ".f90":
        compiler = "gfortran"
        modules = build / "source" / ("build" if program == "S3" else "bin")
        flags = ["-ffree-line-length-none", "-J", tmp, "-I", modules]
        if program == "S3":
            flags += ["-fdefault-real-8", "-fdefault-double-8", "-frecord-marker=4"]
        else:
            flags += "-fno-tree-vectorize -cpp -DNVECTOR=32 -DNDIM=2 -DNPRE=8 -DNENER=0 -DNVAR=4 -DNHYDRO=4 -DSOLVERhydro -DWITHOUTMPI".split()
    elif program == "N6":
        # Replay only include paths and definitions, with the TU's own directory.
        log = (build.parent / "build.log").open(errors="replace")
        with log:
            cmd = next(row for row in log if "linux-gcc -c " in row and
                       row.rstrip().endswith(" " + src.name))
        for flag in shlex.split(cmd):
            if flag.startswith("-I"):
                flags += ["-I", src.parent / flag[2:]]
            elif flag.startswith("-D"):
                flags.append(flag)
    elif program == "N12":
        flags = ["-I", build / "src", "-I", build, "-DHAVE_CONFIG_H", "-fopenmp"]
    elif program == "N13":
        flags = ["-DMINIMP3_NO_SIMD"]
    elif program == "H1":
        flags = ["-I", build / "source/include/generic"]
    elif program == "H8":
        flags = ["-DHAVE_CONFIG_H", "-I", build]
        for d in ("include", "silk", "silk/float", "silk/fixed", "celt", "dnn"):
            flags += ["-I", src.parents[1] / d]
    elif program in ("S6", "C3", "C5", "C6"):
        compiler = "g++"
        newer = SHARED / "S16-131/corpus/parallel" / program / "build"
        if program == "C3":
            sub = ("CMakeFiles/pbrt.dir" if src.name == "lodepng.cpp" else
                   "src/ext/openexr/OpenEXR/IlmImf/CMakeFiles/IlmImf.dir")
            flags = cmake_flags(newer / "obj" / sub / "flags.make")
        elif program == "C5":
            flags = ["-std=c++17", "-DDLIB_NO_GUI_SUPPORT", "-I", src.parents[2]]
            src = ROOT / "tools/devcorpus/dlib_inference.cpp"
        elif program == "C6":
            flags = cmake_flags(newer / "CMakeFiles/lightgbm_objs.dir/flags.make")
    elif program == "B2":
        flags = "-DBLAKE3_NO_AVX2 -DBLAKE3_NO_AVX512 -DBLAKE3_NO_SSE2 -DBLAKE3_NO_SSE41 -DBLAKE3_USE_NEON=0".split()
    elif program == "B4":
        flags = ["-DHAVE_CONFIG_H", "-I", build / "src"]
    elif program == "B6":
        flags = ["-D_GNU_SOURCE", '-DCONFIG_VERSION="2026-06-04"', "-fwrapv"]
    compiler = SHARED / f"gcc-knc-16.2.0-5/bin/k1om-mpss-linux-{compiler}"
    return [compiler, "-O2", "-march=knc", "-ftree-parallelize-loops=60",
            *(["-std=gnu17"] if compiler.name.endswith("-gcc") else []), *flags, src]


def inspect(program, src, rows, tmp):
    ids = {int(r["line"]) for r in rows}
    loc = re.compile(re.escape(src.name) + r":(\d+):\d+")
    depth_re = re.compile(r"basic block \d+, loop depth (\d+)")
    ir, inline = tmp / "optimized", tmp / "inlines"
    for path in (ir, inline):
        path.unlink(missing_ok=True)
    cmd = compile_args(program, src, tmp)
    proc = subprocess.run([*cmd, "-S", "-o", tmp / "unit.s",
                           f"-fdump-tree-optimized-blocks-lineno={ir}",
                           f"-fopt-info-inline-optimized={inline}"], cwd=tmp,
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    evidence = defaultdict(set)
    if proc.returncode:
        error = next((l for l in proc.stdout.splitlines() if "error:" in l.lower()), proc.stdout[:160])
        print(f"{src.name} compile failed: {error}", file=sys.stderr)
        return {i: {"compile failed"} for i in ids}
    depth = None
    with ir.open(errors="replace") as data:
        for line in data:
            block = depth_re.search(line)
            if block:
                depth = block[1]
            at = loc.search(line)
            if at and int(at[1]) in ids and line.lstrip().startswith("["):
                stmt = line[at.end():].lstrip("] ").strip()
                evidence[int(at[1])].add(f"depth {depth}: {stmt[:105]}")
    with inline.open(errors="replace") as data:
        for line in data:
            at = loc.search(line.split(" optimized:", 1)[0])
            if at and int(at[1]) in ids:
                evidence[int(at[1])].add(line.split("optimized:")[-1].strip()[:160])
    return evidence


def main(seed, measured=False):
    groups = defaultdict(list)
    with Path(seed).open() as data:
        for row in csv.DictReader(data, delimiter="\t"):
            if row["form"] in ("a", "c"):
                groups[(row["program"], SHARED / row["file"])].append(row)
    filename = "knc-sites.tsv"
    if measured:
        groups.clear()
        filename = "knc-measured.tsv"
        for program, file, line, callee in [
                ("N6", "editor/pamscale.c", 1100, "basicFunction"),
                ("S10", "hydro/interpol_hydro.f90", 363, "compute_limiter_central"),
                ("B2", "c/blake3.c", 335, "compress_parents_parallel")]:
            path = BASE / program / "build/source" / file
            groups[program, path].append(dict(form="c", line=line, file=path.relative_to(SHARED),
                                              evidence=callee))
    tmp = SCRATCH / "static"
    tmp.mkdir(parents=True, exist_ok=True)
    missing = 0
    with (SCRATCH / filename).open("w", newline="") as out:
        writer = csv.writer(out, delimiter="\t")
        writer.writerow(("program", "form", "file", "line", "seed", "compiler evidence"))
        for (program, src), rows in groups.items():
            if not any(r["form"] == "c" for r in rows):
                continue
            found = inspect(program, src, rows, tmp)
            for row in rows:
                facts = found.get(int(row["line"]), set())
                missing += "compile failed" in facts
                writer.writerow((program, row["form"], row["file"], row["line"],
                                 row["evidence"], " | ".join(sorted(facts)) or "unresolved"))
    print(f"rows without a compiled TU: {missing}")
    return int(bool(missing))


if __name__ == "__main__":
    sys.exit(main(sys.argv[1], "--measured" in sys.argv[2:]))
