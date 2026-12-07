#!/usr/bin/env python3
"""S15-84: C++17 parallel algorithms on libgomp threads (an OpenMP backend for libstdc++'s PSTL).

--install copies contrib/knc-pstl/parallel_backend_omp.h into this lane's prefix and makes its c++config.h
select it under -fopenmp when TBB is absent (s7_09_checks.py install reruns it); GCC 16 ships no OpenMP
backend. --stage builds tools/knc_pstl_check.cc and writes the lead's card job to .work/_shared/S15-84/card.
--stage-moves (S15-89) builds that check and tools/knc_pstl_moves.cc against this worktree's backend header.
"""
import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys

import storage

ROOT = Path(__file__).resolve().parent.parent
SHARED = (ROOT.parent.parent if ROOT.parent.name == '.work' else ROOT) / '.work/_shared'
PREFIX = SHARED / ('gcc-knc-16.2.0' + ('' if storage.gcc_slot() == '1' else '-' + storage.gcc_slot()))
INCLUDE = PREFIX / 'k1om-mpss-linux/include/c++/16.2.0'
CARD = SHARED / 'S15-84/card'
SMALL = SHARED / 'S15-85/card'
MOVES = SHARED / 'S15-89/card'
OLD = '#  define _PSTL_PAR_BACKEND_TBB\n# else\n'
NEW = ('#  define _PSTL_PAR_BACKEND_TBB\n'
       '# elif defined(_OPENMP) && (!defined(_GLIBCXX_USE_OPENMP_PAR_BACKEND) || _GLIBCXX_USE_OPENMP_PAR_BACKEND)\n'
       '#  define _PSTL_PAR_BACKEND_OPENMP // GCC-KNC S15-84: pstl/parallel_backend_omp.h\n# else\n')
RUN = '''#!/bin/sh
# S15-84 card check (tools/knc_pstl.py --stage): par against seq at 60 and 240 threads.
# Expected: every line match=1 and "S15-84 PASS" for each N; exit 0.
export LD_LIBRARY_PATH=.
st=0
for n in 1000000 10000000 100000000; do
  ./pstl_check $n 60,240 || st=1
done
exit $st
'''
RUN_SMALL = '''#!/bin/sh
# S15-85 card job (tools/knc_pstl.py --stage-small): default KNC environment, then spread+threads.
# old = S15-84 header, new = S15-85 header; the libgomp is the staged one (S15-20 parking).
export LD_LIBRARY_PATH=.
for b in old new; do echo "== small $b"; ./pstl_small_$b 60,240 1,16,256,4096,65536; done
echo "== probe default"; ./pstl_probe
echo "== probe spread+threads"; OMP_PLACES=threads OMP_PROC_BIND=spread ./pstl_probe
for n in 1000000 100000000; do echo "== check new $n"; ./pstl_check_new $n 60,240 || exit 1; done
echo "S15-85 JOB DONE"
'''

RUN_MOVES = '''#!/bin/sh
# S15-89 card job (tools/knc_pstl.py --stage-moves): this worktree's backend header, 60 and 240 threads.
# Expected: every check line match=1 and "S15-84 PASS"; every moves line bad=0 and "S15-89 PASS"; exit 0.
export LD_LIBRARY_PATH=.
st=0
for n in 1000000 10000000; do
  echo "== check $n"; ./pstl_check $n 60,240 || st=1
done
echo "== moves 1000000"; ./pstl_moves 1000000 3 60,240 || st=1
echo "== moves 10000000"; ./pstl_moves 10000000 1 60,240 || st=1
echo "S15-89 JOB DONE st=$st"
exit $st
'''


def install():
    config = INCLUDE / 'k1om-mpss-linux/bits/c++config.h'
    text = config.read_text()
    if NEW not in text:
        if text.count(OLD) != 1:
            print('FAIL %s: PSTL backend block not found' % config)
            return 1
        config.write_text(text.replace(OLD, NEW), newline='\n')
    shutil.copyfile(ROOT / 'contrib/knc-pstl/parallel_backend_omp.h', INCLUDE / 'pstl/parallel_backend_omp.h')
    print('PASS OpenMP PSTL backend installed into ' + str(PREFIX))
    return 0


def stage_small(libgomp=None):
    """Builds old/new small, the probe and the new check; the new ones see a copy of the prefix's pstl headers
    with this worktree's backend (the prefix itself is not touched)."""
    SMALL.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ, PATH=str(SHARED / 'toolchain/cygwin/bin') + os.pathsep + os.environ['PATH'])
    inc = SMALL / 'inc'
    shutil.rmtree(inc, ignore_errors=True)
    shutil.copytree(INCLUDE / 'pstl', inc / 'pstl')
    shutil.copyfile(ROOT / 'contrib/knc-pstl/parallel_backend_omp.h', inc / 'pstl/parallel_backend_omp.h')
    gxx = [str(PREFIX / 'bin/k1om-mpss-linux-g++'), '-std=c++17', '-O3', '-fopenmp', '-static-libstdc++', '-static-libgcc']
    for src, out, extra in (('knc_pstl_small', 'pstl_small_old', []), ('knc_pstl_small', 'pstl_small_new', ['-I' + str(inc)]),
                            ('knc_pstl_probe', 'pstl_probe', []), ('knc_pstl_check', 'pstl_check_new', ['-I' + str(inc)])):
        subprocess.run(gxx + extra + [str(ROOT / 'tools' / (src + '.cc')), '-o', str(SMALL / out)], env=env, check=True)
    shutil.copyfile(Path(libgomp) if libgomp else PREFIX / 'k1om-mpss-linux/lib64/libgomp.so.1.0.0', SMALL / 'libgomp.so.1')
    (SMALL / 'run.sh').write_text(RUN_SMALL, newline='\n')
    rel = '.work/_shared/S15-85/card/'
    (SMALL / 'files.txt').write_text(''.join(rel + f + '\n' for f in
                                             ('pstl_small_old', 'pstl_small_new', 'pstl_probe', 'pstl_check_new', 'libgomp.so.1')), newline='\n')
    print('python tools/card_run --benchmark --threads 240 --timeout 3000 --file-list %sfiles.txt %srun.sh'
          ' > %sout.txt 2>&1' % (rel, rel, rel))
    return 0


def stage_moves():
    """The S15-84 check and the S15-89 moves check, both seeing a copy of the prefix's pstl headers with this
    worktree's backend (the prefix itself is not touched); libgomp from the slot-1 prefix."""
    MOVES.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ, PATH=str(SHARED / 'toolchain/cygwin/bin') + os.pathsep + os.environ['PATH'])
    inc = MOVES / 'inc'
    shutil.rmtree(inc, ignore_errors=True)
    shutil.copytree(INCLUDE / 'pstl', inc / 'pstl')
    shutil.copyfile(ROOT / 'contrib/knc-pstl/parallel_backend_omp.h', inc / 'pstl/parallel_backend_omp.h')
    gxx = [str(PREFIX / 'bin/k1om-mpss-linux-g++'), '-std=c++17', '-O3', '-fopenmp', '-static-libstdc++',
           '-static-libgcc', '-I' + str(inc)]
    for src, out, extra in (('knc_pstl_check', 'pstl_check', []),
                            ('knc_pstl_moves', 'pstl_moves', ['-I' + str(inc / 'pstl')])):
        subprocess.run(gxx + extra + [str(ROOT / 'tools' / (src + '.cc')), '-o', str(MOVES / out)], env=env, check=True)
    shutil.copyfile(SHARED / 'gcc-knc-16.2.0/k1om-mpss-linux/lib64/libgomp.so.1.0.0', MOVES / 'libgomp.so.1')
    (MOVES / 'run.sh').write_text(RUN_MOVES, newline='\n')
    rel = '.work/_shared/S15-89/card/'
    (MOVES / 'files.txt').write_text(''.join(rel + f + '\n' for f in ('pstl_check', 'pstl_moves', 'libgomp.so.1')),
                                     newline='\n')
    print('python tools/card_run --benchmark --threads 240 --timeout 3000 --file-list %sfiles.txt %srun.sh'
          ' > %sout.txt 2>&1' % (rel, rel, rel))
    return 0


def stage():
    CARD.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ, PATH=str(SHARED / 'toolchain/cygwin/bin') + os.pathsep + os.environ['PATH'])
    subprocess.run([str(PREFIX / 'bin/k1om-mpss-linux-g++'), '-std=c++17', '-O3', '-fopenmp', '-static-libstdc++',
                    '-static-libgcc', str(ROOT / 'tools/knc_pstl_check.cc'), '-o', str(CARD / 'pstl_check')],
                   env=env, check=True)
    shutil.copyfile(PREFIX / 'k1om-mpss-linux/lib64/libgomp.so.1.0.0', CARD / 'libgomp.so.1')
    (CARD / 'run.sh').write_text(RUN, newline='\n')
    rel = '.work/_shared/S15-84/card/'
    (CARD / 'files.txt').write_text(rel + 'pstl_check\n' + rel + 'libgomp.so.1\n', newline='\n')
    print('python tools/card_run --benchmark --threads 240 --timeout 1800 --file-list %sfiles.txt %srun.sh'
          ' > %sout.txt 2>&1' % (rel, rel, rel))
    return 0


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--install', action='store_true')
    parser.add_argument('--stage', action='store_true')
    parser.add_argument('--stage-small', action='store_true')
    parser.add_argument('--stage-moves', action='store_true')
    parser.add_argument('--libgomp', help='libgomp.so file to stage with the S15-85 job')
    args = parser.parse_args()
    sys.exit((install() if args.install else 0) or (stage() if args.stage else 0)
             or (stage_small(args.libgomp) if args.stage_small else 0) or (stage_moves() if args.stage_moves else 0))
