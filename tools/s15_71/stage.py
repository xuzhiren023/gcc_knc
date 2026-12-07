#!/usr/bin/env python3
"""S15-71: stage the dispatch-head A/B for the card (lead runs it; engineers do not start card jobs).

  python tools/s15_71/stage.py                build into .work/_shared/S15-71/card (overwritten every run)
  python tools/s15_71/stage.py collect OUT... summarize card_run output: probe ticks per dispatch per form,
                                              clox seconds per binary, ratios, stdout agreement

Two forms of the switch-dispatch head, everything else byte-for-byte the same layout:
  k  GCC-KNC 16.2.0-5 -O2 -march=knc as emitted:   cmpb $N,d(%rA); ja D; movzbl d(%rA),%eB; jmp *T(,%rB,8)
  g  the same .s with only the head rewritten:      movzbl d(%rA),%eB; cmpb $N,%bB; ja D; jmp *T(,%rB,8); nop
     (GCC 5.1.1's form; the nop after the jump is never executed and keeps every later address unchanged)
Outputs: s71-probe (tools/s15_71/bench.c + both forms of dispatch.c), clox.kg (S15-63's clox, GCC-KNC -O2,
vm.c head rewritten), clox.kk (the same build without the rewrite; stripped, it must equal S15-63's clox.k), the
S15-63 card driver, s15tool, clox.d (GCC 5.1.1 -O2) and benchmark scripts, plus s71.plan and s71.list.
"""
from pathlib import Path
import re
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
SHARED = ROOT.parent / '_shared' if ROOT.parent.name == '.work' else ROOT / '.work/_shared'
OUT = SHARED / 'S15-71/card'
TMP = SHARED / 'S15-71/build'
S63 = SHARED / 'S15-63'
KNC = SHARED / 'gcc-knc-16.2.0-5/bin/k1om-mpss-linux-gcc'
OBJDUMP = SHARED / 'toolchain/cross/bin/k1om-mpss-linux-objdump'
STRIP = SHARED / 'toolchain/cross/bin/k1om-mpss-linux-strip'
SYSROOT = SHARED / 'toolchain/sysroot'
LINK = ['-Wl,-rpath-link,' + (SYSROOT / 'lib64').as_posix(), '-Wl,-rpath-link,' + (SYSROOT / 'usr/lib64').as_posix()]
HERE = Path(__file__).resolve().parent
CLOX = S63 / 'src/clox/x/c'
FLAGS = ['-O2', '-march=knc']
CLOX_FLAGS = FLAGS + ['-std=gnu11', '-fpermissive']
BYTE = {'eax': 'al', 'ebx': 'bl', 'ecx': 'cl', 'edx': 'dl', 'esi': 'sil', 'edi': 'dil', 'ebp': 'bpl'}
BYTE.update({'r%dd' % i: 'r%db' % i for i in range(8, 16)})
HEAD = re.compile(r'^\tcmpb\t\$(\d+), (-?\d*)\((%r\w+)\)\n\tja\t(\S+)\n\tmovzbl\t\2\(\3\), %(\w+)\n'
                  r'\tjmp\t\*(\S+)\(,%(\w+),8\)\n', re.M)


def run(*argv):
    argv = [a.as_posix() if isinstance(a, Path) else str(a) for a in argv]  # Cygwin gcc: '"x.h"' needs / paths
    print('+', ' '.join(argv), flush=True)
    subprocess.run(argv, check=True)


def rewrite(src, dst):
    """Rewrite the one switch-dispatch head in src into GCC 5.1.1's order; fail unless exactly one."""
    text = src.read_text()
    heads = HEAD.findall(text)
    if len(heads) != 1:
        sys.exit('%s: expected one dispatch head, found %d' % (src, len(heads)))

    def repl(m):
        n, disp, base, lbl, reg, tbl, reg64 = m.groups()
        assert reg64 == 'r' + reg[1:] or reg64 + 'd' == reg, (reg, reg64)
        return ('\tmovzbl\t%s(%s), %%%s\n\tcmpb\t$%s, %%%s\n\tja\t%s\n\tjmp\t*%s(,%%%s,8)\n\tnop\n'
                % (disp, base, reg, n, BYTE[reg], lbl, tbl, reg64))
    dst.write_text(HEAD.sub(repl, text))
    print('rewrote head in', dst.name, heads[0])


def probe():
    objs = []
    for form in ('k', 'g'):
        s = TMP / ('dispatch-%s.s' % form)
        run(KNC, *FLAGS, '-DRUN=run_' + form, '-S', HERE / 'dispatch.c', '-o', s)
        if form == 'g':
            rewrite(s, s)
        o = TMP / ('dispatch-%s.o' % form)
        run(KNC, '-c', s, '-o', o)
        objs.append(o)
    exe = OUT / 's71-probe'
    run(KNC, *FLAGS, '-std=gnu11', '-Wall', '-Werror', '-I', HERE, HERE / 'bench.c', *objs, '-o', exe, *LINK)


def clox():
    objs = []
    for c in sorted(CLOX.glob('*.c')):
        o = TMP / ('clox-%s.o' % c.stem)
        if c.stem == 'vm':
            s = TMP / 'vm.s'
            run(KNC, *CLOX_FLAGS, '-S', c, '-o', s)
            run(KNC, '-c', s, '-o', o)
            rewrite(s, TMP / 'vm-g.s')
            run(KNC, '-c', TMP / 'vm-g.s', '-o', TMP / 'clox-vm-g.o')
        else:
            run(KNC, *CLOX_FLAGS, '-c', c, '-o', o)
        objs.append(o)
    for tag, vm in (('kk', TMP / 'clox-vm.o'), ('kg', TMP / 'clox-vm-g.o')):
        run(KNC, *CLOX_FLAGS, *[vm if o.name == 'clox-vm.o' else o for o in objs], *LINK, '-lm', '-lpthread',
            '-o', TMP / ('clox.' + tag))
    syms = []
    for tag in ('kk', 'kg'):
        out = subprocess.run([str(OBJDUMP), '-t', str(TMP / ('clox.' + tag))], check=True, capture_output=True,
                             text=True).stdout
        syms.append(sorted(l for l in out.splitlines() if ' F .text' in l or ' O .' in l))
    print('function and object symbols at identical addresses and sizes:', syms[0] == syms[1], len(syms[0]))
    if syms[0] != syms[1] or not syms[0]:
        sys.exit('layout differs between clox.kk and clox.kg')
    for tag in ('kk', 'kg'):  # S15-63's card binaries are stripped
        run(STRIP, '-o', OUT / ('clox.' + tag), TMP / ('clox.' + tag))
    same = (OUT / 'clox.kk').read_bytes() == (S63 / 'card/files/clox.k').read_bytes()
    print('clox.kk identical to S15-63 clox.k:', same)
    if not same:
        sys.exit('rebuilt clox differs from S15-63 clox.k')

PLAN_ORDER = [('d', 'gcc5-O2'), ('kk', 'knc-O2'), ('kg', 'knc-O2-g5head')]


def plan():
    for f in ('driver.sh', 's15tool'):
        shutil.copyfile(S63 / 'card' / f, OUT / f)
    for f in ('clox.d', 'equality.lox', 'fib.lox'):
        shutil.copyfile(S63 / 'card/files' / f, OUT / f)
    lines = []
    for r in range(3):
        lines.append('run|probe|r%d|s71-probe|-|-|-|1|0|600|1000000 7' % r)
        for bench, tmo in (('equality', 900), ('fib', 600)):
            order = PLAN_ORDER if r % 2 == 0 else PLAN_ORDER[::-1]
            for tag, cfg in order:
                lines.append('run|clox-%s|%s|clox.%s|-|-|^[0-9]+\\.[0-9]+$|1|0|%d|../%s.lox' % (bench, cfg, tag, tmo,
                                                                                           bench))
            lines.append('drop|clox-%s' % bench)
    (OUT / 's71.plan').write_bytes(('\n'.join(lines) + '\n').encode())
    names = ['driver.sh', 's15tool', 's71.plan', 's71-probe', 'clox.d', 'clox.kk', 'clox.kg', 'equality.lox',
             'fib.lox']
    rel = lambda p: p.relative_to(SHARED.parent.parent).as_posix()
    (OUT / 's71.list').write_bytes(('\n'.join(rel(OUT / n) for n in names[1:]) + '\n').encode())
    for n in ('s71-probe', 'clox.kk', 'clox.kg'):
        run(sys.executable, ROOT / 'tools/knc_lint', OUT / n)


def collect(paths):
    import statistics
    tpd, secs, outs = {}, {}, {}
    for path in paths:
        lines = Path(path).read_text(errors='replace').splitlines()
        key = cfg = None
        for i, line in enumerate(lines):
            if line.startswith('S71P '):
                f = dict(x.split('=', 1) for x in line.split()[1:])
                tpd.setdefault((f['prog'], f['form']), []).append(float(f['tpd']))
            elif line.startswith('S15B '):
                f = dict(x.split('=', 1) for x in line.split()[1:])
                key, cfg = f['key'], f['cfg']
            elif line.startswith('S15T ') and key and key.startswith('clox-'):
                f = dict(x.split('=', 1) for x in line.split()[1:])
                if f.get('exit') == '0' and f.get('timeout') != '1':
                    secs.setdefault((key, cfg), []).append(int(f['ns']) / 1e9)
                else:
                    print('FAILED run', key, cfg, line)
            elif line == 'S15O-BEGIN' and key and key.startswith('clox-'):
                body = lines[i + 1:lines.index('S15O-END', i)]
                outs.setdefault(key, set()).add(tuple(l for l in body if l and not re.match(r'^[0-9.e+-]+$', l)))
    for prog in sorted({p for p, _ in tpd}):
        k, g = tpd.get((prog, 'k'), []), tpd.get((prog, 'g'), [])
        if k and g:
            mk, mg = statistics.median(k), statistics.median(g)
            print('probe %-3s ticks/dispatch k %.3f [%.3f-%.3f] g %.3f [%.3f-%.3f] k-g %.3f n=%d'
                  % (prog, mk, min(k), max(k), mg, min(g), max(g), mk - mg, len(k)))
    for key in sorted({k for k, _ in secs}):
        med = {c: statistics.median(v) for (k, c), v in secs.items() if k == key}
        for c in sorted(med):
            v = secs[(key, c)]
            print('%-15s %-14s median %.2f s [%.2f-%.2f] n=%d  gcc5/this %.3f' % (
                key, c, med[c], min(v), max(v), len(v), med.get('gcc5-O2', float('nan')) / med[c]))
        print('%-15s stdout (numbers dropped) agree across binaries and rounds: %s'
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
