#!/usr/bin/env python3
"""Build and stage the serial Libxc crash diagnosis arms."""
import sys

from reach import build
from stage_ns import copy, main


JOBS = ("G3-O2", "G3-O0", "G3-O1", "G3-O2-novec")


def stage_binaries(args, job, dest):
    out = args.builds.resolve() / job
    status, _ = build(job, args.prior.resolve() / "src/libxc", out, args.compiler.resolve())
    if status:
        raise SystemExit(f"{job}: build exited {status}; see {out / 'build.log'}")
    copy(out / "build/examples/basic", dest, f"{job}.mic")
    copy(out / "build/libxc.so", dest, "libxc.so.15")


if __name__ == "__main__":
    sys.exit(main((*JOBS, "G3-gcc5"), lambda *_: None, stage_binaries, {"libxc.so.15"},
                  default_jobs=JOBS))
