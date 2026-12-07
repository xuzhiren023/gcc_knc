"""S15-97: the exactness oracle of the dgetf2 transfer test must be able to fail.

Host only (no card job). The host build is an algorithm check, not a rounding check: on the host the stock
update and the tile arm use the same double arithmetic; the card self-check and dumps decide rounding.
  1. the self-check (stock netlib dgetf2 against the tile arm in one program, bytes of A with its padding, IPIV
     and INFO) passes, tiles where the guard allows and falls back where it does not;
  2. the same self-check rejects one planted byte;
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
TOOL = ROOT / 'tools/s15_97.py'
DRIVER = ROOT / 'tools/s15_97/run.sh'


def tool(*args):
    return subprocess.run([sys.executable, str(TOOL), *args], capture_output=True, text=True)


class Oracle(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        built = tool('host')
        assert built.returncode == 0, 'host self-check build failed: ' + built.stdout[-800:] + built.stderr[-800:]

    def test_tile_arm_equals_stock_and_guard_falls_back(self):
        done = tool('selfcheck')
        self.assertEqual(done.returncode, 0, done.stdout[-1500:] + done.stderr[-500:])
        cases = re.findall(r'^CASE m=(\d+) n=(\d+) lda=(\d+) data=(\S+) groups=(\d+) (\S+)$', done.stdout, re.M)
        self.assertTrue(cases, done.stdout[-500:])
        self.assertEqual({c[5] for c in cases}, {'EQUAL'})
        self.assertTrue([c for c in cases if int(c[4]) > 0], 'no case took the tiled path')
        self.assertTrue([c for c in cases if int(c[4]) == 0 and int(c[0]) > 1], 'no case took the fallback')
        self.assertTrue([c for c in cases if int(c[2]) > int(c[0]) and int(c[4]) > 0], 'no padded tiled case')
        self.assertTrue([c for c in cases if c[0] != c[1] and int(c[4]) > 0], 'no rectangular tiled case')
        self.assertTrue([c for c in cases if c[3] == 'zero' and int(c[4]) > 0], 'no zero-pivot tiled case')

    def test_selfcheck_rejects_a_planted_byte(self):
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
