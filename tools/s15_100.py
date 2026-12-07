"""Host and staging commands for the exact FP64 division experiment."""
import argparse
import os
from pathlib import Path
import subprocess


ROOT = Path(__file__).resolve().parents[1]
SHARED = ROOT.parent / "_shared"
OUT = SHARED / "S15-100"
PREFIX = SHARED / "gcc-knc-16.2.0-5"
CYG = SHARED / "toolchain/cygwin/bin"
CROSS = SHARED / "toolchain/cross/bin"
CC = PREFIX / "bin/k1om-mpss-linux-gcc.exe"
FLAGS = ["-O3", "-march=knc", "-frounding-math", "-fsignaling-nans", "-ffp-contract=off"]


def run(*argv):
    env = dict(os.environ, PATH=os.pathsep.join(map(str, (CROSS, CYG, os.environ["PATH"]))))
    subprocess.run([str(a) for a in argv], check=True, env=env)


def compare(reference, candidate):
    offset = 0
    try:
        with reference.open("rb") as a, candidate.open("rb") as b:
            while True:
                left, right = a.read(65536), b.read(65536)
                if left != right:
                    index = next((i for i, pair in enumerate(zip(left, right))
                                  if pair[0] != pair[1]), min(len(left), len(right)))
                    print(f"S100V differ at={offset + index}")
                    return 1
                if not left:
                    break
                offset += len(left)
    except FileNotFoundError:
        print("S100V missing")
        return 1
    if not offset:
        print("S100V empty")
        return 1
    print(f"S100V same bytes={offset}")
    return 0


def census(loops):
    OUT.mkdir(exist_ok=True)
    source, output = {"rows": ("s15_100_loops.c", "stock.s"),
                      "flux": ("s15_100_flux.c", "flux.s")}[loops]
    if loops == "rows":
        run(CC, "-v")
    run(CC, *FLAGS, "-S", "-fopt-info-vec-all", ROOT / "tools" / source, "-o", OUT / output)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    cmp = sub.add_parser("cmp")
    cmp.add_argument("reference", type=Path)
    cmp.add_argument("candidate", type=Path)
    scan = sub.add_parser("census")
    scan.add_argument("loops", choices=("rows", "flux"), nargs="?", default="rows")
    args = parser.parse_args()
    if args.command == "cmp":
        return compare(args.reference, args.candidate)
    census(args.loops)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
