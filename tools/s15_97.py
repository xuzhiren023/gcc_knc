#!/usr/bin/env python3
"""S15-97: build and stage the dgetf2 transfer test (stock netlib DGETF2 against the hand-written tile arm),
and run its host oracle. No card job is started here.

  host                build the self-check for the host (algorithm check: one double arithmetic on the host)
  selfcheck [--plant] run it (exit 1 on any byte difference)
  cmp A B             the card driver's dump comparison (tools/s15_97/run.sh cmp)
  stage               build every arm and the self-check into .work/_shared/S15-97/card, both contraction settings

Inputs outside git: the netlib files in .work/_shared/S15-92/lapack (read and compiled, never run), lsame.f and
xerbla.f from the generalization unit, and the prototype in .work/_shared/S15-97/src (driver.c, tile.c,
selfcheck.c). The stock routine is linked into the tile arm as s97_stock_ (objcopy rename, code unchanged)."""
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SHARED = ROOT.parent / '_shared' if ROOT.parent.name == '.work' else ROOT / '.work/_shared'
OUT, SRC = SHARED / 'S15-97', SHARED / 'S15-97/src'
LAPACK, BLAS = SHARED / 'S15-92/lapack', SHARED / 'genset/src/lapack-3.12.0/BLAS/SRC'
FORTRAN = [LAPACK / (f + '.f') for f in ('dgetf2', 'dger', 'dscal', 'idamax', 'dswap', 'dlamch')] + \
          [BLAS / 'lsame.f', BLAS / 'xerbla.f']
CYG, CROSS = SHARED / 'toolchain/cygwin/bin', SHARED / 'toolchain/cross/bin'
KNC = SHARED / 'gcc-knc-16.2.0-5/bin'  # the compiler of S15-92's arms
TAGS = {'off': ['-ffp-contract=off'], 'def': []}


def sh(cmd, **kw):
    env = dict(os.environ, PATH=str(CYG) + os.pathsep + os.environ['PATH'])
    return subprocess.run([str(c).replace('\\', '/') for c in cmd], env=env, **kw)


def build(cmd):
    done = sh(cmd, capture_output=True, text=True, errors='replace')
    if done.returncode:
        raise SystemExit('failed: %s\n%s' % (' '.join(map(str, cmd)), done.stderr[-1500:]))


def programs(out, cc, fc, objcopy, flags, suffix, link):
    """Fortran objects, the renamed stock copy, then the stock arm, the tile arm and the self-check."""
    obj = OUT / 'obj' / (out.name + suffix.replace('.', '-'))
    obj.mkdir(parents=True, exist_ok=True)
    objs = []
    for f in FORTRAN:
        objs.append(obj / (f.stem + '.o'))
        build([fc, *flags, '-c', f, '-o', objs[-1]])
    blas = [o for o in objs if o.stem != 'dgetf2']
    build([objcopy, '--redefine-sym', 'dgetf2_=s97_stock_', obj / 'dgetf2.o', obj / 'stock.o'])
    c = [cc, *flags, '-I', SRC]
    build([*c, '-DS97_ARM_NAME=stock', SRC / 'driver.c', obj / 'dgetf2.o', *blas, '-o', out / ('dgetf2-stock' + suffix), *link])
    build([*c, '-DS97_ARM_NAME=tile', SRC / 'driver.c', SRC / 'tile.c', obj / 'stock.o', *blas, '-o',
           out / ('dgetf2-tile' + suffix), *link])
    build([*c, '-DS97_NAME=dgetf2t_', SRC / 'selfcheck.c', SRC / 'tile.c', obj / 'stock.o', *objs, '-o',
           out / ('selfcheck' + suffix), *link])
    return [out / (p + suffix) for p in ('dgetf2-stock', 'dgetf2-tile', 'selfcheck')]


def stage():
    out = OUT / 'card'
    gfortran = KNC / 'k1om-mpss-linux-gfortran.exe'
    built = []
    for tag, contract in TAGS.items():
        built += programs(out, KNC / 'k1om-mpss-linux-gcc.exe', gfortran, CROSS / 'k1om-mpss-linux-objcopy.exe',
                          ['-O3', '-march=knc', *contract], '-%s.mic' % tag, ['-static-libgcc', '-Wl,-Bstatic', '-lgfortran', '-Wl,-Bdynamic', '-lm'])
        build([KNC / 'k1om-mpss-linux-gcc.exe', '-O3', '-march=knc', *contract, '-S', SRC / 'tile.c', '-o',
               out / ('tile-%s.s' % tag)])
        (out / ('dgetf2-%s.list' % tag)).write_text(''.join('.work/_shared/S15-97/card/dgetf2-%s-%s.mic\n' % (a, tag)
                                                            for a in ('stock', 'tile')), newline='\n')
    for exe in built:
        build([sys.executable, ROOT / 'tools/knc_lint', exe])
    (out / 'run.sh').write_bytes((ROOT / 'tools/s15_97/run.sh').read_bytes().replace(b'\r', b''))
    print('staged %d programs in %s' % (len(built), out))


def main(argv):
    exe = OUT / 'host/selfcheck.exe'
    if argv[:1] == ['host']:
        programs(OUT / 'host', CYG / 'gcc.exe', CYG / 'gfortran.exe', CYG / 'objcopy.exe', ['-O2'], '.exe',
                 ['-lgfortran', '-lm'])
    elif argv[:1] == ['selfcheck']:
        return sh([exe, *argv[1:]], text=True).returncode
    elif argv[:1] == ['cmp'] and len(argv) == 3:
        return sh([CYG / 'sh.exe', ROOT / 'tools/s15_97/run.sh', *argv]).returncode
    elif argv[:1] == ['stage']:
        stage()
    else:
        raise SystemExit(__doc__)
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
