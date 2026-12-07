#!/usr/bin/env python3
"""Build timing fixtures from the existing development-corpus arms."""
from pathlib import Path
import argparse
import json
import os
import random
import re
import shlex
import shutil
import struct
import subprocess
import sys
from tempfile import TemporaryDirectory

from stage_cb import BINARIES as CB_BINARIES, build_driver as build_cb_driver, source
from stage_hg import BINARIES as HG_BINARIES, LIBRARIES, build_driver as build_hg_driver, write_poisson
from stage_ns import BINARIES as NS_BINARIES, HERE

ROOT = HERE.parents[1]
SHARED = ROOT.parent / "_shared"
PRIOR = SHARED / "S16-126"
OUT = SHARED / "S16-212/card"
OLD_PREFIX = PREFIX = SHARED / "gcc-knc-16.2.0-5/bin/k1om-mpss-linux-"


def compile_arm(compiler, arm, output, *args):
    flags = ["-march=knc", "-O2", *shlex.split(os.environ.get("KNC_CORPUS_DRIVER_FLAGS", ""))]
    if arm == "parallel":
        flags.append("-ftree-parallelize-loops=60")
        if PREFIX != OLD_PREFIX:
            flags.append("-mknc-phinix-region-report")
    subprocess.run([str(PREFIX) + compiler, *flags, *args, "-o", output], check=True)


def edit(src, dest, *changes):
    text = src.read_text(encoding="utf-8")
    for old, new in changes:
        if old not in text:
            raise ValueError(f"{src}: cannot find {old!r}")
        text = text.replace(old, new)
    dest.write_text(text, encoding="utf-8")
    return dest


def build_driver(job, arm, output, scratch, builds=None):
    tmp = scratch / "driver.c"
    build = (builds or PRIOR / "corpus") / arm / job / "build"
    if job == "H1":
        src = build / "source"
        file = edit(src / "examples/oapi/09level3.c", tmp,
                    ("m = 4; n = 5; k = 3;", "m = 512; n = 512; k = 512;"),
                    ("m = 5; k = 3;", "m = 512; k = 512;"),
                    ("m = 5; n = 6;", "m = 512; n = 512;"),
                    ("m = 5; n = 4;", "m = 512; n = 512;"),
                    ("% 4.3f", "%.17g"))
        compile_arm("gcc", arm, output, "-I", src / "include/generic",
                    file, src / "lib/generic/libblis.a", "-pthread", "-lm")
    elif job == "H2":
        src = source(PRIOR, "amgcl")
        file = edit(src / "tutorial/1.poisson3Db/poisson3Db.cpp", tmp.with_suffix(".cpp"),
                    ('    prof.toc("solve");', '    prof.toc("solve");\n'
                     '    std::ofstream out("solution.bin", std::ios::binary);\n'
                     '    out.write(reinterpret_cast<const char*>(x.data()), x.size()*sizeof(double));\n'
                     '    out.close();\n    if (!out) return 1;'))
        compile_arm("g++", arm, output, "-std=c++11", "-DAMGCL_NO_BOOST", "-I", src, file)
    elif job == "H5":
        src = source(PRIOR, "pffft")
        file = edit(src / "examples/example_c_real_flt_fwd.c", tmp,
                    ('  for (int k = 0; k < transformLen; k += 2)\n    printf("Y[%d] = %f + i * %f\\n", k/2, Y[k], Y[k+1]);',
                     '  FILE *out = fopen("spectrum.bin", "wb");\n'
                     '  if (!out || fwrite(Y, sizeof(*Y), transformLen, out) != (size_t)transformLen\n'
                     '      || fclose(out)) exit(1);'))
        compile_arm("gcc", arm, output, "-I", src / "include", file, build / "libpffft.a", "-lm")
    elif job == "H6":
        obj = SHARED / f"S16-130/corpus/{arm}/H6/build/obj"
        units = json.loads((obj / "compile_commands.json").read_text(encoding="utf-8"))
        objects = []
        for unit in units:
            if not unit["output"].startswith(("src/libdav1d", "tools/libdav1d", "tools/dav1d.p/")):
                continue
            args = shlex.split(unit["command"])[1:]
            objfile = scratch / unit["output"].replace("/", "_")
            del args[args.index("-MD"):args.index("-o")]
            args[args.index("-o") + 1] = str(objfile)
            args.remove("-fno-fast-math")
            subprocess.run([str(PREFIX) + "gcc", *args], cwd=obj, check=True)
            objects.append(objfile)
        compile_arm("gcc", arm, output, *objects, "-pthread", "-lm", "-ldl")
    elif job == "H9":
        src = build / "source"
        file = edit(src / "examples/firfilt_rrrf_example.c", tmp,
                    ("%12.4e", "%.9g"), ("%12.8f", "%.9g"))
        compile_arm("gcc", arm, output, "-std=gnu17", "-I", src / "include",
                    file, build / "libliquid.a", "-lm")
    elif job == "H11":
        if builds is None:
            build = SHARED / f"S16-130/corpus/{arm}/{job}/build"
        src = build / "source"
        step = edit(src / "benchmark/main.c", tmp,
                    ('{ "joint_grid", GetJointGridCapacity, CreateJointGrid, NULL, 500 }',
                     '{ "joint_grid", GetJointGridCapacity, CreateJointGrid, NULL, 150 }'),
                    ('int main(', 'void save_joint_grid(void);\n\nint main('),
                    ('b2DestroyWorld( worldId );', 'if (benchmark->createFcn == CreateJointGrid) save_joint_grid();\n'
                     '\t\t\t\tb2DestroyWorld( worldId );'))
        grid = edit(src / "shared/benchmarks.c", scratch / "grid.c",
                    ("void CreateJointGrid(", "static b2BodyId *joint_grid;\nstatic int joint_grid_count;\n"
                     "void CreateJointGrid("),
                    ("\tfree( bodies );\n}", "\tjoint_grid = bodies;\n\tjoint_grid_count = index;\n}"))
        with grid.open("a", encoding="utf-8") as stream:
            stream.write('''
#include <stdio.h>
void save_joint_grid(void)
{
    FILE *out = fopen("transforms.bin", "wb");
    if (!out) exit(1);
    for (int i = 0; i < joint_grid_count; ++i) {
        b2WorldTransform t = b2Body_GetTransform(joint_grid[i]);
        const double components[] = {t.p.x, t.p.y, t.q.c, t.q.s};
        if (fwrite(components, sizeof(components), 1, out) != 1) exit(1);
    }
    if (fclose(out)) exit(1);
    free(joint_grid);
}
''')
        compile_arm("gcc", arm, output, "-DNDEBUG", "-std=gnu17", "-ffp-contract=off",
                    "-I", src / "include", "-I", src / "shared", "-I", build / "src",
                    step, grid, build / "shared/libshared.a", build / "src/libbox2d.a",
                    "-pthread", "-lm")
    elif job == "G1":
        src = (build if builds else SHARED / f"S16-130/corpus/{arm}/{job}/build") / "source"
        order = 1728 if builds else 704
        file = edit(HERE / "clapack_solve.c", tmp, ("order = 128", f"order = {order}"))
        compile_arm("gcc", arm, output, "-I", src / "INCLUDE", file,
                    src / "lapack_LINUX.a", src / "blas_LINUX.a", src / "F2CLIBS/libf2c.a", "-lm")


def scale(job, dest, round2=False):
    def fixture(name):
        return dest / f"{job}__{name}"

    if job == "H2":
        write_poisson(dest, 44 if round2 else 36)
        for name in ("poisson.mtx", "rhs.mtx"):
            (dest / name).replace(fixture(name))
    elif job == "H7":
        width, height = (8192, 1408) if round2 else (6272, 512)
        pixels = bytes(c for y in range(height) for x in range(width)
                       for c in (x % 256, y % 256, (3*x + 5*y) % 256))
        fixture("image.ppm").write_bytes(f"P6\n{width} {height}\n255\n".encode() + pixels)
    elif job in {"N8", "C3", "S2"}:
        name, changes = {
            "N8": ("scene.json", [('"width": 320', '"width": 640'), ('"height": 200', '"height": 360'),
                                  ('"samples": 8', '"samples": 24')]),
            "C3": ("scene.pbrt", [('xresolution" [128]', f'xresolution" [{384 if round2 else 256}]'),
                                   ('yresolution" [96]', f'yresolution" [{288 if round2 else 192}]')]),
            "S2": ("bgk.input", [("lx = 100", "lx = 384"), ("ly = 100", "ly = 384"),
                                 ("itfin=100", "itfin=256")]),
        }[job]
        path = fixture(name)
        edit(path, path, *changes)
    elif job == "G7":
        path = fixture("text.txt")
        path.write_bytes(b" ".join([path.read_bytes().strip()] * (65536 if round2 else 2048)))
    elif job == "C6":
        path = fixture("training.tsv")
        path.write_bytes(path.read_bytes() * 32)
    elif job == "N5":
        n = 1280
        edges = [(i, (i + d) % n, 1 + i*d % 97) for i in range(n) for d in (1, 7, 19, 43)]
        fixture("graph.in").write_text(f"{n} {len(edges)}\n" +
                                       "".join(f"{i} {j} {w}\n" for i, j, w in edges))
    elif job in {"N12", "H8"}:
        import wave

        if job == "N12":
            tone = fixture("tone.wav")
            with wave.open(str(tone), "rb") as audio:
                params, samples = audio.getparams(), audio.readframes(audio.getnframes())
            with wave.open(str(tone), "wb") as audio:
                audio.setparams(params)
                audio.writeframes(samples * (192 if round2 else 96))
        else:
            tone = fixture("tone.pcm")
            tone.write_bytes(tone.read_bytes() * (160 if round2 else 32))
    elif job == "H6":
        path = fixture("clip.ivf")
        data = path.read_bytes()
        packets, offset = [], struct.unpack_from("<H", data, 6)[0]
        while offset < len(data):
            size, _ = struct.unpack_from("<IQ", data, offset)
            packets.append(data[offset + 12:offset + 12 + size])
            offset += 12 + size
        header = bytearray(data[:32])
        struct.pack_into("<I", header, 24, len(packets) * 512)
        path.write_bytes(header + b"".join(struct.pack("<IQ", len(p), i) + p
                                           for i, p in enumerate(packets * 512)))
    elif job in {"B1", "B2", "B4", "B7", "B8", "B10", "B5", "B6", "C8"}:
        if job in {"B5", "B6", "C8"}:
            path = fixture("records.json")
            row_block = path.read_bytes().strip()[1:-1]
            copies = 128 if round2 and job in {"B5", "B6"} else 32
            path.write_bytes(b"[" + b",".join([row_block] * copies) + b"]\n")
        else:
            path = fixture("requests.http" if job == "B10" else "records.tsv")
            copies = {"B1": 144, "B4": 144, "B10": 1024}.get(job, 64) if round2 else 64
            path.write_bytes(path.read_bytes() * copies)
    elif job == "S9":
        rng = random.Random(9)
        reference = "".join(rng.choices("ACGT", k=1 << 20))
        query = reference[1 << 17:1 << 19]
        for name, sequence in (("reference", reference), ("query", query)):
            fixture(f"{name}.fa").write_text(f">{name}\n{sequence}\n")
    if round2:
        if job == "N3":
            path = fixture("test_ef_.dat")
            path.write_bytes((path.read_bytes().rstrip(b"\r\n") + b"\n\n") * 96)
        elif job == "N4":
            path = fixture("bcf2ss.dis")
            edit(path, path, ("1.000E+00         1 1.000E+00  SS",
                              "1.000E+00      4000 1.000E+00  SS"))
            fixture("bcf2ss.oc").write_text(
                "HEAD PRINT FORMAT 0\nPERIOD 2 STEP 4000\nPRINT HEAD\n")
        elif job == "N11":
            path = fixture("model.bin")
            model = bytearray(path.read_bytes())
            dim, _, _, heads, _, vocab, steps = struct.unpack_from("<7i", model)
            if vocab <= 0 or steps != 256:
                raise ValueError(f"{path}: expected the shared-weight 256-step fixture")
            struct.pack_into("<i", model, 24, 768)
            model.extend(bytes((768 - steps) * (dim // heads) * 4))  # Skipped RoPE tables.
            path.write_bytes(model)
        elif job == "N13":
            path = fixture("audio.bit")
            path.write_bytes(path.read_bytes() * 80)
        elif job == "S2":
            path = fixture("bgk.input")
            edit(path, path, ("itfin=256", "itfin=640"))
        elif job == "S5":
            path = fixture("configCY50R1.nam")
            edit(path, path, ("nrepeat                 = 1,", "nrepeat                 = 8,"),
                 ("do_write_double_precision = false", "do_write_double_precision = true"))
        elif job == "S10":
            path = fixture("sedov2d.nml")
            edit(path, path, ("levelmax=7", "levelmax=8"))
        elif job == "C4":
            matrix = fixture("makefile-dependencies.mmio")
            names = fixture("makefile-target-names.dat")
            header, dims, *lines = matrix.read_text().splitlines()
            vertices = int(dims.split()[0])
            edges = [tuple(map(int, line.split())) for line in lines]
            copies = 16384
            size = vertices * copies + 1
            with matrix.open("w") as stream:
                stream.write(f"{header}\n{size} {size} {copies * (len(edges) + 1)}\n")
                for copy in range(copies):
                    offset = 1 + copy * vertices
                    stream.write(f"1 {offset + 1}\n")
                    stream.writelines(f"{row + offset} {col + offset}\n" for row, col in edges)
            targets = names.read_text().split()
            names.write_text("root\n" + "".join(f"{copy}-{name}\n" for copy in range(copies)
                                                 for name in targets))
        elif job == "B3":
            path = fixture("records.tsv")
            path.write_bytes(path.read_bytes() * 2048)
        elif job == "B9":
            path = fixture("capture.pcap")
            data = path.read_bytes()
            if data[:4] != b"\xd4\xc3\xb2\xa1":
                raise ValueError(f"{path}: expected little-endian microsecond pcap")
            packets, offset = [], 24
            while offset < len(data):
                _, _, size, wire_size = struct.unpack_from("<IIII", data, offset)
                packets.append((wire_size, data[offset + 16:offset + 16 + size]))
                offset += 16 + size
            if offset != len(data) or not packets:
                raise ValueError(f"{path}: invalid packet records")
            with path.open("wb") as stream:
                stream.write(data[:24])
                for i, (wire_size, packet) in enumerate(packets * 4096):
                    stream.write(struct.pack("<IIII", *divmod(i * 1000, 1000000), len(packet), wire_size))
                    stream.write(packet)
        elif job == "G8":
            path = fixture("example.cfg")
            text = path.read_text()
            start = text.index("books = (") + len("books = (")
            end = text.index(");", start)
            path.write_text(text[:start] + ",\n".join([text[start:end].strip()] * 32768) + text[end:])


def refreshed_binary(job, name, args, output, scratch):
    builds = args.builds
    arm = "serial" if "serial" in name else "parallel"
    target = builds / arm / job.split("-")[0] / "build"
    if job in {"H1", "H2", "H5", "H9", "H11", "G1"}:
        build_driver(job, arm, output, scratch, builds)
        return
    if job in CB_BINARIES and CB_BINARIES[job] is None:
        build_cb_driver(args, job, target, output, arm, compile_arm)
        return
    if name.startswith(f"{arm}-lib"):
        binary = LIBRARIES[job][name.removeprefix(arm + "-")]
    elif job in {"G6", "G7", "G8"}:
        driver = None
        generated = None
        if job == "G6":
            generated = SHARED / "S16-130/flatcc-host"
            driver = edit(target / "source/samples/monster/monster.c", scratch / "monster.c",
                          ("    flatcc_builder_init(&builder);", "    flatcc_builder_init(&builder);\n"
                           "    for (unsigned i = 0; i < 262144; ++i) {"),
                          ("    flatcc_builder_free(buf);", "        if (i == 262143) {\n"
                           "            FILE *out = fopen(\"monster.bin\", \"wb\");\n"
                           "            if (!out || fwrite(buf, 1, size, out) != size || fclose(out)) return 1;\n"
                           "        }\n        flatcc_builder_free(buf);\n        flatcc_builder_reset(&builder);\n    }"))
        elif job == "G8":
            driver = edit(source(PRIOR, "libconfig") / "examples/c/example1.c", scratch / "config.c",
                          ("$%6.2f", "$%.17g"))
        build_hg_driver(args, job, target, output, arm, generated, compile_arm, driver)
        return
    elif job == "B8" and name != f"B8-{arm}.mic":
        binary = "src/" + name.split("-")[1]
    elif job.startswith("N2-"):
        language = job.split("-")[1]
        binary = f"mpi/exercises/heat-equation/{language}/build/serial/heat_mpi"
    elif name.startswith("S3-setup-"):
        binary = "source/bin/phantomsetup"
    elif name.startswith("librebound-"):
        binary = "source/examples/selfgravity_disc/librebound.so"
    elif name.startswith("H7-cjpeg-"):
        binary = "cjpeg-static"
    else:
        binary = (NS_BINARIES | HG_BINARIES | CB_BINARIES)[job]
    shutil.copyfile(target / binary, output)
    if job == "B6":
        subprocess.run(["k1om-mpss-linux-strip", "--strip-debug", output], check=True)


def runtime_files(inputs, compiler, lint):
    base = {"libc.so.6", "libdl.so.2", "libm.so.6", "libpthread.so.0", "librt.so.1",
            "ld-linux-k1om.so.2", "librebound.so"}
    pending = [path for path in inputs if path.suffix in {".mic", ".so"} or ".so." in path.name]
    local = {path.name.split("-", 1)[1] for path in pending if "__serial-lib" in path.name}
    site = False
    while pending:
        path = pending.pop()
        lint.add(path)
        elf = subprocess.check_output(["k1om-mpss-linux-objdump", "-ph", path], text=True)
        needed = set(re.findall(r"^\s+NEEDED\s+(\S+)", elf, re.MULTILINE)) - base - local
        if "parallel" in path.name:
            symbols = subprocess.check_output(["k1om-mpss-linux-objdump", "-T", path], text=True)
            instrumented = bool(re.search(r"\bgcc_knc_phinix\b", elf))
            if not instrumented and re.search(r"\*UND\*.*\bGOMP_parallel(?:_\w+)?\b", symbols):
                raise ValueError(f"Uninstrumented parloops sites in {path}")
            if instrumented:
                needed.add("libgomp.so.1")  # The KNC shim loads it on demand.
                site = True
        for soname in needed:
            dest = OUT / soname
            if dest not in inputs:
                if dest not in lint:
                    shutil.copyfile(compiler / "k1om-mpss-linux/lib64" / soname, dest)
                    subprocess.run(["k1om-mpss-linux-strip", "--strip-debug", dest], check=True)
                inputs.add(dest)
                pending.append(dest)
    return site


def main():
    global PREFIX, OUT
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--compiler", type=Path)
    parser.add_argument("--builds", type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--strata", choices=("NSH", "CBG"), default="NSH")
    parser.add_argument("jobs", nargs="*")
    args = parser.parse_args()
    round2 = args.compiler is not None
    if round2 != bool(args.builds) or round2 != bool(args.output):
        parser.error("Use --compiler, --builds and --output together for round two")
    if round2:
        args.builds = args.builds.resolve()
        args.compiler = args.compiler.resolve()
        args.prior = PRIOR
        PREFIX = args.compiler.resolve() / "bin/k1om-mpss-linux-"
        OUT = args.output.resolve()
    OUT.mkdir(parents=True, exist_ok=True)
    (ROOT / ".scratch").mkdir(exist_ok=True)
    for name in ("compare.sh", "timing.sh"):
        shutil.copyfile(HERE / name, OUT / name)
    common = {OUT / "compare.sh"}
    lint = set()
    if round2:
        version = OUT / "compiler.txt"
        driver = subprocess.check_output([str(PREFIX) + "gcc", "-dumpfullversion"], text=True).strip()
        revision = (args.compiler / "VERSION").read_text().splitlines()[0]
        version.write_text(f"COMPILER GCC {driver} {revision}\n")
        common.add(version)
        if args.strata == "CBG":
            for name in ("precision64.so", "evidence-fields.mic"):
                path = OUT / name
                shutil.copyfile(SHARED / "S16-233/card" / name, path)
                common.add(path)
                lint.add(path)
    else:
        probe = OUT / "regions.so"
        compile_arm("gcc", "serial", probe, "-shared", "-fPIC", HERE / "regions.c", "-ldl")
        lint.add(probe)
        common.add(probe)
    groups = []
    for ticket in (129, 131, 130):
        card = SHARED / f"S16-{ticket}/card"
        jobs, files = [], set()
        for listed in sorted(card.glob("*/files.txt")):
            job = listed.parent.name
            if (job.startswith("G3-") or (round2 and (job[0] not in args.strata or job == "G3"))
                    or (args.jobs and job not in args.jobs)):
                continue
            inputs = set()
            for line in listed.read_text().splitlines():
                original = ROOT.parents[1] / line
                path = OUT / f"{job}__{original.name}" if original.parent == listed.parent else original
                if round2 and path == original:
                    continue
                if path != original:
                    if round2 and (path.suffix in {".mic", ".so"} or ".so." in path.name):
                        with TemporaryDirectory(dir=ROOT / ".scratch") as scratch:
                            refreshed_binary(job, original.name, args, path, Path(scratch))
                    elif job in {"H1", "H2", "H5", "H6", "H9", "H11", "G1"} and path.suffix == ".mic":
                        arm = original.stem.rsplit("-", 1)[1]
                        with TemporaryDirectory(dir=ROOT / ".scratch") as scratch:
                            build_driver(job, arm, path, Path(scratch))
                        lint.add(path)
                    else:
                        shutil.copyfile(original, path)
                inputs.add(path)
            scale(job, OUT, round2)
            if round2:
                site = OUT / f"{job}__parloops-site"
                site.write_text(f"{int(runtime_files(inputs, args.compiler, lint))}\n")
                inputs.add(site)
            if jobs and (job == "N12" and round2 or sum(p.stat().st_size for p in files | inputs) > 54 * 1024**2):
                groups.append((jobs, files))
                jobs, files = [], set()
            jobs.append(job)
            files.update(inputs)
            if round2 and job == "N12":
                groups.insert(0, (jobs, files))  # Verify the known site before the batch.
                jobs, files = [], set()
        if jobs:
            groups.append((jobs, files))
    subprocess.run([sys.executable, HERE.parent / "knc_lint", *sorted(lint)], check=True)
    for number, (jobs, files) in enumerate(groups, 1):
        listing = OUT / f"group-{number}.txt"
        listing.write_text("".join(p.relative_to(ROOT.parents[1]).as_posix() + "\n"
                                  for p in sorted(files | common)))
        print(f"{listing.name}: {' '.join(jobs)}", flush=True)


if __name__ == "__main__":
    main()
