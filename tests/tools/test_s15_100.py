"""S15-100: exact-output comparison must reject corruption and missing output."""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
TOOL = ROOT / "tools" / "s15_100.py"
SCRATCH = ROOT / ".scratch"


class ExactOutputComparison(unittest.TestCase):
    def test_comparison_rejects_a_planted_difference_and_missing_output(self):
        SCRATCH.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=SCRATCH) as tmp:
            reference = Path(tmp) / "reference.bin"
            candidate = Path(tmp) / "candidate.bin"
            missing = Path(tmp) / "missing.bin"
            # Include signed zero, infinities, NaN payloads and arbitrary bits;
            # compare output bytes rather than floating-point equality.
            data = bytes.fromhex(
                "0000000000000000 0000000000000080 "
                "000000000000f07f 000000000000f0ff "
                "010000000000f87f 0100000000000000"
            ) + bytes(range(256)) * 64
            reference.write_bytes(data)
            candidate.write_bytes(data)

            def compare(other):
                return subprocess.run(
                    [sys.executable, str(TOOL), "cmp", str(reference), str(other)],
                    capture_output=True, text=True, cwd=ROOT,
                )

            same = compare(candidate)
            self.assertEqual(same.returncode, 0, same.stdout + same.stderr)
            self.assertEqual(same.stdout.strip(), "S100V same bytes=%d" % len(data))

            changed = bytearray(data)
            changed[9000] ^= 1
            candidate.write_bytes(changed)
            with self.subTest(case="planted difference"):
                different = compare(candidate)
                self.assertNotEqual(different.returncode, 0)
                self.assertEqual(different.stdout.strip(), "S100V differ at=9000")
            with self.subTest(case="missing output"):
                absent = compare(missing)
                self.assertNotEqual(absent.returncode, 0)
                self.assertEqual(absent.stdout.strip(), "S100V missing")


if __name__ == "__main__":
    unittest.main()
