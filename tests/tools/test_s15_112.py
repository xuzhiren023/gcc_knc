"""S15-112: the exactness oracle of the edit-distance experiment must be able to fail.

Host only (no card job). Four arms score the same pairs: the natural C rolling-row recurrence and LLVM's
ComputeMappedEditDistance (both unchanged), the doubling-band reference and the bit-vector reference.
  1. the self-check compares every arm with the full scalar table on the exhaustive short set and on the
     boundary set (lengths 0/1/63/64/65/127/128/129, repeated, distinct, near and full-byte-range strings);
  2. the same self-check rejects one planted score;
  3. the card driver's dump comparison (`run.sh cmp`) rejects a planted byte and a missing dump;
  4. everything the card would read is LF only.
"""
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TOOL = ROOT / 'tools/s15_112.py'
DRIVER = ROOT / 'tools/s15_112/run.sh'
ARMS = {'c', 'llvm', 'band', 'myers'}


def tool(*args):
    return subprocess.run([sys.executable, str(TOOL), *args], capture_output=True, text=True)


class Oracle(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        built = tool('host')
        assert built.returncode == 0, 'host self-check build failed: ' + built.stdout[-800:] + built.stderr[-800:]

    def test_every_arm_equals_the_full_table(self):
        done = tool('selfcheck')
        self.assertEqual(done.returncode, 0, done.stdout[-1500:] + done.stderr[-500:])
        cases = re.findall(r'^CASE set=(\S+) arm=(\S+) pairs=(\d+) (\S+)$', done.stdout, re.M)
        self.assertEqual({(s, a) for s, a, _, _ in cases}, {(s, a) for s in ('exhaustive', 'boundary') for a in ARMS})
        self.assertEqual({c[3] for c in cases}, {'EQUAL'})
        lengths = set(re.search(r'^LENGTHS (.*)$', done.stdout, re.M).group(1).split())
        self.assertTrue({'0', '63', '64', '65', '128', '129'} <= lengths, lengths)
        self.assertRegex(done.stdout, r'(?m)^SELFCHECK ok cases=\d+ differ=0$')

    def test_selfcheck_rejects_a_planted_score(self):
        done = tool('selfcheck', '--plant')
        self.assertNotEqual(done.returncode, 0)
        self.assertIn('DIFFER', done.stdout)

    def test_dump_comparison_rejects_a_planted_byte_and_a_missing_dump(self):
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
