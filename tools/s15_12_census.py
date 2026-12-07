#!/usr/bin/env python3
"""S15-12: vectorizer verdicts (-O2/-O3 -march=knc, compile only, installed gcc-knc-16.2.0-4) at the indirect-update
loops of the development units, into .work/_shared/S15-12/census/summary.txt. No held-out program is touched.
Outputs are overwritten. Run with the Cygwin toolchain first on PATH (setparams is built with its gcc)."""
import re
import subprocess
import tarfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SHARED = ROOT.parent / '_shared' if ROOT.parent.name == '.work' else ROOT / '.work/_shared'
OUT = SHARED / 'S15-12' / 'census'
SRC = SHARED / 'S15-12' / 'src'
PREFIX = SHARED / 'gcc-knc-16.2.0-4' / 'bin'
CC, FC, CXX = (PREFIX / ('k1om-mpss-linux-%s.exe' % t) for t in ('gcc', 'gfortran', 'g++'))
NPB = SRC / 'NPB3.4.2/NPB3.4-OMP'
# label, compiler, extra flags, source, census line ranges (first, last) in that source
JOBS = [
    ('NPB-IS', CC, [], NPB / 'IS/is.c', [(549, 552), (578, 579), (665, 666), (685, 689), (723, 724), (755, 755)]),
    ('NPB-EP', FC, [], NPB / 'EP/ep.f90', [(188, 200)]),
    ('NPB-CG', FC, [], NPB / 'CG/cg.f90', [(813, 820), (917, 919)]),
    ('zlib', CC, [], SRC / 'zlib-1.3.1/deflate.c', [(1910, 2040)]),
    ('zlib', CC, [], SRC / 'zlib-1.3.1/inftrees.c', [(104, 105), (141, 142)]),
    ('HPCG', CXX, ['-DHPCG_NO_MPI', '-DHPCG_NO_OPENMP'], SRC / 'hpcg-3.1/src/ComputeProlongation_ref.cpp', [(49, 49)]),
]
KEEP = re.compile(r'(optimized: loop vectorized.*|missed: couldn\'t vectorize loop|missed: +not vectorized.*|'
                  r'missed: +bad data dependence.*|missed: +failed: evolution.*|missed: +possible alias.*|'
                  r'missed: statement clobbers memory.*|missed: +not vectorized: .*)$')


def extract():
    if (NPB / 'IS/is.c').is_file() and (SRC / 'zlib-1.3.1').is_dir() and (SRC / 'hpcg-3.1').is_dir():
        return
    SRC.mkdir(parents=True, exist_ok=True)
    corpus = SHARED / 'corpus'
    with tarfile.open(corpus / 'NPB3.4.2.tar.gz') as t:
        keep = tuple('NPB3.4.2/NPB3.4-OMP/%s/' % d for d in ('IS', 'EP', 'CG', 'common', 'sys'))
        t.extractall(SRC, members=[m for m in t.getmembers() if m.name.startswith(keep)], filter='data')
    for name in ('hpcg-3.1.tar.gz', 'zlib-1.3.1.tar.gz'):
        with tarfile.open(corpus / name) as t:
            t.extractall(SRC, filter='data')


def run(cmd, cwd):
    r = subprocess.run([str(c).replace(chr(92), '/') for c in cmd], cwd=cwd, capture_output=True, text=True)
    if r.returncode:
        raise SystemExit('failed: %s\n%s' % (' '.join(map(str, cmd)), r.stderr[-2000:]))


def npb_params(name):
    d = OUT / ('NPB-' + name)
    (d / 'w').mkdir(parents=True, exist_ok=True)
    (d / 'config').mkdir(exist_ok=True)  # setparams reads ../config/make.def
    (d / 'config/make.def').write_text('F77 = gfortran\nFLINK = gfortran\nCC = gcc\nCLINK = gcc\n'
                                       'FFLAGS = -O2\nCFLAGS = -O2\nRAND = randi8\n')
    (d / 'w/npbparams.h').unlink(missing_ok=True)  # setparams keeps a stale header
    run(['gcc', NPB / 'sys/setparams.c', '-o', d / 'w/setparams'], d / 'w')
    run([d / 'w/setparams', name.lower(), 'A'], d / 'w')
    return d / 'w'


def main():
    extract()
    OUT.mkdir(parents=True, exist_ok=True)
    lines = []
    for label, comp, extra, src, ranges in JOBS:
        if label.startswith('NPB'):
            work = npb_params(label[4:])
            extra = extra + ['-I.', '-I%s' % (NPB / 'common'), '-J', '.'] if comp == FC else \
                extra + ['-I.', '-I%s' % (NPB / 'common')]
            if comp == FC:  # the data module first, for its .mod
                data = NPB / label[4:] / (label[4:].lower() + '_data.f90')
                run([comp, '-O2', '-march=knc', '-I.', '-c', data, '-J', '.', '-o', 'data.o'], work)
        else:
            work = OUT / label
            work.mkdir(parents=True, exist_ok=True)
        for opt in ('O2', 'O3'):
            info = work / ('%s-%s.optinfo' % (src.stem, opt))
            info.unlink(missing_ok=True)  # -fopt-info=FILE appends
            run([comp, '-' + opt, '-march=knc', *extra, '-fopt-info-vec-all=%s' % info, '-c', src,
                 '-o', work / ('%s-%s.o' % (src.stem, opt))], work)
            seen = set()
            for text in info.read_text(errors='replace').splitlines():
                m = re.match(r'^.*?%s:(\d+):\d+: (.*)$' % re.escape(src.name), text)
                if not m or not any(a <= int(m[1]) <= b for a, b in ranges):
                    continue
                k = KEEP.search(m[2])
                if k and (m[1], k[1]) not in seen:
                    seen.add((m[1], k[1]))
                    lines.append('%s %s %s:%s %s' % (label, opt, src.name, m[1], k[1]))
    (OUT / 'summary.txt').write_text('\n'.join(lines) + '\n')
    print('summary lines:', len(lines), OUT / 'summary.txt')


if __name__ == '__main__':
    main()
