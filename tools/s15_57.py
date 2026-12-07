#!/usr/bin/env python3
"""S15-57 breadth check on public suites nobody in this project chose.

Breadth check only: these suites are held out from tuning (like Q3/Q5). Never tune GCC-KNC to them.

  inventory   list every program of every suite (source, version, licence, recipe) into manifest.json
  build       build every program with GCC 5.1.1 and GCC-KNC (serial; OpenMP for Rodinia/BOTS), lint
  stage       write the card jobs (driver, plans, file lists) and README with exact card_run lines
  collect     read the card outputs, verify outputs, record times, write manifest.json and report.json

Downloads live in .work/_shared/S15-57/src (never in git, never executed on the host); only binaries
built here by the two cross compilers run, and only on the card. Run with the shared Cygwin python3.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import math
import os
from pathlib import Path
import re
import shutil
import statistics
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
SHARED = ROOT.parent / '_shared' if ROOT.parent.name == '.work' else ROOT / '.work/_shared'
OUT = SHARED / 'S15-57'
SRC = OUT / 'src'
HERE = ROOT / 'tools/s15_57'
sys.path.insert(0, str(HERE))
MANIFEST = OUT / 'manifest.json'
DONOR_BIN = SHARED / 'toolchain/cross/bin'
KNC_BIN = SHARED / 'gcc-knc-16.2.0-5/bin'  # current knc (S15-58), not the frozen -4 install
SYSROOT = SHARED / 'toolchain/sysroot'
DONOR_GOMP = SHARED / 'donor-libgomp/lib64'
LINK = ['-Wl,-rpath-link,' + str(SYSROOT / 'lib64'), '-Wl,-rpath-link,' + str(SYSROOT / 'usr/lib64')]

CONFIGS = {
    'gcc-5.1.1-O2': dict(compiler='donor', flags=['-O2'], omp=False, tag='d'),
    'gcc-knc-O2': dict(compiler='knc', flags=['-O2', '-march=knc'], omp=False, tag='k'),
    'gcc-knc-phinix': dict(compiler='knc', flags=['-mphinix', '-march=knc', '-mknc-card=7120'], omp=False, tag='p'),
    'gcc-5.1.1-O2-omp': dict(compiler='donor', flags=['-O2'], omp=True, tag='do'),
    'gcc-knc-O2-omp': dict(compiler='knc', flags=['-O2', '-march=knc'], omp=True, tag='ko'),
    # Graphite arm (S15-59 input): -O3 against -O3 -floop-nest-optimize, serial; opt-info counts the nests.
    'gcc-knc-O3': dict(compiler='knc', flags=['-O3', '-march=knc'], omp=False, tag='k3'),
    'gcc-knc-O3-graphite': dict(compiler='knc', flags=['-O3', '-march=knc', '-floop-nest-optimize'], omp=False,
                                tag='kg', optinfo=True),
}
SERIAL_CONFIGS = ('gcc-5.1.1-O2', 'gcc-knc-O2', 'gcc-knc-phinix')
OMP_CONFIGS = ('gcc-5.1.1-O2-omp', 'gcc-knc-O2-omp')
GRAPHITE_CONFIGS = ('gcc-knc-O3', 'gcc-knc-O3-graphite')
GRAPHITE_RUN = ('gcc-5.1.1-O2',) + GRAPHITE_CONFIGS
# FMA contraction arms (lead 2026-11-22): the six programs whose results differed in card round 1 are rebuilt
# with -ffp-contract=off on both sides. Equal then: the difference was FMA contraction (expected); still
# different: a bug candidate to reduce.
FPC_FLAG = '-ffp-contract=off'
FPC_BASE = {}
for _base in ('gcc-5.1.1-O2', 'gcc-knc-O2', 'gcc-knc-phinix') + GRAPHITE_CONFIGS:
    CONFIGS[_base + '-fpc'] = dict(CONFIGS[_base], flags=CONFIGS[_base]['flags'] + [FPC_FLAG],
                                   tag=CONFIGS[_base]['tag'] + 'f')
    FPC_BASE[_base + '-fpc'] = _base
FPC_VS_DONOR = ('gcc-5.1.1-O2-fpc', 'gcc-knc-O2-fpc', 'gcc-knc-phinix-fpc')
FPC_VS_O3 = ('gcc-knc-O3-fpc', 'gcc-knc-O3-graphite-fpc')
FPC_PROGRAMS = {'polybench.gramschmidt': FPC_VS_DONOR, 'rodinia.cfd': FPC_VS_DONOR, 'rodinia.heartwall': FPC_VS_DONOR,
                'polybench.seidel-2d': FPC_VS_O3, 'tsvc2.all': FPC_VS_O3, 'llvm.Misc.himenobmtxpa': FPC_VS_O3}
# Source-level rounding cases proved for the donor comparisons with contraction disabled.
# The card comparator applies each policy only to the documented output.
FPC_SENSITIVE_MODES = {
    'polybench.gramschmidt': {'arrays.bin': 'gramschmidt-pivot'},
    'rodinia.cfd': {'momentum': 'cfd-cell0-y'},
    'rodinia.heartwall': {'result.txt': 'heartwall-tie'},
}


def fpc_pairs(p):
    """(reference, config, tolerance, exact) checks of the contraction-off arms of program P."""
    arms = FPC_PROGRAMS.get(p['binary_key'], ())
    if arms == FPC_VS_DONOR:
        return [(arms[0], c, p['tol'], False) for c in arms[1:]]
    if arms == FPC_VS_O3:
        return [(arms[0], arms[1], [0.0, 0.0], True)]
    return []  # card jobs: GCC 5.1.1 checks -O3, -O3 checks graphite exactly
NEST = 'optimized: loop nest optimized'
REFERENCE = {False: 'gcc-5.1.1-O2', True: 'gcc-5.1.1-O2-omp'}
# Language standards are fixed for both compilers (GCC 5.1.1's defaults), so the two builds compile the same
# language. GCC-KNC also gets -fpermissive on C: a diagnostic-only flag that keeps old K&R code compiling
# under GCC 14+'s implicit-int/implicit-declaration errors. No optimization flag differs from the configs.
STD = {'c': ['-std=gnu11'], 'c++': ['-std=gnu++14']}
KNC_C_DIAGNOSTICS = ['-fpermissive']
HELD_OUT = {'adi', 'durbin', 'smallpt', 'bzip2', 'md', 'fftw', 'q3', 'q5'}
TSVC_ITERATIONS = 10000  # upstream 100000; reduced 10x in the build copy only, equally for every compiler
# Validation traps (lead note 2026-11-19 14:58): upstream prints the checksum with %f and many reductions (s311)
# return a checksum recomputed from the inputs, so the build copy also prints the checksum in hex (%a) and the
# value each loop last passed to dummy() (its computed reduction result), captured by tools/s15_57/tsvc_dummy.c.
TSVC_PRINT = ('    printf("%10.3f\\t%f\\n", taken, result);\n',
              '    printf("%10.3f\\t%f\\t%a\\t%a\\n", taken, result, result, (double)s15_dummy_s);\n')
TSVC_CALL = ('    double result = vector_func(&func_args);\n',
             '    s15_dummy_s = 0;\n    double result = vector_func(&func_args);\n')

SUITES = {
    'polybench': dict(
        source_url='.work/_shared/corpus/polybench-c-4.2.1-beta.tar.gz (http://web.cse.ohio-state.edu/~pouchet.2/software/polybench/)',
        version='4.2.1-beta', licence='Ohio State University software distribution licence (LICENSE.txt)',
        licence_file='polybench/polybench-c-4.2.1-beta/LICENSE.txt', gpl=False),
    'tsvc2': dict(
        source_url='https://github.com/UoB-HPC/TSVC_2', version='commit 911fc639b933df38a7728477ce4b2e68e9c8eeff',
        licence='University of Illinois/NCSA (license.txt)',
        licence_file='tsvc2/TSVC_2-911fc639b933df38a7728477ce4b2e68e9c8eeff/license.txt', gpl=False),
    'llvm': dict(
        source_url='https://github.com/llvm/llvm-test-suite (SingleSource/Benchmarks)',
        version='llvmorg-23.1.6 (commit 2919e55176a572ee085cb46b291c47b7092c363e)',
        licence='Apache-2.0 WITH LLVM-exception and legacy NCSA (LICENSE.TXT); per-directory notices',
        licence_file='llvm-test-suite/repo/LICENSE.TXT', gpl=False),
    'rodinia': dict(
        source_url='https://www.cs.virginia.edu/~skadron/lava/rodinia/Packages/rodinia_3.1.tar.bz2',
        version='3.1', licence='University of Virginia BSD-style (LICENSE); some applications carry their own notices',
        licence_file='rodinia/rodinia_3.1/LICENSE', gpl=False),
    'embench': dict(
        source_url='https://github.com/embench/embench-iot', version='embench-1.0 (0466a18e4f6b47e19598d7c6ba72916d54b68f65)',
        licence='GPL-3.0-or-later (COPYING); built and run only',
        licence_file='embench/embench-iot-embench-1.0/COPYING', gpl=True),
    'bots': dict(
        source_url='https://github.com/bsc-pm/bots', version='v1.1.2 (bd30b7b2a0d8005c5f90df9e030f6cf507aece99)',
        licence='GPL-2.0-or-later (LICENSE); built and run only',
        licence_file='bots/bots-1.1.2/LICENSE', gpl=True),
}


def check_manifest(data):
    """Problems that keep a program from counting: missing source/version/licence, build status or verified output."""
    problems = []
    suites = data.get('suites') or {}
    for name, suite in suites.items():
        for field in ('source_url', 'version', 'licence'):
            if not suite.get(field):
                problems.append('%s: missing %s' % (name, field))
    programs = data.get('programs') or []
    if not programs:
        problems.append('no programs')
    for p in programs:
        pid = '%s/%s' % (p.get('suite'), p.get('name'))
        if p.get('suite') not in suites:
            problems.append('%s: unknown suite' % pid)
        stem = re.sub(r'\.(c|cpp|cc)$', '', str(p.get('name', '')).lower()).split('/')[-1]
        if stem in HELD_OUT:
            problems.append('%s: held-out program' % pid)
        builds, verified = p.get('builds') or {}, p.get('verified') or {}
        for config in p.get('configs') or SERIAL_CONFIGS:
            build = builds.get(config) or {}
            status = build.get('status')
            if status not in ('built', 'failed'):
                problems.append('%s %s: no build status' % (pid, config))
            elif status == 'failed':
                if not build.get('reason'):
                    problems.append('%s %s: failed build without a reason' % (pid, config))
                if CONFIGS.get(config, {}).get('compiler') == 'knc' and not build.get('ticket'):
                    problems.append('%s %s: GCC-KNC build failure without a ticket' % (pid, config))
            elif verified.get(config) != 'pass':
                problems.append('%s %s: output not verified (%s)' % (pid, config, verified.get(config)))
        problems += check_graphite(p, pid, builds, verified)
    return problems


def check_graphite(p, pid, builds, verified):
    """Graphite arm: both -O3 builds have a status; a program graphite changed needs both outputs verified."""
    if 'graphite' not in p and not any(c in builds for c in GRAPHITE_CONFIGS):
        return []  # manifest written before the graphite arm existed
    problems = []
    for config in GRAPHITE_CONFIGS:
        build = builds.get(config) or {}
        if build.get('status') not in ('built', 'failed'):
            problems.append('%s %s: no build status' % (pid, config))
        elif build['status'] == 'failed' and not (build.get('reason') and build.get('ticket')):
            problems.append('%s %s: GCC-KNC build failure without a reason and ticket' % (pid, config))
    if (p.get('graphite') or {}).get('changed'):
        for config in GRAPHITE_CONFIGS:
            if verified.get(config) != 'pass':
                problems.append('%s %s: graphite changed the code but output not verified (%s)'
                                % (pid, config, verified.get(config)))
    return problems


# ---------------------------------------------------------------------------------------------- inventory

def program(suite, name, category, sources, **kw):
    record = dict(suite=suite, name=name, category=category, sources=[str(s) for s in sources],
                  lang='c++' if any(str(s).endswith(('.cpp', '.cc')) for s in sources) else 'c',
                  includes=[], defines=[], cflags=[], libs=['-lm'], args=[], omp_args=None, stdin=None,
                  inputs=[], outputs=[], check=None, configs=list(SERIAL_CONFIGS), show=False, hash=False,
                  tol=[0.0, 0.0], timeout=900)
    record.update(kw)
    for key in ('includes', 'inputs'):
        record[key] = [str(x) for x in record[key]]
    if record['omp_args'] is not None:
        record['configs'] = list(SERIAL_CONFIGS) + list(OMP_CONFIGS)
    return record


def inventory_polybench():
    base = SRC / 'polybench/polybench-c-4.2.1-beta'
    m4 = {'gemm', 'atax', 'cholesky', 'ludcmp', 'jacobi-2d', 'heat-3d'}
    answer = []
    for source in sorted(base.rglob('*.c')):
        name = source.stem
        if 'utilities' in source.parts or name == 'Nussinov.orig' or name in HELD_OUT:
            continue
        category = source.parent.parent.name if source.parent.parent != base else source.parent.name
        answer.append(program('polybench', name, category, [source, base / 'utilities/polybench.c', HERE / 's15_polybench.c'],
                              includes=[base / 'utilities', source.parent], defines=['POLYBENCH_DUMP_ARRAYS'],
                              cflags=['-include', str(HERE / 's15_polybench.h')], outputs=['arrays.bin'],
                              tol=[1e-8, 1e-6], m4_overlap=name in m4,
                              check='complete live-outs (unrounded, arrays.bin) vs GCC 5.1.1, abs 1e-8 / rel 1e-6 (ADR-0015 tolerance); upstream LARGE dataset'))
    return answer


TSVC_CATEGORIES = [(r'^s1\d', 'dependence analysis (s1xx)'), (r'^s2\d', 'vectorization (s2xx)'),
                   (r'^s3\d', 'idiom recognition (s3xx)'), (r'^s4\d', 'language completeness (s4xx)'),
                   (r'^s0', 'control loops'), (r'^v', 'control loops')]


def tsvc_category(loop):
    return next(c for pattern, c in TSVC_CATEGORIES if re.match(pattern, loop))


def tsvc_source():
    """Build copy of TSVC-2 src/ with only the iteration count changed (header define)."""
    original = SRC / 'tsvc2/TSVC_2-911fc639b933df38a7728477ce4b2e68e9c8eeff/src'
    copy = OUT / 'build/tsvc2-src'
    copy.mkdir(parents=True, exist_ok=True)
    for f in original.iterdir():
        if f.suffix in ('.c', '.h'):
            text = f.read_text()
            edits = {'common.h': [('#define iterations 100000\n', '#define iterations %d\n' % TSVC_ITERATIONS)],
                     'tsvc.c': [TSVC_PRINT, TSVC_CALL,
                                ('void time_function(', 'extern volatile real_t s15_dummy_s;\nvoid time_function(')]}
            for old, new in edits.get(f.name, []):
                if text.count(old) != 1:
                    raise RuntimeError('TSVC %s does not match the pinned commit (%r)' % (f.name, old))
                text = text.replace(old, new)
            if f.name == 'dummy.c':
                text = (HERE / 'tsvc_dummy.c').read_text()
            (copy / f.name).write_text(text)
    return copy


def tsvc_functions():
    """Loop name -> (first line, last line) of its function in the build copy of tsvc.c (maps opt-info lines)."""
    lines = (OUT / 'build/tsvc2-src/tsvc.c').read_text().splitlines()
    starts = [(i + 1, m.group(1)) for i, l in enumerate(lines) for m in [re.match(r'^real_t (\w+)\(struct args_t', l)] if m]
    return {name: (start, (starts[k + 1][0] - 1) if k + 1 < len(starts) else len(lines))
            for k, (start, name) in enumerate(starts)}


def inventory_tsvc():
    src = tsvc_source()
    loops = re.findall(r'time_function\(&(\w+),', (src / 'tsvc.c').read_text())
    # One binary; each loop is its own program record (its own checksum and TSVC's own per-loop timer).
    return [program('tsvc2', loop, tsvc_category(loop), [src / 'tsvc.c', src / 'common.c', src / 'dummy.c'],
                    binary_key='tsvc2.all', show=True, tol=[0.0, 1e-3],
                    check='per-loop checksum (hex, full precision) and the loop\'s own last value passed to dummy() '
                          '(reduction result) vs GCC 5.1.1, rel 1e-3 (float); iterations %d (upstream 100000)'
                          % TSVC_ITERATIONS)
            for loop in loops]


LLVM_DIRS = {  # directory: (benchmarking-only sources or None for every source, extra flags, FP abs tol, FP rel tol, hash)
    'Adobe-C++': (None, [], 0.01, 0.0, False),
    'BenchmarkGame': (None, [], 0.0, 0.0, False),
    'BenchmarkGame/Large': (None, [], 0.0, 0.0, True),
    'CoyoteBench': (None, [], 0.0, 0.0, False),
    'Dhrystone': (None, [], 0.0, 0.0, False),
    'Linpack': (None, ['-ffp-contract=off', '-DFMA_DISABLED=1'], 0.0, 0.0001, False),
    'McGill': (['chomp.c', 'misr.c', 'queens.c'], [], 0.0, 0.001, False),
    'Misc': (['ReedSolomon.c', 'evalloop.c', 'fbench.c', 'ffbench.c', 'flops-1.c', 'flops-2.c', 'flops-3.c', 'flops-4.c',
              'flops-5.c', 'flops-6.c', 'flops-7.c', 'flops-8.c', 'flops.c', 'fp-convert.c', 'himenobmtxpa.c',
              'lowercase.c', 'mandel-2.c', 'mandel.c', 'matmul_f64_4x4.c', 'oourafft.c', 'perlin.c', 'pi.c',
              'revertBits.c', 'richards_benchmark.c', 'salsa20.c', 'whetstone.c', 'dt.c'], [], 0.0, 0.001, False),
    'Misc-C++': (None, [], 0.01, 0.0, False),
    'Misc-C++/Large': (None, ['-ffp-contract=off', '-DFMA_DISABLED=1'], 0.01, 0.0, True),
    'Misc-C++-EH': (None, ['-pthread'], 0.0, 0.0, False),
    'Shootout': (['ackermann.c', 'ary3.c', 'fib2.c', 'hash.c', 'heapsort.c', 'lists.c', 'matrix.c', 'methcall.c',
                  'nestedloop.c', 'objinst.c', 'random.c', 'sieve.c', 'strcat.c'], [], 0.0, 0.0, False),
    'Shootout-C++': (['ackermann.cpp', 'ary.cpp', 'ary2.cpp', 'ary3.cpp', 'fibo.cpp', 'hash.cpp', 'hash2.cpp',
                      'heapsort.cpp', 'lists.cpp', 'lists1.cpp', 'matrix.cpp', 'methcall.cpp', 'moments.cpp',
                      'nestedloop.cpp', 'objinst.cpp', 'random.cpp', 'sieve.cpp', 'strcat.cpp'], [], 0.0, 1e-8, False),
    'Shootout-C++/EH': (None, [], 0.0, 0.0, False),
    'Stanford': (['Bubblesort.c', 'FloatMM.c', 'Oscar.c', 'Perm.c', 'Puzzle.c', 'Queens.c', 'Quicksort.c', 'RealMM.c',
                  'Towers.c', 'Treesort.c'], [], 0.0, 0.001, False),
}


def inventory_llvm():
    base = SRC / 'llvm-test-suite/repo/SingleSource/Benchmarks'
    answer = []
    for directory, (sources, flags, abstol, reltol, hashed) in LLVM_DIRS.items():
        path = base / directory
        files = [path / s for s in sources] if sources else sorted(
            f for f in path.iterdir() if f.suffix in ('.c', '.cpp'))
        for f in files:
            reference = f.with_suffix('.reference_output')
            libs = ['-lm'] + (['-pthread'] if '-pthread' in flags else [])
            answer.append(program('llvm', '%s/%s' % (directory, f.stem), directory.split('/')[0], [f],
                                  cflags=flags, libs=libs, show=not hashed, hash=hashed, tol=[abstol, reltol],
                                  reference=str(reference),
                                  check=('md5 of stdout+exit vs upstream reference_output' if hashed else
                                         'stdout+exit vs upstream reference_output (fpcmp abs %g rel %g)' % (abstol, reltol))))
    return answer


EMBENCH_MHZ = 1000


def inventory_embench():
    base = SRC / 'embench/embench-iot-embench-1.0'
    support = [base / 'support/main.c', base / 'support/beebsc.c',
               base / 'config/native/boards/default/boardsupport.c',
               base / 'config/native/chips/speed-test-gcc/chipsupport.c']
    answer = []
    for bench in sorted(p for p in (base / 'src').iterdir() if p.is_dir()):
        answer.append(program('embench', bench.name, 'embench', sorted(bench.glob('*.c')) + support,
                              includes=[base / 'support', base / 'config/native/boards/default',
                                        base / 'config/native/chips/speed-test-gcc', base / 'config/native', bench],
                              defines=['CPU_MHZ=%d' % EMBENCH_MHZ, 'WARMUP_HEAT=1'],
                              check='built-in verify_benchmark (exit status 0); CPU_MHZ=%d' % EMBENCH_MHZ))
    return answer


BOTS_APPS = {  # app (omp-tasks dir): (extra sources, run-script default arguments, input file)
    'alignment/alignment_single': (['sequence.c'], ['-f', 'prot.100.aa'], 'alignment/prot.100.aa'),
    'concom': ([], [], None),
    'fft': ([], ['-n', str(32 * 1024 * 1024)], None),
    'fib': ([], ['-n', '20'], None),
    'floorplan': ([], ['-f', 'input.20'], 'floorplan/input.20'),
    'health': ([], ['-f', 'medium.input'], 'health/medium.input'),
    'knapsack': ([], ['-f', 'knapsack-036.input'], 'knapsack/knapsack-036.input'),
    'nqueens': ([], ['-n', '14'], None),
    'sort': ([], ['-n', str(32 * 1024 * 1024)], None),
    'sparselu/sparselu_single': ([], ['-n', '25', '-m', '25'], None),
    'strassen': ([], ['-n', '1024'], None),
    'uts': (['brg_sha1.c'], ['-f', 'medium.input'], 'uts/medium.input'),
}


def inventory_bots():
    base = SRC / 'bots/bots-1.1.2'
    answer = []
    for app, (extra, args, data) in BOTS_APPS.items():
        directory = base / 'omp-tasks' / app
        name = app.split('/')[0]
        main = directory.name.split('_')[0] if '_' in directory.name else directory.name
        sources = [directory / (main + '.c')] + [directory / e for e in extra] + [
            base / 'common/bots_main.c', base / 'common/bots_common.c']
        info = ['CDATE="s15-57"', 'CC="cc"', 'LD="cc"', 'CMESSAGE="s15-57"', 'LDFLAGS="s15-57"', 'CFLAGS="s15-57"']
        # Staged as <app>-<file> because two apps ship a medium.input; '::' gives the card name.
        card = '%s-%s' % (name, Path(data).name) if data else None
        inputs = ['%s::%s' % (base / 'inputs' / data, card)] if data else []
        args = [card if a == Path(data or '-').name else a for a in args]
        answer.append(program('bots', name, 'bots', sources, includes=[base / 'common', directory], defines=info,
                              args=['../' + a if a == card else a for a in args] + ['-c'],
                              omp_args=['../' + a if a == card else a for a in args] + ['-c'], inputs=inputs,
                              show=True, omp_stub=True,
                              check='status line exactly "Verification = successful" (-c: sequential result or '
                                    'known answer, computed by the same binary); any UNSUCCESSFUL or error text fails'))
    return answer


def inventory():
    programs = (inventory_polybench() + inventory_tsvc() + inventory_llvm() + inventory_embench() +
                inventory_bots() + inventory_rodinia())
    seen = set()
    for p in programs:
        key = (p['suite'], p['name'])
        if key in seen:
            raise RuntimeError('duplicate program %s/%s' % key)
        seen.add(key)
        p.setdefault('binary_key', '%s.%s' % (p['suite'], re.sub(r'[^A-Za-z0-9+._-]', '.', p['name'])))
    return programs


def inventory_rodinia():
    import s15_57_rodinia  # Rodinia recipes are long; kept apart
    return s15_57_rodinia.inventory_rodinia()


# ---------------------------------------------------------------------------------------------- build

def driver(config, lang):
    info = CONFIGS[config]
    return str((DONOR_BIN if info['compiler'] == 'donor' else KNC_BIN) /
               ('k1om-mpss-linux-' + ('g++' if lang == 'c++' else 'gcc')))


def compile_commands(p, config, directory):
    info = CONFIGS[config]
    lang = p['lang']
    common = list(info['flags'])
    if info['omp']:
        common.append('-fopenmp')
    objects, commands = [], []
    for source in p['sources']:
        slang = 'c++' if source.endswith(('.cpp', '.cc')) else 'c'
        flags = common + STD[slang] + (KNC_C_DIAGNOSTICS if slang == 'c' and info['compiler'] == 'knc' else [])
        flags += p['cflags'] if not source.startswith(str(HERE)) else []
        flags += ['-I' + str(i) for i in p['includes']] + ['-D' + d for d in p['defines']]
        if p.get('omp_stub') and not info['omp']:
            flags += ['-I' + str(HERE / 'omp_stub')]
        if info['omp'] and info['compiler'] == 'donor':
            flags += ['-I' + str(HERE / 'donor_omp')]
        obj = directory / ('%02d-%s.o' % (len(objects), Path(source).stem))
        if info.get('optinfo'):
            flags += ['-fopt-info-loop-optimized=' + str(obj.with_suffix('.optinfo'))]
        commands.append([driver(config, slang)] + flags + ['-c', source, '-o', str(obj)])
        objects.append(str(obj))
    binary = directory / 'program'
    link = [driver(config, lang)] + common + ['-s', '-static-libgcc'] + (['-static-libstdc++'] if lang == 'c++' else [])
    if info['omp'] and info['compiler'] == 'donor':
        link += ['-B' + str(DONOR_GOMP), '-L' + str(DONOR_GOMP)]
    if info['omp'] and info['compiler'] == 'knc':
        link += ['-Wl,-Bstatic', '-lgomp', '-Wl,-Bdynamic']  # static, like the donor's libgomp.a
    if p.get('omp_stub') and not info['omp']:
        objects.append(str(directory / 'omp_stub.o'))
        commands.append([driver(config, 'c')] + common + STD['c'] + ['-c', str(HERE / 'omp_stub/omp_stub.c'),
                                                                     '-o', objects[-1]])
        commands.insert(0, commands.pop())
    commands.append(link + objects + LINK + p['libs'] + ['-lpthread', '-o', str(binary)])
    return commands, binary


def build_one(p, config):
    directory = OUT / 'build' / CONFIGS[config]['tag'] / p['binary_key']
    shutil.rmtree(directory, ignore_errors=True)
    directory.mkdir(parents=True)
    commands, binary = compile_commands(p, config, directory)
    log = directory / 'build.log'
    with log.open('w') as handle:
        for command in commands:
            handle.write('$ ' + ' '.join(command) + '\n')
            handle.flush()
            result = subprocess.run(command, stdout=handle, stderr=subprocess.STDOUT, cwd=directory)
            if result.returncode:
                return dict(status='failed', reason=failure_reason(log), log=str(log))
        lint = subprocess.run([sys.executable, str(ROOT / 'tools/knc_lint'), str(binary)],
                              stdout=handle, stderr=subprocess.STDOUT)
        if lint.returncode:
            return dict(status='failed', reason='knc_lint failed', log=str(log))
    for f in directory.glob('*.o'):
        f.unlink()
    answer = dict(status='built', binary=str(binary), bytes=binary.stat().st_size, log=str(log))
    if CONFIGS[config].get('optinfo'):
        sites = [l.split(': ')[0] for f in sorted(directory.glob('*.optinfo'))
                 for l in f.read_text(errors='replace').splitlines() if NEST in l]
        answer.update(nests=len(sites), nest_sites=sites)
    return answer


def failure_reason(log):
    text = log.read_text(errors='replace')
    lines = [l for l in text.splitlines() if re.search(r'error|internal compiler|Error', l) and not l.startswith('$ ')]
    return (lines[0] if lines else text.strip().splitlines()[-1])[:300]


def build(programs, only=None, jobs=8, configs=None):
    data = load_manifest()
    done = {(p['suite'], p['name']): p for p in data.get('programs', [])}
    units = {}
    for p in programs:
        if only and p['suite'] not in only:
            continue
        for config in list(p['configs']) + list(GRAPHITE_CONFIGS) + list(FPC_PROGRAMS.get(p['binary_key'], ())):
            if configs and config not in configs:
                continue
            units.setdefault((p['binary_key'], config), p)
    with ThreadPoolExecutor(jobs) as pool:
        results = dict(zip(units, pool.map(lambda kv: build_one(kv[1], kv[0][1]), units.items())))
    for p in programs:
        old = done.get((p['suite'], p['name']), {})
        p['builds'] = old.get('builds', {})
        p['verified'] = old.get('verified', {})
        p['times'] = old.get('times', {})
        for config in list(p['configs']) + list(GRAPHITE_CONFIGS) + list(FPC_PROGRAMS.get(p['binary_key'], ())):
            if (p['binary_key'], config) in results:
                p['builds'][config] = results[(p['binary_key'], config)]
        graphite_changed(p)
    write_manifest(programs)
    failed = [(k, r['reason']) for k, r in results.items() if r['status'] != 'built']
    print('built %d of %d units; failures %d' % (len(results) - len(failed), len(results), len(failed)))
    for (key, config), reason in failed:
        print('FAILED %s %s: %s' % (key, config, reason))


def graphite_changed(p):
    """Record whether -floop-nest-optimize changed the program: stripped binaries differ (TSVC: per loop, the
    nests graphite reports inside the loop's own function). Only changed programs are card-timed."""
    builds = p.get('builds', {})
    a, b = builds.get(GRAPHITE_CONFIGS[0], {}), builds.get(GRAPHITE_CONFIGS[1], {})
    if a.get('status') != 'built' or b.get('status') != 'built':
        p.pop('graphite', None)
        return
    differs = Path(a['binary']).read_bytes() != Path(b['binary']).read_bytes()
    nests = b.get('nests', 0)
    if p['suite'] == 'tsvc2':
        first, last = tsvc_functions().get(p['name'], (0, -1))
        nests = sum(1 for s in b.get('nest_sites', [])
                    if s.split(':')[0].endswith('tsvc.c') and first <= int(s.split(':')[1]) <= last)
        changed = differs and nests > 0
    else:
        changed = differs
    p['graphite'] = dict(nests=nests, binary_differs=differs, changed=changed)


def load_manifest():
    return json.loads(MANIFEST.read_text()) if MANIFEST.is_file() else {}


EXCLUDED = {
    'polybench': {'adi': 'held out (ADR-0016)', 'durbin': 'held out (ADR-0016)',
                  'Nussinov.orig': 'original variant of nussinov kept by upstream, not a benchmark'},
    'tsvc2': {},
    'llvm': {'Polybench/': 'counted once in the polybench suite; also contains held-out adi and durbin',
             'SmallPT/': 'held out (Q5 smallpt)',
             'Misc/aarch64-init-cpu-features.c': 'AArch64-only test',
             'hello, reversefile, spellcheck, sumcol, wc, wordfreq, exptree, IntMM':
                 'outside the suite benchmark set (TEST_SUITE_BENCHMARKING_ONLY)'},
    'embench': {},
    'bots': {'alignment_for, sparselu_for': 'second variant of an included app (alignment_single, sparselu_single)',
             'tied, cutoff variants': 'build variants of the same apps; the base untied version is used'},
}


def write_manifest(programs):
    import s15_57_rodinia
    suites = {name: dict(info) for name, info in SUITES.items()}
    excluded = dict(EXCLUDED, rodinia=dict(s15_57_rodinia.EXCLUDED))
    for name in suites:
        suites[name]['excluded'] = excluded[name]
    MANIFEST.write_text(json.dumps(dict(suites=suites, configs=CONFIGS, programs=programs), indent=1) + '\n')


# ---------------------------------------------------------------------------------------------- stage

STAGE_LIMIT = 56 * 1024 * 1024  # card_run maxStageMiB is 64; leave room for helpers
REPS = 2


def card_name(p, config):
    return '%s.%s' % (p['binary_key'], CONFIGS[config]['tag'])


def stage(programs, reps=REPS, done=None, rerun=()):
    from s15_57_stage import write_jobs
    write_jobs(programs, reps, done, set(rerun or ()))


# ---------------------------------------------------------------------------------------------- collect

def collect(paths):
    from s15_57_collect import collect_outputs
    collect_outputs(paths)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest='command', required=True)
    sub.add_parser('inventory')
    b = sub.add_parser('build')
    b.add_argument('--only', nargs='*')
    b.add_argument('--jobs', type=int, default=8)
    b.add_argument('--configs', nargs='*', help='rebuild only these configurations (default: all)')
    s = sub.add_parser('stage')
    s.add_argument('--reps', type=int, default=REPS)
    s.add_argument('--done', help='card output directory: stage only jobs not yet run, pack compute-bound ones')
    s.add_argument('--rerun', nargs='*', help='with --done: binary keys (or omp) to run again in every round')
    c = sub.add_parser('collect')
    c.add_argument('outputs', nargs='+')
    args = parser.parse_args(argv)
    os.environ.setdefault('TMPDIR', str(SHARED.parent / '_state/S15-57-tmp'))
    Path(os.environ['TMPDIR']).mkdir(parents=True, exist_ok=True)
    if args.command == 'inventory':
        programs = inventory()
        old = {(p['suite'], p['name']): p for p in load_manifest().get('programs', [])}
        for p in programs:
            for field in ('builds', 'verified', 'times'):
                p[field] = old.get((p['suite'], p['name']), {}).get(field, {})
        write_manifest(programs)
        counts = {}
        for p in programs:
            counts[p['suite']] = counts.get(p['suite'], 0) + 1
        print(json.dumps(counts))
    elif args.command == 'build':
        build(inventory(), args.only, args.jobs, args.configs)
    elif args.command == 'stage':
        stage(load_manifest()['programs'], args.reps, args.done, args.rerun)
    else:
        collect(args.outputs)


if __name__ == '__main__':
    main()
