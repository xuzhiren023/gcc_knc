#!/usr/bin/env python3
"""Stage the H and G serial/par60 workloads with card_run file lists."""
from itertools import product
import math
import os
import shutil
import struct
import subprocess
import sys

from reach import native_path
from stage_cb import source
from stage_ns import HERE, copy, main


BINARIES = {
    "H1": None,
    "H2": "poisson3Db",
    "H3": "source/test-std-M19937",
    "H4": "source/examples/pi_capi",
    "H5": None,
    "H6": "obj/tools/dav1d",
    "H7": "djpeg-static",
    "H8": "opus_demo",
    "H9": None,
    "H10": "bin/llama-simple",
    "H11": "bin/benchmark",
    "G1": None,
    "G2": "source/corpus.exe",
    "G3": "examples/basic",
    "G4": "source/examples/c/simple_dae_example",
    "G6": None,
    "G7": None,
    "G8": None,
}
REBUILT = {"H6", "H10", "H11", "G1", "G6"}
LIBRARIES = {
    "G3": {"libxc.so.15": "libxc.so"},
    "G4": {"libacados.so": "source/acados/libacados.so",
           "libhpipm.so": "source/external/hpipm/libhpipm.so",
           "libblasfeo.so.0": "source/external/blasfeo/libblasfeo.so"},
    "G8": {"libconfig.so.15": "out/libconfig.so"},
}


def write_poisson(dest, size=20):
    rows = []
    for x, y, z in product(range(size), repeat=3):
        row = (x * size + y) * size + z + 1
        rows.append(f"{row} {row} 6\n")
        for coord, stride in ((x, size * size), (y, size), (z, 1)):
            if coord > 0:
                rows.append(f"{row} {row - stride} -1\n")
            if coord + 1 < size:
                rows.append(f"{row} {row + stride} -1\n")
    count = size ** 3
    (dest / "poisson.mtx").write_text("%%MatrixMarket matrix coordinate real general\n"
                                     f"{count} {count} {len(rows)}\n" + "".join(rows), newline="\n")
    (dest / "rhs.mtx").write_text(f"%%MatrixMarket matrix array real general\n{count} 1\n"
                                  + "1\n" * count, newline="\n")


def inputs(prior, job, dest):
    if job == "H2":
        write_poisson(dest)
    elif job == "H7":
        pixels = bytes(channel for y in range(384) for x in range(512)
                       for channel in (x % 256, y % 256, (3*x + 5*y) % 256))
        (dest / "image.ppm").write_bytes(b"P6\n512 384\n255\n" + pixels)
    elif job == "H8":
        tone = [round(12000 * math.sin(math.tau * i * (440 if i < 24000 else 660) / 48000))
                for i in range(48000)]
        (dest / "tone.pcm").write_bytes(struct.pack("<48000h", *tone))
    elif job == "G7":
        fonts = source(prior, "harfbuzz") / "test/subset/data/fonts"
        copy(fonts / "NotoNastaliqUrdu-Regular.ttf", dest, "font.ttf")
        (dest / "text.txt").write_text("اردو زبان", encoding="utf-8")
    elif job == "G8":
        copy(source(prior, "libconfig") / "examples/c/example.cfg", dest)


def flatcc_headers(args):
    src = source(args.prior, "flatcc")
    host = (args.builds.parent / "flatcc-host").resolve()
    shutil.copytree(src, host / "source", dirs_exist_ok=True, ignore=shutil.ignore_patterns("bin", "lib"))
    build = native_path(host / "build")
    subprocess.run(["cmake", "-S", native_path(host / "source"), "-B", build, "-G", "Unix Makefiles",
                    "-DCMAKE_SYSTEM_NAME=CYGWIN", f"-DCMAKE_C_COMPILER={native_path(shutil.which('gcc.exe'))}",
                    f"-DCMAKE_MAKE_PROGRAM={native_path(shutil.which('make.exe'))}",
                    "-DCMAKE_BUILD_TYPE=Release", "-DCMAKE_POLICY_VERSION_MINIMUM=3.5",
                    "-DFLATCC_TEST=OFF", "-DFLATCC_ALLOW_WERROR=OFF"],
                   check=True)
    subprocess.run(["cmake", "--build", build, "--target", "flatcc_cli", "--parallel",
                    os.environ.get("KNC_BUILD_JOBS", "12")], check=True)
    subprocess.run([host / "source/bin/flatcc.exe", "-a", "-o", host,
                    src / "samples/monster/monster.fbs"], check=True)
    return host


def build_driver(args, job, build, output, arm, generated, compile_arm=None, driver=None):
    prior = args.prior
    if job == "H1":
        src = build / "source"
        options = ["-I", src / "include/generic", src / "examples/oapi/09level3.c",
                   src / "lib/generic/libblis.a", "-pthread"]
    elif job == "H5":
        src = source(prior, "pffft")
        options = ["-I", src / "include", src / "examples/example_c_real_flt_fwd.c", build / "libpffft.a"]
    elif job == "H9":
        src = build / "source"
        options = ["-std=gnu17", "-I", src / "include", src / "examples/firfilt_rrrf_example.c",
                   build / "libliquid.a"]
    elif job == "G1":
        src = build / "source"
        options = ["-I", src / "INCLUDE", HERE / "clapack_solve.c",
                   src / "lapack_LINUX.a", src / "blas_LINUX.a", src / "F2CLIBS/libf2c.a"]
    elif job == "G6":
        src = build / "source"
        options = ["-I", src / "include", "-I", generated, driver or src / "samples/monster/monster.c",
                   src / "lib/libflatccrt.a"]
    elif job == "G7":
        options = ["-I", source(prior, "harfbuzz") / "src", HERE / "harfbuzz_shape.cpp",
                   build / "harfbuzz.o", "-pthread"]
    else:  # G8
        src = source(prior, "libconfig")
        options = ["-I", src / "lib", driver or src / "examples/c/example1.c", build / "out/libconfig.so"]
    compiler = "g++" if job == "G7" else "gcc"
    if compile_arm:
        compile_arm(compiler, arm, output, *options, "-lm")
        return
    flags = ["-O2", "-march=knc"]
    if arm == "parallel":
        flags.append("-ftree-parallelize-loops=60")
    subprocess.run([args.compiler / f"bin/k1om-mpss-linux-{compiler}",
                    *flags, *options, "-lm", "-o", output], check=True)


def stage_binaries(args, job, dest):
    fixtures = args.builds.parent / "inputs"
    if job == "H6":
        copy(fixtures / "clip.ivf", dest)
    elif job == "H10":
        copy(fixtures / "model.gguf", dest)
    generated = flatcc_headers(args) if job == "G6" else None
    for arm in ("serial", "parallel"):
        root = args.builds if job in REBUILT else args.prior / "corpus"
        build = root / arm / job / "build"
        binary = BINARIES[job]
        name = f"{job}-{arm}.mic"
        if binary:
            copy(build / binary, dest, name)
        else:
            build_driver(args, job, build, dest / name, arm, generated)
        if job == "H7":
            copy(build / "cjpeg-static", dest, f"H7-cjpeg-{arm}.mic")
        for soname, filename in LIBRARIES.get(job, {}).items():
            copy(build / filename, dest, f"{arm}-{soname}")


if __name__ == "__main__":
    default_jobs = tuple(job for job in BINARIES if job != "G3")
    sys.exit(main(BINARIES, inputs, stage_binaries,
                  {soname for libs in LIBRARIES.values() for soname in libs},
                  default_jobs=default_jobs))
