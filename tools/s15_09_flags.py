#!/usr/bin/env python3
"""S15-09: which -O3 transformations change code on the M5 development units (host only, installed compiler).

For every -O2/-O3 optimizer difference (and the five inlining params as one group), each development
unit's translation units are compiled to assembly at -O2 and at -O2 plus that one change. Recorded per
unit: functions whose code changed, optimisation reports that are new or gone, wall compile time and
.text bytes. The vect cost model variant also records early-exit (early-break) loops from the vect dump.
Held-out units (bzip2, Q3, Q5, PolyBench adi and durbin) are never extracted or compiled.

  python3 tools/s15_09_flags.py run [--jobs 8] [--units A,B] [--variants V,W]
  python3 tools/s15_09_flags.py summary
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
import time
import zipfile

ROOT = Path(__file__).resolve().parents[1]
SHARED = ROOT.parent / '_shared' if ROOT.parent.name == '.work' else ROOT / '.work/_shared'
OUT = SHARED / 'S15-09'
SRC = OUT / 'src'
PREFIX = SHARED / 'gcc-knc-16.2.0-4/bin/k1om-mpss-linux-'
CROSS = SHARED / 'toolchain/cross/bin/k1om-mpss-linux-'
SUPPORT = ROOT / 'tools/corpus'
GENSET = SHARED / 'genset/src'
CORPUS = SHARED / 'corpus'
MILKYWAY_LOG = SHARED / 'S14-56/build/gcc-knc/0/serial/MilkyWay-Nbody/build.log'
WRF = SHARED / 'wrf-trial/build-knc'
HELD_OUT = ('bzip2', 'adi', 'durbin', 'burkardt-md', 'smallpt', 'q3', 'q5')

FLAGS = ['-fgcse-after-reload', '-fipa-cp-clone', '-floop-interchange', '-floop-unroll-and-jam',
         '-fpeel-loops', '-fpredictive-commoning', '-fsplit-loops', '-fsplit-paths',
         '-ftree-loop-distribution', '-ftree-partial-pre', '-funroll-completely-grow-size',
         '-funswitch-loops']
# Lead scope addition (2026-11-18 21:55 EST): flags GCC 16.2 leaves off even at -O3, each added to -O2.
OFF_AT_O3 = ['-fipa-pta', '-finline-stringops', '-favoid-store-forwarding', '-fipa-reorder-for-locality',
             '-fweb', '-frename-registers', '-ftracer', '-fira-loop-pressure', '-flive-range-shrinkage',
             '-fvariable-expansion-in-unroller', '-fgcse-sm', '-fgcse-las']
PARAMS = ['--param=early-inlining-insns=14', '--param=inline-heuristics-hint-percent=600',
          '--param=inline-min-speedup=15', '--param=max-inline-insns-auto=30',
          '--param=max-inline-insns-single=200']
VARIANTS = dict({'O2': ['-O2'], 'O3': ['-O3'], 'vect-cost-model': ['-O2', '-fvect-cost-model=dynamic'],
                 'inline-params': ['-O2'] + PARAMS},
                **{f[2:]: ['-O2', f] for f in FLAGS + OFF_AT_O3})
PB = {'gemm': ('linear-algebra/blas/gemm', dict(NI=512, NJ=512, NK=512)),
      'atax': ('linear-algebra/kernels/atax', dict(M=4096, N=4096)),
      'cholesky': ('linear-algebra/solvers/cholesky', dict(N=512)),
      'ludcmp': ('linear-algebra/solvers/ludcmp', dict(N=512)),
      'jacobi-2d': ('stencils/jacobi-2d', dict(N=512, TSTEPS=100)),
      'heat-3d': ('stencils/heat-3d', dict(N=64, TSTEPS=40))}
WRF_FILES = ['phys/module_mp_thompson.f90', 'phys/module_bl_mynnedmf.f90', 'dyn_em/module_advect_em.f90',
             'dyn_em/module_small_step_em.f90', 'dyn_em/module_big_step_utilities_em.f90',
             'dyn_em/module_em.f90', 'phys/module_ra_rrtmg_lw.f90', 'phys/module_ra_rrtmg_sw.f90']


def env():
    e = dict(os.environ)
    e['PATH'] = str(SHARED / 'toolchain/cygwin/bin') + os.pathsep + str(SHARED / 'toolchain/cross/bin') + \
        os.pathsep + e.get('PATH', '')
    return e


def extract():
    """Unpack only development members; held-out members are skipped by name."""
    SRC.mkdir(parents=True, exist_ok=True)
    keep = {'polybench-c-4.2.1-beta.tar.gz': lambda n: '/utilities/' in n or any(
                '/' + d + '/' in n for d, _ in PB.values()),
            'NPB3.4.2.tar.gz': lambda n: re.search(r'NPB3\.4-OMP/(CG|EP|MG|IS|common|sys)/', n),
            'hpcg-3.1.tar.gz': lambda n: '/src/' in n,
            'zlib-1.3.1.tar.gz': lambda n: True}
    for name, wanted in keep.items():
        if (SRC / name.split('.tar')[0].replace('NPB3.4.2', 'NPB3.4.2')).exists():
            continue
        with tarfile.open(CORPUS / name) as package:
            members = [m for m in package.getmembers() if m.isfile() and wanted(m.name)
                       and not any(h in m.name for h in HELD_OUT)]
            for m in members:
                if '..' in m.name or m.name.startswith('/'):
                    raise ValueError('unsafe member ' + m.name)
            package.extractall(SRC, members=members)
    if not (SRC / 'sqlite-amalgamation-3460100').exists():
        with zipfile.ZipFile(CORPUS / 'sqlite-amalgamation-3460100.zip') as package:
            package.extractall(SRC)
    shutil.copyfile(CORPUS / 'stream.c', SRC / 'stream.c')
    npb = SRC / 'NPB3.4.2/NPB3.4-OMP'
    setparams = SRC / 'setparams.exe'
    if not setparams.exists():
        subprocess.run(['gcc', str(npb / 'sys/setparams.c'), '-o', str(setparams)], check=True, env=env())
    (SRC / 'config').mkdir(exist_ok=True)  # setparams reads ../config/make.def (as tools/corpus.py)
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
    """Translation units per development unit, with the M5 serial build flags minus the -O level."""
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
        'compress', 'uncompr')] + [tu('gcc', SUPPORT / 'roundtrip.c', '-march=knc', '-I' + str(z), '-DCORPUS_ZLIB')]
    sq = SRC / 'sqlite-amalgamation-3460100'
    u['SQLite'] = [tu('gcc', sq / 'sqlite3.c', '-march=knc', '-I' + str(sq)),
                   tu('gcc', SUPPORT / 'sqlite.c', '-march=knc', '-I' + str(sq))]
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
    u['WRF (hot modules)'] = [tu('gfortran', WRF / f, '-march=knc', '-w', '-ffree-form', '-ffree-line-length-none',
                                 '-fconvert=big-endian', '-frecord-marker=4', '-fallow-argument-mismatch',
                                 '-fallow-invalid-boz', '-fopenmp', *inc) for f in WRF_FILES]
    for name, jobs in u.items():
        for j in jobs:
            if any(h in j['source'].lower() for h in HELD_OUT):
                raise ValueError('held-out source in ' + name)
    return u


def slug(text):
    return re.sub(r'[^A-Za-z0-9_.-]+', '_', text)


FUNC = re.compile(r'^\s*\.type\s+([^,\s]+),\s*@function')


def functions(asm):
    """Normalised body per function: labels renumbered, debug/cfi lines dropped."""
    out, name, body = {}, None, []
    for line in asm.splitlines():
        m = FUNC.match(line)
        if m:
            name, body = m.group(1), []
            continue
        if name is None:
            continue
        s = line.strip()
        if s.startswith('.size') and s.split()[1].rstrip(',') == name:
            out[name] = '\n'.join(body)
            name = None
            continue
        if not s or s.startswith(('.loc', '.cfi', '.file', '#')) or s == name + ':':
            continue
        body.append(re.sub(r'\.L\w+', '.L', s))
    return out


def opt_lines(path):
    if not path.exists():
        return []
    lines = []
    for line in path.read_text(errors='replace').splitlines():
        m = re.match(r'^(?:.*[/\\])?([^/\\:]+):(\d+):\d+: optimized: (.*)$', line)
        if m and 'KNC candidate' not in m.group(3):
            lines.append('%s:%s: %s' % (m.group(1), m.group(2), re.sub(r'\s+', ' ', m.group(3).strip())))
    return lines


def text_bytes(obj):
    r = subprocess.run([str(CROSS) + 'size', '-A', str(obj)], capture_output=True, text=True, env=env())
    return sum(int(l.split()[1]) for l in r.stdout.splitlines() if l.startswith('.text'))


def compile_unit(variant, unit, jobs):
    """Compile one unit's TUs in order (Fortran modules first) for one variant; return per-TU records."""
    work = OUT / 'work' / ('%s-%d' % (variant, os.getpid())) / slug(unit)
    shutil.rmtree(work, ignore_errors=True)
    work.mkdir(parents=True, exist_ok=True)
    base_dir = OUT / 'base' / slug(unit)
    records = []
    for i, job in enumerate(jobs):
        stem = '%03d_%s' % (i, slug(Path(job['source']).name))
        asm, opt, obj = work / (stem + '.s'), work / (stem + '.opt'), work / (stem + '.o')
        cmd = [str(PREFIX) + job['driver'], *VARIANTS[variant], *job['args'], '-S', job['source'],
               '-o', str(asm), '-fopt-info-optimized=' + str(opt)]
        if job['driver'] == 'gfortran':
            cmd += ['-J', str(work)]
        dump = work / (stem + '.vect')
        # Compile cost is the compiler's own CPU time (wait4 rusage, includes cc1/f951), because wall
        # time on this shared host varied by up to 50% with other engineers' load in the first run.
        start = time.perf_counter()
        with open(work / 'stderr.txt', 'w') as err:
            proc = subprocess.Popen(cmd, cwd=work, stdout=subprocess.DEVNULL, stderr=err, env=env())
            _, status, usage = os.wait4(proc.pid, 0)
            proc.returncode = os.waitstatus_to_exitcode(status)
        seconds = time.perf_counter() - start
        cpu = usage.ru_utime + usage.ru_stime
        r = subprocess.CompletedProcess(cmd, proc.returncode, '', (work / 'stderr.txt').read_text(errors='replace'))
        if r.returncode == 0 and variant in ('vect-cost-model', 'O2'):
            # Untimed second compile for the vect dump (early-exit loops), so dump I/O is not in the time.
            subprocess.run([c for c in cmd if not c.startswith('-fopt-info')] +
                           ['-fdump-tree-vect-details=' + str(dump)], cwd=work, capture_output=True, env=env())
        rec = dict(variant=variant, unit=unit, tu=stem, source=job['source'], seconds=round(seconds, 3), cpu=round(cpu, 3),
                   ok=r.returncode == 0)
        if r.returncode:
            rec['error'] = (r.stderr or r.stdout)[-600:]
            records.append(rec)
            continue
        early = []
        if dump.exists():
            with open(dump, errors='replace') as fh:
                for line in fh:
                    if 'transform early-exit' in line:
                        m = re.match(r'^(?:.*[/\\])?([^/\\:]+):(\d+):', line)
                        early.append('%s:%s' % m.groups() if m else line.strip())
            dump.unlink()
        rec['early_exit'] = sorted(set(early))
        a = subprocess.run([str(CROSS) + 'as', '--march=k1om', str(asm), '-o', str(obj)],
                           capture_output=True, text=True, env=env())
        rec['text'] = text_bytes(obj) if a.returncode == 0 else None
        funcs = functions(asm.read_text(errors='replace'))
        rec['opt'] = opt_lines(opt)
        if variant == 'O2':
            base_dir.mkdir(parents=True, exist_ok=True)
            (base_dir / (stem + '.json')).write_text(json.dumps(dict(funcs=funcs, opt=rec['opt'])))
        else:
            base = json.loads((base_dir / (stem + '.json')).read_text())
            bf = base['funcs']
            rec['changed'] = sorted(f for f in funcs if f in bf and funcs[f] != bf[f])
            rec['added'] = sorted(f for f in funcs if f not in bf)
            rec['removed'] = sorted(f for f in bf if f not in funcs)
            old, new = base['opt'], rec['opt']
            rec['opt_new'] = sorted(set(new) - set(old))
            rec['opt_gone'] = sorted(set(old) - set(new))
        rec['functions'] = len(funcs)
        keep = OUT / 'asm' / variant / slug(unit)
        if variant in ('O2', 'O3', 'vect-cost-model'):
            keep.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(asm, keep / (stem + '.s'))
        records.append(rec)
    shutil.rmtree(work, ignore_errors=True)
    return records


def run(args):
    extract()
    all_units = units()
    chosen = args.units.split(',') if args.units else list(all_units)
    variants = args.variants.split(',') if args.variants else list(VARIANTS)
    results = OUT / 'results.jsonl'
    old = []
    if results.exists():
        old = [json.loads(l) for l in results.read_text().splitlines() if l.strip()]
        old = [r for r in old if not (r['unit'] in chosen and r['variant'] in variants)]
    # Big units first so eight workers stay busy.
    order = sorted(chosen, key=lambda n: -sum(Path(j['source']).stat().st_size for j in all_units[n]))
    out = list(old)
    with ThreadPoolExecutor(args.jobs) as pool:
        if 'O2' in variants:
            for recs in pool.map(lambda n: compile_unit('O2', n, all_units[n]), order):
                out += recs
        pairs = [(v, n) for n in order for v in variants if v != 'O2']
        for recs in pool.map(lambda p: compile_unit(p[0], p[1], all_units[p[1]]), pairs):
            out += recs
    results.write_text(''.join(json.dumps(r) + '\n' for r in out))
    failed = [r for r in out if not r['ok']]
    print('records %d, failed %d' % (len(out), len(failed)))
    for r in failed[:10]:
        print('FAIL', r['variant'], r['unit'], r['tu'], r['error'][-200:].replace('\n', ' '))


LOOP = re.compile(r'loop|Loop|vectoriz|unswitch|distribut|interchang|peel|unroll|split|jam|commoning|version')


def summary(args):
    rows = [json.loads(l) for l in (OUT / 'results.jsonl').read_text().splitlines() if l.strip()]
    base = {(r['unit'], r['tu']): r for r in rows if r['variant'] == 'O2'}
    agg = {}
    for r in rows:
        if r['variant'] == 'O2' or not r['ok']:
            continue
        b = base.get((r['unit'], r['tu']))
        a = agg.setdefault((r['variant'], r['unit']), dict(changed=0, added=0, loops=0, early=0, t=0.0, t0=0.0,
                                                           text=0, text0=0, funcs=[]))
        a['changed'] += len(r['changed'])
        a['added'] += len(r['added'])
        a['loops'] += len([l for l in r['opt_new'] if LOOP.search(l)])
        a['early'] += len(set(r.get('early_exit', [])) - set(b.get('early_exit', [])))
        a['t'] += r['cpu']
        a['t0'] += b['cpu']
        a['text'] += r['text'] or 0
        a['text0'] += b['text'] or 0
        a['funcs'] += [r['tu'] + ':' + f for f in r['changed'] + r['added']]
    report = []
    for (variant, unit), a in sorted(agg.items()):
        report.append(dict(variant=variant, unit=unit, changed=a['changed'], added=a['added'], loops=a['loops'],
                           early=a['early'], time_pct=round(100 * (a['t'] / a['t0'] - 1), 1) if a['t0'] else None,
                           text_pct=round(100 * (a['text'] / a['text0'] - 1), 2) if a['text0'] else None,
                           funcs=a['funcs']))
    (OUT / 'summary.json').write_text(json.dumps(report, indent=1))
    for r in report:
        if r['changed'] or r['added'] or args.all:
            print('%-28s %-20s chg %4d add %3d loops %4d early %2d time %6s%% text %6s%%' % (
                r['variant'], r['unit'], r['changed'], r['added'], r['loops'], r['early'], r['time_pct'],
                r['text_pct']))


def main():
    p = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    sub = p.add_subparsers(dest='cmd', required=True)
    r = sub.add_parser('run')
    r.add_argument('--jobs', type=int, default=8)
    r.add_argument('--units')
    r.add_argument('--variants')
    s = sub.add_parser('summary')
    s.add_argument('--all', action='store_true')
    a = p.parse_args()
    if a.jobs > 8 if a.cmd == 'run' else False:
        raise SystemExit('at most 8 host jobs')
    (run if a.cmd == 'run' else summary)(a)



def flag_rows(path=None):
    """Per-variant totals over all units: units changed, functions changed or added, loop reports
    new or different, compile CPU and .text change (sums over every unit), early-exit and
    alignment-versioned loops that are new against -O2."""
    rows = [json.loads(l) for l in (path or OUT / 'results.jsonl').read_text().splitlines() if l.strip()]
    base = {(r['unit'], r['tu']): r for r in rows if r['variant'] == 'O2' and r['ok']}
    out = {}
    for r in rows:
        if r['variant'] == 'O2' or not r['ok'] or (r['unit'], r['tu']) not in base:
            continue
        b = base[(r['unit'], r['tu'])]
        a = out.setdefault(r['variant'], dict(units=set(), funcs=0, loops=0, cpu=0.0, cpu0=0.0, text=0, text0=0,
                                              early=0, align=0, per_unit={}))
        n = len(r['changed']) + len(r['added'])
        if n:
            a['units'].add(r['unit'])
            a['per_unit'][r['unit']] = a['per_unit'].get(r['unit'], 0) + n
        a['funcs'] += n
        a['loops'] += len([l for l in r['opt_new'] if LOOP.search(l)])
        a['cpu'] += r.get('cpu', r['seconds'])
        a['cpu0'] += b.get('cpu', b['seconds'])
        a['text'] += r['text'] or 0
        a['text0'] += b['text'] or 0
        a['early'] += len(set(r.get('early_exit', [])) - set(b.get('early_exit', [])))
        a['align'] += len([l for l in r['opt_new'] if 'versioned for vectorization to enhance alignment' in l])
    for v, a in out.items():
        a['units'] = sorted(a['units'])
        a['cpu_pct'] = round(100 * (a['cpu'] / a['cpu0'] - 1), 1)
        a['text_pct'] = round(100 * (a['text'] / a['text0'] - 1), 2)
    return out


if __name__ == '__main__' and len(sys.argv) > 1 and sys.argv[1] == 'rows':
    for v, a in sorted(flag_rows().items()):
        print('%-32s units %2d funcs %4d loops %4d cpu %6.1f%% text %6.2f%% early %2d align %3d | %s' % (
            v, len(a['units']), a['funcs'], a['loops'], a['cpu_pct'], a['text_pct'], a['early'], a['align'],
            ' '.join('%s:%d' % kv for kv in sorted(a['per_unit'].items()))))
    sys.exit(0)


if __name__ == '__main__':
    main()
