"""S15-123 host test for missed-vectorization diagnostics in math loops."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
from vec_triage import diagnostics, reason_for


class MathLoopRefusals(unittest.TestCase):
    def test_opt_info_refusal_classes(self):
        # GCC diagnostic text with fixture source coordinates.
        cases = (
            ("loop.c:12:5: missed: KNC rejected masked epilogue candidate: "
             "non-contiguous or backward masked access", "masked epilogue"),
            ("loop.c:24:5: missed: not vectorized: unsupported control flow in loop.",
             "control flow"),
            ("loop.c:36:5: missed: unsupported SLP instances", "SLP"),
            ("loop.c:48:5: missed: couldn't vectorize loop", None),
        )
        for line, expected in cases:
            with self.subTest(line=line):
                report, = diagnostics(line)
                self.assertEqual(reason_for(report["message"]), expected)


if __name__ == "__main__":
    unittest.main()
