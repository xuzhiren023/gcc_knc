"""Build, lint and stage the S15-68 probe; host-smoke the same source. No card job, no GCC build.

    python tests/bench/s15-68/build.py [--host-only]

Native compiler: the installed GCC-KNC 16.2.0-5 (.work/_shared/gcc-knc-16.2.0-5), read-only.
Staged in .work/_shared/S15-68: bwprobe.mic, bwprobe.s, card.sh, analyze.py.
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
FLAGS = ['-O2', '-fno-tree-vectorize', '-fno-prefetch-loop-arrays', '-std=gnu11', '-Wall', '-Wextra', '-pthread']


def host_binary(env):
    """The same source on the host (no IMCI, no huge pages, fake page frames): used by the host test."""
    out = Path(env['TMPDIR']) / 's15-68-bwprobe-host.exe'
    subprocess.run(['gcc', *FLAGS, str(HERE / 'bwprobe.c'), '-lrt', '-o', str(out)], env=env, check=True, timeout=300)
    return out


def main():
    env = os.environ.copy()
    env['PATH'] = os.pathsep.join(str(TC / p) for p in ('cross/bin', 'cygwin/bin')) + os.pathsep + env.get('PATH', '')
    if os.name == 'nt':
        script = subprocess.check_output([str(TC / 'cygwin/bin/cygpath.exe'), '-u', str(Path(__file__))], text=True).strip()
        return subprocess.call([str(TC / 'cygwin/bin/python3.12.exe'), script] + sys.argv[1:], env=env)
    out = SHARED / 'S15-68'
    out.mkdir(exist_ok=True)
    env['TMPDIR'] = str(SHARED / 'tmp')
    host = host_binary(env)
    smoke = subprocess.run([str(host), '--mib', '8', '--pages', 'small', '--fake-pfn', '--cores', '4', '--seconds', '0.02',
                            '--repeats', '1', '--run', '62', '--phase', '0', '--case', 'block', 'comb', 'rwseg'],
                           env=dict(env, BWPROBE_FAKE_SIBLINGS='1'), capture_output=True, text=True, timeout=120)
    if smoke.returncode or '"kind":"end","valid":true' not in smoke.stdout:
        print(smoke.stdout[-2000:], smoke.stderr[-2000:])
        return 1
    print('host smoke: valid')
    if '--host-only' in sys.argv:
        return 0
    sysroot = TC / 'sysroot'
    compiler = [str(SHARED / 'gcc-knc-16.2.0-5/bin/k1om-mpss-linux-gcc.exe'), '--sysroot=' + str(sysroot),
                '-Wl,-rpath-link,' + str(sysroot / 'lib64'), '-Wl,-rpath-link,' + str(sysroot / 'usr/lib64'),
                '-march=knc', *FLAGS, str(HERE / 'bwprobe.c')]
    binary = out / 'bwprobe.mic'
    for command in (compiler + ['-lrt', '-o', str(binary)], compiler + ['-S', '-o', str(out / 'bwprobe.s')]):
        print(' '.join(command), flush=True)
        subprocess.run(command, env=env, check=True, timeout=300)
    lint = runpy.run_path(str(ROOT / 'tools/knc_lint'))['lint']
    violations = list(lint(binary, TC, env))
    if violations:
        for item in violations[:10]:
            print(item)
        return 1
    for name in ('card.sh', 'analyze.py'):
        shutil.copyfile(HERE / name, out / name)
    print('PASS native build/lint: ' + str(binary) + '; native execution pending lead')
    return 0


if __name__ == '__main__':
    sys.exit(main())
