"""Build and lint the S15-40 noise probe; smoke-run the same source on the host. No card job."""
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
        return subprocess.call([str(TC / 'cygwin/bin/python3.12.exe'), script], env=env)
    out = SHARED / 'S15-40'
    out.mkdir(exist_ok=True)
    env['TMPDIR'] = str(SHARED / 'tmp')
    flags = ['-O2', '-std=gnu11', '-Wall', '-Wextra', '-pthread', str(HERE / 'noise.c'), '-lrt']
    host = Path(env['TMPDIR']) / 's15-40-noise-host.exe'
    subprocess.run(['gcc', *flags, '-o', str(host)], env=env, check=True, timeout=300)
    smoke = subprocess.run([str(host), '--seconds', '1'], env=env, capture_output=True, text=True, timeout=60)
    host.unlink()
    summary = [line for line in smoke.stdout.splitlines() if line.startswith('SUMMARY ')]
    if smoke.returncode or len(summary) != 1 or 'CPU ' not in smoke.stdout:
        print(smoke.stdout[-2000:], smoke.stderr[-2000:])
        return 1
    print('host smoke: ' + summary[0])
    binary = out / 's15-40-noise.mic'
    command = ['k1om-mpss-linux-gcc', '--sysroot=' + str(TC / 'sysroot'), *flags, '-o', str(binary)]
    print(' '.join(command), flush=True)
    subprocess.run(command, env=env, check=True, timeout=300)
    lint = runpy.run_path(str(ROOT / 'tools/knc_lint'))['lint']
    violations = list(lint(binary, TC, env))
    if violations:
        for item in violations[:10]:
            print(item)
        return 1
    shutil.copyfile(HERE / 'card.sh', out / 's15-40-card.sh')
    print('PASS native build/lint: ' + str(binary) + '; native execution pending lead')
    return 0


if __name__ == '__main__':
    sys.exit(main())
