"""Build the matched NPB 3.4.2 class-A pair with the installed KNC compiler."""

from pathlib import Path
import os
import re
import shutil
import subprocess


ROOT = Path(__file__).resolve().parents[2]
SHARED = ROOT.parent / "_shared"
NPB = SHARED / "S15-90/src/NPB3.4.2/NPB3.4-OMP"
CENSUS = SHARED / "S16-64"
COMPILER = SHARED / "gcc-knc-16.2.0-5"
TOOLCHAIN = SHARED / "toolchain"
BUILD = ROOT / ".scratch/mg"
STAGE = SHARED / "S16-72"


def preserve_serial_loop(source, routine, scratch, guard):
    """Generate a direct serial fallback and an outer-plane OpenMP version."""
    start = f"      if (timeron) call timer_start(T_{routine})\n"
    stop = f"      if (timeron) call timer_stop(T_{routine})"
    before, region = source.split(start)
    region, after = region.split(stop)
    directive, loop = region.split("\n", 1)
    private = f"private(i1,i2,i3,{scratch})"
    if directive != f"!!omp parallel do default(shared) {private} collapse(2)":
        raise ValueError(f"unexpected NPB {routine} loop")
    # The reference accumulates each four-term scratch sum in x87 precision
    # and rounds at its store. Outlining enabled packed binary64 additions
    # here, including in the fallback. Keep the output loop vectorizable.
    producer = "            do i1=1,n1\n"
    if loop.count(producer) != 1:
        raise ValueError(f"cannot locate {routine} scratch producer")
    loop = loop.replace(producer, "!GCC$ novector\n" + producer)
    return (before + start + f"      if ({guard}) then\n"
            + f"!$omp parallel do default(shared) {private} schedule(static)\n"
            + loop + "!$omp end parallel do\n      else\n" + loop + "      end if\n"
            + stop + after)


def stage_support():
    runtime = COMPILER / "k1om-mpss-linux/lib64"
    libraries = ("libgfortran.so.5", "libgomp.so.1", "libgcc_s.so.1")
    strip = TOOLCHAIN / "cross/bin/k1om-mpss-linux-strip"
    for name in libraries:
        subprocess.run([strip, "--strip-debug", "-o", STAGE / name, runtime / name], check=True)
    shutil.copyfile(CENSUS / "card/npb/tools/launch", STAGE / "launch")
    shutil.copyfile(Path(__file__).resolve().with_name("run.sh"), STAGE / "run.sh")
    payload = ("mg-serial", "mg-private", "launch", *libraries)
    (STAGE / "files.txt").write_text("".join(f".work/_shared/S16-72/{name}\n" for name in payload))


def main():
    BUILD.mkdir(parents=True, exist_ok=True)
    STAGE.mkdir(parents=True, exist_ok=True)
    os.chdir(BUILD)
    os.environ["PATH"] = os.pathsep.join(
        [str(TOOLCHAIN / "cross/bin"), str(TOOLCHAIN / "cygwin/bin"), os.environ["PATH"]]
    )
    params = CENSUS / "build/knc-ser/NPB-MG-large/obj/npbparams.h"
    if params.read_text().splitlines()[0].strip() != "! CLASS = A":
        raise ValueError(f"expected class A in {params}")
    shutil.copyfile(params, "npbparams.h")

    prefix = str(COMPILER / "bin/k1om-mpss-linux-")
    flags = ["-O3", "-march=knc", "-g", "-I.", "-I" + str(NPB / "common")]
    subprocess.run([prefix + "gcc", *flags, "-c", NPB / "common/wtime.c"], check=True)
    common = [NPB / "MG/mg_data.f90",
              *(NPB / "common" / name for name in ("timers.f90", "randi8.f90", "print_results.f90"))]
    subprocess.run([prefix + "gfortran", *flags, "-c", *common], check=True)
    objects = [f"{path.stem}.o" for path in common] + ["wtime.o"]
    sysroot = TOOLCHAIN / "sysroot"
    link = [f"-Wl,-rpath-link,{sysroot / directory}" for directory in ("lib64", "usr/lib64")]

    # Disable every upstream directive and conditional OpenMP source line in
    # both arms. Common support objects above are compiled serially.
    serial = re.sub(r"(?m)^([ \t]*)!\$", r"\1!!", (NPB / "MG/mg.f90").read_text())
    stop = "      call timer_stop(T_bench)\n"
    if serial.count(stop) != 1:
        raise ValueError("cannot locate end of the NPB timed region")
    serial = serial.replace(stop, stop + '''      write(*,'(A,2(1X,Z16.16))') 'Final norm bits', &
     &  transfer(rnm2,0_8), transfer(rnmu,0_8)
''')
    candidate = preserve_serial_loop(serial, "psinv", "r1,r2", "n3-2 >= 64")
    # Only the finest-level callers use distinct v and r fields. Every
    # intermediate same-cell v/r call goes through the original serial nest.
    candidate = preserve_serial_loop(candidate, "resid", "u1,u2", "k == lt .and. n3-2 >= 64")
    for name, source in (("serial", serial), ("private", candidate)):
        path = Path(f"mg-{name}.f90")
        path.write_text(source)
        binary = STAGE / f"mg-{name}"
        subprocess.run([prefix + "gfortran", *flags, "-fopenmp", path, *objects,
                        *link, "-lm", "-o", binary], check=True)
        print(f"class A {name}: {binary}", flush=True)

    stage_support()


if __name__ == "__main__":
    main()
