#!/usr/bin/env python3
"""S15-13: loops of the development units that the vectorizer analyses with non-unit-stride or grouped
(interleaved) memory accesses, from -fdump-tree-vect-details of the installed gcc-knc-16.2.0-4 at -O2 and -O3
-march=knc (compile only). Held-out units (bzip2, Q3, Q5, PolyBench adi and durbin) are never extracted or
compiled. Outputs, overwritten each run, in .work/_shared/S15-13/census/:

  loops.jsonl   one record per (unit, level, source line, function) with a non-unit constant step or a group
  summary.txt   one line per loop rejected for its strided/grouped access ("strided-reject" lines), then the
                other access rejections ("other-reject <kind>": reversed, indexed, no constant step)

Run under the project Cygwin python (python3.12.exe from toolchain/cygwin/bin first on PATH):
  python3.12.exe tools/s15_13_census.py run [--jobs 8] [--units A,B]
  python3.12.exe tools/s15_13_census.py parse <vect dump>      # records of one dump, for tests
The unit list and flags follow the M5 serial builds (as S15-09 compiles them).
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tarfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
SHARED = ROOT.parent / '_shared' if ROOT.parent.name == '.work' else ROOT / '.work/_shared'
OUT = SHARED / 'S15-13'
SRC = OUT / 'src'
CENSUS = OUT / 'census'
PREFIX = SHARED / 'gcc-knc-16.2.0-4/bin/k1om-mpss-linux-'
SUPPORT = ROOT / 'tools/corpus'
GENSET = SHARED / 'genset/src'
CORPUS = SHARED / 'corpus'
MILKYWAY_LOG = SHARED / 'S14-56/build/gcc-knc/0/serial/MilkyWay-Nbody/build.log'
WRF = SHARED / 'wrf-trial/build-knc'
HELD_OUT = ('bzip2', 'adi', 'durbin', 'burkardt-md', 'smallpt', 'q3', 'q5')
LEVELS = ('O2', 'O3')
PB = {'gemm': ('linear-algebra/blas/gemm', dict(NI=512, NJ=512, NK=512)),
      'atax': ('linear-algebra/kernels/atax', dict(M=4096, N=4096)),
      'cholesky': ('linear-algebra/solvers/cholesky', dict(N=512)),
      'ludcmp': ('linear-algebra/solvers/ludcmp', dict(N=512)),
      'jacobi-2d': ('stencils/jacobi-2d', dict(N=512, TSTEPS=100)),
      'heat-3d': ('stencils/heat-3d', dict(N=64, TSTEPS=40))}
WRF_FILES = ['phys/module_mp_thompson.f90', 'phys/module_bl_mynnedmf.f90', 'dyn_em/module_advect_em.f90',
             'dyn_em/module_small_step_em.f90', 'dyn_em/module_big_step_utilities_em.f90',
             'dyn_em/module_em.f90', 'phys/module_ra_rrtmg_lw.f90', 'phys/module_ra_rrtmg_sw.f90']

# Messages of get_group_load_store_type / get_load_store_type (tree-vect-stmts.cc) that end the analysis of a
# strided or grouped access, and the notes that show which access form was chosen.
REJECT = ('not falling back to elementwise accesses', 'Grouped store with gaps requires',
          'peeling for gaps insufficient', 'complicated access pattern', 'unsupported vector types for emulated gather')
NOTES = {'perm-elementwise': 'permutation not supported, using elementwise access',
         'single-elementwise': 'single-element interleaving not supported',
         'gather-for-group': 'using gather/scatter for strided/grouped access',
         'no-array-mode': 'no array mode for'}
LOC = re.compile(r'^(?:.*[/\\])?([^/\\:]+):(\d+):\d+: (missed|note|optimized): +(.*)$')
TYPE_BYTES = {'double': 8, 'float': 4, 'long': 8, 'int': 4, 'short': 2, 'char': 1, 'real(kind=8)': 8,
              'real(kind=4)': 4, 'integer(kind=8)': 8, 'integer(kind=4)': 4, 'integer(kind=2)': 2,
              'integer(kind=1)': 1, 'logical(kind=4)': 4}


def env():
    e = dict(os.environ)
    e['PATH'] = str(SHARED / 'toolchain/cygwin/bin') + os.pathsep + str(SHARED / 'toolchain/cross/bin') + \
        os.pathsep + e.get('PATH', '')
    return e


def elem_bytes(vectype):
    """'const vector(8) double' -> 8; None when the scalar type is not recognised."""
    m = re.search(r'vector\((\d+)\)\s+(.*)$', vectype.strip())
    if not m:
        return None
    name = re.sub(r'^(const |unsigned |signed |volatile )+', '', m[2].strip())
    name = re.sub(r'^(long long|long int|long unsigned int)$', 'long', name)
    name = re.sub(r'^(short int|short unsigned int)$', 'short', name)
    name = re.sub(r'^unsigned int$', 'int', name)
    if name in TYPE_BYTES:
        return TYPE_BYTES[name]
    if name.endswith('*'):
        return 8
    return 64 // int(m[1]) if int(m[1]) in (8, 16, 32, 64) else None


def parse(lines):
    """Vect-details dump -> list of loop records (one per analysed loop occurrence, merged by caller)."""
    loops, cur, func = [], None, None
    pending_type = None  # statement waiting for its vectype line
    dr = None
    for raw in lines:
        line = raw.rstrip('\n')
        if line.startswith(';; Function '):
            func = line.split()[2]
            cur = None
            continue
        m = re.match(r'^Analyzing loop at (?:.*[/\\])?([^/\\:]+):(\d+)$', line)
        if m:
            cur = dict(func=func, file=m[1], line=int(m[2]), vectorized=False, outer=False, refs={}, groups=set(),
                       reject=set(), notes=set(), blockers=set(), types={})
            loops.append(cur)
            dr = None
            continue
        if cur is None:
            continue
        if pending_type is not None:
            cur['types'][pending_type] = elem_bytes(line)
            pending_type = None
            continue
        m = re.match(r'^Creating dr for (.*)$', line)
        if m:
            dr = m[1].strip()
            continue
        m = re.match(r'^\tstep: (-?\d+)$', line)
        if m and dr is not None:
            cur['refs'].setdefault(dr, int(m[1]))
            dr = None
            continue
        m = LOC.match(line)
        if not m:
            continue
        kind, text = m[3], m[4].strip()
        if text.endswith('in outer loop.'):  # outer-loop vectorization attempt; its inner loop is analysed alone
            cur['outer'] = True
        if kind == 'optimized' and text.startswith('loop vectorized'):
            cur['vectorized'] = True
        g = re.match(r'got vectype for stmt: [^=]*= (.*);$', text) or re.match(r'got vectype for stmt: (.*) = ', text)
        if g:
            pending_type = g[1].strip()
            continue
        g = re.match(r'Detected interleaving (load|store) of size (\d+)', text)
        if g:
            cur['groups'].add((g[1], int(g[2])))
        if text.startswith('Detected single element interleaving'):
            cur['groups'].add(('single', 0))
        for r in REJECT:
            if r in text:
                cur['reject'].add(r)
        for key, r in NOTES.items():
            if r in text:
                cur['notes'].add(text if key == 'no-array-mode' else key)
        if kind == 'missed' and text.startswith('not vectorized:') and 'relevant stmt not supported' not in text:
            cur['blockers'].add(re.sub(r'\s+', ' ', text)[:140])
        if kind == 'missed' and text.startswith('in-order reduction chain without SLP'):
            cur['blockers'].add('in-order (strict FP) reduction')
    return loops


def merge(loops):
    """Merge repeated analyses (vector modes, epilogues) of one source loop in one function."""
    out = {}
    for lp in loops:
        key = (lp['func'], lp['file'], lp['line'])
        r = out.setdefault(key, dict(func=lp['func'], file=lp['file'], line=lp['line'], vectorized=False, outer=False,
                                     refs={},
                                     groups=set(), reject=set(), notes=set(), blockers=set(), types={}))
        r['vectorized'] |= lp['vectorized']
        r['outer'] |= lp['outer']
        for k in ('groups', 'reject', 'notes', 'blockers'):
            r[k] |= lp[k]
        r['refs'].update(lp['refs'])
        r['types'].update(lp['types'])
    return list(out.values())


def strided(rec):
    """Non-unit constant-step references with their stride in elements: [(ref, step bytes, elem bytes, stride)]."""
    out = []
    for ref, step in sorted(rec['refs'].items()):
        size = rec['types'].get(ref)
        if size is None:  # the dr text is the rhs/lhs of a statement whose vectype was seen
            size = next((v for k, v in rec['types'].items() if ref in k or k in ref), None)
        if step == 0 or size is None or step == size or step % size:
            if step not in (0,) and size is not None and step != size and step % size:
                out.append((ref, step, size, None))
            continue
        out.append((ref, step, size, step // size))
    return out


def record(unit, level, rec):
    s = strided(rec)
    strides = sorted({x[3] for x in s if x[3] is not None})
    elem = sorted({x[2] for x in s})
    return dict(unit=unit, level=level, file=rec['file'], line=rec['line'], func=rec['func'],
                vectorized=rec['vectorized'], outer=rec['outer'], strides=strides, elem_bytes=elem,
                groups=sorted('%s:%d' % g for g in rec['groups']), reject=sorted(rec['reject']),
                notes=sorted(rec['notes']), blockers=sorted(rec['blockers']),
                refs=[dict(ref=r, step=st, elem=e, stride=k) for r, st, e, k in s])


def interesting(rec):
    return bool(rec['groups'] or rec['reject'] or rec['refs'] and strided(rec))


def extract():
    """Unpack only development members; held-out members are skipped by name."""
    SRC.mkdir(parents=True, exist_ok=True)
    keep = {'polybench-c-4.2.1-beta.tar.gz': lambda n: '/utilities/' in n or any(
                '/' + d + '/' in n for d, _ in PB.values()),
            'NPB3.4.2.tar.gz': lambda n: re.search(r'NPB3\.4-OMP/(CG|EP|MG|IS|common|sys)/', n),
            'hpcg-3.1.tar.gz': lambda n: '/src/' in n,
            'zlib-1.3.1.tar.gz': lambda n: True}
    for name, wanted in keep.items():
        if (SRC / name.split('.tar')[0]).exists():
            continue
        with tarfile.open(CORPUS / name) as package:
            members = [m for m in package.getmembers() if m.isfile() and wanted(m.name)
                       and not any(h in m.name for h in HELD_OUT)]
            package.extractall(SRC, members=members, filter='data')
    if not (SRC / 'sqlite-amalgamation-3460100').exists():
        with zipfile.ZipFile(CORPUS / 'sqlite-amalgamation-3460100.zip') as package:
            package.extractall(SRC)
    shutil.copyfile(CORPUS / 'stream.c', SRC / 'stream.c')
    npb = SRC / 'NPB3.4.2/NPB3.4-OMP'
    setparams = SRC / 'setparams.exe'
    if not setparams.exists():
        subprocess.run(['gcc', str(npb / 'sys/setparams.c'), '-o', str(setparams)], check=True, env=env())
    (SRC / 'config').mkdir(exist_ok=True)  # setparams reads ../config/make.def
    (SRC / 'config/make.def').write_text('F77 = gfortran\nFLINK = gfortran\nCC = gcc\nCLINK = gcc\n'
                                         'FFLAGS = -O2\nCFLAGS = -O2\nRAND = randi8\n')
    for bench in ('cg', 'ep', 'mg', 'is'):
        target = SRC / ('npb-' + bench)
        target.mkdir(exist_ok=True)
        if not (target / 'npbparams.h').exists():
            subprocess.run([str(setparams), bench, 'A'], cwd=target, check=True, env=env())


def tu(driver, source, *args):
    return dict(driver=driver, source=str(source), args=[str(a) for a in args])


def units():
    u = {}
    pbdir = SRC / 'polybench-c-4.2.1-beta'
    for name, (where, dims) in PB.items():
        defs = ['-I' + str(pbdir / 'utilities'), '-DPOLYBENCH_DUMP_ARRAYS', '-DDATA_TYPE_IS_DOUBLE'] + \
            ['-D%s=%s' % x for x in dims.items()]
        u['PB-' + name] = [tu('gcc', pbdir / where / (name + '.c'), '-march=knc', *defs, '-include',
                              SUPPORT / 'polybench_capture.h')]
    u['STREAM'] = [tu('gcc', SUPPORT / 'stream_capture.c', '-march=knc', '-I' + str(SRC),
                      '-DSTREAM_ARRAY_SIZE=16777216', '-DNTIMES=20')]
    npb = SRC / 'NPB3.4.2/NPB3.4-OMP'
    for bench in ('CG', 'EP', 'MG'):
        files = [npb / bench / (bench.lower() + '_data.f90'), npb / bench / (bench.lower() + '.f90')]
        if bench == 'EP':
            files.append(npb / bench / 'verify.f90')
        files += [npb / 'common/randi8.f90']
        u['NPB-' + bench] = [tu('gfortran', f, '-march=knc', '-I' + str(SRC / ('npb-' + bench.lower())),
                                '-I' + str(npb / 'common')) for f in files]
    u['NPB-IS'] = [tu('gcc', npb / 'IS/is.c', '-march=knc', '-I' + str(SRC / 'npb-is'), '-I' + str(npb / 'common'))]
    hpcg = SRC / 'hpcg-3.1/src'
    u['HPCG'] = [tu('g++', f, '-march=knc', '-DHPCG_NO_MPI', '-DHPCG_NO_OPENMP', '-I' + str(hpcg))
                 for f in sorted(hpcg.glob('*.cpp'))]
    z = SRC / 'zlib-1.3.1'
    u['zlib'] = [tu('gcc', z / (s + '.c'), '-march=knc', '-I' + str(z), '-DCORPUS_ZLIB') for s in (
        'adler32', 'crc32', 'deflate', 'infback', 'inffast', 'inflate', 'inftrees', 'trees', 'zutil',
        'compress', 'uncompr')]
    sq = SRC / 'sqlite-amalgamation-3460100'
    u['SQLite'] = [tu('gcc', sq / 'sqlite3.c', '-march=knc', '-I' + str(sq))]
    gs = ROOT / 'tools/genset'
    ray = GENSET / 'raytracing-v4.0.2/src/InOneWeekend'
    u['Q1/Q2'] = [tu('g++', gs / q, '-march=knc', '-std=c++11', '-I' + str(ray), '-I' + str(gs))
                  for q in ('q1.cpp', 'q2.cpp')]
    blas = GENSET / 'lapack-3.12.0/BLAS/SRC'
    u['Q4'] = [tu('gfortran', blas / 'dgemm.f', '-march=knc'),
               tu('g++', gs / 'q4.cpp', '-march=knc', '-std=c++11', '-I' + str(blas), '-I' + str(gs))]
    u['Q6'] = [tu('gcc', gs / 'q6.c', '-march=knc', '-std=c99', '-I' + str(
        GENSET / 're2c-3.1/extract/re2c-3.1/examples/c/submatch'), '-I' + str(gs))]
    mw = []
    for line in MILKYWAY_LOG.read_text(errors='replace').splitlines():
        if line.startswith('COMMAND ') and '"-c"' in line:
            cmd = json.loads(line[8:])
            source = cmd[cmd.index('-c') + 1]
            args = [a for a in cmd[1:cmd.index('-c')] if not re.fullmatch(r'-O\d|-O', a)]
            mw.append(tu('g++' if cmd[0].endswith('g++') else 'gcc', source, *args))
    u['MilkyWay-Nbody'] = mw
    inc = ['-I' + str(WRF / d) for d in ('main', 'external/io_netcdf', 'external/io_int', 'frame', 'share',
                                          'phys', 'wrftladj', 'chem', 'inc', 'dyn_em', 'external/esmf_time_f90')]
    u['WRF'] = [tu('gfortran', WRF / f, '-march=knc', '-w', '-ffree-form', '-ffree-line-length-none',
                   '-fconvert=big-endian', '-frecord-marker=4', '-fallow-argument-mismatch',
                   '-fallow-invalid-boz', '-fopenmp', *inc) for f in WRF_FILES]
    for name, jobs in u.items():
        for j in jobs:
            if any(h in j['source'].lower() for h in HELD_OUT):
                raise ValueError('held-out source in ' + name)
    return u


def slug(text):
    return re.sub(r'[^A-Za-z0-9_.-]+', '_', text)


def compile_unit(unit, jobs, level):
    work = OUT / 'work' / slug(unit) / level
    shutil.rmtree(work, ignore_errors=True)
    work.mkdir(parents=True, exist_ok=True)
    recs, errors = [], []
    for i, job in enumerate(jobs):
        dump = work / ('%03d.vect' % i)
        cmd = [str(PREFIX) + job['driver'], '-' + level, *job['args'], '-S', job['source'],
               '-o', str(work / ('%03d.s' % i)), '-fdump-tree-vect-details=' + str(dump)]
        if job['driver'] == 'gfortran':
            cmd += ['-J', str(work)]
        r = subprocess.run(cmd, cwd=work, capture_output=True, text=True, env=env())
        if r.returncode:
            errors.append('%s %s %s: %s' % (unit, level, job['source'], r.stderr[-400:]))
            continue
        if not dump.exists():  # no function bodies (a Fortran data module): nothing analysed
            continue
        with open(dump, errors='replace') as fh:
            for rec in merge(parse(fh)):
                if interesting(rec):
                    recs.append(record(unit, level, rec))
        dump.unlink()
        (work / ('%03d.s' % i)).unlink(missing_ok=True)
    return recs, errors


def summary_line(r):
    return '%s %s %s:%d %s stride=%s elem=%s groups=%s reject=%s blockers=%s' % (
        r['unit'], r['level'], r['file'], r['line'], r['func'],
        ','.join(map(str, r['strides'])) or '-', ','.join(map(str, r['elem_bytes'])) or '-',
        ','.join(r['groups']) or '-', ';'.join(r['reject']), ' | '.join(r['blockers']) or '-')


def kind(r):
    """Why a rejected loop's access failed: 'group' (two or more elements of a record per iteration), 'stride'
    (one element at a non-unit constant stride), 'reverse' (unit stride downwards), 'indexed' (an indexed gather
    GCC cannot emulate), 'other' (no constant step: pointer bumps, outer-loop forms); None if not rejected."""
    if r['vectorized'] or r['outer'] or not r['reject']:
        return None
    if set(r['reject']) == {'unsupported vector types for emulated gather'}:
        return 'indexed'
    if any(int(g.split(':')[1]) >= 2 for g in r['groups'] if not g.startswith('single')):
        return 'group'
    if any(abs(s) != 1 for s in r['strides']):
        return 'stride'
    if -1 in r['strides']:
        return 'reverse'
    return 'other'


def is_reject(r):
    """Rejected for a strided or grouped access: the loops this census must name."""
    return kind(r) in ('group', 'stride')


def summarize(recs, errors=()):
    lines = ['strided-reject ' + summary_line(r) + ' kind=' + kind(r) for r in recs if is_reject(r)]
    lines += ['other-reject %s %s' % (kind(r), summary_line(r)) for r in recs if kind(r) and not is_reject(r)]
    (CENSUS / 'summary.txt').write_text('\n'.join(lines + ['error ' + e.replace('\n', ' ') for e in errors]) + '\n')
    print('loops with strided/grouped access:', len(recs), 'rejected for it:',
          sum(1 for r in recs if is_reject(r)), 'other access rejections:', sum(1 for r in recs if kind(r) and not is_reject(r)),
          'errors:', len(errors))


def run(args):
    extract()
    CENSUS.mkdir(parents=True, exist_ok=True)
    u = units()
    names = args.units.split(',') if args.units else list(u)
    tasks = [(n, lv) for n in names for lv in LEVELS]
    recs, errors = [], []
    with ThreadPoolExecutor(max_workers=min(args.jobs, 8)) as pool:
        for got, err in pool.map(lambda t: compile_unit(t[0], u[t[0]], t[1]), tasks):
            recs += got
            errors += err
    recs.sort(key=lambda r: (r['unit'], r['level'], r['file'], r['line'], r['func']))
    with open(CENSUS / 'loops.jsonl', 'w') as fh:
        for r in recs:
            fh.write(json.dumps(r) + '\n')
    summarize(recs, errors)


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest='cmd', required=True)
    p = sub.add_parser('run')
    p.add_argument('--jobs', type=int, default=8)
    p.add_argument('--units')
    p = sub.add_parser('parse')
    p.add_argument('dump')
    sub.add_parser('summary')
    args = ap.parse_args()
    if args.cmd == 'run':
        run(args)
    elif args.cmd == 'summary':  # re-derive summary.txt from loops.jsonl
        summarize([json.loads(l) for l in open(CENSUS / 'loops.jsonl')])
    else:
        with open(args.dump, errors='replace') as fh:
            for rec in merge(parse(fh)):
                if interesting(rec):
                    print(json.dumps(record('-', '-', rec)))


if __name__ == '__main__':
    main()
