#!/usr/bin/env python3
"""S15-44: stage the mechanism check of docs/research/s15-44-density-param.md (lead runs it; no card job here).

Builds tools/s15_44/show.c with the installed gcc-knc-16.2.0-4 (the compiler of the S15-28 binaries), lints it,
and writes one file list per unit that reuses S15-28's `tpc1` A/B binaries unchanged
(A = -mphinix, B = -mphinix --param=knc-threads-per-core=1). Prints the card_run lines.

  python3 tools/s15_44/stage.py
"""
import subprocess
import sys
from pathlib import Path

TOOLS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TOOLS))
import corpus  # noqa: E402

SHARED = corpus.SHARED
OUT = SHARED / 'S15-44' / 'card'
PREFIX4 = SHARED / 'gcc-knc-16.2.0-4'
TPC1 = SHARED / 'S15-28' / 'card' / 'tpc1'
RUNTIME = SHARED / 'S15-28' / 'card' / 'runtime'
UNITS = {'STREAM': [], 'NPB-MG': ['libgcc_s.so.1', 'libgfortran.so.5']}
SECONDS = {'STREAM': 10, 'NPB-MG': 23}  # S15-28 tpc1 medians, rounded up
REPS = 2


def root():
    return corpus.ROOT.parent.parent if corpus.ROOT.parent.name == '.work' else corpus.ROOT


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    show = OUT / 'show'
    subprocess.run([str(PREFIX4 / 'bin/k1om-mpss-linux-gcc'), '-O2', '-std=gnu99', str(TOOLS / 's15_44/show.c'),
                    *corpus.link_paths(), '-o', str(show)], check=True)
    subprocess.run([sys.executable, str(TOOLS / 'knc_lint'), str(show)], check=True)
    for unit, libs in UNITS.items():
        files = [TPC1 / unit / 'workload.A', TPC1 / unit / 'workload.B'] + [RUNTIME / lib for lib in libs]
        missing = [f for f in files if not f.is_file()]
        if missing:
            raise SystemExit('missing: %s' % missing)
        lst = OUT / (unit + '.files.txt')
        lst.write_text(''.join(f.relative_to(root()).as_posix() + '\n' for f in files), newline='\n')
        timeout = int(2 * REPS * SECONDS[unit] * 1.5 + 120)
        print('python tools/card_run --benchmark --threads 1 --timeout %d --file-list %s %s %d ./workload.A ./workload.B'
              % (timeout, lst.relative_to(root()).as_posix(), show.relative_to(root()).as_posix(), REPS))


if __name__ == '__main__':
    main()
