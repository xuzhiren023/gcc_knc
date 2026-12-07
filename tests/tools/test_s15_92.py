"""S15-92: the exactness oracle of the loop-nest experiment must be able to fail, and the guard must fall back.

Host only (x87 arithmetic through -mfpmath=387, as the card's scalar code): no card job.
  1. the kernel self-check (reference nest against every transformed arm, bytes of the whole buffer with its
     padding) passes, takes the fast clone on disjoint ranges and the serial fallback on overlapping ones;
  2. the same self-check rejects one planted byte;
  3. the card driver's dump comparison (`run.sh cmp`, what decides EQUAL/DIFFER between two programs' matrix and
     right-hand-side dumps) rejects one planted byte;
  4. everything the card would read is LF only.
"""
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TOOL = ROOT / 'tools/s15_92.py'
DRIVER = ROOT / 'tools/s15_92/run.sh'


def tool(*args):
    return subprocess.run([sys.executable, str(TOOL), *args], capture_output=True, text=True)


class Oracle(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        built = tool('host')
        assert built.returncode == 0, 'host self-check build failed: ' + built.stdout[-800:] + built.stderr[-800:]

    def test_arms_equal_reference_and_overlap_takes_the_fallback(self):
        done = tool('selfcheck')
        self.assertEqual(done.returncode, 0, done.stdout[-1500:] + done.stderr[-500:])
        cases = re.findall(r'^CASE (\S+) arm=(\S+) n=(\d+) ld=(\d+) layout=(\S+) guard=(\S+) (\S+)$', done.stdout, re.M)
        self.assertTrue(cases, done.stdout[-500:])
        self.assertEqual({c[6] for c in cases}, {'EQUAL'})
        for nest in ('init', 'lu'):
            for arm in ('x', 'xt'):
                mine = [c for c in cases if c[0] == nest and c[1] == arm]
                self.assertEqual({c[5] for c in mine if c[4] == 'overlap'}, {'fallback'}, (nest, arm))
                self.assertEqual({c[5] for c in mine if c[4] != 'overlap'}, {'fast'}, (nest, arm))
                self.assertTrue([c for c in mine if int(c[2]) % 8], 'no size off the vector width')
                self.assertTrue([c for c in mine if c[4] == 'padded' and int(c[3]) > int(c[2])], 'no padded case')

    def test_selfcheck_rejects_a_planted_byte(self):
        done = tool('selfcheck', '--plant')
        self.assertNotEqual(done.returncode, 0)
        self.assertIn('DIFFER', done.stdout)

    def test_dump_comparison_rejects_a_planted_byte(self):
        with tempfile.TemporaryDirectory() as tmp:
            a, b = Path(tmp, 'a.bin'), Path(tmp, 'b.bin')
            data = bytes(range(256)) * 64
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
