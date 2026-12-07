#!/usr/bin/env python3
"""S15-112: build and stage the edit-distance experiment (natural C rolling row and LLVM's
ComputeMappedEditDistance, both unchanged, against the doubling-band and bit-vector references), and run its
host oracle. No card job is started here.

  host                build the self-check for the host
  selfcheck [--plant] run it (exit 1 on any score difference)
  cmp A B             the card driver's dump comparison (tools/s15_112/run.sh cmp)
  stage               build the four arms and the self-check into .work/_shared/S15-112/card, and the GIMPLE
                      witness dumps of both sources into .work/_shared/S15-112/witness

Inputs outside git, in .work/_shared/S15-112: src/ (prototype: driver.c, selfcheck.c, natural.c, llvm_arm.cc,
band.c, myers.c) and shim/llvm/ADT (LLVM 20.1.0 edit_distance.h as downloaded, and a minimal ArrayRef and
SmallVector written for this experiment)."""
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SHARED = ROOT.parent / '_shared' if ROOT.parent.name == '.work' else ROOT / '.work/_shared'
OUT, SRC, SHIM = SHARED / 'S15-112', SHARED / 'S15-112/src', SHARED / 'S15-112/shim'
CYG = SHARED / 'toolchain/cygwin/bin'
KNC = SHARED / 'gcc-knc-16.2.0-5/bin'
ARMS = {'c': ['natural'], 'llvm': ['llvm_arm'], 'band': ['band'], 'myers': ['myers']}
UNITS = ['natural', 'llvm_arm', 'band', 'myers']


def sh(cmd, **kw):
    env = dict(os.environ, PATH=str(CYG) + os.pathsep + os.environ['PATH'])
    return subprocess.run([str(c).replace(os.sep, '/') for c in cmd], env=env, **kw)


def build(cmd):
    done = sh(cmd, capture_output=True, text=True, errors='replace')
    if done.returncode:
        raise SystemExit('failed: %s\n%s' % (' '.join(map(str, cmd)), done.stderr[-1500:]))


def programs(out, cc, cxx, flags, suffix):
    """Each unit compiled once; one driver per arm and the self-check over all four arms."""
    obj = out / 'obj'
    obj.mkdir(parents=True, exist_ok=True)
    for unit in UNITS:
        src = SRC / (unit + ('.cc' if unit == 'llvm_arm' else '.c'))
        tool = [cxx, '-fno-exceptions', '-fno-rtti', '-I', SHIM] if src.suffix == '.cc' else [cc]
        build([*tool, *flags, '-I', SRC, '-c', src, '-o', obj / (unit + '.o')])
    made = []
    for arm, units in ARMS.items():
        made.append(out / ('ed-%s%s' % (arm, suffix)))
        build([cc, *flags, '-I', SRC, '-DED=ed_' + arm, SRC / 'driver.c', *[obj / (u + '.o') for u in units],
               '-o', made[-1]])
    made.append(out / ('selfcheck' + suffix))
    build([cc, *flags, '-I', SRC, SRC / 'selfcheck.c', *[obj / (u + '.o') for u in UNITS], '-o', made[-1]])
    return made


def stage():
    out, gcc = OUT / 'card', KNC / 'k1om-mpss-linux-gcc.exe'
    built = programs(out, gcc, KNC / 'k1om-mpss-linux-g++.exe', ['-O3', '-march=knc'], '.mic')
    for exe in built:
        build([sys.executable, ROOT / 'tools/knc_lint', exe])
    (out / 'ed.list').write_text(''.join('.work/_shared/S15-112/card/ed-%s.mic\n' % a for a in ARMS), newline='\n')
    (out / 'run.sh').write_bytes((ROOT / 'tools/s15_112/run.sh').read_bytes().replace(b'\r', b''))
    wit = OUT / 'witness'
    wit.mkdir(exist_ok=True)
    for unit, tool in (('natural.c', gcc), ('llvm_arm.cc', KNC / 'k1om-mpss-linux-g++.exe')):
        build([tool, '-O3', '-march=knc', '-fno-exceptions', '-I', SRC, '-I', SHIM, '-S', SRC / unit,
               '-fdump-tree-lim2', '-fdump-tree-optimized', '-dumpdir', str(wit).replace(os.sep, '/') + '/',
               '-o', wit / (unit + '.s')])
    print('staged %d programs in %s' % (len(built), out))


def main(argv):
    exe = OUT / 'host/selfcheck.exe'
    if argv[:1] == ['host']:
        programs(OUT / 'host', CYG / 'gcc.exe', CYG / 'g++.exe', ['-O2'], '.exe')
    elif argv[:1] == ['selfcheck']:
        return sh([exe, *argv[1:]], text=True).returncode
    elif argv[:1] == ['cmp'] and len(argv) == 3:
        return sh([CYG / 'sh.exe', ROOT / 'tools/s15_112/run.sh', *argv]).returncode
    elif argv[:1] == ['stage']:
        stage()
    else:
        raise SystemExit(__doc__)
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
