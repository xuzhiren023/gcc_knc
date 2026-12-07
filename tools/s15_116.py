#!/usr/bin/env python3
"""S15-116: build and stage the sorted-list intersection oracle test (solo merge, solo gallop, serial adaptive
merge/gallop), and summarize its card output. No card job is started here.

  host                    build the prototype for the host (algorithm and comparison check only)
  selfcheck [--plant X]   run it (X = diff or missing; exit 1 on any difference or missing output)
  stage                   build it with gcc-knc into .work/_shared/S15-116/card and lint it
  summary FILE|-          virtual oracle min(merge, gallop) per input against the best single adaptive threshold;
                          refuses a run with a failed comparison; prints VERDICT KILL below a 15% median reduction

The prototype source is outside git: .work/_shared/S15-116/src/isect.c."""
import math
import os
import re
import statistics
import subprocess
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SHARED = ROOT.parent / '_shared' if ROOT.parent.name == '.work' else ROOT / '.work/_shared'
OUT, SRC = SHARED / 'S15-116', SHARED / 'S15-116/src/isect.c'
CYG = SHARED / 'toolchain/cygwin/bin'
KNC = SHARED / 'gcc-knc-16.2.0-5/bin/k1om-mpss-linux-gcc.exe'
GATE = 0.15


def sh(cmd, **kw):
    env = dict(os.environ, PATH=str(CYG) + os.pathsep + os.environ['PATH'])
    return subprocess.run([str(c).replace('\\', '/') for c in cmd], env=env, **kw)


def build(cmd):
    done = sh(cmd, capture_output=True, text=True, errors='replace')
    if done.returncode:
        raise SystemExit('failed: %s\n%s' % (' '.join(map(str, cmd)), done.stderr[-1500:]))


def summary(text):
    rows = [dict(f.split('=', 1) for f in l.split()[1:]) for l in text.splitlines() if l.startswith('S116 ')]
    if not rows:
        raise SystemExit('no S116 lines')
    adaptive = sorted((k for k in rows[0] if re.fullmatch(r'a\d+', k)), key=lambda k: int(k[1:]))
    for r in rows:
        if r.get('check') != 'EQUAL' or any(k not in r for k in ['merge', 'gallop', *adaptive]):
            raise SystemExit('refused: failed comparison or missing arm: %s' % r)
        r['oracle'] = min(int(r['merge']), int(r['gallop']))
    control = min(adaptive, key=lambda k: sum(math.log(int(r[k])) for r in rows))
    groups = defaultdict(list)
    for r in rows:
        r['red'] = 1 - r['oracle'] / int(r[control])
        groups[(int(r['n']), r['dist'], r['pre'])].append(r)
    print('control=%s (lowest geometric-mean time of %s)' % (control, ' '.join(adaptive)))
    print('%8s %4s %3s %5s %8s %10s %10s %10s' % ('n', 'dist', 'pre', 'cases', 'red_med', 'merge/ctl', 'gallop/ctl',
                                               'merge_win'))
    for (n, dist, pre), rs in sorted(groups.items()):
        print('%8d %4s %3s %5d %7.1f%% %10.3f %10.3f %9d%%' % (
            n, dist, pre, len(rs), 100 * statistics.median(r['red'] for r in rs),
            statistics.median(int(r['merge']) / int(r[control]) for r in rs),
            statistics.median(int(r['gallop']) / int(r[control]) for r in rs),
            round(100 * sum(int(r['merge']) <= int(r['gallop']) for r in rs) / len(rs))))
    red = sorted(r['red'] for r in rows)
    med = statistics.median(red)
    geo = 1 - math.exp(statistics.fmean(math.log(r['oracle'] / int(r[control])) for r in rows))
    total = 1 - sum(r['oracle'] for r in rows) / sum(int(r[control]) for r in rows)
    print('MIX inputs=%d control=%s median=%.1f%% geomean=%.1f%% total=%.1f%% worst=%.1f%% best=%.1f%% oracle_wins=%d'
          % (len(rows), control, 100 * med, 100 * geo, 100 * total, 100 * red[0], 100 * red[-1],
             sum(x > 0 for x in red)))
    print('VERDICT %s (median per-input reduction %.1f%%, gate %.0f%%)' % ('SURVIVE' if med >= GATE else 'KILL',
                                                                          100 * med, 100 * GATE))


def main(argv):
    exe = OUT / 'host/isect.exe'
    if argv[:1] == ['host']:
        exe.parent.mkdir(parents=True, exist_ok=True)
        build([CYG / 'gcc.exe', '-O2', '-Wall', '-Wextra', '-Werror', SRC, '-o', exe])
    elif argv[:1] == ['selfcheck']:
        return sh([exe, *argv], text=True).returncode
    elif argv[:1] == ['stage']:
        card = OUT / 'card'
        card.mkdir(parents=True, exist_ok=True)
        flags = ['-O2', '-march=knc', '-Wall', '-Wextra', '-Werror']
        build([KNC, *flags, SRC, '-o', card / 'isect.mic'])
        build([KNC, *flags, '-S', SRC, '-o', card / 'isect.s'])
        build([sys.executable, ROOT / 'tools/knc_lint', card / 'isect.mic'])
        print('staged', card / 'isect.mic')
    elif argv[:1] == ['summary'] and len(argv) == 2:
        summary(sys.stdin.read() if argv[1] == '-' else Path(argv[1]).read_text())
    else:
        raise SystemExit(__doc__)
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
