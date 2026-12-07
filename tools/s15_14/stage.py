"""Stage S15-14 on the host: build and lint the card checks of the large-allocation runtime.

    KNC_GCC_SLOT=4 python tools/s15_14/stage.py

Compiler: the lane's build-tree driver (gcc-build-N/gcc/xgcc), -O2 -march=knc; nothing is installed.
Output: .work/_shared/S15-14/ (README.md with the card lines, run.sh, allocprobe.mic, PB-*.{base,huge},
files-*.txt).  Never launches a card job.  Model: docs/research/s15-11-huge-pages.md.
"""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
import storage                                          # noqa: E402

SHARED = ROOT.parent / '_shared' if ROOT.parent.name == '.work' else ROOT / '.work/_shared'
OUT = SHARED / 'S15-14'
REL = '.work/_shared/S15-14'
BUILD = SHARED / storage.GCC_SLOTS[storage.gcc_slot()][1]
TC = SHARED / 'toolchain'
XGCC = BUILD / 'gcc/xgcc'
# forward slashes: collect2 hands a backslashed -B path to ld's plugin loader mangled
BASE = ['-B' + (BUILD / 'gcc').as_posix() + '/', '--sysroot=' + (TC / 'sysroot').as_posix(), '-O2', '-march=knc']
LINK = ['-Wl,-rpath-link,' + (TC / 'sysroot/lib64').as_posix(), '-Wl,-rpath-link,' + (TC / 'sysroot/usr/lib64').as_posix()]
PB = {'cholesky': 'linear-algebra/solvers/cholesky', 'ludcmp': 'linear-algebra/solvers/ludcmp'}
HELD_OUT = ('adi', 'durbin')


def env():
    e = dict(os.environ)
    e['PATH'] = os.pathsep.join([str(TC / 'cygwin/bin'), str(TC / 'cross/bin'), e['PATH']])
    return e


def sh(cmd, **kw):
    # forward slashes throughout: the Cygwin-built cc1 does not resolve #include "../x" next to a
    # backslashed source path
    cmd = [c.as_posix() if isinstance(c, Path) else str(c) for c in cmd]
    print('+', ' '.join(cmd), flush=True)
    subprocess.run(cmd, check=True, env=env(), **kw)


def lint(path):
    subprocess.run([sys.executable, str(ROOT / 'tools/knc_lint'), str(path)], check=True)


def polybench():
    """Only utilities and the two development programs; held-out members are never unpacked."""
    src = OUT / 'src'
    pb = src / 'polybench-c-4.2.1-beta'
    if not pb.exists():
        with tarfile.open(SHARED / 'corpus/polybench-c-4.2.1-beta.tar.gz') as package:
            members = [m for m in package.getmembers() if m.isfile()
                       and ('/utilities/' in m.name or any('/' + d + '/' in m.name for d in PB.values()))
                       and not any('/' + h in m.name for h in HELD_OUT)]
            package.extractall(src, members=members, filter='data')
    return pb


RUN_SH = """#!/bin/sh
# S15-14: run.sh [NAME=VALUE ...] PROGRAM [ARGS]: exports each NAME=VALUE and KNC_HUGE_ALLOC_REPORT=1
# (the runtime's one-line report at exit), then runs PROGRAM from this directory.
set -eu
export KNC_HUGE_ALLOC_REPORT=1
while [ $# -gt 0 ]; do
  case "$1" in
    *=*) export "$1"; shift ;;
    *) break ;;
  esac
done
exec "$@"
"""


CR = 'python tools/card_run'
F = '--file-list {rel}/files-%s.txt {rel}/run.sh'
README = """# S15-14 card list: large allocations on 2 MiB pages (-mknc-huge-alloc)

Lead only. Host-built and linted with the lane's build-tree compiler; no card job has been run. Run each line from
the main checkout root. Rebuild with `KNC_GCC_SLOT=4 python tools/s15_14/stage.py`. Nothing here changes a card
setting. `run.sh` sets `KNC_HUGE_ALLOC_REPORT=1`, so every program linked with the runtime prints one line on
stderr at exit: `KNC_HUGE_ALLOC blocks= pages_2m= live_at_exit= fallbacks= verified_2048kB=` (verified = blocks
whose mapping /proc/self/smaps showed at KernelPageSize 2048 kB when it was made). Programs: `allocprobe.mic`
(built with -mknc-huge-alloc; tools/s15_14/allocprobe.c, which reuses S15-11's probe), `PB-{{cholesky,ludcmp}}.base`
and `.huge` (corpus flags -O2 -march=knc, N=512; `.huge` adds -mknc-huge-alloc). Model and predictions:
docs/research/s15-11-huge-pages.md. Total: about 8.5 min of card time, ceiling 28 min.

Lead rulings 2026-11-19: only -mknc-huge-alloc links the runtime (no -fopenmp variant, no GOMP_KNC_HUGE_ALLOC);
the pool job (allocprobe.c still has it) is skipped; the lead runs the x86 check. WRF pairs wait for S15-02.

### blocks (every entry point)

`{cr} --threads 4 --timeout 120 {probe} ./allocprobe.mic blocks`

malloc, calloc, realloc (from NULL, growing from 1000 bytes), posix_memalign(4096), aligned_alloc(64) and
memalign(3000) at 2 MiB and 5 MiB + 3; smaps per block, alignment, offset inside the first 2 MiB page,
malloc_usable_size >= size, calloc zero, data kept through realloc to 2 MiB pages and back; 1 MiB stays on glibc.
Decision rule: `RESULT blocks PASS` and the KNC_HUGE_ALLOC line with blocks=14, verified_2048kB=14, fallbacks=0,
live_at_exit=0. Any BLOCK FAIL: the runtime does not do what the ticket says on the card; stop.
Expected card time: about 5 s; ceiling 120 s.

### fallback (mapping refused, glibc serves it)

`{cr} --threads 4 --timeout 120 {probe} ./allocprobe.mic fallback`

A 2 MiB malloc under an RLIMIT_AS that leaves 3 MiB: the 4 MiB MAP_HUGETLB mapping fails with ENOMEM (the limit
is checked before the hugetlb reservation), glibc's 2 MiB + 4 KiB mapping fits. Then the limit is restored and the
same request is on 2 MiB pages again.
Decision rule: `RESULT fallback PASS` (first block on 4 kB pages, a valid pointer, no message; second on 2048 kB)
and fallbacks=1, blocks=1 in the KNC_HUGE_ALLOC line.
Expected card time: about 2 s; ceiling 120 s.

### streams (S15-11 kernel, runtime-placed region)

`{cr} --benchmark --threads 240 --timeout 400 {probe} ./allocprobe.mic streams`

S15-11's streams job with a third page source per cell: `2m-alloc`, one malloc of ncpu x 2 MiB placed by the
runtime, beside `4k` and the hand-mapped `2m` of S15-11, rotated over three reps (108 cells).
Decision rule: `BACKING 2m-alloc-verified` (the whole region at 2048 kB) and RESULT streams3 PASS. Per (regime,
streams, tpc) take the median over the three reps of ticks_per_iter_median. Acceptance: mem 29/tpc4 and l2 29/tpc4
of `2m-alloc` within 10% of `2m` in the same run (S15-11's hand-mapped rates were 5599 and 5527 ticks); a cell
more than 10% slower is a finding against the runtime's placement. The 8-stream controls are recorded only: one
block keeps every thread's slot at the same offset, so they are not expected to differ from `2m`.
Expected card time: about 1.5 min (108 cells of 0.1-0.5 s, 1.4 GiB touched, 960 MiB of it on 2 MiB pages);
ceiling 400 s.

### PolyBench pairs (labelled runtime/OpenMP panel; ADR-0015 pairs)

`{cr} --benchmark --threads 4 --timeout 420 {pb} ./allocprobe.mic pairs 6 ./PB-cholesky.base ./PB-cholesky.huge`
`{cr} --benchmark --threads 4 --timeout 600 {pb} ./allocprobe.mic pairs 6 ./PB-ludcmp.base ./PB-ludcmp.huge`

Six pairs, alternating which binary goes first, each timed launch to exit; arrays.bin of every launch must equal
the first (RESULT pairs PASS). Each `.huge` launch prints a KNC_HUGE_ALLOC line: blocks=2 (the 512 x 512 matrix
and init_array's temporary, 2 MiB each), verified_2048kB=2, fallbacks=0; `.base` launches print none.
The probe's own line, last, shows blocks=0.
Model (S15-11, not measured on the units): base/huge = 1.19x for cholesky, 1.15x for ludcmp, from the column-walk
saving of 18.2 ticks per access. Ratio = median(base) / median(huge). Within 0.97-1.03: no effect on the unit
(then the init loop is not translation-bound here; record it). Report both on the runtime/OpenMP panel, never in
the serial median.
Expected card time: about 2.5 min (cholesky, 12 launches of about 11 s) and 4 min (ludcmp, about 18 s each);
ceilings 420 s and 600 s.
"""


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    obj = OUT / 'obj'
    obj.mkdir(exist_ok=True)
    sh([XGCC, *BASE, '--version'])
    flags = ['-std=gnu11', '-Wall', '-Wextra', '-Werror', '-pthread']
    s1511 = ROOT / 'tools/s15_11'
    sh([XGCC, *BASE, *flags, '-DCOLFN=column_pf', '-c', s1511 / 'column.c', '-o', obj / 'column_pf.o'])
    sh([XGCC, *BASE, *flags, '-fno-prefetch-loop-arrays', '-DCOLFN=column_nopf', '-c', s1511 / 'column.c',
        '-o', obj / 'column_nopf.o'])
    columns = [obj / 'column_pf.o', obj / 'column_nopf.o']
    probe = HERE / 'allocprobe.c'
    sh([XGCC, *BASE, *flags, '-mknc-huge-alloc', probe, *columns, *LINK, '-lrt', '-o', OUT / 'allocprobe.mic'])
    pb = polybench()
    support = ROOT / 'tools/corpus'
    for name, folder in PB.items():
        defs = ['-I' + (pb / 'utilities').as_posix(), '-DPOLYBENCH_DUMP_ARRAYS', '-DDATA_TYPE_IS_DOUBLE', '-DN=512']
        for variant, extra in (('base', []), ('huge', ['-mknc-huge-alloc'])):
            # relative: the Cygwin-built driver does not find an absolute C:/ -include file
            shutil.copyfile(support / 'polybench_capture.h', obj / 'polybench_capture.h')
            sh([XGCC, *BASE, *defs, '-include', 'polybench_capture.h', '-c',
                pb / folder / (name + '.c'), '-o', obj / 'benchmark.o'], cwd=obj)
            sh([XGCC, *BASE, *defs, *extra, obj / 'benchmark.o', pb / 'utilities/polybench.c',
                support / 'polybench_capture.c', *LINK, '-lm', '-o', OUT / ('PB-%s.%s' % (name, variant))])
    shutil.rmtree(obj)
    for elf in sorted(OUT.glob('*.mic')) + sorted(OUT.glob('PB-*')):
        lint(elf)
    (OUT / 'run.sh').write_text(RUN_SH, newline='\n')
    sh([TC / 'cygwin/bin/bash', '-n', OUT / 'run.sh'])
    lists = {'probe': ['allocprobe.mic'],
             'pb': ['allocprobe.mic', 'PB-cholesky.base', 'PB-cholesky.huge', 'PB-ludcmp.base', 'PB-ludcmp.huge']}
    for key, names in lists.items():
        (OUT / ('files-%s.txt' % key)).write_text(''.join('%s/%s\n' % (REL, n) for n in names), newline='\n')
    files = {key: F.format(rel=REL) % key for key in lists}
    (OUT / 'README.md').write_text(README.format(cr=CR, probe=files['probe'], pb=files['pb']),
                                   newline='\n')
    for path in OUT.iterdir():
        if path.is_file():
            path.chmod(0o755 if path.name.endswith(('.mic', '.sh', '.base', '.huge')) else 0o644)
    print('staged', OUT)


if __name__ == '__main__':
    main()
