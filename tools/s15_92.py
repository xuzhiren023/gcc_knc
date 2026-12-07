#!/usr/bin/env python3
"""S15-92: build and stage the loop-nest experiment (stock, Graphite and hand-transformed arms of PB-ludcmp,
PB-cholesky), and run its host oracle. No card job is started here.

  host                build the kernel self-check for the host with x87 arithmetic
  selfcheck [--plant] run it (exit 1 on any byte difference)
  cmp A B             the card driver's dump comparison (tools/s15_92/run.sh cmp)
  stage [--host]      write the patched sources and build every arm into .work/_shared/S15-92/card (or host/)

Hand-written inputs live outside git in .work/_shared/S15-92/src: nests.h (the transformed nests and their
guards), s92_main.h (timing marks and dumps for main), selfcheck.c. PolyBench sources are patched as text: main() gets marks and dumps in every arm; only the transformed arms get their nests replaced.
Held-out units are never built."""
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SHARED = ROOT.parent / '_shared' if ROOT.parent.name == '.work' else ROOT / '.work/_shared'
OUT, SRC = SHARED / 'S15-92', SHARED / 'S15-92/src'
CYG = SHARED / 'toolchain/cygwin/bin'
KNC = SHARED / 'gcc-knc-16.2.0-5/bin/k1om-mpss-linux-gcc.exe'  # the isl build, so every arm has one compiler
PB = SHARED / 'S15-10/src/polybench-c-4.2.1-beta'
ARMS = {'stock': [], 'graphite': ['-floop-nest-optimize'], 'x': ['-DS92_ARM=1'], 'xt': ['-DS92_ARM=2'],
        'naive': ['-DS92_ARM=3']}
TAGS = {'off': ['-ffp-contract=off'], 'def': []}
INIT = re.compile(r'for \(t = 0; t < n; \+\+t\)\s*for \(r = 0; r < n; \+\+r\)\s*for \(s = 0; s < n; \+\+s\)\s*'
                  r'\(POLYBENCH_ARRAY\(B\)\)\[r\]\[s\] \+= A\[r\]\[t\] \* A\[s\]\[t\];')
LU = re.compile(r'for \(i = 0; i < _PB_N; i\+\+\) \{\s*for \(j = 0; j <i; j\+\+\).*?'
                r'(?=for \(i = 0; i < _PB_N; i\+\+\) \{\s*w = b\[i\];)', re.S)
HEAD = '#include "s92_main.h"\n'
POLY = {'ludcmp': ('linear-algebra/solvers/ludcmp/ludcmp.c', ['A'], ['A', 'b', 'y', 'x']),
        'cholesky': ('linear-algebra/solvers/cholesky/cholesky.c', ['A'], ['A'])}


def sh(cmd, **kw):
    env = dict(os.environ, PATH=str(CYG) + os.pathsep + os.environ['PATH'])
    return subprocess.run([str(c).replace('\\', '/') for c in cmd], env=env, **kw)


def build(cmd):
    done = sh(cmd, capture_output=True, text=True, errors='replace')
    if done.returncode:
        raise SystemExit('failed: %s\n%s' % (' '.join(map(str, cmd)), done.stderr[-1500:]))


def once(pattern, new, text):
    text, count = (pattern.subn(lambda m: new, text) if hasattr(pattern, 'subn')
                   else (text.replace(pattern, new), text.count(pattern)))
    if count != 1:
        raise SystemExit('expected one match of %r, found %d' % (pattern, count))
    return text


def marks(text, name, start, stop, before, after):
    """Timing marks and dumps around the timed call of main(); `before`/`after` are dump statements."""
    text = once(start, 's92_mark(1); %s s92_mark(2); %s' % (before, start), text)
    return once(stop, '%s s92_mark(3); %s s92_report("%s");' % (stop, after, name), text)


def sources(gen):
    gen.mkdir(parents=True, exist_ok=True)
    for name, (path, first, last) in POLY.items():
        dump = lambda arrays: ' '.join('s92_dump(*%s, sizeof *%s);' % (a, a) for a in arrays)
        text = HEAD + once('int n = N;', 'int n = N; s92_mark(0);', (PB / path).read_text())
        text = marks(text, name, 'polybench_start_instruments;', 'polybench_stop_instruments;', dump(first), dump(last))
        (gen / (name + '-stock.c')).write_text(text, newline='\n')
        text = once(INIT, 's92_init(S92_ARM, n, N, &A[0][0], &(POLYBENCH_ARRAY(B))[0][0]);', text)
        if name == 'ludcmp':
            text = once(LU, 's92_lu(S92_ARM, n, N, &A[0][0]);\n  ', text)
        (gen / (name + '-arm.c')).write_text('#include "nests.h"\n' + text, newline='\n')


def stage(host):
    out = OUT / ('host' if host else 'card')
    out.mkdir(parents=True, exist_ok=True)
    sources(OUT / 'gen')
    cc = [CYG / 'gcc.exe', '-O2', '-mfpmath=387', '-DN=120'] if host else [KNC, '-O3', '-march=knc', '-DN=512']
    common = ['-I', SRC]
    for tag, contract in TAGS.items():
        build([*cc[:-1], *contract, *common, SRC / 'selfcheck.c', '-o', out / ('selfcheck-%s.mic' % tag)])
        for arm, flags in ARMS.items():
            if host and arm == 'graphite':
                continue
            kind = 'stock' if arm in ('stock', 'graphite') else 'arm'
            base = [*cc, *contract, *flags, '-DS92_ARM_NAME=' + arm, *common]
            for name in POLY:
                build([*base, '-I', PB / 'utilities', '-I', (PB / POLY[name][0]).parent, '-DDATA_TYPE_IS_DOUBLE', OUT / 'gen' / ('%s-%s.c' % (name, kind)),
                       PB / 'utilities/polybench.c', '-o', out / ('%s-%s-%s.mic' % (name, arm, tag)), '-lm'])
    (out / 'run.sh').write_bytes((ROOT / 'tools/s15_92/run.sh').read_bytes().replace(b'\r', b''))
    built = sorted(out.glob('*.mic'))
    if not host:
        for exe in built:
            build([sys.executable, ROOT / 'tools/knc_lint', exe])
        for tag in TAGS:
            for name in POLY:
                rows = ['.work/_shared/S15-92/card/' + e.name for e in built if e.name.startswith(name + '-')
                        and e.name.endswith('-%s.mic' % tag)]
                (out / ('%s-%s.list' % (name, tag))).write_text('\n'.join(rows) + '\n', newline='\n')
    print('staged %d programs in %s' % (len(built), out))


def main(argv):
    exe = OUT / 'selfcheck-host.exe'
    if argv[:1] == ['host']:
        build([CYG / 'gcc.exe', '-O2', '-mfpmath=387', '-I', SRC, SRC / 'selfcheck.c', '-o', exe])
    elif argv[:1] == ['selfcheck']:
        return sh([exe, *argv[1:]]).returncode
    elif argv[:1] == ['cmp'] and len(argv) == 3:
        return sh([CYG / 'sh.exe', ROOT / 'tools/s15_92/run.sh', *argv]).returncode
    elif argv[:1] == ['stage']:
        stage('--host' in argv)
    else:
        raise SystemExit(__doc__)
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
