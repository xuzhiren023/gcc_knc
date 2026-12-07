"""S15-50 staging check: in every staged job B links the 2 MiB runtime and A does not; nothing held out is staged.

Needs `python3 tools/s15_50/stage.py build` and `layout` first (Cygwin Python); skipped otherwise.
"""
import json
import os
from pathlib import Path
import subprocess
import unittest

ROOT = Path(__file__).resolve().parents[2]
SHARED = ROOT.parent / '_shared' if ROOT.parent.name == '.work' else ROOT / '.work/_shared'
CARD = SHARED / 'S15-50/card'
TC = SHARED / 'toolchain'
HELD_OUT = ('bzip2', 'Q3', 'Q5', 'adi', 'durbin', 'FFTW')


def symbols(binary):
    env = dict(os.environ, PATH=os.pathsep.join([str(TC / 'cygwin/bin'), os.environ['PATH']]))
    return subprocess.check_output([str(TC / 'cross/bin/k1om-mpss-linux-nm'), str(binary)], text=True, env=env)


@unittest.skipUnless((CARD / 'jobs.json').exists(), 'S15-50 not staged')
class Staged(unittest.TestCase):
    def test_b_links_the_runtime_a_does_not(self):
        jobs = json.loads((CARD / 'jobs.json').read_text())['jobs']
        self.assertEqual(len(jobs), 8)
        for job in jobs:
            with self.subTest(unit=job['unit']):
                folder = ROOT.parent.parent / job['dir'] if ROOT.parent.name == '.work' else ROOT / job['dir']
                a, b = (folder / Path(name).name for name in job['args'][1:3])
                self.assertNotIn('kha_huge', symbols(a))
                self.assertIn('kha_huge', symbols(b))
                self.assertFalse(any(h.lower() in job['unit'].lower() for h in HELD_OUT))


if __name__ == '__main__':
    unittest.main()
