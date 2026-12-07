"""Recompute the S19 gap reports from their committed xcost records."""
from pathlib import Path
import sys
import unittest


ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from tools.xcost.s19 import render_reports, verdict

FLOOR = {"total": {"floor": {"seconds": 2}}, "regions": {"work": {"floor": {"seconds": 2},
         "terms": {"issue": {"seconds": 2, "class": "conditional floor"}}}}}
AUDIT = {"work": {"phase": "Compute", "audited": ["issue"]}}
CASE = {"plain": [1], "rewrite": [3], "C": {"wall": [4]}, "F": {"wall": [3]}, "missing": "a matched timing"}


class S19Pilot(unittest.TestCase):
    def test_committed_gap_reports_match_recomputation(self):
        report = ROOT / "docs" / "research" / "xcost-s19-pilot.md"
        committed, current = report.read_text(encoding="utf-8"), render_reports()
        if committed != current:
            old, new = (dict(field.split("=", 1) for line in text.splitlines()
                             if line.startswith("Input SHA-256 ") for field in line.split()[2:])
                        for text in (committed, current))
            changed = ", ".join(sorted(key for key in old.keys() | new.keys() if old.get(key) != new.get(key)))
            self.fail(f"S19 report differs ({changed or 'report text or renderer changed'}). From the project root run "
                      "python -m tools.xcost.s19 --output docs/research/xcost-s19-pilot.md")

    def test_hardware_verdict_requires_audit_and_compares_each_host(self):
        self.assertEqual(verdict(FLOOR, AUDIT, CASE),
                         {"plain": "parity hardware-limited", "rewrite": "open, needs a matched timing"})
        self.assertEqual(verdict(FLOOR, {}, CASE)["plain"], "open, needs a matched timing")

    def test_floor_rejects_a_measured_sample_below_its_scope(self):
        for phase in ("wall", "Compute"):
            with self.subTest(phase=phase), self.assertRaisesRegex(ValueError, f"Measured F {phase} is below"):
                verdict(FLOOR, AUDIT, dict(CASE, F={"wall": [3], phase: [3, 1]}))


if __name__ == "__main__":
    unittest.main()
