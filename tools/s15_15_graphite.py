#!/usr/bin/env python3
"""S15-15: what -floop-nest-optimize does (slot 3, isl) to the S15-10 nests and the PolyBench dev kernels, and
the card A/B binaries.  Writes .work/_shared/S15-15/{optinfo.txt,nests-today.mic,nests-graphite.mic}.
Held-out PB-adi and PB-durbin are never compiled.  Run with the Cygwin toolchain's python3 or Windows python."""
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SHARED = ROOT.parent / '_shared' if ROOT.parent.name == '.work' else ROOT / '.work/_shared'
OUT = SHARED / 'S15-15'
SRC = SHARED / 'S15-10' / 'src' / 'polybench-c-4.2.1-beta'
TODAY = SHARED / 'gcc-knc-16.2.0-4' / 'bin' / 'k1om-mpss-linux-gcc.exe'
G = SHARED / 'gcc-build-3' / 'gcc'
GRAPHITE = [str(G / 'xgcc.exe'), '-B' + G.as_posix() + '/']
PB = {'gemm': 'NI=512 NJ=512 NK=512', 'atax': 'M=4096 N=4096', 'cholesky': 'N=512', 'ludcmp': 'N=512',
      'jacobi-2d': 'N=512 TSTEPS=100', 'heat-3d': 'N=64 TSTEPS=40'}
PBDEV = ['2mm', '3mm', 'bicg', 'doitgen', 'gemver', 'gesummv', 'mvt', 'syr2k', 'syrk', 'trmm', 'lu', 'fdtd-2d',
         'seidel-2d', 'correlation', 'covariance', 'floyd-warshall', 'trisolv', 'symm']
EV = re.compile(r'loop nest optimized|Graphite|graphite|not optimized|interchang|tiling|fused|distributed', re.I)


def sh(cmd, check=True):
    r = subprocess.run([str(c).replace(chr(92), '/') for c in cmd], capture_output=True, text=True, errors='replace')
    if check and r.returncode:
        raise SystemExit('failed: %s\n%s' % (' '.join(map(str, cmd)), r.stderr[-1500:]))
    return r


def optinfo(label, srcs, flags, lines):
    r = sh([*GRAPHITE, *flags, '-march=knc', '-floop-nest-optimize', '-fopt-info-all', '-S', '-o', '/dev/null', *srcs],
           check=False)
    got = sorted({l.strip() for l in r.stderr.splitlines() if EV.search(l) and 'vectorized' not in l})
    nest = [l for l in got if 'loop nest optimized' in l]
    lines.append('== %s %s: rc=%d, "loop nest optimized" x%d' % (label, ' '.join(flags), r.returncode, len(nest)))
    lines += ['   ' + l[-170:] for l in got[:12]]
    if r.returncode:
        lines.append('   ERROR ' + r.stderr[-400:].strip())


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    lines = []
    nests = ROOT / 'tools/s15_10/nests.c'
    for o in ('-O2', '-O3'):
        optinfo('nests.c', [nests], [o], lines)
    pb = SRC / 'utilities'
    for name in [*PB, *PBDEV]:
        found = list(SRC.rglob(name + '.c'))
        if not found:
            continue
        dims = ['-D' + d for d in PB.get(name, '').split()]
        optinfo('PB-' + name, found[:1],
                ['-O3', '-I%s' % pb, '-DPOLYBENCH_DUMP_ARRAYS', '-DDATA_TYPE_IS_DOUBLE', *dims], lines)
    (OUT / 'optinfo.txt').write_text('\n'.join(lines) + '\n')
    print('optinfo lines:', len(lines))
    # Same nests with restrict-qualified array parameters (the harness arrays never overlap): graphite needs
    # known dependences, and the PolyBench-style pointers give it none.
    text = re.sub(r'(r512|r4k|p64) [*]([A-Za-z])', lambda m: m[1] + ' *restrict ' + m[2], nests.read_text())
    text = re.sub(r'double [*](x|y|tmp)([,)])', lambda m: 'double *restrict ' + m[1] + m[2], text)
    (OUT / 'nests-restrict.c').write_text(text)
    for out, cc, extra, src in (('nests-today.mic', [TODAY], [], nests),
                                ('nests-graphite.mic', GRAPHITE, ['-floop-nest-optimize'], nests),
                                ('nests-today-restrict.mic', [TODAY], [], OUT / 'nests-restrict.c'),
                                ('nests-graphite-restrict.mic', GRAPHITE, ['-floop-nest-optimize'], OUT / 'nests-restrict.c')):
        sh([*cc, '-O2', '-march=knc', *extra, src, '-o', OUT / out, '-lm'])
        sh(['python', ROOT / 'tools/knc_lint', OUT / out])
        print('staged', OUT / out)


if __name__ == '__main__':
    main()
