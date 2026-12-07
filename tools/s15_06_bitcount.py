#!/usr/bin/env python3
"""S15-06: scalar POPCNT, LZCNT and TZCNT for -march=knc.

  python3.12.exe tools/s15_06_bitcount.py stage [--installed]
      Build the card probe tools/s15_06/bitcount_probe.c (-O2 -march=knc) with the installed driver on slot 1's
      compilers (-B .work/_shared/gcc-build/gcc/) into .work/_shared/S15-06/bitcount-slot1.mic, or with
      --installed on gcc-knc-16.2.0-4 alone into bitcount.mic (round 1), with its assembly beside it, and lint it.

  python3.12.exe tools/s15_06_bitcount.py census [--jobs 8] [--units A,B]
      Compile every development unit (tools/s15_13_census.py units(); held-out bzip2, Q3, Q5, PolyBench adi
      and durbin are never compiled) to assembly at -O2 and -O3 with the installed gcc-knc-16.2.0-4 ("old") and
      with the same driver using slot 1's compilers (-B .work/_shared/gcc-build/gcc/, "new"), and count the
      bit-count sites: calls to libgcc __popcount/__clz/__ctz/__ffs helpers, bsf/bsr (with or without rep), and
      popcnt/lzcnt/tzcnt.  Output, overwritten each run: .work/_state/s15-06/census.tsv (one row per unit,
      level and compiler) and a total per level on stdout.

Run under the project Cygwin python (toolchain/cygwin/bin first on PATH).
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import re
import subprocess
import sys

import s15_13_census as c13  # SHARED, PREFIX, env()

ROOT = c13.ROOT
DEST = c13.SHARED / 'S15-06'
PROBE_FLAGS = ['-O2', '-march=knc']


def stage(args):
    DEST.mkdir(parents=True, exist_ok=True)
    src = str(ROOT / 'tools/s15_06/bitcount_probe.c').replace(chr(92), '/')
    cc = [str(c13.PREFIX) + 'gcc']
    name = 'bitcount' if args.installed else 'bitcount-slot1'
    if not args.installed:
        cc.append('-B' + str(c13.SHARED / 'gcc-build/gcc').replace(chr(92), '/') + '/')
    mic = DEST / (name + '.mic')
    for cmd in ([*cc, *PROBE_FLAGS, '-S', src, '-o', str(DEST / (name + '.s'))],
                [*cc, *PROBE_FLAGS, src, '-o', str(mic)],
                [sys.executable, str(ROOT / 'tools/knc_lint'), str(mic)]):
        r = subprocess.run(cmd, capture_output=True, text=True, env=c13.env())
        if r.returncode:
            print('FAILED', ' '.join(cmd), r.stdout[-1500:], r.stderr[-1500:])
            return 1
    os.chmod(mic, 0o755)
    print('staged', mic)
    return 0


STATE = c13.SHARED.parent / '_state' / 's15-06'
NEW_B = c13.SHARED / 'gcc-build/gcc/'
KINDS = ('libcall', 'bsf', 'bsr', 'popcnt', 'lzcnt', 'tzcnt')
SITE = re.compile(r'^\s*(?:rep;?\s*)?(call\s+__(?:popcount|clz|ctz|ffs)\w*|bsf\w*|bsr\w*|popcnt\w*|lzcnt\w*|tzcnt\w*)\b',
                  re.M)


def count_sites(text):
    n = dict.fromkeys(KINDS, 0)
    for m in SITE.finditer(text):
        op = m[1]
        n[next(k for k in KINDS if op.startswith('call' if k == 'libcall' else k))] += 1
    return n


def compile_unit(unit, jobs, level, which):
    work = STATE / 'work' / c13.slug(unit) / level / which
    work.mkdir(parents=True, exist_ok=True)
    total, errors = dict.fromkeys(KINDS, 0), []
    for i, job in enumerate(jobs):
        src = job['source']
        if any(h in src.lower() for h in c13.HELD_OUT):
            raise ValueError('held-out source ' + src)
        out = work / ('%03d.s' % i)
        cmd = [str(c13.PREFIX) + job['driver'], '-' + level, *[a.replace(chr(92), '/') for a in job['args']],
               '-S', src, '-o', str(out)]
        if which == 'new':
            cmd.insert(1, '-B' + str(NEW_B).replace(chr(92), '/') + '/')
        if job['driver'] == 'gfortran':
            cmd += ['-J', str(work)]
        r = subprocess.run(cmd, cwd=work, capture_output=True, text=True, env=c13.env())
        if r.returncode:
            errors.append('%s %s %s %s: %s' % (unit, level, which, src, r.stderr[-300:]))
            continue
        for k, v in count_sites(out.read_text(errors='replace')).items():
            total[k] += v
    return unit, level, which, total, errors


def census(args):
    u = c13.units()
    names = args.units.split(',') if args.units else list(u)
    STATE.mkdir(parents=True, exist_ok=True)
    tasks = [(n, lv, w) for n in names for lv in c13.LEVELS for w in ('old', 'new')]
    with ThreadPoolExecutor(args.jobs) as ex:
        rows = list(ex.map(lambda t: compile_unit(t[0], u[t[0]], t[1], t[2]), tasks))
    errs = [e for row in rows for e in row[4]]
    with open(STATE / 'census.tsv', 'w') as f:
        f.write('unit\tlevel\tcompiler\t' + '\t'.join(KINDS) + '\n')
        for unit, level, which, n, _ in rows:
            f.write('\t'.join([unit, level, which] + [str(n[k]) for k in KINDS]) + '\n')
    for level in c13.LEVELS:
        for which in ('old', 'new'):
            tot = {k: sum(r[3][k] for r in rows if r[1] == level and r[2] == which) for k in KINDS}
            print(level, which, ' '.join('%s=%d' % (k, tot[k]) for k in KINDS))
        changed = sorted(r[0] for r in rows if r[1] == level and r[2] == 'new'
                         and any(r[3][k] != next(o for o in rows if o[:3] == (r[0], level, 'old'))[3][k]
                                 for k in KINDS))
        print(level, 'units that change:', ', '.join(changed) or 'none')
    for e in errs:
        print('ERROR', e)
    print('wrote', STATE / 'census.tsv', 'errors', len(errs))
    return 1 if errs else 0


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest='cmd', required=True)
    st = sub.add_parser('stage')
    st.add_argument('--installed', action='store_true')
    c = sub.add_parser('census')
    c.add_argument('--jobs', type=int, default=8)
    c.add_argument('--units')
    a = p.parse_args()
    return stage(a) if a.cmd == 'stage' else census(a)


if __name__ == '__main__':
    sys.exit(main())
