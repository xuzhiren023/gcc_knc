"""Stage S15-11 on the host: build and lint the huge-page probe and write the card list.

    python tools/s15_11/stage.py

Output: .work/_shared/S15-11/hugeprobe.mic, README.md, src/.  Never launches a card job.
Compiler: the installed GCC-KNC (.work/_shared/gcc-knc-16.2.0), -O2 -march=knc.
Model and predictions: docs/research/s15-11-huge-pages.md.
"""
import os
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
SHARED = ROOT.parent / '_shared' if ROOT.parent.name == '.work' else ROOT / '.work/_shared'
OUT = SHARED / 'S15-11'
GCC = SHARED / 'gcc-knc-16.2.0/bin/k1om-mpss-linux-gcc.exe'
SYSROOT = SHARED / 'toolchain/sysroot'
FLAGS = ['-O2', '-march=knc', '-std=gnu11', '-Wall', '-Wextra', '-Werror', '-pthread']
LINK = ['-Wl,-rpath-link,' + str(SYSROOT / 'lib64'), '-Wl,-rpath-link,' + str(SYSROOT / 'usr/lib64'), '-lrt']
PROBE = '.work/_shared/S15-11/hugeprobe.mic'


def env():
    e = dict(os.environ)
    e['PATH'] = str(SHARED / 'toolchain/cygwin/bin') + os.pathsep + e['PATH']
    return e


def sh(cmd):
    print('+', ' '.join(map(str, cmd)), flush=True)
    subprocess.run(list(map(str, cmd)), check=True, env=env())


README = """# S15-11 card list: 2 MiB pages for data (TLB reach)

Lead only. Host-built and linted; no card job has been run. Run each line from the main checkout root, in this
order (facts first: it says whether the 2 MiB cells of the timed jobs can be valid without any OS change).
Program: `{probe}` (sources `src/`, rebuilt by `python tools/s15_11/stage.py`). Clock: rdtsc ticks
per thread plus CLOCK_MONOTONIC_RAW. Model and predictions: `docs/research/s15-11-huge-pages.md`.
Nothing here changes a card setting. A 2 MiB cell counts only when `/proc/self/smaps` shows the whole region on
2 MiB pages (`BACKING 2m-...-verified`); otherwise the cell prints `INVALID` and is never replaced by small pages.
Total: about 1.5 min of card time, ceiling 9 min.

### facts

What MPSS 3.8.6 gives a user program: THP and hugetlb settings, hugetlbfs mounts, and the actual backing of a
64 MiB malloc (F1), PolyBench's posix_memalign(4096) of one 2 MiB matrix (F2), a plain mmap (F3), a 2 MiB-aligned
mmap with no advice (F4), aligned plus MADV_HUGEPAGE (F5), explicit MAP_HUGETLB (F6) and a static .bss array (F7),
then F1/F3/F7 again after 12 s for khugepaged. Not timed; allocates about 400 MiB.

`python tools/card_run --threads 4 --timeout 120 {probe} facts`

Decision rule: read `SUMMARY facts`. hugetlb=YES: 2 MiB pages are available with no OS change through MAP_HUGETLB
(on MPSS 3.8.6 the boot line's huge_page=1 reserves 1024 pages and allows 7757 overcommit; S15-11 facts 2026-11-18);
the timed jobs use it, and a runtime path builds on it. thp_madvise / thp_fault_aligned are recorded only: THP backed
nothing on 2.6.38.8+mpss3.8.6, so no THP-based path. hugetlb=NO (another image without the pool): the 2 MiB cells will
be INVALID; run column and streams anyway for the 4 KiB baseline, and send the owner the proposal below. F2 huge share 0 with thp_fault_aligned=YES confirms that THP 'always' alone gives PolyBench
nothing (its arrays are 4 KiB-aligned mmaps, never covering an aligned 2 MiB range). F7 above 0.9 means static
arrays (STREAM, NPB) already get 2 MiB pages under THP, equally for the donor and GCC-KNC builds.
Changes: S15-11 decision inputs only: which runtime path a follow-up can use (THP madvise needs no root; hugetlb needs the owner).
Expected card time: about 20 s (12 s of it the khugepaged wait); ceiling 120 s.

### column

Serial strided column walk, the matrix-build loop of the PolyBench cholesky/ludcmp initialisation
(b[r][s] += a[r][t]*a[s][t], 512x512 doubles, 16 t steps = 4.2 M iterations; every iteration reads a new 4 KiB
page). Built twice by GCC-KNC -O2: with its default prefetches (`pf`, the units' own code shape: eight
vprefetch0/1 per eight rows) and with -fno-prefetch-loop-arrays (`nopf`). 4 KiB vs 2 MiB pages, three rotations.

`python tools/card_run --benchmark --threads 4 --timeout 120 {probe} column`

Decision rule: read `SUMMARY column` (minimum of three reps). Model: ticks_4k about 100 (the units' measured init
rate), ticks_2m about 71 (one page walk of 28.7 ticks, C4, removed per iteration), saving_per_access 29, range
20-38. Saving >= 15 ticks on `pf`: TLB reach is the init mechanism (S15-11 measured 18.2, ratio 1.195; predicts
cholesky 1.19x, ludcmp 1.15x). Saving < 5 ticks: the init loop is bound by memory/L2 sets, not translation. Lead
ruling 2026-11-18: this is init code and cannot carry the serial-score go alone; the go for the MAP_HUGETLB
allocator path rests on streams, with the result on the labelled runtime/OpenMP panel. ticks_4k outside 80-120: the probe does not reproduce the program's loop;
use the ratio, not the absolute ticks. `check` must be equal across pages (RESULT PASS).
Changes: secondary row for the follow-up (large allocations on MAP_HUGETLB pages in the GCC-KNC runtime); updates
the 2 MiB rows proposed for knc-machine.yaml.
Expected card time: about 10 s (12 timed cells of 0.25-0.35 s, setup); ceiling 120 s.

### streams

Many-stream kernel (out[i] = sum of 28 weighted input streams, 64-byte vector FMA with memory operands) on every
granted core at 1, 2 and 4 threads per core (one pinned thread per logical CPU, siblings from
thread_siblings_list), 29 streams (WRF-like) and an 8-stream control, in two regimes: `l2` (2 KiB per stream, no
prefetch; 29 x 4 threads stay inside the 512 KiB L2) and `mem` (64 KiB per stream, vprefetch0 at 8 and vprefetch1
at 32 lines; from memory). 4 KiB vs 2 MiB pages; each thread's streams sit in its own 2 MiB slot. Three rotations.

`python tools/card_run --benchmark --threads 240 --timeout 300 {probe} streams`

Decision rule: ratio = ticks_per_iter_median(4k) / (2m), per (regime, streams, tpc), median of three reps.
Model (l2, 29 streams): 29/58/116 small pages per core at 1/2/4 threads against 64 entries, so ratio about 1.00 at
tpc 1, 1.00-1.10 at tpc 2, 1.1-1.4 at tpc 4; the 8-stream control 1.00 everywhere (32 pages at tpc 4). TLB reach
limits many-stream loops if l2 29/tpc4 >= 1.10 while 8-stream and tpc1 stay <= 1.03. mem: 1.00-1.08 predicted;
mem 29/tpc4 > 1.15 means prefetches lose their effect on small pages (dropped or stalled on a TLB miss), a
stronger case for the OpenMP runtime path. Any `check=FAIL` voids the cell.
Changes: whether a libgomp/OpenMP huge-page path (OpenMP side tracks; M5 scores serial) gets a ticket, and
whether WRF's 2-threads-per-core preference is TLB reach.
Expected card time: about 1 min (72 cells of 0.1-0.5 s, 960 MiB touched); ceiling 300 s.

## Read-only card facts

Optional, from a card shell (the facts job prints the same):

```sh
uname -r
cat /sys/kernel/mm/transparent_hugepage/enabled /sys/kernel/mm/transparent_hugepage/defrag
cat /proc/sys/vm/nr_hugepages /proc/sys/vm/nr_overcommit_hugepages
grep -i huge /proc/meminfo
grep huge /proc/mounts
```

## Proposal for the owner (root, not run)

Only if facts says hugetlb=NO (not needed on MPSS 3.8.6 as booted 2026-11-18). On-demand 2 MiB pages, nothing reserved until a program asks,
freed on exit, lost at the next card reboot (the owner set 4096 on 2026-11-11 under MPSS 3.7.1):

```sh
echo 512 > /proc/sys/vm/nr_overcommit_hugepages    # up to 1 GiB of 2 MiB pages on demand; 0 restores today's state
```

Then rerun column and streams with the source named: append ` hugetlb` to their card_run lines. No hugetlbfs
mount is needed (the probe uses MAP_HUGETLB). knc-boinc and PhiWeather would see the same pool.
"""


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    src = OUT / 'src'
    src.mkdir(exist_ok=True)
    for name in ('hugeprobe.c', 'column.c'):
        shutil.copyfile(HERE / name, src / name)
    obj = OUT / 'obj'
    obj.mkdir(exist_ok=True)
    sh([GCC, *FLAGS, '-DCOLFN=column_pf', '-c', HERE / 'column.c', '-o', obj / 'column_pf.o'])
    sh([GCC, *FLAGS, '-fno-prefetch-loop-arrays', '-DCOLFN=column_nopf', '-c', HERE / 'column.c',
        '-o', obj / 'column_nopf.o'])
    sh([GCC, *FLAGS, HERE / 'hugeprobe.c', obj / 'column_pf.o', obj / 'column_nopf.o', *LINK,
        '-o', OUT / 'hugeprobe.mic'])
    shutil.rmtree(obj)
    subprocess.run([sys.executable, str(ROOT / 'tools/knc_lint'), str(OUT / 'hugeprobe.mic')], check=True)
    with (OUT / 'README.md').open('w', encoding='utf8', newline='\n') as f:
        f.write(README.format(probe=PROBE))
    print('staged', OUT)


if __name__ == '__main__':
    main()
