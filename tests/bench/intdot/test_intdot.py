"""S15-67 host contract for the integer dot-product baseline (no card, no timing).

1. Every loop in loops.c has a scalar reference in ref.c and an entry in the harness table.
2. The harness built for the host accepts correct sums for every loop and rejects a
   planted wrong sum (--plant-wrong) for every loop, in the timed runs and in the untimed
   --check pass (odd lengths, offset pointers).
3. docs/research/intdot-baseline.md has a results row for each loop x build option.
"""
import os
from pathlib import Path
import re
import subprocess
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
PROJECT = ROOT.parent.parent if ROOT.parent.name == '.work' else ROOT
TC = PROJECT / '.work/_shared/toolchain'
OPTIONS = ('knc-O2', 'knc-O3', 'knc-mphinix', 'gcc511-O2')


def loops():
    names = re.findall(r'^int32_t\s+dot_(\w+)\s*\(|^float\s+dot_(\w+)\s*\(',
                       (HERE / 'loops.c').read_text(), re.M)
    return [a or b for a, b in names]


def main():
    if os.name == 'nt':
        env = os.environ.copy()
        env['PATH'] = os.pathsep.join(str(TC / p) for p in ('cross/bin', 'cygwin/bin')) + os.pathsep + env['PATH']
        script = subprocess.check_output([str(TC / 'cygwin/bin/cygpath.exe'), '-u', __file__],
                                         env=env, text=True).strip()
        return subprocess.call([str(TC / 'cygwin/bin/python3.12.exe'), script], env=env)
    names = loops()
    assert sorted(names) == ['blk32', 'q4s8', 's16s16', 's8s8', 'u8s8'], names
    ref = (HERE / 'ref.c').read_text()
    harness = (HERE / 'intdot.c').read_text()
    for name in names:
        assert re.search(r'\bref_' + name + r'\s*\(', ref), 'no scalar reference for ' + name
        assert '"' + name + '"' in harness, 'harness table lacks ' + name

    exe = Path(os.environ.get('TMPDIR', '/tmp')) / 's15-67-intdot-host.exe'
    subprocess.run(['gcc', '-O2', '-std=gnu11', '-Wall', '-Wextra', '-Werror', '-pthread',
                    str(HERE / 'intdot.c'), str(HERE / 'loops.c'), str(HERE / 'ref.c'),
                    '-o', str(exe)], check=True, timeout=300)
    try:
        for size in ('l1', 'stream'):
            args = [str(exe), '--size', size, '--seconds', '0', '--samples', '1']
            if size == 'stream':
                args += ['--elements', '1048576']  # host smoke: small stand-in for 256 Mi
            good = subprocess.run(args, capture_output=True, text=True, timeout=300)
            assert good.returncode == 0, good.stdout[-2000:] + good.stderr[-2000:]
            rows = [l for l in good.stdout.splitlines() if l.startswith('intdot ')]
            assert sorted(re.search(r'loop=(\w+)', l).group(1) for l in rows) == sorted(names), rows
            assert all(' check=ok' in l for l in rows), rows
            for name in names:
                bad = subprocess.run(args + ['--loop', name, '--plant-wrong'],
                                     capture_output=True, text=True, timeout=300)
                assert bad.returncode != 0, 'planted wrong sum accepted for ' + name
                assert 'check=WRONG' in bad.stdout, bad.stdout[-1000:]
        good = subprocess.run([str(exe), '--check'], capture_output=True, text=True, timeout=300)
        rows = [l for l in good.stdout.splitlines() if l.startswith('intdot-check ')]
        assert good.returncode == 0 and len(rows) == len(names) and all(' check=ok' in l for l in rows),             good.stdout[-2000:] + good.stderr[-2000:]
        for name in names:
            bad = subprocess.run([str(exe), '--check', '--loop', name, '--plant-wrong'],
                                 capture_output=True, text=True, timeout=300)
            assert bad.returncode != 0 and 'check=WRONG' in bad.stdout, 'check pass accepted a wrong sum: ' + name
        threaded = subprocess.run([str(exe), '--size', 'stream', '--elements', '1048576',
                                   '--threads', '2', '--seconds', '0', '--samples', '1'],
                                  capture_output=True, text=True, timeout=300)
        assert threaded.returncode == 0 and threaded.stdout.count('check=ok') == len(names), \
            threaded.stdout[-2000:] + threaded.stderr[-2000:]
    finally:
        exe.unlink(missing_ok=True)

    note = (ROOT / 'docs/research/intdot-baseline.md').read_text()
    for name in names:
        for option in OPTIONS:
            assert re.search(r'^\| *' + name + r' *\| *' + re.escape(option) + r' *\|', note, re.M), \
                'results table lacks ' + name + ' x ' + option
    print('PASS intdot host contract: %d loops, references, planted-wrong rejection, %d result rows'
          % (len(names), len(names) * len(OPTIONS)))
    return 0


if __name__ == '__main__':
    sys.exit(main())
