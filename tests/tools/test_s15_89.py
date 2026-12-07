"""S15-89: the OpenMP PSTL backend's sort and merge stay correct for elements whose move resets the source
(a record with a long key, and a std::string key). Every job's split points must be found before any job moves
elements out of the shared source runs. Host only: the backend header is compiled with the tag types declared by
hand, at 2, 7 and 48 threads, repeated because the old race depends on timing."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
PROJECT = ROOT.parents[1] if ROOT.parent.name == '.work' else ROOT
ENV = dict(os.environ, PATH=str(PROJECT / '.work/_shared/toolchain/cygwin/bin') + os.pathsep + os.environ['PATH'])
REPS = 20
SRC = ROOT / 'tools/knc_pstl_moves.cc'


class MovingSort(unittest.TestCase):
    def test_sort_and_merge_of_records_whose_move_resets_the_source(self):
        with tempfile.TemporaryDirectory() as tmp:
            exe = Path(tmp) / 't.exe'
            subprocess.run([str(PROJECT / '.work/_shared/toolchain/cygwin/bin/g++'), '-std=c++17', '-O2', '-fopenmp',
                            '-I', str(ROOT / 'contrib/knc-pstl'), SRC, '-o', exe], env=ENV, check=True)
            result = subprocess.run([str(exe), str(1 << 16), str(REPS), '2,7,48'], env=ENV, capture_output=True,
                                    text=True)
        lines = [l for l in result.stdout.splitlines() if ' bad=' in l]
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn('S15-89 PASS', result.stdout)
        self.assertEqual(len(lines), 36, result.stdout)
        self.assertEqual([l for l in lines if not l.endswith(' bad=0')], [])


if __name__ == '__main__':
    unittest.main()
