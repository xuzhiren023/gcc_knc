#!/usr/bin/env python3
"""S15-10: opt-info census (-O2/-O3, compile only) of the PolyBench dev kernels, NPB-CG/MG class A and the WRF
M5 hot files with the installed compiler, into .work/_shared/S15-10/census/summary.txt; then stages nests.mic.
No held-out program is touched. Outputs are overwritten."""
import re
import subprocess
import tarfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SHARED = ROOT.parent / '_shared' if ROOT.parent.name == '.work' else ROOT / '.work/_shared'
OUT = SHARED / 'S15-10' / 'census'
SRC = SHARED / 'S15-10' / 'src'
PREFIX = SHARED / 'gcc-knc-16.2.0-4' / 'bin'
CC, FC = PREFIX / 'k1om-mpss-linux-gcc.exe', PREFIX / 'k1om-mpss-linux-gfortran.exe'
WRF = SHARED / 'wrf-trial' / 'build-knc'
PB = {'gemm': 'NI=512 NJ=512 NK=512', 'atax': 'M=4096 N=4096', 'cholesky': 'N=512',
      'ludcmp': 'N=512', 'jacobi-2d': 'N=512 TSTEPS=100', 'heat-3d': 'N=64 TSTEPS=40'}
WRF_FILES = ['phys/module_mp_thompson.f90', 'dyn_em/module_advect_em.f90',
             'phys/module_bl_mynnedmf.f90', 'dyn_em/module_em.f90', 'dyn_em/module_small_step_em.f90']
WRF_FLAGS = '-O2 -march=knc -ftree-vectorize -funroll-loops -w -ffree-form -ffree-line-length-none ' \
            '-fconvert=big-endian -frecord-marker=4 -fallow-argument-mismatch -fallow-invalid-boz -fopenmp'
EVENTS = re.compile(r'loops interchanged|unroll and jam|distributed|loop vectorized|'
                    r'not interchangeable|Fail to interchange|Consider loop interchange', re.I)


def extract():
    if (SRC / 'polybench-c-4.2.1-beta').is_dir() and (SRC / 'NPB3.4.2').is_dir():
        return
    SRC.mkdir(parents=True, exist_ok=True)
    corpus = SHARED / 'corpus'
    with tarfile.open(corpus / 'polybench-c-4.2.1-beta.tar.gz') as t:
        t.extractall(SRC, filter='data')
    with tarfile.open(corpus / 'NPB3.4.2.tar.gz') as t:
        keep = ('NPB3.4.2/NPB3.4-OMP/CG/', 'NPB3.4.2/NPB3.4-OMP/MG/', 'NPB3.4.2/NPB3.4-OMP/sys/')
        t.extractall(SRC, members=[m for m in t.getmembers() if m.name.startswith(keep)], filter='data')


def run(cmd, cwd):
    r = subprocess.run([str(c).replace(chr(92), '/') for c in cmd], cwd=cwd, capture_output=True, text=True)
    if r.returncode:
        raise SystemExit('failed: %s\n%s' % (' '.join(map(str, cmd)), r.stderr[-2000:]))


def compile_all():
    jobs = []  # (label, compiler, flags list, source, cwd)
    pb = SRC / 'polybench-c-4.2.1-beta'
    for name, dims in PB.items():
        src = next(pb.rglob(name + '.c'))
        flags = ['-march=knc', '-I%s' % (pb / 'utilities'), '-DPOLYBENCH_DUMP_ARRAYS', '-DDATA_TYPE_IS_DOUBLE',
                 '-I%s' % (ROOT / 'tools/corpus'), '-include', 'polybench_capture.h'] + ['-D' + d for d in dims.split()]
        jobs.append(('PB-' + name, CC, flags, [src]))
    npb = SRC / 'NPB3.4.2/NPB3.4-OMP'
    (OUT / 'config').mkdir(parents=True, exist_ok=True)  # setparams reads ../config/make.def
    (OUT / 'config/make.def').write_text('F77 = gfortran\nFLINK = gfortran\nCC = gcc\nCLINK = gcc\n'
                                         'FFLAGS = -O2 -march=knc\nCFLAGS = -O2 -march=knc\nRAND = randi8\n')
    for name in ('CG', 'MG'):
        d = OUT / ('NPB-' + name)
        d.mkdir(parents=True, exist_ok=True)
        (d / 'npbparams.h').unlink(missing_ok=True)  # setparams keeps a stale header
        run(['gcc', npb / 'sys/setparams.c', '-o', d / 'setparams'], d)
        run([d / 'setparams', name.lower(), 'A'], d)
        srcs = [npb / name / (name.lower() + '_data.f90'), npb / name / (name.lower() + '.f90')]
        jobs.append(('NPB-' + name, FC, ['-march=knc', '-fopenmp', '-I.'], srcs))
    inc = ['-I%s' % (WRF / p) for p in ('frame', 'share', 'phys', 'dyn_em', 'main', 'inc',
                                         'external/esmf_time_f90')]
    for f in WRF_FILES:
        jobs.append(('WRF', FC, WRF_FLAGS.split()[1:] + inc, [WRF / f]))
    lines = []
    for label, comp, flags, srcs in jobs:
        for opt in ('O2', 'O3'):
            d = OUT / label / opt
            d.mkdir(parents=True, exist_ok=True)
            if label.startswith('NPB'):
                (d / 'npbparams.h').write_text((OUT / label / 'npbparams.h').read_text())
            dumps = ['-fdump-tree-linterchange-details', '-fdump-tree-unrolljam-details'] if opt == 'O3' else []
            for src in srcs:
                info = d / (Path(src).stem + '.optinfo')
                extra = ['-J', d] if comp == FC else []
                info.unlink(missing_ok=True)  # -fopt-info=FILE appends
                run([comp, '-' + opt, *flags, *extra, *dumps, '-fopt-info-loop-all=%s' % info,
                     '-c', src, '-o', d / (Path(src).stem + '.o')], d)
                text = info.read_text(errors='replace')
                for dump in d.glob(Path(src).name + '.*t.*'):
                    text += dump.read_text(errors='replace')
                for line in text.splitlines():
                    if EVENTS.search(line):
                        line = re.sub(r'^.*[/\\]', '', line)
                        lines.append('%s %s %s' % (label, opt, line))
    lines = list(dict.fromkeys(lines))  # the -details dumps repeat the opt-info lines
    (OUT / 'summary.txt').write_text('\n'.join(lines) + '\n')
    print('summary lines:', len(lines), OUT / 'summary.txt')


def stage():
    """Build the card A/B binary at the M5 primary flags and lint it."""
    d = SHARED / 'S15-10'
    run([CC, '-O2', '-march=knc', '-fopt-info-loop-optimized=%s' % (d / 'nests.optinfo'), ROOT / 'tools/s15_10/nests.c',
         '-o', d / 'nests.mic', '-lm'], d)
    run(['python', ROOT / 'tools/knc_lint', d / 'nests.mic'], d)
    print('staged', d / 'nests.mic')


if __name__ == '__main__':
    extract()
    compile_all()
    stage()
