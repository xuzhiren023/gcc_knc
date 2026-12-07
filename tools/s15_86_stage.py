#!/usr/bin/env python3
"""S15-86: stage the card job. A = slot 2's installed libgomp, B = slot 4's (the fix). The same
pstl_probe binary (S15-85's, which loads libgomp.so.1 from LD_LIBRARY_PATH) and knc_place_check run
on both, under the KNC default, spread+threads, close+threads and spread with no places. Prints the
card_run line. Nothing runs here."""
from pathlib import Path
import shutil
import subprocess

ROOT = Path(__file__).resolve().parents[1]
SHARED = ROOT.parent / '_shared' if ROOT.parent.name == '.work' else ROOT / '.work/_shared'
OUT = SHARED / 'S15-86'
LIB = 'k1om-mpss-linux/lib64/libgomp.so.1.0.0'
A = SHARED / 'gcc-knc-16.2.0-2' / LIB
B = SHARED / 'gcc-knc-16.2.0-4' / LIB
PROBE = SHARED / 'S15-85/card/pstl_probe'
GCC = SHARED / 'gcc-knc-16.2.0-4/bin/k1om-mpss-linux-gcc'

RUN = '''#!/bin/sh
# S15-86 card job: probe rows and thread places, libgomp A (slot 2) then B (slot 4, fix), per environment.
mkdir -p a b && cp libgomp_a.so.1 a/libgomp.so.1 && cp libgomp_b.so.1 b/libgomp.so.1 || exit 1
for e in default spread+threads close+threads spread+unset; do
  case $e in
    default) set -- ;;
    spread+threads) set -- OMP_PROC_BIND=spread OMP_PLACES=threads ;;
    close+threads) set -- OMP_PROC_BIND=close OMP_PLACES=threads ;;
    spread+unset) set -- OMP_PROC_BIND=spread ;;
  esac
  for l in a b; do
    echo "== probe $e lib=$l"; env LD_LIBRARY_PATH=$l "$@" ./pstl_probe
    env LD_LIBRARY_PATH=$l "$@" ./place_check > place_$l.txt || echo "S15-86 place_check failed lib=$l"
  done
  if cmp -s place_a.txt place_b.txt; then s=1; else s=0; fi
  echo "S15-86 places env=$e lines=$(wc -l < place_b.txt) same=$s"
  [ $s = 1 ] || diff place_a.txt place_b.txt | head -20
done
echo "S15-86 JOB DONE"
'''


def main():
    OUT.mkdir(exist_ok=True)
    subprocess.run([str(GCC), '-O2', '-fopenmp', '-static-libgcc', str(ROOT / 'tools/knc_place_check.c'),
                    '-o', str(OUT / 'place_check')], check=True)
    shutil.copyfile(A, OUT / 'libgomp_a.so.1')
    shutil.copyfile(B, OUT / 'libgomp_b.so.1')
    shutil.copyfile(PROBE, OUT / 'pstl_probe')
    (OUT / 'run.sh').write_text(RUN, newline='\n')
    rel = '.work/_shared/S15-86/'
    (OUT / 'files.txt').write_text(''.join(rel + n + '\n' for n in
                                           ('pstl_probe', 'place_check', 'libgomp_a.so.1', 'libgomp_b.so.1')),
                                   newline='\n')
    print('python tools/card_run --benchmark --threads 240 --timeout 1800 --file-list %sfiles.txt %srun.sh'
          % (rel, rel))


if __name__ == '__main__':
    main()
