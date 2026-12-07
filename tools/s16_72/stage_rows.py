"""Build the KNC worker-count check with the slot 1 Fortran compiler."""

from pathlib import Path
import subprocess

from stage import COMPILER, ROOT, SHARED, STAGE, TOOLCHAIN


def main():
    work = ROOT / ".scratch"
    work.mkdir(exist_ok=True)
    slot = SHARED / "gcc-build/gcc"
    fixture = SHARED / "gcc/gcc/testsuite/gfortran.dg/knc-parloops-row-scratch.f90"
    installed = str(COMPILER / "bin/k1om-mpss-linux-")
    driver = [slot / "gfortran", "-B" + str(slot) + "/", "-O3", "-march=knc"]

    def run(*args):
        subprocess.run(args, cwd=work, check=True)

    run(*driver, "-cpp", "-Dsmooth_rows=serial_rows", "-c", fixture, "-o", "row-serial.o")
    run(*driver, "-ftree-parallelize-loops", "-fdump-tree-parloops2-details=row.parloops2",
        "-c", fixture, "-o", "row-private.o")
    dump = (work / "row.parloops2").read_text()
    if dump.count("parallelizing outer loop") != 1 or "privatizing 1 row scratch" not in dump:
        raise SystemExit("missing outer loop with worker-private scratch in .scratch/row.parloops2")
    run(installed + "gcc", "-O3", "-march=knc", "-fopenmp", "-c",
        Path(__file__).resolve().with_name("row-exact.c"), "-o", "row-exact.o")
    sysroot = TOOLCHAIN / "sysroot"
    run(installed + "gfortran", "-fopenmp", "-Wl,--wrap=GOMP_parallel", "-Wl,-rpath,$ORIGIN",
        *(f"-Wl,-rpath-link,{sysroot / d}" for d in ("lib64", "usr/lib64")),
        "row-serial.o", "row-private.o", "row-exact.o", "-o", STAGE / "row-exact")


if __name__ == "__main__":
    main()
