#!/usr/bin/env python3
"""S15-07 phase 1: census of scalar FP->int conversions (x87 control-word switches) in the development units.

Compiles every development unit (the M5 serial unit list of tools/s15_13_census.py; held-out bzip2, Q3, Q5,
PolyBench adi and durbin are never compiled) to assembly with the installed gcc-knc-16.2.0-4 at -O2 and -O3
-march=knc, and reports every loop (backward-jump range, innermost first) that contains an x87 control-word
load (fldcw), with the conversions (fist/fistp/frndint) and the instruction count of that loop.

Outputs, overwritten each run, in .work/_state/s15-07/census/:
  loops.tsv   unit level file function loop(innermost|outer) insns fldcw fnstcw fistp frndint calls
  funcs.tsv   unit level file function fldcw fistp (whole function, any position)

Run under the project Cygwin python (toolchain/cygwin/bin first on PATH):
  python3.12.exe tools/s15_07_census.py run [--jobs 8] [--units A,B] [--levels O2,O3]
  python3.12.exe tools/s15_07_census.py scan FILE.s       # one assembly file, for checks
  python3.12.exe tools/s15_07_census.py stage             # build and lint the card probe into .work/_shared/S15-07
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import s15_04_census as c4  # noqa: E402  parse(), loops()
import s15_13_census as c13  # noqa: E402  units(), env(), PREFIX, HELD_OUT

ROOT = Path(__file__).resolve().parents[1]
STATE = (ROOT.parent / '_state' if ROOT.parent.name == '.work' else ROOT / '.work/_state') / 's15-07'
OUT = STATE / 'census'
CONV = ('fistp', 'fistpl', 'fistpll', 'fistpq', 'fistps', 'fist', 'fistl', 'fists', 'frndint')


def count(items, a, b):
    n = dict(insns=0, fldcw=0, fnstcw=0, fistp=0, frndint=0, calls=0)
    for k, op, _ in items[a:b + 1]:
        if k != 'I':
            continue
        n['insns'] += 1
        if op == 'fldcw':
            n['fldcw'] += 1
        elif op == 'fnstcw':
            n['fnstcw'] += 1
        elif op == 'frndint':
            n['frndint'] += 1
        elif op.startswith('fist'):
            n['fistp'] += 1
        elif op == 'call':
            n['calls'] += 1
    return n


def scan(path):
    """Rows (function, kind, counts) for loops with fldcw, and (function, counts) per function."""
    loops, funcs = [], []
    for fn, items in c4.parse(path).items():
        whole = count(items, 0, len(items) - 1)
        if whole['fldcw'] or whole['fistp']:
            funcs.append((fn, whole))
        ls = c4.loops(items)
        for (a, b) in ls:
            n = count(items, a, b)
            if not n['fldcw']:
                continue
            inner = not any(a <= c and d <= b and (c, d) != (a, b) for (c, d) in ls)
            loops.append((fn, 'innermost' if inner else 'outer', n))
    return loops, funcs


def compile_unit(unit, jobs, level):
    work = STATE / 'work' / c13.slug(unit) / level
    work.mkdir(parents=True, exist_ok=True)
    lrows, frows, errors = [], [], []
    for i, job in enumerate(jobs):
        src = job['source']
        if any(h in src.lower() for h in c13.HELD_OUT):
            raise ValueError('held-out source ' + src)
        s = work / ('%03d.s' % i)
        cmd = [str(c13.PREFIX) + job['driver'], '-' + level, *[a.replace(chr(92), '/') for a in job['args']], '-S', src,
               '-o', str(s)]
        if job['driver'] == 'gfortran':
            cmd += ['-J', str(work)]
        r = subprocess.run(cmd, cwd=work, capture_output=True, text=True, env=c13.env())
        if r.returncode:
            errors.append('%s %s %s: %s' % (unit, level, src, r.stderr[-300:]))
            continue
        name = Path(src).name
        loops, funcs = scan(s)
        for fn, kind, n in loops:
            lrows.append([unit, level, name, fn, kind, n['insns'], n['fldcw'], n['fnstcw'], n['fistp'],
                          n['frndint'], n['calls']])
        for fn, n in funcs:
            frows.append([unit, level, name, fn, n['fldcw'], n['fistp']])
    return lrows, frows, errors


def run(args):
    u = c13.units()
    names = args.units.split(',') if args.units else list(u)
    levels = args.levels.split(',')
    OUT.mkdir(parents=True, exist_ok=True)
    tasks = [(n, lv) for n in names for lv in levels]
    with ThreadPoolExecutor(args.jobs) as ex:
        results = list(ex.map(lambda t: compile_unit(t[0], u[t[0]], t[1]), tasks))
    with open(OUT / 'loops.tsv', 'w') as fl, open(OUT / 'funcs.tsv', 'w') as ff:
        fl.write('unit\tlevel\tfile\tfunction\tloop\tinsns\tfldcw\tfnstcw\tfist\tfrndint\tcalls\n')
        ff.write('unit\tlevel\tfile\tfunction\tfldcw\tfist\n')
        errs = []
        for lrows, frows, e in results:
            for r in lrows:
                fl.write('\t'.join(map(str, r)) + '\n')
            for r in frows:
                ff.write('\t'.join(map(str, r)) + '\n')
            errs += e
    for e in errs:
        print('ERROR', e)
    print('wrote', OUT / 'loops.tsv', OUT / 'funcs.tsv', 'errors', len(errs))
    return 1 if errs else 0


PROBE_FLAGS = ['-O2', '-march=knc', '-fno-tree-vectorize', '-fno-prefetch-loop-arrays', '-Wall', '-Wextra', '-Werror']


def stage(_args):
    """Card probe tools/s15_07/dtoi_probe.c -> .work/_shared/S15-07/dtoi.mic (+ dtoi.s for the twin), linted."""
    dest = c13.SHARED / 'S15-07'
    dest.mkdir(parents=True, exist_ok=True)
    src = str(ROOT / 'tools/s15_07/dtoi_probe.c').replace(chr(92), '/')
    cc = str(c13.PREFIX) + 'gcc'
    for cmd in ([cc, *PROBE_FLAGS, '-S', src, '-o', str(dest / 'dtoi.s')],
                [cc, *PROBE_FLAGS, '-pthread', src, '-o', str(dest / 'dtoi.mic'), '-lm'],
                [sys.executable, str(ROOT / 'tools/knc_lint'), str(dest / 'dtoi.mic')]):
        r = subprocess.run(cmd, capture_output=True, text=True, env=c13.env())
        if r.returncode:
            print('FAILED', ' '.join(cmd), r.stdout[-1500:], r.stderr[-1500:])
            return 1
    os.chmod(dest / 'dtoi.mic', 0o755)
    print('staged', dest / 'dtoi.mic')
    return 0


def main():
    p = argparse.ArgumentParser()
    sub = p.add_subparsers(dest='cmd', required=True)
    r = sub.add_parser('run')
    r.add_argument('--jobs', type=int, default=8)
    r.add_argument('--units')
    r.add_argument('--levels', default='O2,O3')
    s = sub.add_parser('scan')
    s.add_argument('file')
    sub.add_parser('stage')
    a = p.parse_args()
    if a.cmd == 'run':
        return run(a)
    if a.cmd == 'stage':
        return stage(a)
    loops, funcs = scan(a.file)
    for fn, kind, n in loops:
        print(fn, kind, n)
    for fn, n in funcs:
        print('func', fn, n)
    return 0


if __name__ == '__main__':
    sys.exit(main())
