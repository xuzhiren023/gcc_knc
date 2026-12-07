"""S15-117: the comparison that decides EQUAL/DIFFER between the dumps of a pass-off and a pass-on build
(`tools/s15_117.py cmp`, the card driver's own comparison) must be able to fail. Host only: no card job."""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TOOL = ROOT / 'tools/s15_117.py'


def cmp(a, b):
    return subprocess.run([sys.executable, str(TOOL), 'cmp', str(a), str(b)], capture_output=True, text=True)


class Comparison(unittest.TestCase):
    def test_rejects_a_planted_byte_and_a_missing_dump(self):
        with tempfile.TemporaryDirectory() as tmp:
            a, b = Path(tmp, 'a.bin'), Path(tmp, 'b.bin')
            data = bytes(range(256)) * 64
            a.write_bytes(data)
            b.write_bytes(data)
            same = cmp(a, b)
            self.assertEqual(same.returncode, 0, same.stdout + same.stderr)
            self.assertIn('EQUAL', same.stdout)
            b.write_bytes(data[:9000] + bytes([data[9000] ^ 1]) + data[9001:])
            for other in (b, Path(tmp, 'missing.bin')):
                diff = cmp(a, other)
                self.assertNotEqual(diff.returncode, 0, other)
                self.assertIn('DIFFER', diff.stdout)


if __name__ == '__main__':
    unittest.main()
