"""Host checks for S15-78 and S15-80: knc-autotune (tools/knc_autotune.py, BACKLOG E7-18). No card execution.

No assertion depends on host wall-clock time:
- the decision rule: spread (half the range of the pair ratios), the 1% minimum gain, an outlier, a tie;
- the search with an injected runner that returns scripted pair ratios: every trial's verdict, the
  chosen settings and the tuning-note option, for an OpenMP and a serial program;
- one smoke run of the whole tool on the host (`--runner local`), checked only for completion and
  output exactness, not for times.
"""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'tools'))
import knc_autotune                                     # noqa: E402

SHARED = ROOT.parent / '_shared' if ROOT.parent.name == '.work' else ROOT / '.work/_shared'
CYGWIN = SHARED / 'toolchain/cygwin/bin'
ENV = dict(os.environ, PATH=os.pathsep.join([str(CYGWIN), os.environ['PATH']]))


class Verdict(unittest.TestCase):
    def test_rule(self):
        v = knc_autotune.verdict
        self.assertEqual(v([0.90, 0.92, 0.91]), 'faster')
        self.assertEqual(v([1.10, 1.08, 1.09]), 'slower')
        self.assertEqual(v([0.97, 1.02, 0.99]), 'same')            # gain 1%, spread 2.5%
        self.assertEqual(v([0.90, 0.90, 0.90, 0.90, 1.40]), 'same')  # one outlier: spread 0.25
        self.assertEqual(v([1.0, 1.0, 1.0]), 'same')                # tie
        self.assertEqual(v([0.995] * 3, 0.01), 'same')              # under the minimum gain
        self.assertEqual(v([0.99] * 3, 0.01), 'same')               # exactly 1% is not more than 1%
        self.assertEqual(v([0.985] * 3, 0.01), 'faster')
        self.assertEqual(v([1.015] * 3, 0.01), 'slower')


# Fake build for the injected-runner search: the "binary" is its flag list (and the OpenMP marker).
FAKE_BUILD = r'''
import os, sys
args = sys.argv[1:]
out = args[args.index('-o') + 1]
flags = [a for a in args if a.startswith('-') and a != '-o']
marker = 'libgomp.so.1' if os.environ.get('FAKE_OMP') else ''
open(out, 'w').write(' '.join(flags) + '\n' + marker)
'''
# Time of each build at 4 threads per core (huge-alloc changes nothing: a tie, so it is kept).
COST = {'-mphinix': 100, '-O2 -march=knc': 120, '-O2 -march=knc -flto': 50,
        '-O2 -march=knc --param=knc-threads-per-core=2': 100, '-O2 -march=knc --param=knc-threads-per-core=2 -flto': 99,
        '-mphinix -flto': 90, '-mphinix --param=knc-threads-per-core=2': 95,
        '-mphinix --param=knc-threads-per-core=2 -flto': 93.1,
        '-O2 -march=knc --param=knc-threads-per-core=1': 100, '-O2 -march=knc --param=knc-threads-per-core=1 -flto': 100,
        '-mphinix --param=knc-threads-per-core=1': 100, '-mphinix --param=knc-threads-per-core=1 -flto': 100}
DENSITY = {'4': 1.0, '1': 0.6, '2': 0.7, '3': 0.695}


class ScriptedRunner:
    """Answers each pair job as the driver would, from COST and DENSITY: no timing."""
    def __init__(self):
        self.calls = []

    def arm(self, job, name, env):
        flags = (job / name).read_text().split('\n')[0].replace(' -mknc-huge-alloc', '')
        tpc = next((e.split('=')[1] for e in env if e.startswith('GOMP_KNC_THREADS_PER_CORE=')), '4')
        result = 8 if tpc == '1' or flags == '-O2 -march=knc -flto' else 7
        return flags, COST[flags] * DENSITY[tpc], result

    def __call__(self, args, job):
        self.calls.append(args)
        env = {'-a': [], '-b': []}
        for flag, value in zip(args, args[1:]):
            if flag in env:
                env[flag].append(value)
        a, b = self.arm(job, 'A', env['-a']), self.arm(job, 'B', env['-b'])
        reps = int(args[args.index('./A') - 1])
        ratios = [round(b[1] / a[1], 6)] * reps
        if b[0] == '-mphinix -flto':
            ratios[-1] += 0.5                                  # one outlier pair
        lines = ['PAIR %d %.6f' % (i, r) for i, r in enumerate(ratios)]
        lines.append('SUMMARY pairs %d medianA %.6f medianB %.6f ratio %.6f spread 0 exact %s failed none'
                     % (reps, a[1], b[1], ratios[0], 'yes' if a[2] == b[2] else 'no'))
        return '\n'.join(lines) + '\n'


class Search(unittest.TestCase):
    def search(self, omp):
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            (folder / 'build.py').write_text(FAKE_BUILD)
            build = '%s %s {flags} -o {out}' % (Path(sys.executable).as_posix(), (folder / 'build.py').as_posix())
            runner = ScriptedRunner()
            old = os.environ.pop('FAKE_OMP', None)
            if omp:
                os.environ['FAKE_OMP'] = '1'
            try:
                self.assertEqual(knc_autotune.main(['--build', build, '--work', str(folder / 'tune'), '--lib-dir', ''],
                                                   execute=runner), 0)
            finally:
                os.environ.pop('FAKE_OMP', None)
                if old is not None:
                    os.environ['FAKE_OMP'] = old
            report = json.loads((folder / 'tune/knc-autotune.json').read_text())
        return report, runner

    def test_openmp(self):
        report, runner = self.search(omp=True)
        table = [(t['name'], t['verdict'], t['exact'], t['accepted']) for t in report['trials']]
        self.assertEqual(table, [
            ('tpc=1', 'faster', False, False),                     # faster, but the result changes
            ('tpc=2', 'faster', True, True),
            ('tpc=3', 'same', True, False),                        # 0.993 of tpc=2: under 1%
            ('huge-alloc', 'same', True, True),                    # a tie keeps 2 MiB pages
            ('-O2 -march=knc', 'slower', True, False),
            ('-O2 -march=knc -flto', 'faster', False, False),
            ('-O2 -march=knc --param=knc-threads-per-core=2', 'same', True, False),
            ('-O2 -march=knc --param=knc-threads-per-core=2 -flto', 'same', True, False),  # exactly 1%
            ('-mphinix -flto', 'same', True, False),               # 0.90 with one outlier pair
            ('-mphinix --param=knc-threads-per-core=2', 'faster', True, True),
            ('-mphinix --param=knc-threads-per-core=2 -flto', 'faster', True, True),
        ])
        best = report['best']
        self.assertEqual(best['flags'], ['-mphinix', '--param=knc-threads-per-core=2', '-flto'])
        self.assertEqual((best['threads_per_core'], best['huge_alloc'], best['option']),
                         (2, True, '-mknc-tune=tpc=2,huge-alloc'))
        self.assertAlmostEqual(best['ratio'], 0.7 * 0.95 * 0.98, places=5)
        last = runner.calls[-1]
        self.assertEqual(last[:6], ['-a', 'GOMP_KNC_THREADS_PER_CORE=2', '-b', 'GOMP_KNC_THREADS_PER_CORE=2',
                                    '-w', '1'])
        self.assertEqual(last[6:], ['5', './A', './B'])

    def test_serial(self):
        report, _ = self.search(omp=False)
        self.assertFalse(report['openmp'])
        self.assertEqual([t['name'] for t in report['trials']][:3],
                         ['huge-alloc', '-O2 -march=knc', '-O2 -march=knc -flto'])
        self.assertIn('-mphinix --param=knc-threads-per-core=1', [t['name'] for t in report['trials']])
        self.assertEqual(report['best']['option'], '-mknc-tune=huge-alloc')


# Smoke run: a real program, the real driver, host times (not asserted).
SMOKE_C = r'''
#include <stdio.h>
#include <stdlib.h>
static const char marker[] = "libgomp.so.1";
int main(void)
{
  const char *t = getenv("GOMP_KNC_THREADS_PER_CORE");
  printf("result %d %s\n", 7 + (t && atoi(t) == 1), marker);
  return 0;
}
'''
SMOKE_CC = r'''
import os, subprocess, sys
out = sys.argv[sys.argv.index('-o') + 1]
subprocess.run([os.environ['FAKE_GCC'], '-O1', os.environ['FAKE_SRC'], '-o', out], check=True)
if not os.path.exists(out) and os.path.exists(out + '.exe'):
    os.replace(out + '.exe', out)
'''


class Smoke(unittest.TestCase):
    def test_host_run(self):
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            (folder / 'smoke.c').write_text(SMOKE_C)
            (folder / 'cc.py').write_text(SMOKE_CC)
            env = dict(ENV, FAKE_GCC=str(CYGWIN / 'gcc'), FAKE_SRC=str(folder / 'smoke.c'))
            build = '%s %s {flags} -o {out}' % (Path(sys.executable).as_posix(), (folder / 'cc.py').as_posix())
            run = subprocess.run(
                [sys.executable, str(ROOT / 'tools/knc_autotune.py'), '--build', build, '--reps', '2',
                 '--runner', 'local', '--work', str(folder / 'tune'), '--driver-cc', (CYGWIN / 'gcc').as_posix(),
                 '--lib-dir', ''], env=env, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=600)
            self.assertEqual(run.returncode, 0, run.stdout[-3000:])
            report = json.loads((folder / 'tune/knc-autotune.json').read_text())
        trials = {t['name']: t for t in report['trials']}
        self.assertFalse(trials['tpc=1']['exact'])              # its output differs
        self.assertTrue(trials['tpc=2']['exact'])
        self.assertIn('BEST ', run.stdout)


if __name__ == '__main__':
    unittest.main()
