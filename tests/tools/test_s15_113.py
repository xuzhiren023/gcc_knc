"""S15-113: the exactness oracle of the bit-plane experiment must be able to fail.

Host only (no card job). The packed arms (scalar 64-bit words, and 512-bit vectors that the host compiler
lowers to generic code) replace one function of each unmodified byte-per-cell program; the oracle compares the
bytes the programs write.
  1. the qualification passes for both sources and both packed arms, compares every generation (not only the
     last), and covers a grid narrower than one word, a ragged word tail and a row wider than one 512-bit vector;
  2. it rejects one planted cell;
  3. the card driver's comparison (`run.sh cmp`) rejects a planted byte and a missing output;
  4. everything the card would read is LF only.
"""
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TOOL = ROOT / 'tools/s15_113.py'
DRIVER = ROOT / 'tools/s15_113/run.sh'


def tool(*args):
    return subprocess.run([sys.executable, str(TOOL), *args], capture_output=True, text=True)


class Oracle(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        built = tool('host')
        assert built.returncode == 0, 'host build failed: ' + built.stdout[-800:] + built.stderr[-800:]

    def test_packed_arms_equal_the_byte_programs_at_every_generation(self):
        done = tool('check')
        self.assertEqual(done.returncode, 0, done.stdout[-1500:] + done.stderr[-500:])
        cases = [dict(f.split('=') for f in line.split()[1:-1]) | {'verdict': line.split()[-1]}
                 for line in done.stdout.splitlines() if line.startswith('BYTES ')]
        self.assertTrue(cases, done.stdout[-500:])
        self.assertEqual({c['verdict'] for c in cases}, {'EQUAL'})
        self.assertEqual({(c['src'], c['arm']) for c in cases},
                         {(s, a) for s in ('life', 'morph') for a in ('words', 'imci')})
        for c in cases:
            self.assertEqual(int(c['bytes']), int(c['w']) * int(c['h']) * int(c['gens']), c)
            self.assertGreater(int(c['gens']), 1, c)
        widths = {int(c['w']) for c in cases}
        self.assertTrue([w for w in widths if w < 64], 'no grid narrower than one word')
        self.assertTrue([w for w in widths if w > 512 and w % 64], 'no ragged row wider than one vector')

    def test_check_rejects_a_planted_cell(self):
        done = tool('check', '--plant')
        self.assertNotEqual(done.returncode, 0)
        self.assertTrue(re.search(r'^BYTES .* DIFFER$', done.stdout, re.M), done.stdout[-500:])

    def test_comparison_rejects_a_planted_byte_and_a_missing_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            a, b = Path(tmp, 'a.bin'), Path(tmp, 'b.bin')
            data = bytes([0, 1, 1, 0, 1]) * 4000
            a.write_bytes(data)
            b.write_bytes(data)
            same = tool('cmp', str(a), str(b))
            self.assertEqual(same.returncode, 0, same.stdout + same.stderr)
            self.assertIn('EQUAL', same.stdout)
            b.write_bytes(data[:9000] + bytes([data[9000] ^ 1]) + data[9001:])
            for other in (b, Path(tmp, 'missing.bin')):
                diff = tool('cmp', str(a), str(other))
                self.assertNotEqual(diff.returncode, 0, other)
                self.assertIn('DIFFER', diff.stdout)

    def test_card_files_are_lf_only(self):
        self.assertNotIn(b'\r', DRIVER.read_bytes())


if __name__ == '__main__':
    unittest.main()
