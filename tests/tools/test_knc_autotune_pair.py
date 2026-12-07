"""Host checks for S15-49: the knc-autotune pair driver (tools/knc_autotune_pair.c). No card execution.

The driver is built with the Cygwin gcc and given scripted launch times (-t), so no assertion depends on
host wall-clock time: ABBA order, warm-up launches discarded, per-arm environment, ignored lines, and an
output mismatch reported as "exact no". The search tool that uses it is S15-78.
"""
import os
from pathlib import Path
import re
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
PAIR_SRC = ROOT / 'tools/knc_autotune_pair.c'
SHARED = ROOT.parent / '_shared' if ROOT.parent.name == '.work' else ROOT / '.work/_shared'
CYGWIN = SHARED / 'toolchain/cygwin/bin'
ENV = dict(os.environ, PATH=os.pathsep.join([str(CYGWIN), os.environ['PATH']]))


def gcc(source, out, *defines):
    subprocess.run([str(CYGWIN / 'gcc'), '-O1', *defines, str(source), '-o', str(out)], env=ENV, check=True)
    return out


# Scripted program for the pair driver: launch number n (a counter file shared by both arms) writes
# TIMES[n] to the -t file; its result line depends on BAD; an "elapsed" line differs on every launch.
SCRIPTED_C = r'''
#include <stdio.h>
#include <stdlib.h>
int main(void)
{
  static const double times[] = {50.0, 70.0, 1.0, 0.9, 0.9, 1.0, 1.0, 0.9};
  int n = 0;
  FILE *f = fopen("count", "r");
  if (f) { fscanf(f, "%d", &n); fclose(f); }
  f = fopen("count", "w"); fprintf(f, "%d\n", n + 1); fclose(f);
  f = fopen("t.txt", "w"); fprintf(f, "%f\n", times[n % 8]); fclose(f);
  const char *tpc = getenv("GOMP_KNC_THREADS_PER_CORE");
#ifdef ARM_B
  const char *arm = "B";
#else
  const char *arm = "A";
#endif
  f = fopen("envlog", "a"); fprintf(f, "%s %s\n", arm, tpc ? tpc : "-"); fclose(f);
  printf("result %d\nelapsed %d\n", 7 + (getenv("BAD") != NULL), n);
  return 0;
}
'''


class Driver(unittest.TestCase):
    def run_pair(self, folder, *options):
        for name in ('count', 'envlog'):
            (folder / name).unlink(missing_ok=True)
        result = subprocess.run([str(folder / 'pair'), '-w', '1', '-t', 't.txt', '-i', '^elapsed',
                                 '-b', 'GOMP_KNC_THREADS_PER_CORE=2', *options, '3', './A', './B'],
                                cwd=folder, env=ENV, text=True, stdout=subprocess.PIPE)
        return result.returncode, result.stdout, (folder / 'envlog').read_text().split('\n')

    def test_scripted_times(self):
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            (folder / 'p.c').write_text(SCRIPTED_C)
            gcc(PAIR_SRC, folder / 'pair', '-Wall', '-Werror')
            for arm in 'AB':
                gcc(folder / 'p.c', folder / arm, '-DARM_' + arm)
                if (folder / (arm + '.exe')).exists():
                    os.replace(folder / (arm + '.exe'), folder / arm)
            rc, out, envlog = self.run_pair(folder)
            rc_bad, out_bad, _ = self.run_pair(folder, '-b', 'BAD=1')
        runs = re.findall(r'^RUN .*$', out, re.M)
        self.assertEqual(rc, 0, out)
        # warm-up launches (50 s, 70 s) are not reported; then A B, B A, A B with their scripted times
        self.assertEqual(runs, ['RUN A 0 1.000000', 'RUN B 0 0.900000', 'RUN B 1 0.900000',
                                'RUN A 1 1.000000', 'RUN A 2 1.000000', 'RUN B 2 0.900000'])
        self.assertEqual(re.findall(r'^PAIR .*$', out, re.M), ['PAIR 0 0.900000', 'PAIR 1 0.900000', 'PAIR 2 0.900000'])
        self.assertIn('SUMMARY pairs 3 medianA 1.000000 medianB 0.900000 ratio 0.900000 spread 0.000000 '
                      'exact yes failed none', out)
        self.assertEqual(envlog[:8], ['A -', 'B 2', 'A -', 'B 2', 'B 2', 'A -', 'A -', 'B 2'])
        self.assertEqual(rc_bad, 0)
        self.assertIn('exact no', out_bad)
        self.assertIn('DIFF pair-out.B.0 got: result 8', out_bad)


if __name__ == '__main__':
    unittest.main()
