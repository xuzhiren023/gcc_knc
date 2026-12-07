"""S15-84: GCC-KNC g++ -std=c++17 -fopenmp runs std::execution::par on libgomp threads (the prefix's
OpenMP backend for libstdc++'s PSTL), and the card check (tools/knc_pstl_check.cc) rejects a planted
mismatch. Host only; the card run is the lead's (tools/knc_pstl.py stage)."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
PROJECT = ROOT.parents[1] if ROOT.parent.name == '.work' else ROOT
TC = PROJECT / '.work/_shared/toolchain'
CXX = PROJECT / '.work/_shared/gcc-knc-16.2.0/bin/k1om-mpss-linux-g++'
NM = TC / 'cross/bin/k1om-mpss-linux-nm'
SRC = ROOT / 'tools/knc_pstl_check.cc'
ENV = dict(os.environ, PATH=str(TC / 'cygwin/bin') + os.pathsep + os.environ['PATH'])


def run(*args, check=True):
    return subprocess.run([str(a) for a in args], env=ENV, capture_output=True, text=True, check=check)


@unittest.skipUnless(CXX.with_suffix('.exe').exists() or CXX.exists(), 'no installed GCC-KNC prefix')
class Backend(unittest.TestCase):
    def test_par_program_uses_the_openmp_backend(self):
        macros = run(CXX, '-std=c++17', '-O3', '-fopenmp', '-dM', '-E', SRC).stdout
        backends = sorted(set(l for l in macros.splitlines() if l.startswith('#define _PSTL_PAR_BACKEND_')))
        self.assertEqual(backends, ['#define _PSTL_PAR_BACKEND_OPENMP '])
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / 'check.mic'
            run(CXX, '-std=c++17', '-O3', '-fopenmp', SRC, '-o', out)
            # The parallel regions are the backend's: the check program itself has none.
            self.assertIn('GOMP_parallel', run(NM, '-u', out).stdout)


class OutputCheck(unittest.TestCase):
    def test_planted_mismatch_fails_every_line(self):
        with tempfile.TemporaryDirectory() as tmp:
            for plant in (False, True):
                exe = Path(tmp) / ('plant.exe' if plant else 'clean.exe')
                run('g++', '-std=c++17', '-O2', *(['-DPLANT'] if plant else []), SRC, '-o', exe)
                result = run(exe, 1000, '1,2', check=False)
                lines = [l for l in result.stdout.splitlines() if ' match=' in l]
                self.assertEqual(len(lines), 10)
                self.assertEqual(result.returncode, int(plant))
                self.assertEqual({l.endswith('match=%d' % (not plant)) for l in lines}, {True})
                self.assertIn('S15-84 FAIL' if plant else 'S15-84 PASS', result.stdout)


if __name__ == '__main__':
    unittest.main()
