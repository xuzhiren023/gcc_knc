#!/usr/bin/env python3
"""S15-91: outermost independent-output parallelism with a size-aware serial/team choice. Serial -O3, current parloops,
a hand persistent OpenMP team and a hand run-time dispatch on spectral-norm, a rectangular row kernel and NPB-CG.
Exact results are the contract: an arm whose output or final vectors differ from the serial arm is a BUG, listed
first, and gets no speedup. Hand sources, builds and card staging: .work/_shared/S15-91 (never the held-out units).
  build (Cygwin toolchain on PATH is set here) | stage | collect CAPTURE...
"""
import argparse, os, re, shutil, statistics, subprocess, sys  # noqa: E401
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SHARED = ROOT.parent / '_shared' if (ROOT.parent / '_shared').is_dir() else ROOT / '.work/_shared'
OUT, SRC, CARD = SHARED / 'S15-91', SHARED / 'S15-91/src', SHARED / 'S15-91/card'
PREFIX = SHARED / 'gcc-knc-16.2.0'  # slot 1; its libgomp has S15-20 and S15-86
SYSROOT, NPB = SHARED / 'toolchain/sysroot', SHARED / 'S15-09/src/NPB3.4.2/NPB3.4-OMP'
SPECTRAL = SHARED / 'S15-63/src/benchgame/x/spectralnorm/spectralnorm.gcc-8.gcc'
BASE, THREADS, TEAMS, REPS = ['-O3', '-march=knc'], (60, 120, 240), (0, 1, 4, 15, 60, 120, 240), 3
LINK = ['-Wl,-rpath-link,%s/lib64' % SYSROOT.as_posix(), '-Wl,-rpath-link,%s/usr/lib64' % SYSROOT.as_posix(), '-lm']
# key -> (program, arguments, serial seconds estimated for the timeout, arms left out)
KEYS = {'spectral-100': ('spectral', '100', 1, ()), 'spectral-300': ('spectral', '300', 1, ()),
        'spectral-1000': ('spectral', '1000', 3, ('h0nb',)), 'spectral-3000': ('spectral', '3000', 25, ('h0nb',)),
        'rows-small': ('rows', '200 50 20', 1, ('r60', 'h0nb')), 'rows-mid': ('rows', '2000 500 20', 2, ('r60', 'h0nb')),
        'rows-wide': ('rows', '48 200000 10', 5, ('r60', 'h0nb')), 'rows-large': ('rows', '16000 1500 8', 20, ('r60', 'h0nb')),
        'rows-overlap': ('rows', '2000 500 20 o', 2, ('r60', 'h0nb', 'h0', 'h1', 'h4', 'h15', 'h120', 'h240', 'par120', 'par240')),
        'cg-A': ('cg', '', 30, ('r60', 'h0nb'))}
# arm -> (binary, S91_TEAM, S91_REGIONS). h0 is the hand source's serial clone (h0nb: with OMP_PROC_BIND=false, set by
# the driver, to split libgomp's start-up cost), r60 one region per loop, disp the run-time choice.
ARMS = {'ser': ('ser', '', ''), **{'par%d' % n: ('par%d' % n, '', '') for n in THREADS},
        **{'h%d' % t: ('hand', str(t), '') for t in TEAMS}, 'h0nb': ('hand', '0', ''), 'r60': ('hand', '60', '1'), 'disp': ('hand', '', '')}
NOT_RESULT = re.compile(r'seconds|Mop/s|Compile date')  # NPB's timing lines


def parse(text):
    """Launches of one card capture (driver format S91B/S91T/S91O/S91E/S91V/S91X)."""
    runs, run, lines, i = [], None, text.splitlines(), 0
    while i < len(lines):
        line = lines[i]
        f = dict(x.split('=', 1) for x in line.split()[1:] if '=' in x)
        if line.startswith('S91B '):
            run = dict(key=f['key'], arm=f['arm'], rep=int(f['rep']), out=None, vec=None, vec0=None, team=None, exit=None,
                       timeout=True, wall=0.0, cpu=0.0)
        elif run is not None and line.startswith('S91T '):
            run.update(wall=int(f['wall_ns']) / 1e9, cpu=int(f['cpu_ns']) / 1e9, exit=int(f['exit']), timeout=f['timeout'] == '1')
        elif run is not None and line == 'S91O-BEGIN':
            j = lines.index('S91O-END', i)
            run['out'] = '\n'.join(lines[i + 1:j]).rstrip('\n')
            i = j
        elif run is not None and line.startswith('S91E ') and run['team'] is None:
            run['team'] = f.get('team')
        elif run is not None and line.startswith(('S91V ', 'S91W ')):  # against serial; against the hand serial clone
            run['vec' if line[3] == 'V' else 'vec0'] = line[5:]
        elif run is not None and line == 'S91X':
            runs.append(run)
            run = None
        i += 1
    return runs


def result(out):
    return [l for l in (out or '').split('\n') if not NOT_RESULT.search(l)]


def verdicts(runs, expected=()):
    """(key, arm) -> problems; empty means every launch's result lines and the final vectors equal the serial arm's."""
    by = {}
    for r in runs:
        by.setdefault((r['key'], r['arm']), []).append(r)
    res = {}
    for key, arm in list(by) + [k for k in expected if k not in by]:
        mine, ref = by.get((key, arm), []), by.get((key, 'ser'), [])
        bug, gap = [], []
        if not mine:
            gap.append('no launch')
        if any(r['exit'] != 0 or r['timeout'] for r in mine):
            bug.append('a launch failed or timed out')
        if not ref or not ref[0]['out'] or not any((r['vec'] or '').startswith('same') for r in ref):
            gap.append('no serial output or vectors to compare with')
        for r in mine:
            if not r['out']:
                gap.append('no output')
            elif ref and ref[0]['out'] and result(r['out']) != result(ref[0]['out']):
                bug.append('output differs from serial (rep %d)' % r['rep'])
            if (r['vec'] or '').startswith('differ'):
                bug.append('final vectors differ from serial (%s)' % r['vec'])
        if mine and not any((r['vec'] or '').startswith('same') for r in mine):
            gap.append('no vector verdict')
        res[(key, arm)] = ['BUG: ' + x for x in dict.fromkeys(bug)] + ['UNVERIFIED: ' + x for x in dict.fromkeys(gap)]
    return res


def table(runs, expected=()):
    """(key, arm) -> seconds and CPU seconds (median of the timed launches), team, speedup over serial if verified."""
    bad, rows = verdicts(runs, expected), {}
    med = lambda key, arm, field: (lambda v: statistics.median(v) if v else None)(
        [r[field] for r in runs if (r['key'], r['arm']) == (key, arm) and (r['rep'] or not any(
            x['rep'] for x in runs if (x['key'], x['arm']) == (key, arm)))])
    for key, arm in bad:
        sec, ser = med(key, arm, 'wall'), med(key, 'ser', 'wall')
        ok = not bad[(key, arm)] and not bad.get((key, 'ser'), ['no serial'])
        team = next((r['team'] for r in runs if (r['key'], r['arm']) == (key, arm) and r['team']), None)
        rows[(key, arm)] = dict(seconds=sec, cpu=med(key, arm, 'cpu'), speedup=ser / sec if ok and sec else None,
                                team=team or (arm[3:] if arm.startswith('par') else '1' if arm == 'ser' else None))
    return rows


def collect(paths):
    runs = [r for p in paths for r in parse(Path(p).read_text(errors='replace'))]
    expected = [(k, a) for k, v in KEYS.items() for a in ARMS if a not in v[3] and any(r['key'] == k for r in runs)]
    bad, rows = verdicts(runs, expected), table(runs, expected)
    lines = sorted('%s %s %s:%s' % (p.split(':')[0], ka[0], ka[1], p.split(':', 1)[1]) for ka, ps in bad.items() for p in ps)
    lines += ['%d arms with an output mismatch or unverified' % sum(1 for ps in bad.values() if ps), '',
              '| key | arm | seconds | speedup | CPU s | team | init s | solve s | vectors against h0 |', '|---' * 9 + '|']
    for key in KEYS:
        fixed = {a: rows[(key, a)]['seconds'] for a in ARMS if a[0] == 'h' and a != 'h0nb' and (key, a) in rows and rows[(key, a)]['speedup']}
        for arm in ARMS:
            r = rows.get((key, arm))
            if not r:
                continue
            out = next((x['out'] or '' for x in runs if (x['key'], x['arm'], bool(x['rep'])) == (key, arm, True)), '')
            phase = [(re.search(p + r'\s*=\s*([0-9.]+)', out) or [None, '-'])[1] for p in ('Initialization time', 'Time in seconds')]
            vec0 = next((x['vec0'] for x in runs if (x['key'], x['arm']) == (key, arm) and x['vec0']
                         and (key, 'h0') in rows), '-')  # a key without h0 has no clone to compare with
            lines.append('| %s | %s | %s | %s | %s | %s | %s | %s | %s |' % (
                key, arm, '%.4f' % r['seconds'] if r['seconds'] else '-', '%.2f' % r['speedup'] if r['speedup'] else
                (bad[(key, arm)] or ['-'])[0].split(':')[0], '%.2f' % r['cpu'] if r['cpu'] else '-', r['team'] or '-', *phase, vec0))
        d, s = rows.get((key, 'disp')), rows.get((key, 'ser'))
        if fixed and d and d['speedup'] and s and s['seconds']:
            best = min(fixed, key=fixed.get)
            lines.append('| %s | verdict | best fixed %s %.4f s; dispatch (team %s) %+.1f%% against it, %+.1f%% against serial | | | | | | |'
                         % (key, best, fixed[best], d['team'], 100 * (d['seconds'] / fixed[best] - 1), 100 * (d['seconds'] / s['seconds'] - 1)))
    (OUT / 'report.md').write_text('\n'.join(lines) + '\n')
    print('\n'.join(lines))


def env():
    e = dict(os.environ)
    e['PATH'] = str(SHARED / 'toolchain/cygwin/bin') + os.pathsep + e['PATH']
    return e


def tool(name, *args, log=None):
    r = subprocess.run([(PREFIX / 'bin' / ('k1om-mpss-linux-' + name)).as_posix()] + [a.as_posix() if isinstance(a, Path) else a
                       for a in args], env=env(), capture_output=True, text=True)
    if log:
        log.write_text(r.stdout + r.stderr)
    if r.returncode:
        sys.exit('%s failed: %s' % (name, (r.stdout + r.stderr)[-2000:]))
    return r.stdout


def cg_sources(build, hand):
    """NPB-CG's cg.f90 with the dump hook; for the hand arm also the two sparse row loops as calls, and rho kept at
    x87 width across them (serial keeps it on the x87 stack there; a call rounds it to 53 bits, and a plain real(10)
    copy is narrowed back to the double, so the copy is volatile)."""
    text = (NPB / 'CG/cg.f90').read_text()
    text, n = re.subn(r'(\n\s*call timer_stop\( T_bench \))', r'\1\n      call s91_dump_cg(x, z, p, q, r, naa)', text)
    assert n == 1
    if hand:
        loop = r'\n( *)do j=1,lastrow-firstrow\+1\n\s*suml = 0\.d0\n\s*do k=rowstr\(j\),rowstr\(j\+1\)-1\n\s*suml = suml \+ ' \
               r'a\(k\)\*(\w)\(colidx\(k\)\)\n\s*enddo\n\s*(\w)\(j\) = suml\n\s*enddo'
        text, n = re.subn(loop, r'\n\1call s91_matvec(\2, \3)', text)
        assert n == 2
        for old, new in (('rnorm, suml\n', 'rnorm, suml\n      real(10), volatile :: s91_rho0\n'), ('rho0 = rho\n', 's91_rho0 = rho\n'),
                         ('alpha = rho0 / d\n', 'alpha = s91_rho0 / d\n'), ('beta = rho / rho0\n', 'beta = rho / s91_rho0\n')):
            assert text.count(old) == 1, old
            text = text.replace(old, new)
    (build / 'cg.f90').write_text(text, newline='\n')
    shutil.copyfile(SHARED / 'S15-83/build/knc-ser/NPB-CG/npbparams.h', build / 'npbparams.h')  # setparams cg A
    return [NPB / 'CG/cg_data.f90', build / 'cg.f90'] + [NPB / 'common' / f for f in ('print_results.f90', 'randi8.f90', 'timers.f90')]


def build():
    """Every binary: ser, par60/120/240 (-ftree-parallelize-loops=N) and hand (-fopenmp) per program, linted."""
    for program in ('spectral', 'rows', 'cg'):
        for arm in ['ser'] + ['par%d' % n for n in THREADS] + ['hand']:
            b = OUT / 'build' / program / arm
            shutil.rmtree(b, ignore_errors=True)
            b.mkdir(parents=True)
            hand = arm == 'hand'
            flags = BASE + (['-fopenmp', '-D_GNU_SOURCE'] if hand else ['-ftree-parallelize-loops=' + arm[3:], '-fopt-info-loop-optimized',
                            '-fdump-tree-parloops2-details'] if arm != 'ser' else []) + ['-I' + SRC.as_posix(), '-dumpdir', b.as_posix() + '/']
            c = flags + ['-std=gnu11', '-include', 's91_dump.h']
            if program == 'cg':
                srcs = cg_sources(b, hand)
                tool('gcc', *BASE, '-I' + SRC.as_posix(), *(['-DS91_HAND', '-D_GNU_SOURCE'] if hand else []), '-c', SRC / 's91_cg.c', '-o', b / 's91_cg.o')
                tool('gcc', *BASE, '-I' + (NPB / 'common').as_posix(), '-c', NPB / 'common/wtime.c', '-o', b / 'wtime.o')
                if hand:  # only the row loop is compiled with OpenMP; cg.f90's own directives stay comments
                    tool('gfortran', *BASE, '-J' + b.as_posix(), '-I' + b.as_posix(), '-c', NPB / 'CG/cg_data.f90', '-o', b / 'cg_data.o')
                    tool('gfortran', *flags, '-J' + b.as_posix(), '-c', SRC / 's91_matvec.f90', '-o', b / 'matvec.o')
                    flags = [f for f in flags if f not in ('-fopenmp', '-D_GNU_SOURCE')]
                tool('gfortran', *flags, '-J' + b.as_posix(), '-I' + b.as_posix(), '-I' + (NPB / 'common').as_posix(), *srcs,
                     *([b / 'matvec.o'] if hand else []), b / 's91_cg.o', b / 'wtime.o', *LINK, *(['-lgomp', '-lpthread'] if hand else []),
                     '-o', b / 'bin', log=b / 'build.log')
            elif hand:
                tool('gcc', *c, SRC / (program + '_hand.c'), *LINK, '-o', b / 'bin', log=b / 'build.log')
            else:
                src = SRC / 'rows.c'
                if program == 'spectral':  # the unmodified source plus the dump hook before its one printf
                    text = SPECTRAL.read_text()
                    assert text.count('  printf("%0.9f') == 1
                    src = b / 'spectral.c'
                    src.write_text(text.replace('  printf("%0.9f', '  s91_dump(2, u, (long)N * 8, v, (long)N * 8);\n  printf("%0.9f'), newline='\n')
                tool('gcc', *c, '-fpermissive', '-x', 'c', src, *LINK, '-o', b / 'bin', log=b / 'build.log')
            lint = subprocess.run([sys.executable, str(ROOT / 'tools/knc_lint'), str(b / 'bin')], capture_output=True, text=True, env=env())
            took = len(re.findall(r'optimized: parallelizing', (b / 'build.log').read_text()))
            print('%-8s %-6s built, lint %s, parloops regions %d' % (program, arm, 'ok' if lint.returncode == 0 else 'FAILED', took), flush=True)
            if lint.returncode:
                sys.exit(lint.stdout + lint.stderr)
    (OUT / 'build/tools').mkdir(exist_ok=True)
    tool('gcc', '-O2', SRC / 's91run.c', *LINK, '-lrt', '-o', OUT / 'build/tools/s91run')


def stage():
    rel = lambda p: '.work/_shared/' + Path(p).resolve().relative_to(SHARED.resolve()).as_posix()
    lf = lambda path, text: path.write_text(text, newline='\n')
    shutil.rmtree(CARD, ignore_errors=True)
    (CARD / 'out').mkdir(parents=True)
    lf(CARD / 'driver.sh', (SRC / 'driver.sh').read_text())
    commands = []
    for program in ('spectral', 'rows', 'cg'):
        job = CARD / program
        job.mkdir()
        for arm in ['ser'] + ['par%d' % n for n in THREADS] + ['hand']:
            shutil.copyfile(OUT / 'build' / program / arm / 'bin', job / ('bin.' + arm))
        shutil.copyfile(OUT / 'build/tools/s91run', job / 's91run')
        for lib in ['libgomp.so.1'] + (['libgfortran.so.5', 'libgcc_s.so.1'] if program == 'cg' else []):
            real = max((PREFIX / 'k1om-mpss-linux/lib64').glob(lib + '*'), key=lambda f: len(f.name))  # past the Cygwin link
            shutil.copyfile(real, job / ('rt@' + lib))
        for f in job.iterdir():  # the prefix has no strip; the toolchain's binutils serve both compilers
            subprocess.run([(SHARED / 'toolchain/cross/bin/k1om-mpss-linux-strip').as_posix(), f.as_posix()], check=True, env=env())
        plan, seconds = [], 0
        for key, (prog, args, est, skip) in KEYS.items():
            arms = [a for a in ARMS if a not in skip] if prog == program else []
            for rep in range(REPS + 1 if arms else 0):  # rep 0 verifies (vectors dumped, serial first); then rotated order
                order = arms if rep == 0 else arms[rep % len(arms):] + arms[:rep % len(arms)]
                for arm in order:
                    binary, team, regions = ARMS[arm]
                    slow = arm in ('ser', 'h0', 'h0nb', 'h1') or arm.startswith('par')
                    plan.append('|'.join([key, arm, str(rep), str(max(60, 6 * est)), 'bin.' + binary, team, regions, '1' if rep == 0 else '', args]))
                    seconds += est * (1.2 if slow else 0.3) + 0.3
        lf(job / 'plan', '\n'.join(plan) + '\n')
        names = sorted(p for p in job.iterdir() if p.name != 'files.txt')
        lf(job / 'files.txt', ''.join(rel(p) + '\n' for p in names))
        commands.append('python tools/card_run --benchmark --threads 240 --timeout %d --file-list %s %s plan > %s/out/%s.txt 2>&1'
                        '  # est %.0f min if no arm is slower than serial, %.1f MiB' % (
                            2 * seconds + 600, rel(job / 'files.txt'), rel(CARD / 'driver.sh'), rel(CARD), program,
                            seconds / 60, sum(p.stat().st_size for p in names) / 2 ** 20))
    lf(CARD / 'lead.sh', '#!/bin/sh\n# S15-91 card jobs (tools/s15_91.py stage), lead only, from the main checkout root, one at a time.\n'
       '# Then: python tools/s15_91.py collect %s/out/*.txt\n' % rel(CARD) + '\n'.join(commands) + '\n')
    print((CARD / 'lead.sh').read_text())


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('command', choices=['build', 'stage', 'collect'])
    p.add_argument('captures', nargs='*')
    a = p.parse_args()
    {'build': build, 'stage': stage, 'collect': lambda: collect(a.captures)}[a.command]()
