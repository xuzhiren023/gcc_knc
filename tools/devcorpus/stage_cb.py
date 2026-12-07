#!/usr/bin/env python3
"""Stage the C and B serial/par60 workloads with card_run file lists."""
import json
import subprocess

from stage_ns import HERE, copy, main


BINARIES = {
    "C1": "bin/curve_fitting",
    "C2": "spectra",
    "C3": "obj/pbrt",
    "C4": "obj/examples/bgl-book/ch3_toposort",
    "C5": None,
    "C6": "lightgbm",
    "C7": "Examples/EquityOption/EquityOption",
    "C8": "json",
    "B1": "source/programs/lz4",
    "B2": None,
    "B3": None,
    "B4": "pcre2grep",
    "B5": None,
    "B6": "source/qjs",
    "B7": None,
    "B8": "src/sort",
    "B9": "tcpdump/tcpdump",
    "B10": None,
}
REBUILT = {"C1", "C2", "C3", "C4", "C6", "C7", "B3", "B6"}
TABLE_JOBS = {"B1", "B2", "B3", "B4", "B7", "B8"}


def source(prior, project):
    root, = (prior / "src" / project).iterdir()
    entries = list(root.iterdir())
    return entries[0] if len(entries) == 1 and entries[0].is_dir() else root


def inputs(prior, job, dest):
    if job in TABLE_JOBS:
        rows = 4 if job == "B3" else 16384
        (dest / "records.tsv").write_text("".join(
            f"group-{i % 43:02d}\t{i * 91 % 501}\t{'pass' if i % 7 else 'fail'}\n"
            for i in range(rows)), newline="\n")
    if job in {"C8", "B5", "B6"}:
        records = [{"name": f"group-{i % 43:02d}", "value": i * 91 % 501,
                    "tags": ["café", "line\nbreak", str(i % 11)]} for i in range(4096)]
        (dest / "records.json").write_text(json.dumps(records) + "\n", newline="\n")
    if job == "B6":
        (dest / "workload.js").write_text(
            "import * as std from 'std';\n"
            "const totals = new Map();\n"
            "for (const {name, value} of JSON.parse(std.loadFile(scriptArgs[1]))) {\n"
            "    if (value % 3 === 0) totals.set(name, (totals.get(name) ?? 0) + value);\n"
            "}\n"
            "print(JSON.stringify([...totals].sort()));\n", newline="\n")
    if job == "C3":
        (dest / "scene.pbrt").write_text(
            'LookAt 0 0 -5  0 0 0  0 1 0\nCamera "perspective" "float fov" [45]\n'
            'Film "image" "integer xresolution" [128] "integer yresolution" [96]\n'
            'Sampler "halton" "integer pixelsamples" [8]\n'
            'Integrator "path" "integer maxdepth" [3]\nWorldBegin\n'
            'LightSource "point" "point from" [2 3 -3] "rgb I" [35 30 25]\n'
            'Material "matte" "rgb Kd" [0.5 0.3 0.2]\nShape "sphere"\nWorldEnd\n', newline="\n")
    if job == "C6":
        (dest / "training.tsv").write_text("".join(
            f"{int(i % 47 > i % 31)}\t{i % 47}\t{i % 31}\t{i * 37 % 113}\n"
            for i in range(8192)), newline="\n")
    if job == "C4":
        example = source(prior, "nwgraph") / "examples/bgl-book"
        name = "makefile-dependencies.mmio"
        _, dimensions, *edges = (example / name).read_text().splitlines()
        coordinates = "".join(f"{int(row) + 1} {int(col) + 1}\n"
                              for row, col in (line.split() for line in edges))
        (dest / name).write_text(f"%%MatrixMarket matrix coordinate pattern general\n"
                                 f"{dimensions}\n{coordinates}", newline="\n")
        copy(example / "makefile-target-names.dat", dest)
    if job == "B9":
        copy(source(prior, "tcpdump") / "tests/bfd-multihop.pcap", dest, "capture.pcap")
    if job == "B10":
        (dest / "requests.http").write_bytes("".join(
            f"{('GET', 'HEAD')[i % 2]} /item/{i % 113} HTTP/1.1\r\n"
            f"Host: example.invalid\r\nX-Position: {i}\r\n\r\n"
            for i in range(512)).encode("ascii"))


def build_driver(args, job, build, output, arm, compile_arm=None):
    prior = args.prior
    if job == "C5":
        options = ["-std=c++17", "-DDLIB_NO_GUI_SUPPORT", "-I", source(prior, "dlib"),
                   HERE / "dlib_inference.cpp", build / "dlib_build/libdlib.a", "-pthread"]
    elif job == "B2":
        options = ["-DBLAKE3_WORKLOAD", "-I", build / "source/c",
                   HERE / "branch.c", build / "obj/libblake3.a"]
    elif job == "B3":
        options = ["-DSODIUM_WORKLOAD", "-I", build / "source/src/libsodium/include",
                   "-I", build / "source/src/libsodium/include/sodium",
                   "-I", build / "src/libsodium/include",
                   HERE / "branch.c", build / "src/libsodium/.libs/libsodium.a", "-pthread"]
    elif job == "B5":
        options = ["-std=c++17", "-DSIMDJSON_WORKLOAD", "-DSIMDJSON_EXPERIMENTAL_HAS_SSE2=0",
                   "-DSIMDJSON_IMPLEMENTATION_ICELAKE=0", "-DSIMDJSON_IMPLEMENTATION_HASWELL=0",
                   "-DSIMDJSON_IMPLEMENTATION_WESTMERE=0", "-I", build,
                   HERE / "branch.cpp", build / "simdjson.o"]
    elif job == "B7":
        options = ["-std=c++17", "-I", source(prior, "leveldb") / "include",
                   HERE / "branch.cpp", build / "libleveldb.a", "-pthread"]
    else:  # B10
        options = ["-I", source(prior, "picohttpparser"),
                   HERE / "branch.c", build / "picohttpparser.o"]
    compiler = "g++" if job in {"C5", "B5", "B7"} else "gcc"
    if compile_arm:
        if job == "C5":
            options.insert(0, "-DDLIB_WORKLOAD_IMAGES=16384")
        elif job == "B2":
            options.insert(0, "-DBLAKE3_BLOCK_COPIES=24")
        compile_arm(compiler, arm, output, *options)
        return
    flags = ["-O2", "-march=knc"]
    if arm == "parallel":
        flags.append("-ftree-parallelize-loops=60")
    subprocess.run([args.compiler / f"bin/k1om-mpss-linux-{compiler}",
                    *flags, *options, "-o", output], check=True)


def stage_binaries(args, job, dest):
    for arm in ("serial", "parallel"):
        root = args.builds if job in REBUILT else args.prior / "corpus"
        build = root / arm / job / "build"
        name = f"{job}-{arm}.mic"
        if BINARIES[job] is None:
            build_driver(args, job, build, dest / name, arm)
        else:
            copy(build / BINARIES[job], dest, name)
        if job == "B8":
            for program in ("cut", "uniq", "wc"):
                copy(build / "src" / program, dest, f"B8-{program}-{arm}.mic")


if __name__ == "__main__":
    raise SystemExit(main(BINARIES, inputs, stage_binaries))
