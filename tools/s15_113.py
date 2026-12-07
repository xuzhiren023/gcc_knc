#!/usr/bin/env python3
"""S15-113: build and stage the bit-plane experiment and run its host oracle. No card job is started here.

  host             build the six arms and bptest for the host (the imci arm is then generic vector code)
  check [--plant]  the qualification of tools/s15_113/run.sh on the host (exit 1 on any byte difference)
  cmp A B          the card driver's comparison (run.sh cmp)
  stage            build everything with GCC-KNC into .work/_shared/S15-113/card, with assembly for the model

Prototype outside git, in .work/_shared/S15-113/src: the two byte-per-cell programs (life.c, morph.c), the
packed replacements of one function each (bp_life.c simulate, bp_morph.c pipeline; bp.h), and bptest.c.
dense = the source as it is. words / imci = the same source text with that one definition renamed (so its
main, input and output code are the source's own) linked with the packed function."""
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SHARED = ROOT.parent / '_shared' if ROOT.parent.name == '.work' else ROOT / '.work/_shared'
OUT, SRC = SHARED / 'S15-113', SHARED / 'S15-113/src'
CYG = SHARED / 'toolchain/cygwin/bin'
KNC = SHARED / 'gcc-knc-16.2.0-5/bin/k1om-mpss-linux-gcc.exe'
# the function each packed arm replaces, and its prototype
ROOTS = {'life': ('void simulate(', 'void simulate(unsigned char *, int, int, int, FILE *);'),
         'morph': ('void pipeline(', 'void pipeline(image *, int, FILE *);')}
DRIVER = ROOT / 'tools/s15_113/run.sh'


def sh(cmd, **kw):
    env = dict(kw.pop('env', os.environ), PATH=str(CYG) + os.pathsep + os.environ['PATH'])
    return subprocess.run([str(c).replace('\\', '/') for c in cmd], env=env, **kw)


def build(cmd):
    done = sh(cmd, capture_output=True, text=True, errors='replace')
    if done.returncode:
        raise SystemExit('failed: %s\n%s' % (' '.join(map(str, cmd)), done.stderr[-1500:]))


def programs(out, cc, suffix, imci=(), asm=False):
    out.mkdir(parents=True, exist_ok=True)
    built = [out / ('bptest' + suffix)]
    build([*cc, SRC / 'bptest.c', '-o', built[0]])
    for src, (root, proto) in ROOTS.items():
        text = (SRC / (src + '.c')).read_text()
        if text.count(root) != 1:
            raise SystemExit('%s.c: expected one definition %r' % (src, root))
        renamed = out / (src + '-renamed.c')
        renamed.write_text(text.replace(root, proto + chr(10) + root.replace('(', '_dense(')), newline='\n')
        for arm, extra in (('dense', [SRC / (src + '.c')]), ('words', [renamed, SRC / ('bp_%s.c' % src)]),
                           ('imci', ['-DBP_IMCI', *imci, renamed, SRC / ('bp_%s.c' % src)])):
            built.append(out / ('%s-%s%s' % (src, arm, suffix)))
            build([*cc, '-I', SRC, *extra, '-o', built[-1]])
            if asm:
                for f in extra[-1:]:
                    build([*cc, '-I', SRC, *extra[:-2], '-S', f, '-o', out / ('%s-%s.s' % (src, arm))])
    (out / 'run.sh').write_bytes(DRIVER.read_bytes().replace(b'\r', b''))
    return built


def main(argv):
    if argv[:1] == ['host']:
        programs(OUT / 'host', [CYG / 'gcc.exe', '-O2', '-Wall'], '.exe')
    elif argv[:1] == ['check']:
        env = dict(os.environ, **({'S113_PLANT': '1'} if '--plant' in argv else {}))
        return sh([CYG / 'sh.exe', 'run.sh', 'check', '.exe'], cwd=OUT / 'host', env=env).returncode
    elif argv[:1] == ['cmp'] and len(argv) == 3:
        return sh([CYG / 'sh.exe', DRIVER, *argv]).returncode
    elif argv[:1] == ['stage']:
        built = programs(OUT / 'card', [KNC, '-O3', '-march=knc'], '.mic', imci=['-DBP_ASM'], asm=True)
        for exe in built:
            build([sys.executable, ROOT / 'tools/knc_lint', exe])
        (OUT / 'card/files.list').write_text(
            ''.join('.work/_shared/S15-113/card/%s\n' % p.name for p in built), newline='\n')
        print('staged %d programs in %s' % (len(built), OUT / 'card'))
    else:
        raise SystemExit(__doc__)
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
