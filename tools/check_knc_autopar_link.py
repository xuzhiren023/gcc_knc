"""Check KNC autopar dispatch and link the selector against both libgomp generations."""
import argparse
from pathlib import Path
import re
import subprocess
import tempfile


def check_dispatch(cc, sysroot, tmp):
    source = Path(__file__).resolve().parents[1] / "tests/t1/knc-autopar-workers.c"
    cases = (
        ("bare", ["-ftree-parallelize-loops"], 0),
        ("fixed", ["-ftree-parallelize-loops=15", "-mknc-adaptive-autopar"], 15),
    )
    for name, options, workers in cases:
        result = subprocess.run(
            [str(cc), "-B" + str(cc.parent) + "/", "--sysroot=" + str(sysroot),
             "-O3", "-march=knc", *options, "-fdump-tree-optimized=stderr",
             "-S", source, "-o", tmp / "dispatch.s"],
            text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        )
        if result.returncode:
            raise SystemExit(result.stdout)
        fork = rf"__builtin_GOMP_parallel \(stream_add\._loopfn\.\d+, [^,]+, {workers}, 0\);"
        if "GOMP_knc_autopar_" in result.stdout or not re.search(fork, result.stdout):
            raise SystemExit(f"{name} autopar: expected a constant dispatch request of {workers}")
        print(f"PASS {name} autopar dispatch request {workers}", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cc", required=True)
    parser.add_argument("--dispatch-cc", required=True, type=Path, help="xgcc from the slot being tested")
    parser.add_argument("--sysroot", required=True, type=Path)
    parser.add_argument("--libgcc", required=True, type=Path)
    parser.add_argument("--old-libgomp", required=True, type=Path)
    parser.add_argument("--new-libgomp", required=True, type=Path)
    parser.add_argument("--readelf", required=True)
    args = parser.parse_args()
    hook = "GOMP_knc_autopar_workers_v1"
    v2 = "GOMP_knc_autopar_workers_v2"
    version = "GOMP_KNC_1.0"
    with tempfile.TemporaryDirectory() as tmp:
        check_dispatch(args.dispatch_cc.resolve(), args.sysroot, Path(tmp))
        source = Path(tmp) / "caller.c"
        source.write_text("""extern unsigned GOMP_knc_autopar_workers
  (unsigned long long, unsigned, unsigned, unsigned);
extern unsigned GOMP_knc_autopar_choose
  (unsigned long long, unsigned, unsigned, unsigned, unsigned, unsigned long long, unsigned, unsigned);
extern void GOMP_parallel (void (*) (void *), void *, unsigned, unsigned);
static void body (void *arg) { (void) arg; }
int main (void)
{
  unsigned n = GOMP_knc_autopar_workers (65535, 24, 11, 0);
  n += GOMP_knc_autopar_choose (65535, 24, 11, 0, 0, 0, 0, 1);
  GOMP_parallel (body, (void *) 0, n, 0);
  return 0;
}
""")
        for library, old in ((args.old_libgomp, True), (args.new_libgomp, False)):
            binary = Path(tmp) / "caller"
            subprocess.run([args.cc, "--sysroot=" + str(args.sysroot), source,
                            args.libgcc, library, "-Wl,-rpath-link," + str(args.sysroot / "lib64"),
                            "-o", binary], check=True)
            elf = subprocess.check_output([args.readelf, "-Wd", "-r", "-V", "--dyn-syms",
                                           binary], text=True)
            if "Shared library: [libgomp.so.1]" not in elf or "GOMP_parallel@GOMP_4.0" not in elf:
                raise SystemExit(f"{library}: missing existing libgomp dependency or dispatch")
            if old:
                if v2 in elf or version in elf or hook + "@" in elf or re.search(r"GLOBAL\s+DEFAULT\s+UND\s+" + hook, elf):
                    raise SystemExit(f"{library}: link against the old runtime requires the selector")
            else:
                for symbol in (hook, v2):
                    if not re.search(r"WEAK\s+DEFAULT\s+UND\s+" + symbol + "@" + re.escape(version) + r"\b", elf):
                        raise SystemExit(f"{library}: expected weak {symbol} at {version}")
            print(f"PASS selector link against {library}", flush=True)


if __name__ == "__main__":
    main()
