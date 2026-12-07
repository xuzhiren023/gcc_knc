#!/usr/bin/env python3
"""Stage the N and S serial/par60 workloads with card_run file lists."""
import argparse
import json
from pathlib import Path
import random
import re
import shutil
import struct
import subprocess
import sys
import wave


BINARIES = {
    "N1": "source/moldy",
    "N2-cpp": None,
    "N2-fortran": None,
    "N3": "source/mopac.exe",
    "N4": "source/make/mf2005",
    "N5": "dynamic_programming/floyd_warshall",
    "N6": "source/editor/pamscale",
    "N7": "fastblur",
    "N8": "bin/c-ray",
    "N9": "source/smith_waterman",
    "N10": "source/example4",
    "N11": "run",
    "N12": "src/sox",
    "N13": "minimp3",
    "S1": "source/examples/laminar/cavity2d/cavity2d",
    "S2": "source/RUN/bgk2d.serial.x",
    "S3": "source/bin/phantom",
    "S4": "source/examples/selfgravity_disc/rebound",
    "S5": "source/bin/ecrad",
    "S6-ex1": "source/examples/ex1",
    "S6-ex2": "source/examples/ex2",
    "S7-cvode": "cvode/examples/cvode/serial/cvDiurnal_kry",
    "S7-arkode": "arkode/examples/arkode/C_serial/ark_brusselator1D",
    "S8": "richdem",
    "S9": "source/minimap2",
    "S10": "source/bin/ramses2d",
}
REBUILT = {"N5", "N9", "N10", "S4", "S5", "S8", "S9"}
HERE = Path(__file__).resolve().parent


def copy(source, dest, name=None):
    shutil.copyfile(source, dest / (name or source.name))


def inputs(prior, job, dest):
    source = prior / "src"
    if job in {"N1", "N6", "N7", "N11"}:
        names = {"N1": ("argon.in", "control.argon"), "N6": ("blur.pgm",),
                 "N7": ("blur.pgm",), "N11": ("tokenizer.bin",)}
        for name in names[job]:
            copy(prior / "card" / name, dest)
    if job == "N11":
        # A deterministic small checkpoint for the card runner's SSH stage cap.
        dim, hidden, layers, heads, vocab, steps = 48, 96, 2, 4, 32000, 256
        count = vocab * dim + layers * (2 * dim + 4 * dim**2 + 3 * dim * hidden)
        count += dim + steps * (dim // heads)
        rng = random.Random(11)
        with (dest / "model.bin").open("wb") as model:
            model.write(struct.pack("<7i", dim, hidden, layers, heads, heads, vocab, steps))
            for start in range(0, count, 4096):
                size = min(4096, count - start)
                model.write(struct.pack(f"<{size}f", *(rng.uniform(-0.1, 0.1) for _ in range(size))))
    if job == "N3":
        copy(next(source.glob("mopac7/*/*/test_ef_.dat")), dest)
    if job == "N4":
        for path in source.glob("modflow2005/*/*/test-run/bcf2ss.*"):
            copy(path, dest)
    if job == "N5":
        edges = [(i, (i + delta) % 144, 1 + (i * delta) % 97)
                 for i in range(144) for delta in (1, 7, 19, 43)]
        (dest / "graph.in").write_text(f"144 {len(edges)}\n" +
                                     "".join(f"{i} {j} {w}\n" for i, j, w in edges))
    if job == "N8":
        scene = json.loads(next(source.glob("c-ray/*/*/input/scene.json")).read_text())
        scene["renderer"].update(threads=1, width=320, height=200, samples=8, bounces=8, fileType="bmp")
        scene["scene"].pop("meshes", None)
        (dest / "scene.json").write_text(json.dumps(scene))
    if job in {"N9", "S9"}:
        rng = random.Random(9)
        reference = "".join(rng.choices("ACGT", k=4096))
        query = reference[768:2816]
        query = "".join("ACGT"[("ACGT".index(c) + 1) % 4] if i % 83 == 0 else c
                        for i, c in enumerate(query))
        for name, bases in (("reference", reference), ("query", query)):
            (dest / f"{name}.fa").write_text(f">{name}\n{bases}\n")
    if job == "N10":
        copy(next(source.glob("genann/*/*/example/iris.data")), dest)
    if job == "N12":
        with wave.open(str(dest / "tone.wav"), "wb") as audio:
            audio.setparams((1, 2, 48000, 0, "NONE", "not compressed"))
            audio.writeframes(b"".join(struct.pack("<h", (i % 197 - 98) * 240)
                                       for i in range(96000)))
    if job == "N13":
        for ext in ("bit", "pcm"):
            copy(next(source.glob(f"minimp3/*/*/vectors/l3-compl.{ext}")), dest, f"audio.{ext}")
    if job == "S1":
        xml = next(source.glob("openlb/*/*/examples/laminar/cavity2d/cavity2d.xml")).read_text()
        (dest / "cavity2d.xml").write_text(xml.replace("<PhysMaxTime>100", "<PhysMaxTime>1"))
    if job == "S2":
        copy(next(source.glob("bgk2d/*/*/CI/bgk.input")), dest)
    if job == "S3":
        (dest / "sedov.setup").write_text("npartx = 20\nlattice = 2\nshuffle_parts = F\n")
    if job == "S5":
        root = next(source.glob("ecrad/*/*/test/ifs")).parents[1]
        config = (root / "test/ifs/configCY50R1.nam").read_text()
        (dest / "configCY50R1.nam").write_text(config.replace("../../data", "data"))
        copy(root / "test/ifs/ecrad_meridian.nc", dest)
        for name in ("RADRRTM", "RADSRTM", "socrates_droplet_scattering_rrtm.nc",
                     "fu_ice_scattering_rrtm.nc", "aerosol_ifs_50R1.nc", "mcica_gamma.nc"):
            copy(root / "data" / name, dest)
    if job.startswith("S6-"):
        name = "square-disc.mesh" if job == "S6-ex1" else "beam-tri.mesh"
        copy(next(source.glob(f"mfem/*/*/data/{name}")), dest)
    if job == "S10":
        config = next(source.glob("ramses/*/*/namelist/sedov2d.nml")).read_text()
        (dest / "sedov2d.nml").write_text(config.replace("levelmax=10", "levelmax=7").replace("tout=1.0", "tout=0.1"))


def stage_binaries(args, job, dest):
    project = job.split("-")[0]
    for arm in ("serial", "parallel"):
        name = f"{job}-{arm}.mic"
        root = args.builds if project in REBUILT else args.prior / "corpus"
        build = root / arm / project / "build"
        binary = BINARIES[job]
        copy(args.prior / "card" / name if binary is None else build / binary, dest, name)
        if job == "S3":
            copy(build / "source/bin/phantomsetup", dest, f"S3-setup-{arm}.mic")
        if job == "S4":
            copy((build / binary).with_name("librebound.so"), dest, f"librebound-{arm}.so")


def main(binaries=BINARIES, prepare_inputs=inputs, prepare_binaries=stage_binaries, staged_sonames=(),
         *, default_jobs=None):
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("prior", "builds", "compiler", "output"):
        parser.add_argument(f"--{name}", required=True, type=Path)
    parser.add_argument("jobs", nargs="*", metavar="JOB")
    args = parser.parse_args()
    for job in args.jobs:
        if job not in binaries:
            parser.error(f"Unknown workload {job}")
    objdump = "k1om-mpss-linux-objdump"
    runtime = args.compiler / "k1om-mpss-linux/lib64"
    base = {"libc.so.6", "libdl.so.2", "libm.so.6", "libpthread.so.0", "librt.so.1",
            "ld-linux-k1om.so.2", "librebound.so", *staged_sonames}
    lint = set()
    libraries = set()
    repo = HERE.parents[1]
    if repo.parent.name == ".work":
        repo = repo.parent.parent
    args.output.mkdir(parents=True, exist_ok=True)
    (args.output / "compare.sh").write_text((HERE / "compare.sh").read_text(), newline="\n")
    for job in args.jobs or default_jobs or binaries:
        dest = args.output.resolve() / job
        dest.mkdir(parents=True, exist_ok=True)
        prepare_inputs(args.prior, job, dest)
        prepare_binaries(args, job, dest)
        files = {path for path in dest.iterdir() if path.name != "files.txt"}
        pending = [path for path in files if path.suffix in {".mic", ".so"} or ".so." in path.name]
        while pending:
            path = pending.pop()
            lint.add(path)
            elf = subprocess.check_output([objdump, "-p", path], text=True)
            for soname in set(re.findall(r"^\s+NEEDED\s+(\S+)", elf, re.MULTILINE)) - base:
                target = args.output.resolve() / soname
                if target not in files:
                    if target not in libraries:
                        candidates = sorted(p for p in runtime.glob(soname + "*") if p.name[-1].isdigit())
                        if not candidates:
                            raise FileNotFoundError(f"Missing {soname} in {runtime}")
                        copy(candidates[0], target.parent, target.name)
                        if soname == "libstdc++.so.6":
                            subprocess.run(["k1om-mpss-linux-strip", "--strip-debug", target], check=True)
                        libraries.add(target)
                    files.add(target)
                    pending.append(target)
        (dest / "files.txt").write_text("".join(f"{path.relative_to(repo).as_posix()}\n"
                                               for path in sorted(files)))
        print(f"{job}: {len(files)} files, {sum(path.stat().st_size for path in files)} bytes", flush=True)
    python = shutil.which(Path(sys.executable).name) or sys.executable
    return subprocess.call([python, HERE.parent / "knc_lint", *sorted(lint)]) if lint else 0


if __name__ == "__main__":
    sys.exit(main())
