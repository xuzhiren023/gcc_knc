#!/usr/bin/env python3
"""S15-63 whole programs written the ordinary way, measured against GCC 5.1.1 -O2. Breadth only: never tune on these.

  build     build every program with GCC 5.1.1 -O2 and GCC-KNC (-O2, -O3 -march=knc, -mphinix), lint, record status
  hostref   build host x86-64 -O0 references (and -O2 timing guides) and write the reference outputs
  stage     write the card jobs (driver, plans, file lists, README with exact card_run lines)
  collect   read card outputs, verify outputs, compute speedups with intervals, write manifest.json and report

Downloads live in .work/_shared/S15-63/src (never in git). Run from a shell whose PATH starts with
.work/_shared/toolchain/cygwin/bin (the script adds it itself). Programs built here run only on the card;
the host x86-64 -O0 reference builds of the small C programs run on the host (owner/lead approved).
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


def shared_dir(root):
    """The shared area: next to a worktree under .work/, or .work/_shared in the main checkout."""
    beside = root.parent / '_shared'
    return beside if beside.is_dir() else root / '.work' / '_shared'


SHARED = shared_dir(ROOT)
OUT = SHARED / 'S15-63'
SRC = OUT / 'src'
HERE = ROOT / 'tools/s15_63'
CYGWIN_BIN = SHARED / 'toolchain/cygwin/bin'
DONOR_BIN = SHARED / 'toolchain/cross/bin'
KNC_BIN = SHARED / 'gcc-knc-16.2.0-5/bin'
SYSROOT = SHARED / 'toolchain/sysroot'
LINK = ['-Wl,-rpath-link,' + (SYSROOT / 'lib64').as_posix(), '-Wl,-rpath-link,' + (SYSROOT / 'usr/lib64').as_posix()]
MANIFEST = ROOT / 'bench/whole_programs/manifest.json'
RUNS = OUT / 'runs.json'
REPS = 3
STAGE_LIMIT = 56 * 1024 * 1024

CONFIGS = {
    'gcc5-O2': dict(compiler='donor', flags=['-O2'], tag='d'),
    'knc-O2': dict(compiler='knc', flags=['-O2', '-march=knc'], tag='k'),
    'knc-O3-march=knc': dict(compiler='knc', flags=['-O3', '-march=knc'], tag='k3'),
    'knc-mphinix': dict(compiler='knc', flags=['-mphinix', '-march=knc', '-mknc-card=7120'], tag='p'),
}
REFERENCE = 'gcc5-O2'
STD = {'c': ['-std=gnu11'], 'c++': ['-std=gnu++14']}
KNC_C_DIAGNOSTICS = ['-fpermissive']  # diagnostics only; keeps old C compiling under GCC 14+ (as S15-57)

LLVM = SRC / 'llvm-test-suite/repo'
LOX = SRC / 'clox/x'
BG = SRC / 'benchgame/x'
BULLET = LLVM / 'MultiSource/Benchmarks/Bullet'
TRAMP = LLVM / 'MultiSource/Benchmarks/tramp3d-v4'

PROGRAMS = {
    'clox': dict(
        category='ordinary (interpreter)', lang='c', sources=sorted((LOX / 'c').glob('*.c')), libs=['-lm'],
        source_url='https://github.com/munificent/craftinginterpreters',
        pin='4a840f70f69c6ddd17cfef4f6964f8e1bcd8c3d4',
        archive=SRC / 'clox/craftinginterpreters-4a840f70.tar.gz',
        licence='MIT (LICENSE)', licence_file='src/clox/x/LICENSE'),
    'nbody': dict(
        category='ordinary (naive C)', lang='c', sources=[BG / 'nbody/nbody.gcc'], libs=['-lm'], xc=True,
        source_url='https://salsa.debian.org/benchmarksgame-team/benchmarksgame (nbody/nbody.gcc, Christoph Bauer)',
        pin='40296663ed350d5fe4a6ab5e367bab61cb77c219', archive=SRC / 'benchgame/benchmarksgame-sourcecode.zip',
        licence='BSD-3-Clause (LICENSE.md)', licence_file='src/benchgame/LICENSE.md'),
    'fannkuch-redux': dict(
        category='ordinary (naive C)', lang='c', sources=[BG / 'fannkuchredux/fannkuchredux.gcc'], libs=['-lm'], xc=True,
        source_url='https://salsa.debian.org/benchmarksgame-team/benchmarksgame (fannkuchredux/fannkuchredux.gcc)',
        pin='40296663ed350d5fe4a6ab5e367bab61cb77c219', archive=SRC / 'benchgame/benchmarksgame-sourcecode.zip',
        licence='BSD-3-Clause (LICENSE.md)', licence_file='src/benchgame/LICENSE.md'),
    'spectral-norm': dict(
        category='ordinary (naive C)', lang='c', sources=[BG / 'spectralnorm/spectralnorm.gcc-8.gcc'], libs=['-lm'],
        xc=True,
        source_url='https://salsa.debian.org/benchmarksgame-team/benchmarksgame (spectralnorm/spectralnorm.gcc-8.gcc)',
        pin='40296663ed350d5fe4a6ab5e367bab61cb77c219', archive=SRC / 'benchgame/benchmarksgame-sourcecode.zip',
        licence='BSD-3-Clause (LICENSE.md)', licence_file='src/benchgame/LICENSE.md'),
    'tramp3d-v4': dict(
        category='abstraction-heavy (C++ expression templates)', lang='c++', sources=[TRAMP / 'tramp3d-v4.cpp'],
        libs=['-lm'], cxx_std='-std=gnu++14', cflags=['-fno-exceptions'],
        source_url='https://github.com/llvm/llvm-test-suite MultiSource/Benchmarks/tramp3d-v4',
        pin='llvmorg-23.1.6 (commit 2919e55176a572ee085cb46b291c47b7092c363e)',
        archive=None, licence='FreePOOMA parts BSD-3-Clause, rest public domain (README.txt); '
        'inside LLVM test-suite Apache-2.0 WITH LLVM-exception / NCSA', licence_file='src/llvm-test-suite/repo/'
        'MultiSource/Benchmarks/tramp3d-v4/README.txt'),
    'bullet': dict(
        category='abstraction-heavy (C++ virtual dispatch, FP)', lang='c++',
        sources=sorted(BULLET.glob('*.cpp')), includes=[BULLET / 'include', BULLET], defines=['NO_TIME'],
        libs=['-lm'], cxx_std='-std=gnu++98',
        source_url='https://github.com/llvm/llvm-test-suite MultiSource/Benchmarks/Bullet',
        pin='llvmorg-23.1.6 (commit 2919e55176a572ee085cb46b291c47b7092c363e)',
        archive=None, licence='zlib (Bullet file headers, Erwin Coumans); inside LLVM test-suite Apache-2.0/NCSA',
        licence_file='src/llvm-test-suite/repo/MultiSource/Benchmarks/Bullet/main.cpp'),
}
LLVM_COMMIT = '2919e55176a572ee085cb46b291c47b7092c363e'

LOX_BENCH = ['binary_trees', 'equality', 'fib', 'instantiation', 'invocation', 'method_call', 'properties',
             'trees', 'zoo']  # string_equality (too many constants in one chunk, fails on upstream clox) and zoo_batch (fixed 10 s duration) excluded
TRAMP_ARGS = '--cartvis 1.0 0.0 --rhomin 1e-8 -n 10 --domain 32 32 32'

# Workloads. kind: how the output is checked.
#   exact      stdout equals the reference (host x86-64 -O0 run, or the published file for the small checks)
#   fpcmp      LLVM fpcmp at abstol, stdout plus "exit N"
#   lox        loxtest summary: all tests pass
# `timed` workloads get REPS launches per configuration; check-only workloads one.
# `mask` drops lines matching the ERE from stdout before comparison (clox benchmarks print elapsed seconds).
WORKLOADS = []


def host_est(b):
    t = json.loads(RUNS.read_text()).get('host', {}).get('clox-' + b, {}).get('-O2', 1) if RUNS.is_file() else 1
    return max(5, int(25 * t))


def workloads():
    if WORKLOADS:
        return WORKLOADS
    add = lambda **kw: WORKLOADS.append(dict(dict(program=kw['program'], args='', timed=True, mask=None, tol=0.0,
                                                  inputs=[], kind='exact', est=10), **kw))
    add(id='clox-tests', program='clox', kind='lox', timed=False, est=20, inputs=[str(OUT / 'lox-tests.bundle')],
        args='@LOXTEST')
    for b in LOX_BENCH:
        add(id='clox-' + b, program='clox', args='../%s.lox' % b, inputs=[str(LOX / ('test/benchmark/%s.lox' % b))],
            mask=r'^[0-9]+\.[0-9]+$', est=host_est(b))
    add(id='nbody-1000', program='nbody', args='1000', timed=False, est=1, published='nbody')
    add(id='nbody', program='nbody', args='1000000', est=10)
    add(id='fannkuch-redux-7', program='fannkuch-redux', args='7', timed=False, est=1, published='fannkuchredux')
    add(id='fannkuch-redux', program='fannkuch-redux', args='10', est=10)
    add(id='spectral-norm-100', program='spectral-norm', args='100', timed=False, est=1, published='spectralnorm')
    add(id='spectral-norm', program='spectral-norm', args='1000', est=10)
    add(id='tramp3d-v4', program='tramp3d-v4', args=TRAMP_ARGS, kind='fpcmp', tol=1e-7, est=60,
        reference=str(TRAMP / 'tramp3d-v4.reference_output'))
    add(id='bullet', program='bullet', kind='exact', est=100, reference=str(BULLET / 'bullet.reference_output'),
        with_exit=True)
    return WORKLOADS


def env():
    e = dict(os.environ)
    e['PATH'] = str(CYGWIN_BIN) + os.pathsep + e['PATH']
    return e


def posix(p):
    return Path(p).as_posix()


# ---------------------------------------------------------------------------------------------- build

def driver(config, lang):
    info = CONFIGS[config]
    return posix((DONOR_BIN if info['compiler'] == 'donor' else KNC_BIN) /
                 ('k1om-mpss-linux-' + ('g++' if lang == 'c++' else 'gcc')))


def compile_commands(name, config, directory):
    p, info = PROGRAMS[name], CONFIGS[config]
    common = list(info['flags'])
    lang = p['lang']
    std = [p.get('cxx_std') or STD['c++']][0:1] if lang == 'c++' else STD['c']
    std = std if lang == 'c' else [p['cxx_std']]
    flags = common + std + (KNC_C_DIAGNOSTICS if lang == 'c' and info['compiler'] == 'knc' else []) + \
        p.get('cflags', []) + ['-I' + posix(i) for i in p.get('includes', [])] + ['-D' + d for d in p.get('defines', [])]
    commands, objects = [], []
    for i, source in enumerate(p['sources']):
        obj = directory / ('%03d-%s.o' % (i, Path(source).stem.replace('.', '_')))
        xc = ['-x', 'c'] if p.get('xc') else []
        commands.append([driver(config, lang)] + flags + xc + ['-c', posix(source), '-o', posix(obj)])
        objects.append(posix(obj))
    binary = directory / 'program'
    link = [driver(config, lang)] + common + ['-s', '-static-libgcc'] + (['-static-libstdc++'] if lang == 'c++' else [])
    commands.append(link + objects + LINK + p['libs'] + ['-lpthread', '-o', posix(binary)])
    return commands, binary


def failure_reason(log):
    text = log.read_text(errors='replace')
    lines = [l for l in text.splitlines() if re.search(r'error|internal compiler|Error', l) and not l.startswith('$ ')]
    return (lines[0] if lines else text.strip().splitlines()[-1])[:300]


def build_one(name, config):
    directory = OUT / 'build' / CONFIGS[config]['tag'] / name
    shutil.rmtree(directory, ignore_errors=True)
    directory.mkdir(parents=True)
    commands, binary = compile_commands(name, config, directory)
    log = directory / 'build.log'
    with log.open('w') as handle:
        for command in commands[:-1] if len(commands) > 20 else commands:
            handle.write('$ ' + ' '.join(command) + '\n')
            handle.flush()
            if len(commands) > 20:
                break
            result = subprocess.run(command, stdout=handle, stderr=subprocess.STDOUT, cwd=directory, env=env())
            if result.returncode:
                return dict(status='failed', cause=failure_reason(log), log=str(log))
        if len(commands) > 20:  # many sources: compile in parallel, then link
            def one(command):
                r = subprocess.run(command, capture_output=True, text=True, cwd=directory, env=env())
                return command, r
            with ThreadPoolExecutor(6) as pool:
                for command, r in pool.map(one, commands[:-1]):
                    handle.write('$ ' + ' '.join(command) + '\n' + r.stdout + r.stderr)
                    if r.returncode:
                        handle.flush()
                        return dict(status='failed', cause=failure_reason(log), log=str(log))
            handle.write('$ ' + ' '.join(commands[-1]) + '\n')
            handle.flush()
            r = subprocess.run(commands[-1], stdout=handle, stderr=subprocess.STDOUT, cwd=directory, env=env())
            if r.returncode:
                return dict(status='failed', cause=failure_reason(log), log=str(log))
        lint = subprocess.run([sys.executable, str(ROOT / 'tools/knc_lint'), str(binary)],
                              stdout=handle, stderr=subprocess.STDOUT, env=env())
        if lint.returncode:
            return dict(status='failed', cause='knc_lint failed', log=str(log))
    for f in directory.glob('*.o'):
        f.unlink()
    return dict(status='built', binary=str(binary), bytes=binary.stat().st_size, log=str(log))


def load_runs():
    return json.loads(RUNS.read_text()) if RUNS.is_file() else {}


def save_runs(data):
    RUNS.write_text(json.dumps(data, indent=1) + '\n')


def build(only, jobs):
    data = load_runs()
    builds = data.setdefault('builds', {})
    units = [(n, c) for n in PROGRAMS if not only or n in only for c in CONFIGS]
    with ThreadPoolExecutor(jobs) as pool:
        results = list(pool.map(lambda u: build_one(*u), units))
    for (n, c), r in zip(units, results):
        builds.setdefault(n, {})[c] = r
        print('%-15s %-18s %s %s' % (n, c, r['status'], r.get('cause', '')))
    save_runs(data)
    write_manifest(data)


# ---------------------------------------------------------------------------------------------- lox tests bundle

def lox_bundle():
    """Compile the upstream test expectations (tool/bin/test.dart rules) into one bundle for card-side loxtest."""
    skip = ('test/scanning', 'test/expressions')
    out_pat, err_pat = re.compile(r'// expect: ?(.*)'), re.compile(r'// (Error.*)')
    line_pat = re.compile(r'// \[((java|c) )?line (\d+)\] (Error.*)')
    rt_pat = re.compile(r'// expect runtime error: (.+)')
    chunks, count = [], 0
    for path in sorted((LOX / 'test').rglob('*.lox')):
        rel = path.relative_to(LOX).as_posix()
        if rel.startswith(skip) or rel.startswith('test/benchmark'):
            continue
        raw = path.read_bytes()
        lines = raw.decode('utf-8').splitlines()
        if any('// nontest' in l for l in lines):
            continue
        out, errs, rt, rtline, code = [], [], None, 0, 0
        for n, l in enumerate(lines, 1):
            m = out_pat.search(l)
            if m:
                out.append(m[1])
                continue
            m = err_pat.search(l)
            if m:
                errs.append('[%d] %s' % (n, m[1]))
                code = 65
                continue
            m = line_pat.search(l)
            if m:
                if m[2] in (None, 'c'):
                    errs.append('[%s] %s' % (m[3], m[4]))
                    code = 65
                continue
            m = rt_pat.search(l)
            if m:
                rt, rtline, code = m[1], n, 70
        if code == 70:
            errs = [rt]
        expected_out = ''.join(l + '\n' for l in out).encode()
        expected_err = ''.join(e + '\n' for e in errs).encode()
        chunks.append(b'T %s %d %d %d %d %d\n' % (rel.replace(' ', '_').encode(), code, rtline, len(expected_out),
                                                   len(expected_err), len(raw)) + expected_out + expected_err + raw)
        count += 1
    (OUT / 'lox-tests.bundle').write_bytes(b''.join(chunks))
    return count


# ---------------------------------------------------------------------------------------------- host references

def host_cc(lang):
    return posix(CYGWIN_BIN / ('g++.exe' if lang == 'c++' else 'gcc.exe'))


def hostref(only):
    ref = OUT / 'ref'
    ref.mkdir(exist_ok=True)
    host = OUT / 'host'
    host.mkdir(exist_ok=True)
    count = lox_bundle()
    print('lox tests in bundle:', count)
    data = load_runs()
    times = data.setdefault('host', {})
    for name in ('clox', 'nbody', 'fannkuch-redux', 'spectral-norm'):
        if only and name not in only:
            continue
        p = PROGRAMS[name]
        for opt in ('-O0', '-O2'):
            exe = host / (name + opt.replace('-', '.') + '.exe')
            xc = ['-x', 'c'] if p.get('xc') else []
            cmd = [host_cc('c'), opt, '-std=gnu11', '-w'] + xc + [posix(s) for s in p['sources']] + ['-lm', '-o', posix(exe)]
            r = subprocess.run(cmd, capture_output=True, text=True, env=env())
            if r.returncode:
                print('host build failed', name, opt, r.stderr[:300])
                continue
            for w in workloads():
                if w['program'] != name or w['kind'] == 'lox':
                    continue
                args = w['args'].split()
                if name == 'clox':
                    args = [posix(LOX / ('test/benchmark/%s.lox' % w['id'][5:]))]
                import time
                t0 = time.time()
                run = subprocess.run([str(exe)] + args, capture_output=True, text=True, env=env(), timeout=1800)
                dt = time.time() - t0
                times.setdefault(w['id'], {})[opt] = dt
                if opt == '-O0':
                    (ref / (w['id'] + '.txt')).write_text(run.stdout)
                print('%-22s %s %.2fs exit %d' % (w['id'], opt, dt, run.returncode))
    for w in workloads():
        pub = w.get('published')
        if pub:
            shutil.copyfile(SRC / 'benchgame' / (pub + '-output.txt'), ref / (w['id'] + '.published.txt'))
    save_runs(data)


def reference_text(w):
    if w.get('reference'):
        return Path(w['reference']).read_text()
    f = OUT / 'ref' / (w['id'] + '.published.txt')
    if w.get('published') and f.is_file():
        return f.read_text()
    return (OUT / 'ref' / (w['id'] + '.txt')).read_text()


# ---------------------------------------------------------------------------------------------- stage

def card_name(name, config):
    return '%s.%s' % (name, CONFIGS[config]['tag'])


def plan_for(w, data, order):
    lines = []
    for config in order:
        binary = card_name(w['program'], config)
        if w['kind'] == 'lox':
            args = '../%s ../lox-tests.bundle' % binary
            binary = 'loxtest'
        else:
            args = w['args']
        timeout = int(min(3600, max(300, 10 * w['est'])))
        lines.append('|'.join(['run', w['id'], config, binary, '-', '-', w['mask'] or '-', '1', '0', str(timeout), args]))
    return lines


CR, CRLF = chr(13), chr(13) + chr(10)


def write_lf(path, text):
    """Card shell scripts and plans must be LF: the card cannot exec a CRLF shebang."""
    text = text.replace(CRLF, chr(10))
    if CR in text:
        raise SystemExit('refusing CR in %s' % path)
    Path(path).write_bytes(text.encode())


def stage(reps, program=None, first=1):
    data = load_runs()
    card = OUT / 'card'
    shutil.rmtree(card, ignore_errors=True)
    files = card / 'files'
    files.mkdir(parents=True)
    for src, name in (('s15tool.c', 's15tool'), ('loxtest.c', 'loxtest')):
        out = card / name
        subprocess.run([driver(REFERENCE, 'c'), '-O2', '-s', posix(HERE / src)] + LINK + ['-lm', '-o', posix(out)],
                       check=True, env=env())
        shutil.copyfile(out, files / name)
    write_lf(card / 'driver.sh', (HERE / 'driver.sh').read_text())
    jobs, skipped = [], []
    for w in workloads():
        if program and w['program'] != program:
            continue
        built = [c for c in CONFIGS if data['builds'][w['program']][c]['status'] == 'built']
        if built != list(CONFIGS):
            skipped.append((w['id'], 'not built for %s' % sorted(set(CONFIGS) - set(built))))
            continue
        size = sum(Path(data['builds'][w['program']][c]['binary']).stat().st_size for c in CONFIGS)
        nreps = reps if w['timed'] else 1
        for rep in range(first - 1, first - 1 + nreps):
            order = list(CONFIGS) if rep % 2 == 0 else list(reversed(CONFIGS))
            lines = plan_for(w, data, order)
            seconds = w['est'] * len(CONFIGS) * 25 if False else w['est'] * len(CONFIGS)
            name = 'r%d-%s' % (rep + 1, w['id'])
            bins = {card_name(w['program'], c): Path(data['builds'][w['program']][c]['binary']) for c in CONFIGS}
            extra = {Path(i).name: Path(i) for i in w['inputs']}
            if w['kind'] == 'lox':
                extra = {'lox-tests.bundle': Path(w['inputs'][0])}
            jobs.append(dict(name=name, lines=lines, bins=bins, extra=extra, seconds=seconds,
                             bytes=size + sum(p.stat().st_size for p in extra.values()),
                             loxtest=w['kind'] == 'lox'))
    # merge small jobs of one round into packs (<= 40 min estimate, <= STAGE_LIMIT)
    packs = []
    for rep in range(first - 1, first - 1 + reps):
        current = None
        for job in [j for j in jobs if j['name'].startswith('r%d-' % (rep + 1))]:
            if current is None or current['seconds'] + job['seconds'] > 2400 or current['bytes'] + job['bytes'] > STAGE_LIMIT:
                current = dict(name='r%d-pack%d' % (rep + 1, 1 + sum(1 for p in packs if p['name'].startswith('r%d-' % (rep + 1)))),
                               lines=[], files={}, seconds=0, bytes=0)
                packs.append(current)
            current['lines'] += job['lines'] + ['drop|' + job['name'].split('-', 1)[1]]
            current['files'].update(job['bins'])
            current['files'].update(job['extra'])
            if job['loxtest']:
                current['files']['loxtest'] = card / 'loxtest'
            current['seconds'] += job['seconds']
            current['bytes'] += job['bytes']
    rel = lambda p: Path(p).resolve().relative_to(ROOT.parent.parent).as_posix()
    commands, total = [], 0
    for pack in packs:
        plan = card / (pack['name'] + '.plan')
        write_lf(plan, '\n'.join(pack['lines']) + '\n')
        names = []
        for name, path in sorted(pack['files'].items()):
            target = files / name
            if not target.exists():
                shutil.copyfile(path, target)
            os.chmod(target, 0o755 if not name.endswith(('.lox', '.bundle')) else 0o644)
            names.append(target)
        listing = card / (pack['name'] + '.list')
        listing.write_text('\n'.join(rel(p) for p in [card / 's15tool', plan] + names) + '\n')
        timeout = int(3 * pack['seconds'] + 600)
        total += pack['seconds']
        commands.append('python tools/card_run --benchmark --timeout %d --file-list %s %s %s.plan > '
                        '.work/_state/s15-63-card/%s.out   # est %.0f min, %.1f MiB'
                        % (timeout, rel(listing), rel(card / 'driver.sh'), pack['name'], pack['name'],
                           pack['seconds'] / 60, pack['bytes'] / 2 ** 20))
    text = ['# S15-63 card runs (staged by tools/s15_63.py stage; breadth only, never tune to these programs)', '',
            'Serial, one core. Each pack runs its workloads one at a time, all four configurations back to back',
            '(GCC 5.1.1 -O2, GCC-KNC -O2, -O3 -march=knc, -mphinix); odd rounds reverse the order. %d rounds.' % reps,
            'Estimated card time (a guess from host -O2 times x 25; expect 0.3x to 3x error): %.1f h in total.'
            % (total / 3600), 'Each pack timeout is 3x its estimate plus 10 min.', '', '```text',
            'mkdir -p .work/_state/s15-63-card'] + commands + ['```', '', 'Collect:', '', '```text',
            'python tools/s15_63.py collect .work/_state/s15-63-card/*.out', '```', '']
    if skipped:
        text += ['Not staged:', ''] + ['- %s: %s' % s for s in skipped] + ['']
    (card / 'README.md').write_text('\n'.join(text))
    print('%d packs; estimated %.1f h; README %s' % (len(packs), total / 3600, card / 'README.md'))


# ---------------------------------------------------------------------------------------------- collect

def parse(paths):
    runs = {}
    for path in paths:
        lines = Path(path).read_text(errors='replace').splitlines()
        legacy = not any(l.startswith('S15D probe') for l in lines)  # driver before the stdout fix lost program output
        i, run = 0, None
        while i < len(lines):
            line = lines[i]
            if line.startswith('S15B '):
                f = dict(x.split('=', 1) for x in line.split()[1:])
                run = dict(key=f['key'], cfg=f['cfg'], stdout=None, source=str(path), legacy=legacy)
            elif line.startswith('S15T ') and run is not None:
                f = dict(x.split('=', 1) for x in line.split()[1:])
                run.update(ns=int(f['ns']), timeout=f.get('timeout') == '1',
                           exit=int(f['exit']) if 'exit' in f else None,
                           signal=int(f['signal']) if 'signal' in f else None)
            elif line == 'S15O-BEGIN' and run is not None:
                j = i + 1
                while j < len(lines) and lines[j] != 'S15O-END':
                    j += 1
                body = lines[i + 1:j]
                if body and body[-1] == '':
                    body = body[:-1]
                run['stdout'] = body
                i = j
            elif line.startswith('S15X ') and run is not None:
                runs.setdefault((run['key'], run['cfg']), []).append(run)
                run = None
            i += 1
    return runs


def fpcmp(expected_text, actual_text, tol):
    exe = OUT / 'host/fpcmp.exe'
    if not exe.exists():
        subprocess.run([host_cc('c'), '-O2', posix(LLVM / 'tools/fpcmp.c'), '-lm', '-o', posix(exe)], check=True, env=env())
    a, b = OUT / 'tmp/fp-expected.txt', OUT / 'tmp/fp-actual.txt'
    a.write_text(expected_text)
    b.write_text(actual_text)
    r = subprocess.run([posix(exe), '-a', repr(tol), posix(a), posix(b)], capture_output=True, text=True, env=env())
    return r.returncode == 0


def verify(w, run):
    if run.get('stdout') is None or run.get('exit') is None or run.get('timeout'):
        return False
    stdout = list(run['stdout'])
    if w['kind'] == 'lox':
        return any(l == 'S15L pass=%d fail=0' % lox_count() for l in stdout) and run['exit'] == 0
    if w['mask']:
        stdout = [l for l in stdout if not re.search(w['mask'], l)]
    actual = ''.join(l + '\n' for l in stdout)
    expected = reference_text(w)
    if w['mask']:
        expected = ''.join(l + '\n' for l in expected.splitlines() if not re.search(w['mask'], l))
    if w.get('with_exit') or w['kind'] == 'fpcmp':
        actual += 'exit %d' % run['exit'] + chr(10)
    elif run['exit'] != 0:
        return False
    if w['kind'] == 'fpcmp':
        return fpcmp(expected, actual, w['tol'])
    return actual.splitlines() == expected.splitlines()


_LOX_COUNT = []


def lox_count():
    if not _LOX_COUNT:
        data, pos, n = (OUT / 'lox-tests.bundle').read_bytes(), 0, 0
        while pos < len(data):  # records: header line, then nout + nerr + nsrc payload bytes (no newline needed)
            end = data.index(bytes([10]), pos)
            f = data[pos:end].split()
            pos = end + 1 + int(f[4]) + int(f[5]) + int(f[6])
            n += 1
        _LOX_COUNT.append(n)
    return _LOX_COUNT[0]


def config_verified(w, runs):
    """Verified only if at least one run kept its output and every run that kept its output verifies."""
    kept = [r for r in runs if not r.get('legacy')]
    return bool(kept) and all(verify(w, r) for r in kept)


def ratio_interval(ref, mine):
    """speedup = median(ref)/median(mine); interval from the min/max extremes (n is small)."""
    return (statistics.median(ref) / statistics.median(mine), min(ref) / max(mine), max(ref) / min(mine))


def collect(paths):
    data = load_runs()
    runs = parse(paths)
    results = data.setdefault('results', {})
    for w in workloads():
        res = results.setdefault(w['id'], {})
        for config in CONFIGS:
            have = runs.get((w['id'], config))
            if not have:
                continue
            ok = config_verified(w, have)
            res[config] = dict(verified=ok, seconds=[r['ns'] / 1e9 for r in have if r.get('exit') == 0],
                               stdout_sample=(have[0].get('stdout') or [])[:6])
    save_runs(data)
    write_manifest(data)
    report(data)


def report(data):
    rows = []
    for w in workloads():
        if not w['timed']:
            continue
        res = data.get('results', {}).get(w['id'], {})
        ref = res.get(REFERENCE, {})
        for config in list(CONFIGS)[1:]:
            mine = res.get(config, {})
            if ref.get('seconds') and mine.get('seconds') and ref.get('verified') and mine.get('verified'):
                s, lo, hi = ratio_interval(ref['seconds'], mine['seconds'])
                rows.append(dict(workload=w['id'], program=w['program'], config=config, speedup=s, low=lo, high=hi,
                                 ref_s=statistics.median(ref['seconds']), s=statistics.median(mine['seconds']),
                                 n=len(mine['seconds'])))
    summary = {}
    for config in list(CONFIGS)[1:]:
        mine = [r for r in rows if r['config'] == config]
        if mine:
            summary[config] = dict(n=len(mine), median=statistics.median(r['speedup'] for r in mine),
                                   slowest=sorted(mine, key=lambda r: r['speedup'])[:5],
                                   over_5pct_slower=[r['workload'] for r in mine if r['speedup'] < 1 / 1.05])
    for config, sm in summary.items():
        mine = [r for r in rows if r['config'] == config]
        per = {}
        for r in mine:
            per.setdefault(r['program'], []).append(r['speedup'])
        sm['per_program'] = {k: statistics.median(v) for k, v in per.items()}  # clox counts once
        sm['median_per_program'] = statistics.median(sm['per_program'].values())
        rest = [v for k, v in sm['per_program'].items() if k != 'clox']
        sm['median_without_clox'] = statistics.median(rest) if rest else None
    (OUT / 'report.json').write_text(json.dumps(dict(rows=rows, summary=summary), indent=1) + '\n')
    for config, s in summary.items():
        print('%s: n=%d per-workload median %.3f (clox is %d of them); per-program median %.3f over %d programs, '
              'without clox %.3f; >5%% slower: %s'
              % (config, s['n'], s['median'], sum(1 for r in rows if r['config'] == config and r['program'] == 'clox'),
                 s['median_per_program'], len(s['per_program']), s['median_without_clox'] or 0, s['over_5pct_slower']))


# ---------------------------------------------------------------------------------------------- manifest

def write_manifest(data):
    programs = {}
    for name, p in PROGRAMS.items():
        ws = [w for w in workloads() if w['program'] == name]
        results = data.get('results', {})
        checked = [w for w in ws if all(results.get(w['id'], {}).get(c, {}).get('verified') for c in CONFIGS)]
        kind = {'clox': 'expect-comments', 'tramp3d-v4': 'fpcmp'}.get(name, 'exact')
        reference = {'clox': 'upstream test/ expect comments (loxtest) plus host x86-64 -O0 clox on the benchmarks',
                     'tramp3d-v4': 'upstream tramp3d-v4.reference_output via LLVM fpcmp, abstol 1e-7',
                     'bullet': 'upstream bullet.reference_output (frame lines and exit 0)',
                     }.get(name, 'published Benchmarks Game output at the small size; host x86-64 -O0 run at the timed size')
        programs[name] = dict(
            category=p['category'], source_url=p['source_url'], pin=p['pin'],
            licence=p['licence'], licence_file=p['licence_file'],
            builds={c: dict(data.get('builds', {}).get(name, {}).get(c, dict(status='failed', cause='not built yet')))
                    for c in CONFIGS},
            workloads=[w['id'] for w in ws],
            output_check=dict(kind=kind, reference=reference, verified=len(checked) == len(ws) and bool(ws)))
        for b in programs[name]['builds'].values():
            b.pop('log', None)
            b.pop('binary', None)
        if name == 'nbody':
            programs[name]['output_check']['kind'] = 'exact'
    MANIFEST.parent.mkdir(parents=True, exist_ok=True)
    MANIFEST.write_text(json.dumps(dict(
        note='breadth only: never tune GCC-KNC on these programs (S15-63)', configs=list(CONFIGS), programs=programs),
        indent=1) + '\n')


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest='command', required=True)
    b = sub.add_parser('build')
    b.add_argument('--only', nargs='*')
    b.add_argument('--jobs', type=int, default=4)
    h = sub.add_parser('hostref')
    h.add_argument('--only', nargs='*')
    s = sub.add_parser('stage')
    s.add_argument('--reps', type=int, default=REPS)
    s.add_argument('--program', help='stage only this program (e.g. clox)')
    s.add_argument('--first-round', type=int, default=1, help='number of the first round staged')
    c = sub.add_parser('collect')
    c.add_argument('outputs', nargs='+')
    sub.add_parser('manifest')
    args = parser.parse_args(argv)
    (OUT / 'tmp').mkdir(parents=True, exist_ok=True)
    if args.command == 'build':
        build(args.only, args.jobs)
    elif args.command == 'hostref':
        hostref(args.only)
    elif args.command == 'stage':
        stage(args.reps, args.program, args.first_round)
    elif args.command == 'manifest':
        write_manifest(load_runs())
    else:
        collect(args.outputs)


if __name__ == '__main__':
    main()
