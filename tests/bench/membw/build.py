"""Build/lint the native artifact only; never launch a card job or build GCC.

    python tests/bench/membw/build.py [--installed] [--out TICKET]

Default: this lane's GCC-KNC build tree, staged in .work/_shared/S11-05.
--installed uses the installed GCC-KNC (.work/_shared/gcc-knc-16.2.0) read-only;
--out stages in .work/_shared/TICKET instead (S15-30 uses both).
"""
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
PROJECT = ROOT.parent.parent if ROOT.parent.name == '.work' else ROOT
SHARED = PROJECT / '.work/_shared'
TC = SHARED / 'toolchain'


def main():
    env = os.environ.copy()
    env['PATH'] = os.pathsep.join(str(TC / p) for p in ('cross/bin', 'cygwin/bin')) + os.pathsep + env.get('PATH', '')
    if os.name == 'nt':
        script = subprocess.check_output([str(TC / 'cygwin/bin/cygpath.exe'), '-u', str(Path(__file__))], text=True).strip()
        return subprocess.call([str(TC / 'cygwin/bin/python3.12.exe'), script] + sys.argv[1:], env=env)
    args = sys.argv[1:]
    out = SHARED / (args[args.index('--out') + 1] if '--out' in args else 'S11-05')
    out.mkdir(exist_ok=True)
    binary = out / 'membw.mic'
    env.setdefault('TMPDIR', str(SHARED / 'tmp'))
    if '--installed' in args:
        sysroot = TC / 'sysroot'
        compiler = [str(SHARED / 'gcc-knc-16.2.0/bin/k1om-mpss-linux-gcc.exe'),
                    '--sysroot=' + str(sysroot),
                    '-Wl,-rpath-link,' + str(sysroot / 'lib64'),
                    '-Wl,-rpath-link,' + str(sysroot / 'usr/lib64')]
    else:
        sys.path.insert(0, str(ROOT / 'tools'))
        import storage
        build = Path(storage.gcc_build_dir(PROJECT)) / 'gcc'
        compiler = [str(build / 'xgcc'), '-B' + str(build) + '/', '--sysroot=' + str(TC / 'sysroot')]
    command = compiler + ['-march=knc', '-O2',
               '-fno-tree-vectorize', '-fno-prefetch-loop-arrays',
               '-ffp-contract=off', '-std=gnu11', '-Wall', '-Wextra',
               '-pthread', str(HERE / 'membw.c'), '-lrt', '-o', str(binary)]
    print(' '.join(command), flush=True)
    subprocess.run(command, env=env, check=True, timeout=300)
    lint = runpy.run_path(str(ROOT / 'tools/knc_lint'))['lint']
    violations = list(lint(binary, TC, env))
    if violations:
        for item in violations[:10]:
            print(item)
        return 1
    for name in ('sweep.sh', 'p2_analyze.py', 'p1_analyze.py'):
        shutil.copyfile(HERE / name, out / name)
    print('PASS native build/lint: ' + str(binary) + '; native execution pending lead')
    return 0


if __name__ == '__main__':
    sys.exit(main())
