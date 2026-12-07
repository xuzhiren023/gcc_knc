#!/usr/bin/env python3
"""S15-94: stage the card job that times process start with and without libgomp.

python tools/s15_94.py stage   builds .work/_shared/S15-94/s15_94_probe.c four ways with the slot's compiler into
.work/_shared/S15-94/card/ (e0 no extra library, ept libpthread and libdl only, egomp -fopenmp,
epar -ftree-parallelize-loops=60), ships the slot's libgomp.so.1, lints, and prints the card_run line.
python tools/s15_94.py ab      stages the before/after job in .work/_shared/S15-94/ab/: libgomp A (the
knc build, saved as .work/_shared/S15-94/libgomp_a.so.1) and B (the slot's build tree), alternating per row:
the empty programs, S15-83's Q1 and Q4 serial and par60 binaries, S15-85's pstl_probe region costs, and
.work/_shared/S15-94/knc_place_check.c's places and initial-thread view (5 environments, queries first and a default team
first) and OMP_DISPLAY_ENV=verbose, compared A against B.
"""
import os
import shutil
import subprocess
import sys
from pathlib import Path

import storage

ROOT = Path(__file__).resolve().parent.parent
SHARED = ROOT.parent / '_shared' if ROOT.parent.name == '.work' else ROOT / '.work/_shared'
SLOT = storage.gcc_slot()
PREFIX = SHARED / ('gcc-knc-16.2.0' + ('' if SLOT == '1' else '-' + SLOT))
CARD = SHARED / 'S15-94/card'
REL = '.work/_shared/S15-94/card/'
ARMS = {'e0': [], 'ept': ['-Wl,--no-as-needed', '-lpthread', '-ldl', '-Wl,--as-needed'],
        'egomp': ['-fopenmp'], 'epar': ['-O3', '-ftree-parallelize-loops=60']}

RUN = r'''#!/bin/sh
# S15-94 card job (tools/s15_94.py stage): start cost of an empty program with and without libgomp.
cd "$(dirname "$0")" || exit 2
export LD_LIBRARY_PATH=$PWD
echo "S94J start uname=$(uname -r)"
./e0 steps 7
for b in e0 ept egomp epar; do ./e0 launch 21 ./$b || echo "S94 FAIL launch $b"; done
for e in OMP_PROC_BIND=false GOMP_SPINCOUNT=1000 MALLOC_ARENA_MAX=8; do
  echo "S94E env=$e"; env "$e" ./e0 launch 21 ./egomp
done
echo "S94E env=all3"; env OMP_PROC_BIND=false GOMP_SPINCOUNT=1000 MALLOC_ARENA_MAX=8 ./e0 launch 21 ./egomp
for b in e0 egomp; do echo "S94L $b"; LD_DEBUG=statistics ./$b > ld.txt 2>&1; echo "rc=$?"; grep -i -e time -e reloc ld.txt; done
echo "S94J done"
'''


AB = SHARED / 'S15-94/ab'
REL_AB = '.work/_shared/S15-94/ab/'
Q = SHARED / 'S15-83/card'
RT = ('libgcc_s.so.1', 'libstdc++.so.6', 'libgfortran.so.5')
RUN_AB = r'''#!/bin/sh
# S15-94 card job (tools/s15_94.py ab): libgomp A (knc) against B (first-use card reads), alternating.
cd "$(dirname "$0")" || exit 2
mkdir -p a b && cp libgomp_a.so.1 a/libgomp.so.1 && cp libgomp_b.so.1 b/libgomp.so.1 || exit 1
echo "S94J start uname=$(uname -r)"
row() { n=$1; shift; for l in a b; do echo "S94AB lib=$l"; env LD_LIBRARY_PATH=$PWD/$l:$PWD "$@" ./e0 launch $n "$p"; done; }
for p in ./e0 ./ept ./egomp ./epar; do row 21; done
p=./egomp; row 21 OMP_PROC_BIND=false
for p in ./q1-ser ./q1-par60 ./q4-ser ./q4-par60; do row 11; done
for l in a b; do echo "S94P lib=$l"; LD_LIBRARY_PATH=$PWD/$l ./pstl_probe; done
for e in default OMP_PROC_BIND=false OMP_PLACES=threads,OMP_PROC_BIND=spread OMP_NUM_THREADS=60 GOMP_KNC_THREADS_PER_CORE=2; do
  case $e in default) set -- ;; *) set -- $(echo "$e" | tr , ' ') ;; esac
  for m in queries region; do
    for l in a b; do env LD_LIBRARY_PATH=$PWD/$l "$@" ./place_check $m > place_$l.txt || echo "S94 FAIL place_check $l"; done
    if cmp -s place_a.txt place_b.txt; then s=1; else s=0; fi
    echo "S94C env=$e first=$m lines=$(wc -l < place_b.txt) same=$s $(grep '^init' place_b.txt)"
    [ $s = 1 ] || diff place_a.txt place_b.txt | head -10
  done
  for l in a b; do env LD_LIBRARY_PATH=$PWD/$l "$@" OMP_DISPLAY_ENV=verbose ./place_check queries > disp_$l.txt 2>&1; done
  if cmp -s disp_a.txt disp_b.txt; then s=1; else s=0; fi
  echo "S94D env=$e lines=$(wc -l < disp_b.txt) same=$s"; [ $s = 1 ] || diff disp_a.txt disp_b.txt | head -10
done
echo "S94J done"
'''


def ab():
    AB.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ, PATH=str(SHARED / 'toolchain/cygwin/bin') + os.pathsep + os.environ['PATH'])
    for arm in ARMS:
        shutil.copyfile(CARD / arm, AB / arm)
    subprocess.run([str(PREFIX / 'bin/k1om-mpss-linux-gcc'), '-O2', '-fopenmp', '-static-libgcc',
                    str(SHARED / 'S15-94/knc_place_check.c'), '-o', str(AB / 'place_check')], env=env, check=True)
    subprocess.run([sys.executable, str(ROOT / 'tools/knc_lint'), str(AB / 'place_check')], check=True)
    for q in ('Q1', 'Q4'):
        for arm in ('ser', 'par60'):
            shutil.copyfile(Q / q / ('bin.knc-' + arm), AB / ('%s-%s' % (q.lower(), arm)))
    for lib in RT:
        shutil.copyfile(Q / 'Q4' / ('knc@' + lib), AB / lib)
    shutil.copyfile(SHARED / 'S15-86/pstl_probe', AB / 'pstl_probe')
    shutil.copyfile(SHARED / 'S15-94/libgomp_a.so.1', AB / 'libgomp_a.so.1')
    shutil.copyfile(SHARED / storage.GCC_SLOTS[SLOT][1] / 'k1om-mpss-linux/libgomp/.libs/libgomp.so.1.0.0',
                    AB / 'libgomp_b.so.1')
    (AB / 'run.sh').write_text(RUN_AB, newline='\n')
    files = list(ARMS) + ['place_check', 'q1-ser', 'q1-par60', 'q4-ser', 'q4-par60', 'pstl_probe',
                          'libgomp_a.so.1', 'libgomp_b.so.1'] + list(RT)
    (AB / 'files.txt').write_text(''.join(REL_AB + f + '\n' for f in files), newline='\n')
    print('python tools/card_run --benchmark --threads 240 --timeout 1800 --file-list %sfiles.txt %srun.sh'
          % (REL_AB, REL_AB))


def stage():
    CARD.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ, PATH=str(SHARED / 'toolchain/cygwin/bin') + os.pathsep + os.environ['PATH'])
    gcc = [str(PREFIX / 'bin/k1om-mpss-linux-gcc'), '-O2', '-std=gnu11', '-static-libgcc',
           '-I' + str(SHARED / ('gcc' if SLOT == '1' else 'gcc-' + SLOT) / 'libgomp/config/linux/knc'),
           str(SHARED / 'S15-94/s15_94_probe.c')]
    for arm, extra in ARMS.items():
        subprocess.run(gcc + extra + ['-o', str(CARD / arm)], env=env, check=True)
    shutil.copyfile(PREFIX / 'k1om-mpss-linux/lib64/libgomp.so.1.0.0', CARD / 'libgomp.so.1')
    subprocess.run([sys.executable, str(ROOT / 'tools/knc_lint')] + [str(CARD / a) for a in ARMS], check=True)
    (CARD / 'run.sh').write_text(RUN, newline='\n')
    (CARD / 'files.txt').write_text(''.join(REL + f + '\n' for f in list(ARMS) + ['libgomp.so.1']), newline='\n')
    print('python tools/card_run --benchmark --threads 240 --timeout 900 --file-list %sfiles.txt %srun.sh' % (REL, REL))


if __name__ == '__main__':
    if sys.argv[1:] not in (['stage'], ['ab']):
        sys.exit(__doc__)
    stage() if sys.argv[1] == 'stage' else ab()
