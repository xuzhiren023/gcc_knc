#!/usr/bin/env python3
"""S15-62 hard cases with little headroom: serial adaptive solvers, pointer chasing, search.

Breadth only: these programs are held out from tuning (like S15-57). Never tune GCC-KNC to them.

  build       build every unit with GCC 5.1.1 -O2 and GCC-KNC -O2, -O3 -march=knc, -mphinix; lint; manifest.json
  stage       write the card plans, file lists and README with exact card_run lines (serial, one core)
  collect     read card outputs, check every result, write manifest.json and report.json

Sources live in .work/_shared/S15-62/src (never in git, never executed on the host); only binaries built here by
the two cross compilers run, and only on the card. Run with the shared Cygwin python3.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import math
import os
from pathlib import Path
import random
import re
import shutil
import statistics
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
SHARED = ROOT.parent / '_shared' if ROOT.parent.name == '.work' else ROOT / '.work/_shared'
OUT = SHARED / 'S15-62'
SRC = OUT / 'src'
HERE = ROOT / 'tools/s15_62'
MANIFEST = OUT / 'manifest.json'
REPORT = OUT / 'report.json'
CARD = OUT / 'card'
DONOR_BIN = SHARED / 'toolchain/cross/bin'
KNC_PREFIX = os.environ.get('S15_62_KNC_PREFIX') or next(
    (str(SHARED / p) for p in ('gcc-knc-16.2.0-5', 'gcc-knc-16.2.0-4') if (SHARED / p).is_dir()), '')
KNC_BIN = Path(KNC_PREFIX) / 'bin'
SYSROOT = SHARED / 'toolchain/sysroot'
LINK = ['-Wl,-rpath-link,' + str(SYSROOT / 'lib64'), '-Wl,-rpath-link,' + str(SYSROOT / 'usr/lib64')]

CONFIGS = {
    'gcc-5.1.1-O2': dict(compiler='donor', flags=['-O2'], tag='d'),
    'gcc-knc-O2': dict(compiler='knc', flags=['-O2', '-march=knc'], tag='k2'),
    'gcc-knc-O3': dict(compiler='knc', flags=['-O3', '-march=knc'], tag='k3'),
    'gcc-knc-phinix': dict(compiler='knc', flags=['-mphinix', '-march=knc', '-mknc-card=7120'], tag='p'),
}
DONOR = 'gcc-5.1.1-O2'
KNC_CONFIGS = [c for c in CONFIGS if CONFIGS[c]['compiler'] == 'knc']
# Language standards are the same for both compilers (GCC 5.1.1 defaults). GCC-KNC also gets diagnostic-only
# flags that keep old code compiling under GCC 14+ errors (implicit int and declarations; Fortran 77 argument
# type mismatches in ODEPACK). No optimization flag differs from the configs.
STD = {'c': ['-std=gnu11'], 'c++': ['-std=gnu++14'], 'fortran': []}
KNC_DIAGNOSTICS = {'c': ['-fpermissive'], 'c++': [], 'fortran': ['-fallow-argument-mismatch']}
HELD_OUT = {'bzip2', 'md', 'q3', 'smallpt', 'q5', 'adi', 'durbin', 'fftw'}

LLVM = SRC / 'llvm-test-suite/repo'
LLVM_PIN = 'llvmorg-23.1.6 (commit 2919e55176a572ee085cb46b291c47b7092c363e)'
LLVM_URL = 'https://github.com/llvm/llvm-test-suite'
LLVM_LICENCE = 'Apache-2.0 WITH LLVM-exception (legacy NCSA)'
ODEPACK_PIN = 'netlib, unversioned (files dated 2001-2005; see SOURCES.txt)'
SOURCES = {
    'odepack': dict(source_url='https://netlib.org/odepack/', pin=ODEPACK_PIN,
                    licence='public domain (LLNL: "in the public domain and freely available")'),
    'quadpack': dict(source_url='https://github.com/jacobwilliams/quadpack',
                     pin='tag 2.1.2 (commit d57fa08aedc867fff724665d790ddb7e60675f15)',
                     licence='BSD-3-Clause (original QUADPACK public domain)'),
    'olden': dict(source_url=LLVM_URL + ' MultiSource/Benchmarks/Olden', pin=LLVM_PIN,
                  licence=LLVM_LICENCE + ' plus Olden notice (Rogers, Carlisle 1994-1996; no sale)'),
    'ptrdist': dict(source_url=LLVM_URL + ' MultiSource/Benchmarks/Ptrdist', pin=LLVM_PIN,
                    licence=LLVM_LICENCE + ' plus per-program notices'),
    'fhourstones': dict(source_url=LLVM_URL + ' MultiSource/Benchmarks/Fhourstones*', pin=LLVM_PIN,
                        licence='John Tromp notice (not for sale)'),
    'minisat': dict(source_url=LLVM_URL + ' MultiSource/Applications/minisat', pin=LLVM_PIN, licence='MIT'),
}
PTRDIST_LICENCE = {'anagram': 'LLVM plus Raymond Chen 1991 notice', 'ft': 'LLVM plus Wisconsin 1993 and UC 1983 notices',
                   'bc': 'GPL-2.0 (build and run only)', 'ks': 'GPL-2.0 (build and run only)',
                   'yacr2': 'GPL-2.0 (build and run only)'}

# name: (directory, cppflags, args, stdin, inputs, abstol, reltol, hashed, lang, libs, expected exit, est. seconds)
OLDEN = 'MultiSource/Benchmarks/Olden/'
PTRDIST = 'MultiSource/Benchmarks/Ptrdist/'
LLVM_UNITS = {
    'olden/treeadd': (OLDEN + 'treeadd', ['-DTORONTO'], ['22'], None, [], 0, 0, False, 'c', [], 0, 3),
    'olden/bisort': (OLDEN + 'bisort', ['-DTORONTO'], ['700000'], None, [], 0, 0, False, 'c', ['-lm'], 0, 10),
    'olden/mst': (OLDEN + 'mst', ['-DTORONTO'], ['1000'], None, [], 0, 0, False, 'c', [], 0, 10),
    'olden/health': (OLDEN + 'health', ['-DTORONTO'], ['9', '20', '1'], None, [], 0, 0.001, False, 'c', ['-lm'], 0, 20),
    'olden/perimeter': (OLDEN + 'perimeter', ['-DTORONTO'], ['10'], None, [], 0, 0, False, 'c', [], 0, 5),
    'olden/em3d': (OLDEN + 'em3d', ['-DTORONTO'], ['1024', '1000', '125'], None, [], 0, 0, False, 'c', [], 0, 20),
    'olden/tsp': (OLDEN + 'tsp', ['-DTORONTO'], ['1024000'], None, [], 0, 0, False, 'c', ['-lm'], 0, 30),
    'ptrdist/anagram': (PTRDIST + 'anagram', [], ['words', '2'], 'input.OUT', ['words', 'input.OUT'], 0, 0, False,
                        'c', [], 0, 20),
    'ptrdist/ks': (PTRDIST + 'ks', [], ['KL-4.in'], None, ['KL-4.in'], 0, 0, False, 'c', [], 0, 20),
    'ptrdist/ft': (PTRDIST + 'ft', [], ['1500', '100000'], None, [], 0, 0, True, 'c', [], 0, 20),
    'ptrdist/yacr2': (PTRDIST + 'yacr2', ['-DTODD'], ['input2.in'], None, ['input2.in'], 0, 0, True, 'c', [], 0, 15),
    'ptrdist/bc': (PTRDIST + 'bc', [], [], 'primes.b', ['primes.b'], 0, 0, True, 'c', [], 0, 20),
    'fhourstones/fhourstones': ('MultiSource/Benchmarks/Fhourstones',
                                ['-DUNIX', '-DTRANSIZE=1050011', '-DPROBES=8', '-DREPORTPLY=8'], [], 'input',
                                ['input'], 0, 0, False, 'c', [], 0, 30),
    'fhourstones/fhourstones3.1': ('MultiSource/Benchmarks/Fhourstones-3.1', [], [], 'inputs', ['inputs'], 0, 0,
                                   False, 'c', [], 0, 40),
    'minisat/minisat': ('MultiSource/Applications/minisat', [], ['-verbosity=0', 'short.cnf'], None, ['short.cnf'],
                        0, 0.1, False, 'c++', ['-lm'], 10, 90),
}
SOLVER_UNITS = ['odepack/dlsoda-vdp', 'odepack/dlsoda-linear', 'quadpack/qags-invsqrt', 'quadpack/qag-oscill']
UNITS = SOLVER_UNITS + list(LLVM_UNITS)
TIMED = {'odepack/dlsoda-vdp': ('dlsoda-time', ['1', '2']), 'odepack/dlsoda-linear': ('dlsoda-time', ['2', '5']),
         'quadpack/qags-invsqrt': ('quad-time', ['1']), 'quadpack/qag-oscill': ('quad-time', ['2'])}
DLSODA_RUN = {'odepack/dlsoda-vdp': (1, 2), 'odepack/dlsoda-linear': (2, 5)}
DLSODA_LIMIT = {1: 1.0e-2, 2: 1000.0}   # the demo's own limits: |x| at a root; analytic error / atol
QUAD = {'quadpack/qags-invsqrt': (1, 2.0), 'quadpack/qag-oscill': (2, 2.0 / math.sqrt(3.0))}
QUAD_EPSREL = 1.0e-10
# Limit on the actual error |result - exact| / |exact|. QUADPACK's abserr is an estimate, not a bound: on the card
# (2026-11-19 smoke run) QAG key 6 on the oscillatory case returns ier 0 and abserr 1.1e-10 with an actual relative
# error of 1.1e-9, bit-identical for GCC 5.1.1 and all GCC-KNC configs, so the limit is 100x epsrel.
QUAD_ERROR_LIMIT = 100 * QUAD_EPSREL
SAMPLES = 50          # timed solves per solver launch; each sample is one solve, the first is reported as cold
REPS = 5              # launches per unit and config, config order alternating


# ---------------------------------------------------------------------------------------------- checks

def check_manifest(data):
    problems = []
    programs = data.get('programs') or []
    names = [p.get('name', '') for p in programs]
    for name in sorted(set(UNITS) - set(names)):
        problems.append('%s: missing' % name)
    for name in names:
        if name.split('/')[-1].lower() in HELD_OUT:
            problems.append('%s: held-out program' % name)
        elif name not in UNITS:
            problems.append('%s: not a ticket unit' % name)
    for p in programs:
        name = p.get('name', '?')
        for field in ('source_url', 'pin', 'licence', 'check'):
            if not p.get(field):
                problems.append('%s: no %s' % (name, field))
        builds = p.get('builds') or {}
        verified = p.get('verified') or {}
        for config in CONFIGS:
            build = builds.get(config)
            if not build:
                problems.append('%s: no build status for %s' % (name, config))
            elif build.get('status') == 'built':
                if not build.get('binary'):
                    problems.append('%s %s: built without a binary' % (name, config))
                if verified.get(config) != 'pass':
                    problems.append('%s %s: result %s' % (name, config, verified.get(config) or 'not verified'))
            elif build.get('status') == 'failed':
                if not build.get('reason'):
                    problems.append('%s %s: failed build without a reason' % (name, config))
            else:
                problems.append('%s %s: unknown build status %r' % (name, config, build.get('status')))
    return problems


def _number(text):
    try:
        return float(text.replace('D', 'E').replace('d', 'e'))
    except ValueError:
        return None


def check_dlsoda_demo(text, exit_code):
    """Full parse of the ODEPACK DLSODA demonstration output: every run's statistics, errors and status lines."""
    problems, counts, errors = [], {}, {}
    if exit_code != 0:
        problems.append('demo exit code %s' % exit_code)
    for line in text.splitlines():
        if line.strip().startswith('DLSODA-') or 'Warning' in line:
            problems.append('demo printed: %s' % line.strip()[:120])
    nerr = re.search(r'Number of errors encountered =\s*(\d+)', text)
    if not nerr:
        problems.append('demo output has no error total (truncated)')
    elif int(nerr.group(1)) != 0:
        problems.append('demo reports %s errors' % nerr.group(1))
    head, sep, tail = text.partition(' Problem 2:')
    sections = {1: head, 2: tail if sep else ''}
    for problem, jts in ((1, (1, 2)), (2, (4, 5))):
        blocks = re.split(r'Solution with jt =\s*', sections[problem])[1:]
        found = {}
        for block in blocks:
            jt = int(block.split()[0]) if block.split()[0].isdigit() else None
            found[jt] = block
        for jt in jts:
            block = found.get(jt)
            if block is None:
                problems.append('problem %d jt %d: no output block' % (problem, jt))
                continue
            values = {}
            for key, pattern in (('nst', r'number of steps =\s*(\S+)'), ('nfe', r'number of f-s\s*=\s*(\S+)'),
                                 ('nje', r'number of J-s\s*=\s*(\S+)')):
                m = re.search(pattern, block)
                values[key] = int(m.group(1)) if m and m.group(1).isdigit() else None
            m = re.search(r'(?:max\. error at root|error overrun) =\s*(\S+)', block)
            error = _number(m.group(1)) if m else None
            if None in values.values() or error is None:
                problems.append('problem %d jt %d: statistics do not parse' % (problem, jt))
                continue
            if error > DLSODA_LIMIT[problem]:
                problems.append('problem %d jt %d: error %g above %g' % (problem, jt, error, DLSODA_LIMIT[problem]))
            counts[(problem, jt)] = values
            errors[(problem, jt)] = error
    return dict(problems=problems, counts=counts, errors=errors)


def check_timed_dlsoda(lines, exit_code, unit, expected=None):
    problems, counts, times, errs = [], None, [], []
    problem, jt = DLSODA_RUN[unit]
    if exit_code != 0:
        problems.append('exit code %s' % exit_code)
    samples = [dict(FIELD.findall(l)) for l in lines if l.startswith('S62D ')]
    if not samples:
        problems.append('no timed solve reported')
    for s in samples:
        try:
            if (int(s['prob']), int(s['jt'])) != (problem, jt):
                problems.append('sample is problem %s jt %s, expected %d %d' % (s['prob'], s['jt'], problem, jt))
            if int(s['istate']) != 2:
                problems.append('istate %s' % s['istate'])
            err = float(s['err'])
            if not err <= DLSODA_LIMIT[problem]:
                problems.append('error %g above %g' % (err, DLSODA_LIMIT[problem]))
            c = dict(nst=int(s['nst']), nfe=int(s['nfe']), nje=int(s['nje']))
            if counts is not None and c != counts:
                problems.append('counts differ between samples: %s vs %s' % (c, counts))
            counts = counts or c
            times.append(int(s['ns']))
            errs.append(err)
        except (KeyError, ValueError):
            problems.append('sample line does not parse: %s' % s)
    if expected is not None and counts is not None and counts != expected:
        problems.append('timed counts %s differ from the demo run %s' % (counts, expected))
    return dict(problems=problems, counts=counts, times=times, error=max(errs) if errs else None)


def check_quadpack(lines, exit_code, unit):
    problems, neval, times, results = [], None, [], []
    case, exact = QUAD[unit]
    if exit_code != 0:
        problems.append('exit code %s' % exit_code)
    samples = [dict(FIELD.findall(l)) for l in lines if l.startswith('S62Q ')]
    if not samples:
        problems.append('no QUADPACK result reported')
    for s in samples:
        try:
            if int(s['case']) != case:
                problems.append('case %s, expected %d' % (s['case'], case))
            if int(s['ier']) != 0:
                problems.append('ier = %s (QUADPACK failure)' % s['ier'])
            result, abserr = float(s['result']), float(s['abserr'])
            if not abs(result - exact) <= QUAD_ERROR_LIMIT * abs(exact):
                problems.append('result %.17g, exact %.17g' % (result, exact))
            if not abserr <= QUAD_EPSREL * abs(result):
                problems.append('abserr %g above the requested accuracy' % abserr)
            if neval is not None and int(s['neval']) != neval:
                problems.append('neval differs between samples: %s vs %d' % (s['neval'], neval))
            neval = int(s['neval']) if neval is None else neval
            times.append(int(s['ns']))
            results.append(result)
        except (KeyError, ValueError):
            problems.append('sample line does not parse: %s' % s)
    error = max(abs(r - exact) for r in results) if results else None
    return dict(problems=problems, counts=dict(neval=neval) if neval is not None else None, times=times,
                error=error)


FIELD = re.compile(r'(\w+)=\s*(\S+)')  # Fortran Ew.d output puts a blank after '='
NUMBER = re.compile(r'([-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?)')


def check_reference(stdout, exit_code, reference, abstol, reltol, hashed=False):
    """stdout plus the "exit N" line against an LLVM test-suite reference_output (fpcmp rule, or its md5)."""
    actual = stdout + ('' if not stdout or stdout.endswith('\n') else '\n') + 'exit %d\n' % exit_code
    if hashed:
        want = reference.split()[0] if reference.split() else ''
        got = hashlib.md5(actual.encode()).hexdigest()
        return [] if got == want else ['md5 %s, reference %s' % (got, want)]
    if not abstol and not reltol:
        return [] if actual.rstrip() == reference.rstrip() else ['output differs from reference']
    a, r = NUMBER.split(actual), NUMBER.split(reference)
    if len(a) != len(r):
        return ['output differs from reference (token count)']
    for i, (x, y) in enumerate(zip(a, r)):
        if i % 2 == 0:
            if x.split() != y.split():
                return ['text differs: %r vs %r' % (x[:40], y[:40])]
        else:
            fx, fy = float(x), float(y)
            if fx != fy and abs(fx - fy) > abstol and abs(fx - fy) > reltol * max(abs(fx), abs(fy)):
                return ['number %s vs reference %s outside tolerance' % (x, y)]
    return []


def count_problems(counts, reasons):
    """Counts must be identical across the GCC-KNC configs (default FP policy) unless a reason is recorded."""
    base = counts.get('gcc-knc-O2')
    return ['%s counts %s differ from gcc-knc-O2 %s' % (c, counts.get(c), base)
            for c in KNC_CONFIGS if c != 'gcc-knc-O2' and counts.get(c) != base and not reasons.get(c)]


# ---------------------------------------------------------------------------------------------- build

def binaries():
    """binary key -> (lang, sources, flags, libs); several units share the ODEPACK binaries."""
    out = {}
    ode = SRC / 'odepack'
    lib = [str(ode / f) for f in ('opkdmain.f', 'opkda1.f', 'opkda2.f')]
    out['dlsoda-demo'] = ('fortran', lib + [str(OUT / 'build/dlsoda_demo.f')], [], [])
    out['dlsoda-time'] = ('fortran', lib + [str(HERE / 's62clock.c'), str(HERE / 'dlsoda_time.f90')], [], [])
    q = SRC / 'quadpack/src'
    out['quad-time'] = ('fortran', [str(q / 'quadpack_double.F90'), str(HERE / 's62clock.c'),
                                    str(HERE / 'quad_time.f90')], ['-cpp', '-I' + str(q)], [])
    for unit, spec in LLVM_UNITS.items():
        # -DNDEBUG: the references come from a Release build (minisat's reference 'exit 10' needs NDEBUG)
        directory, cppflags, lang, libs = LLVM / spec[0], ['-DNDEBUG'] + spec[1], spec[8], spec[9]
        sources = sorted(str(f) for f in directory.iterdir() if f.suffix in ('.c', '.cpp'))
        out[unit.replace('/', '-')] = (lang, sources, cppflags, libs)
    return out


def crlf_inputs():
    """LLVM run inputs with CR LF line ends (a Windows checkout with core.autocrlf); upstream files are LF."""
    return sorted(str(LLVM / spec[0] / name) for spec in LLVM_UNITS.values() for name in spec[4]
                  if b'\r\n' in (LLVM / spec[0] / name).read_bytes())


def extract_demo():
    """The DLSODA demonstration program from opkddemos (one merged file of nine demos plus sample outputs)."""
    lines = (SRC / 'odepack/opkddemos').read_text().splitlines()
    start = next(i for i, l in enumerate(lines) if 'Demonstration program for the DLSODA package' in l) - 1
    end = next(i for i in range(start + 2, len(lines)) if lines[i].startswith('Demonstration program for DLSODA'))
    while not lines[end].strip().startswith('end'):
        end -= 1
    target = OUT / 'build/dlsoda_demo.f'
    target.parent.mkdir(parents=True, exist_ok=True)
    body = lines[start:end + 1]
    # keep the program and its subroutines, up to the last 'end' before the sample output
    target.write_text('\n'.join(body) + '\n')


def compiler(config, lang):
    tool = {'c': 'gcc', 'c++': 'g++', 'fortran': 'gfortran'}[lang]
    return str((DONOR_BIN if CONFIGS[config]['compiler'] == 'donor' else KNC_BIN) / ('k1om-mpss-linux-' + tool))


def build_one(key, config):
    lang, sources, extra, libs = binaries()[key]
    info = CONFIGS[config]
    directory = OUT / 'build' / info['tag'] / key
    shutil.rmtree(directory, ignore_errors=True)
    directory.mkdir(parents=True)
    log = directory / 'build.log'
    objects = []
    with log.open('w') as handle:
        for i, source in enumerate(sources):
            slang = 'c' if source.endswith('.c') else 'c++' if source.endswith('.cpp') else 'fortran'
            flags = list(info['flags']) + STD[slang] + extra
            if info['compiler'] == 'knc':
                flags += KNC_DIAGNOSTICS[slang]
            obj = directory / ('%02d-%s.o' % (i, Path(source).stem))
            command = [compiler(config, slang)] + flags + ['-J', str(directory), '-c', source, '-o', str(obj)] \
                if slang == 'fortran' else [compiler(config, slang)] + flags + ['-c', source, '-o', str(obj)]
            handle.write('$ ' + ' '.join(command) + '\n')
            handle.flush()
            if subprocess.run(command, stdout=handle, stderr=subprocess.STDOUT, cwd=directory).returncode:
                return dict(status='failed', reason=failure_reason(log), log=str(log))
            objects.append(str(obj))
        binary = directory / 'program'
        link = [compiler(config, lang)] + list(info['flags']) + ['-s', '-static-libgcc']
        link += ['-static-libstdc++'] if lang == 'c++' else ['-static-libgfortran'] if lang == 'fortran' else []
        command = link + objects + LINK + libs + ['-o', str(binary)]
        handle.write('$ ' + ' '.join(command) + '\n')
        handle.flush()
        if subprocess.run(command, stdout=handle, stderr=subprocess.STDOUT, cwd=directory).returncode:
            return dict(status='failed', reason=failure_reason(log), log=str(log))
        if subprocess.run([sys.executable, str(ROOT / 'tools/knc_lint'), str(binary)], stdout=handle,
                          stderr=subprocess.STDOUT).returncode:
            return dict(status='failed', reason='knc_lint failed', log=str(log))
    for f in directory.glob('*.o'):
        f.unlink()
    return dict(status='built', binary=str(binary), bytes=binary.stat().st_size, log=str(log))


def failure_reason(log):
    text = log.read_text(errors='replace')
    lines = [l for l in text.splitlines() if re.search(r'error|internal compiler', l, re.I) and not l.startswith('$ ')]
    return (lines[0] if lines else text.strip().splitlines()[-1])[:300]


def unit_binaries(unit):
    if unit.startswith('odepack/'):
        return ['dlsoda-demo', 'dlsoda-time']
    if unit.startswith('quadpack/'):
        return ['quad-time']
    return [unit.replace('/', '-')]


def unit_record(unit, old):
    suite = unit.split('/')[0]
    record = dict(name=unit, suite=suite, **SOURCES[suite])
    if suite == 'ptrdist':
        record['licence'] = SOURCES['ptrdist']['licence'] + '; ' + PTRDIST_LICENCE[unit.split('/')[1]]
    if suite == 'odepack':
        record['check'] = ('demo: full status parse (errors total, warnings, solver messages, every run statistics, '
                           'error vs demo limit); timed solve: istate, error, nst/nfe/nje equal to the demo run')
    elif suite == 'quadpack':
        record['check'] = ('ier = 0, abserr within epsrel 1e-10, actual |result - exact| within 1e-8 relative, '
                           'neval identical across samples and GCC-KNC configs')
    else:
        spec = LLVM_UNITS[unit]
        record['check'] = ('md5 of stdout+exit vs upstream reference_output' if spec[7] else
                           'stdout+exit vs upstream reference_output (fpcmp abs %g rel %g)' % (spec[5], spec[6]))
    for field in ('builds', 'verified', 'results', 'reasons'):
        record[field] = old.get(field, {})
    return record


def load_manifest():
    return json.loads(MANIFEST.read_text()) if MANIFEST.is_file() else {}


def write_manifest(programs):
    MANIFEST.write_text(json.dumps(dict(knc_prefix=KNC_PREFIX, configs=CONFIGS, programs=programs), indent=1) + '\n')


def build(jobs=6):
    extract_demo()
    keys = list(binaries())
    pairs = [(k, c) for k in keys for c in CONFIGS]
    with ThreadPoolExecutor(jobs) as pool:
        results = dict(zip(pairs, pool.map(lambda kc: build_one(*kc), pairs)))
    old = {p['name']: p for p in load_manifest().get('programs', [])}
    programs = []
    for unit in UNITS:
        record = unit_record(unit, old.get(unit, {}))
        for config in CONFIGS:
            parts = [results[(k, config)] for k in unit_binaries(unit)]
            failed = [p for p in parts if p['status'] != 'built']
            record['builds'][config] = failed[0] if failed else dict(
                status='built', binary=','.join(p['binary'] for p in parts), bytes=sum(p['bytes'] for p in parts))
        programs.append(record)
    write_manifest(programs)
    bad = [(k, c, r['reason']) for (k, c), r in results.items() if r['status'] != 'built']
    print('built %d of %d binaries with %s; failures %d' % (len(results) - len(bad), len(results), KNC_PREFIX, len(bad)))
    for k, c, reason in bad:
        print('FAILED %s %s: %s' % (k, c, reason))


# ---------------------------------------------------------------------------------------------- stage

JOBS = {'solvers': SOLVER_UNITS, 'olden': [u for u in LLVM_UNITS if u.startswith('olden/')],
        'ptrdist': [u for u in LLVM_UNITS if u.startswith('ptrdist/')],
        'search': ['fhourstones/fhourstones', 'fhourstones/fhourstones3.1', 'minisat/minisat']}


def card_name(key, config):
    return '%s.%s' % (key, CONFIGS[config]['tag'])


def plan_for(units, reps=REPS):
    lines, files, seconds = [], {}, 0.0
    builds = {p['name']: p['builds'] for p in load_manifest()['programs']}
    for unit in units:
        if any(builds[unit][c]['status'] != 'built' for c in CONFIGS):
            print('not staged (incomplete builds): %s' % unit)
            continue
        for config in CONFIGS:
            for key, path in zip(unit_binaries(unit), builds[unit][config]['binary'].split(',')):
                files[card_name(key, config)] = Path(path)
        if unit in LLVM_UNITS:
            spec = LLVM_UNITS[unit]
            for name in spec[4]:
                files[name] = LLVM / spec[0] / name
        for rep in range(reps):
            order = list(CONFIGS) if rep % 2 == 0 else list(reversed(list(CONFIGS)))
            for config in order:
                if unit == 'odepack/dlsoda-vdp' and rep == 0:
                    lines.append('|'.join(['run', 'odepack/demo', config, card_name('dlsoda-demo', config), '-',
                                           '1', '60']))
                if unit in TIMED:
                    key, args = TIMED[unit]
                    lines.append('|'.join(['run', unit, config, card_name(key, config), '-', '1', '600',
                                           ' '.join(args + [str(SAMPLES)])]))
                    seconds += 2
                else:
                    spec = LLVM_UNITS[unit]
                    timeout = max(300, 10 * spec[11])
                    lines.append('|'.join(['run', unit, config, card_name(unit.replace('/', '-'), config),
                                           spec[3] or '-', '1' if rep == 0 else '0', str(timeout), ' '.join(spec[2])]))
                    seconds += spec[11]
    return lines, files, seconds


def stage(reps=REPS):
    if crlf_inputs():
        sys.exit('CR LF run inputs (check out with core.autocrlf=false): %s' % ', '.join(crlf_inputs()))
    shutil.rmtree(CARD, ignore_errors=True)
    (CARD / 'files').mkdir(parents=True)
    subprocess.run([str(DONOR_BIN / 'k1om-mpss-linux-gcc'), '-O2', '-s', str(HERE / 's62run.c')] + LINK +
                   ['-o', str(CARD / 's62run')], check=True)
    os.chmod(CARD / 's62run', 0o755)
    shutil.copyfile(HERE / 'driver.sh', CARD / 'driver.sh')
    os.chmod(CARD / 'driver.sh', 0o755)
    rel = lambda p: p.relative_to(SHARED.parent.parent).as_posix()
    commands, total = [], 0.0
    for job, units in JOBS.items():
        lines, files, seconds = plan_for(units, reps)
        if not lines:
            continue
        plan = CARD / (job + '.plan')
        plan.write_text('\n'.join(lines) + '\n')
        staged = []
        for name, path in sorted(files.items()):
            target = CARD / 'files' / name
            shutil.copyfile(path, target)
            os.chmod(target, 0o755 if '.' in name and name.rsplit('.', 1)[1] in ('d', 'k2', 'k3', 'p') else 0o644)
            staged.append(target)
        (CARD / (job + '.list')).write_text('\n'.join(rel(p) for p in [CARD / 's62run', plan] + staged) + '\n')
        size = sum(p.stat().st_size for p in staged) / 2 ** 20
        total += seconds
        commands.append('python tools/card_run --benchmark --timeout %d --file-list %s %s %s.plan > '
                        '.work/_state/s15-62-card/%s.out   # est %.0f min, %.1f MiB'
                        % (int(3 * seconds + 600), rel(CARD / (job + '.list')), rel(CARD / 'driver.sh'), job, job,
                           seconds / 60, size))
    text = ['# S15-62 card runs (staged by tools/s15_62.py stage; breadth only, never tune to these programs)', '',
            'All jobs are serial on one core (card_run default --threads 1). Every unit runs %d launches per' % reps,
            'configuration (GCC 5.1.1 -O2, GCC-KNC -O2, -O3 -march=knc, -mphinix), configuration order alternating.',
            'Solver units: each launch times %d single solves, one at a time (latency); the first is cold.' % SAMPLES,
            'Program units: one launch is one run on the fixed upstream input, timed from fork to wait.', '',
            'Estimated card time before any run (expect 0.3x to 3x error): %.0f min in total.' % (total / 60), '',
            '```text', 'mkdir -p .work/_state/s15-62-card'] + commands + ['```', '', 'Collect:', '', '```text',
            '.work/_shared/toolchain/cygwin/bin/python3.12.exe tools/s15_62.py collect .work/_state/s15-62-card/*.out',
            '```', '']
    (CARD / 'README.md').write_text('\n'.join(text))
    print('%d jobs; estimated %.0f min; README %s' % (len(commands), total / 60, CARD / 'README.md'))


# ---------------------------------------------------------------------------------------------- collect

def parse_card(paths):
    runs = {}
    for path in paths:
        lines = Path(path).read_text(errors='replace').splitlines()
        run, i = None, 0
        while i < len(lines):
            line = lines[i]
            if line.startswith('S62B '):
                run = dict(f.split('=', 1) for f in line.split()[1:])
            elif line.startswith('S62R ') and run is not None:
                run.update((k, int(v) if k in ('exit', 'signal', 'ns', 'bytes') else v)
                           for k, v in (f.split('=', 1) for f in line.split()[1:]))
            elif line == 'S62O-BEGIN' and run is not None:
                j = i + 1
                while j < len(lines) and lines[j] != 'S62O-END':
                    j += 1
                run['stdout'] = '\n'.join(lines[i + 1:j]) + ('\n' if j > i + 1 else '')
                i = j
            elif line.startswith('S62X ') and run is not None:
                runs.setdefault((run['unit'], run['cfg']), []).append(run)
                run = None
            i += 1
    return runs


def interval(a, b, rounds=2000):
    """Median ratio b/a with a 95% bootstrap interval (fixed seed)."""
    rng = random.Random(62)
    ratio = statistics.median(b) / statistics.median(a)
    boots = sorted(statistics.median(rng.choices(b, k=len(b))) / statistics.median(rng.choices(a, k=len(a)))
                   for _ in range(rounds))
    return [ratio, boots[int(0.025 * rounds)], boots[int(0.975 * rounds) - 1]]


def collect(paths):
    runs = parse_card(paths)
    data = load_manifest()
    programs = {p['name']: p for p in data['programs']}
    report = {}
    for unit in UNITS:
        p = programs[unit]
        times, counts = {}, {}
        for config in CONFIGS:
            if p['builds'][config]['status'] != 'built':
                continue
            launches = runs.get((unit, config), [])
            problems = [] if launches else ['no card run']
            values = []
            result = {}
            if unit in TIMED:
                expected = None
                if unit in DLSODA_RUN:
                    demo = runs.get(('odepack/demo', config), [])
                    d = check_dlsoda_demo(demo[0].get('stdout', ''), demo[0].get('exit')) if demo else \
                        dict(problems=['no demo run'], counts={}, errors={})
                    problems += d['problems']
                    expected = d['counts'].get(DLSODA_RUN[unit])
                    result['demo_counts'] = {'%d,%d' % k: v for k, v in d['counts'].items()}
                for launch in launches:
                    lines = (launch.get('stdout') or '').splitlines()
                    c = check_timed_dlsoda(lines, launch.get('exit'), unit, expected) if unit in DLSODA_RUN else \
                        check_quadpack(lines, launch.get('exit'), unit)
                    problems += c['problems']
                    values += c['times'][1:]
                    result.setdefault('cold_ns', []).append(c['times'][0] if c['times'] else None)
                    result['counts'], result['error'] = c['counts'], c['error']
                counts[config] = result.get('counts')
            else:
                spec = LLVM_UNITS[unit]
                reference = next(LLVM.joinpath(spec[0]).glob('*.reference_output'))
                first = next((l for l in launches if 'stdout' in l), None)
                if first is None:
                    problems.append('no shown output')
                else:
                    problems += check_reference(first['stdout'], first.get('exit', -1), reference.read_text(),
                                                spec[5], spec[6], spec[7])
                for launch in launches:
                    if launch.get('exit') != spec[10] or launch.get('signal'):
                        problems.append('launch exit %s signal %s' % (launch.get('exit'), launch.get('signal')))
                    if first is not None and launch.get('fnv') != first.get('fnv'):
                        problems.append('stdout differs between launches')
                    values.append(launch.get('ns'))
            p['verified'][config] = 'pass' if not problems else 'fail'
            result['problems'] = sorted(set(problems))[:20]
            p['results'][config] = result
            times[config] = [v for v in values if v]
        if unit in TIMED:
            count_issue = count_problems(counts, p.get('reasons', {}))
            if count_issue:
                for config in KNC_CONFIGS:
                    p['verified'][config] = 'fail'
                    p['results'].setdefault(config, {}).setdefault('problems', []).extend(count_issue)
        r = dict(median_ns={c: statistics.median(t) for c, t in times.items() if t})
        pairs = (('O2_vs_gcc511', DONOR, 'gcc-knc-O2'), ('O3_vs_O2', 'gcc-knc-O2', 'gcc-knc-O3'),
                 ('phinix_vs_O2', 'gcc-knc-O2', 'gcc-knc-phinix'))
        for name, a, b in pairs:
            if times.get(a) and times.get(b):
                ratio = interval(times[a], times[b])
                r[name] = ratio
                r[name + '_verdict'] = ('loss' if ratio[1] > 1.05 else 'possible loss' if ratio[0] > 1.05 else
                                        'gain' if ratio[2] < 1.0 else 'no clear change')
        report[unit] = r
    write_manifest(list(programs.values()))
    REPORT.write_text(json.dumps(report, indent=1) + '\n')
    for unit, r in report.items():
        print('%-28s %s' % (unit, '  '.join('%s %.3f [%.3f, %.3f]' % (k, *r[k]) for k in
                                           ('O2_vs_gcc511', 'O3_vs_O2', 'phinix_vs_O2') if k in r)))
    problems = check_manifest(load_manifest())
    print('manifest problems: %d' % len(problems))
    for line in problems[:40]:
        print('  ' + line)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest='command', required=True)
    b = sub.add_parser('build')
    b.add_argument('--jobs', type=int, default=6)
    s = sub.add_parser('stage')
    s.add_argument('--reps', type=int, default=REPS)
    c = sub.add_parser('collect')
    c.add_argument('outputs', nargs='+')
    args = parser.parse_args(argv)
    if args.command == 'build':
        build(args.jobs)
    elif args.command == 'stage':
        stage(args.reps)
    else:
        collect(args.outputs)


if __name__ == '__main__':
    main()
