#!/usr/bin/env python3
"""S15-74: stage the card A/B for the one-load switch index (lead runs it; engineers do not start card jobs).

  python tools/s15_74/stage.py                build into .work/_shared/S15-74/card (overwritten every run)
  python tools/s15_74/stage.py collect OUT... summarize card_run output

Both GCC-KNC arms come from the same slot-4 build (KNC_GCC_SLOT, default 4), -O2 -march=knc; they differ only in
--param tablejump-index-reg (0: the old two-load head; default under -march=knc: 1, one load):
  s74-probe  S15-71's reduced dispatch loop (bench.c, dispatch.c); run_k built with the param at 0, run_g with the
             default. S15-71's card numbers: two-load head 31.48 ticks per dispatch (eq), GCC 5.1.1's head 27.45.
  clox.k0    S15-63's clox, param 0 (the control)
  clox.kn    the same, default (the fix)
  clox.d     S15-63's GCC 5.1.1 -O2 binary
Plan s74.plan (LF): clox's 246 language tests on clox.kn once, then 3 rounds of the probe and the nine clox
benchmarks with d, k0, kn (order reversed on odd rounds), through S15-63's driver and s15tool.
"""
from pathlib import Path
import os
import re
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
SHARED = ROOT.parent / '_shared' if ROOT.parent.name == '.work' else ROOT / '.work/_shared'
sys.path.insert(0, str(ROOT / 'tools'))
import storage  # noqa: E402

OUT = SHARED / 'S15-74/card'
TMP = SHARED / 'S15-74/build'
S63 = SHARED / 'S15-63'
GCC = Path(storage.gcc_build_dir(SHARED.parent.parent, os.environ.get('KNC_GCC_SLOT', '4'))) / 'gcc'
CC = [GCC / 'xgcc', '-B' + GCC.as_posix() + '/']
SYSROOT = SHARED / 'toolchain/sysroot'
LINK = ['-Wl,-rpath-link,' + (SYSROOT / 'lib64').as_posix(), '-Wl,-rpath-link,' + (SYSROOT / 'usr/lib64').as_posix()]
STRIP = SHARED / 'toolchain/cross/bin/k1om-mpss-linux-strip'
CLOX = S63 / 'src/clox/x/c'
FLAGS = ['-O2', '-march=knc']
CLOX_FLAGS = FLAGS + ['-std=gnu11', '-fpermissive']
ARMS = {'k0': ['--param', 'tablejump-index-reg=0'], 'kn': []}
BENCH = [('equality', 1130), ('fib', 350), ('binary_trees', 1050), ('instantiation', 690), ('invocation', 300),
         ('method_call', 300), ('properties', 300), ('trees', 1030), ('zoo', 300)]
CONFIGS = [('d', 'gcc5-O2'), ('k0', 'knc-O2-param0'), ('kn', 'knc-O2-S15-74')]


def reducer():
    """S15-71's probe sources: in this tree once main is merged in, else in the main checkout."""
    for d in (ROOT / 'tools/s15_71', SHARED.parent.parent / 'tools/s15_71'):
        if (d / 'bench.c').exists():
            return d
    sys.exit('S15-71 probe sources (tools/s15_71) not found')


def run(*argv):
    argv = [a.as_posix() if isinstance(a, Path) else str(a) for a in argv]
    print('+', ' '.join(argv), flush=True)
    subprocess.run(argv, check=True)


def probe():
    src = reducer()
    objs = []
    for form, arm in (('k', 'k0'), ('g', 'kn')):
        o = TMP / ('dispatch-%s.o' % form)
        run(*CC, *FLAGS, *ARMS[arm], '-DRUN=run_' + form, '-c', src / 'dispatch.c', '-o', o)
        objs.append(o)
    run(*CC, *FLAGS, '-std=gnu11', '-Wall', '-Werror', '-I', src, src / 'bench.c', *objs, '-o',
        OUT / 's74-probe', *LINK)


def clox():
    for tag, extra in ARMS.items():
        objs = []
        for c in sorted(CLOX.glob('*.c')):
            o = TMP / ('clox-%s-%s.o' % (tag, c.stem))
            run(*CC, *CLOX_FLAGS, *extra, '-c', c, '-o', o)
            objs.append(o)
        run(*CC, *CLOX_FLAGS, *objs, *LINK, '-lm', '-lpthread', '-o', TMP / ('clox.' + tag))
        run(STRIP, '-o', OUT / ('clox.' + tag), TMP / ('clox.' + tag))


def plan():
    for f in ('driver.sh', 's15tool'):
        shutil.copyfile(S63 / 'card' / f, OUT / f)
    data = ['clox.d', 'loxtest', 'lox-tests.bundle'] + [b + '.lox' for b, _ in BENCH]
    for f in data:
        shutil.copyfile(S63 / 'card/files' / f, OUT / f)
    lines = ['run|clox-tests|knc-O2-S15-74|loxtest|-|-|-|1|0|300|../clox.kn ../lox-tests.bundle']
    for r in range(3):
        lines.append('run|probe|r%d|s74-probe|-|-|-|1|0|600|1000000 7' % r)
        for bench, tmo in BENCH:
            order = CONFIGS if r % 2 == 0 else CONFIGS[::-1]
            for tag, cfg in order:
                lines.append('run|clox-%s|%s|clox.%s|-|-|^[0-9]+\\.[0-9]+$|1|0|%d|../%s.lox'
                             % (bench, cfg, tag, tmo, bench))
            lines.append('drop|clox-%s' % bench)
    (OUT / 's74.plan').write_bytes(('\n'.join(lines) + '\n').encode())
    names = ['s15tool', 's74.plan', 's74-probe', 'clox.k0', 'clox.kn'] + data
    rel = lambda p: p.relative_to(SHARED.parent.parent).as_posix()
    (OUT / 's74.list').write_bytes(('\n'.join(rel(OUT / n) for n in names) + '\n').encode())
    for n in ('s74-probe', 'clox.k0', 'clox.kn'):
        run(sys.executable, ROOT / 'tools/knc_lint', OUT / n)


def collect(paths):
    import statistics
    tpd, secs, outs = {}, {}, {}
    for path in paths:
        lines = Path(path).read_text(errors='replace').splitlines()
        key = cfg = None
        for i, line in enumerate(lines):
            f = dict(x.split('=', 1) for x in line.split()[1:] if '=' in x)
            if line.startswith('S71P '):
                tpd.setdefault((f['prog'], f['form']), []).append(float(f['tpd']))
            elif line.startswith('S15B '):
                key, cfg = f['key'], f['cfg']
            elif line.startswith('S15T ') and key and key.startswith('clox-'):
                if f.get('exit') == '0' and f.get('timeout') != '1':
                    secs.setdefault((key, cfg), []).append(int(f['ns']) / 1e9)
                else:
                    print('FAILED run', key, cfg, line)
            elif line == 'S15O-BEGIN' and key == 'clox-tests':
                print('clox-tests', cfg, ' | '.join(lines[i + 1:lines.index('S15O-END', i)][-3:]))
            elif line == 'S15O-BEGIN' and key and key.startswith('clox-'):
                body = lines[i + 1:lines.index('S15O-END', i)]
                outs.setdefault(key, set()).add(tuple(l for l in body if l and not re.match(r'^[0-9.e+-]+$', l)))
    for prog in sorted({p for p, _ in tpd}):
        k, g = tpd.get((prog, 'k'), []), tpd.get((prog, 'g'), [])
        if k and g:
            mk, mg = statistics.median(k), statistics.median(g)
            print('probe %-3s ticks/dispatch param0 %.3f [%.3f-%.3f] S15-74 %.3f [%.3f-%.3f] saved %.3f n=%d'
                  % (prog, mk, min(k), max(k), mg, min(g), max(g), mk - mg, len(k)))
    for key in sorted({k for k, _ in secs}):
        med = {c: statistics.median(v) for (k, c), v in secs.items() if k == key}
        for c in sorted(med):
            v = secs[(key, c)]
            print('%-18s %-14s median %.2f s [%.2f-%.2f] n=%d  gcc5/this %.3f  param0/this %.3f' % (
                key, c, med[c], min(v), max(v), len(v), med.get('gcc5-O2', float('nan')) / med[c],
                med.get('knc-O2-param0', float('nan')) / med[c]))
        print('%-18s stdout (numbers dropped) agree across binaries and rounds: %s'
              % (key, len(outs.get(key, ())) == 1))


def main():
    if sys.argv[1:2] == ['collect']:
        return collect(sys.argv[2:])
    for d in (OUT, TMP):
        d.mkdir(parents=True, exist_ok=True)
    probe()
    clox()
    plan()
    print('STAGED:', OUT)


if __name__ == '__main__':
    main()
