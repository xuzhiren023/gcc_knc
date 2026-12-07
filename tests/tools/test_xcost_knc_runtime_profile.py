"""Check the KNC runtime portion of the X0 machine profile."""

from datetime import date
import json
import math
from pathlib import Path
import unittest


PROFILE = (Path(__file__).resolve().parents[2] / "tools" / "xcost"
           / "machines" / "knc-7120-runtime.json")
VMATH = ("exp", "log", "pow", "sin", "cos", "erf", "expm1")
COST_UNITS = {
    **{f"libm.x87.{name}": "ns/call" for name in (*VMATH, "sqrt")},
    **{f"libm.v8df.{name}": "ns/call" for name in VMATH},
    **{f"autopar.{mode}.{path}": "ns/visit" for mode in ("adaptive", "fixed")
       for path in ("below_floor", "chooser_decline", "fork")},
    **{f"omp.{event}.{size}": "ns/event" for size in (15, 30, 60, 120, 240)
       for event in ("fork_join", "barrier")},
    "process.start_exit": "ns/process",
    "process.output": "ns/MB",
}


class KncRuntimeProfile(unittest.TestCase):
    def test_costs_have_spread_and_provenance(self):
        profile = json.loads(PROFILE.read_text(encoding="utf-8")) if PROFILE.is_file() else {}
        costs = profile.get("costs", {})
        missing = COST_UNITS.keys() - costs.keys()
        self.assertFalse(missing, f"Missing cost keys in {PROFILE}: {', '.join(sorted(missing))}")
        self.assertEqual(profile["base_machine"], "docs/research/knc-machine.yaml")

        for key, unit in COST_UNITS.items():
            with self.subTest(cost=key):
                cost = costs[key]
                self.assertEqual(cost["unit"], unit)
                source = profile["provenance"][cost["provenance"]]
                self.assertTrue(all(source[field].strip() for field in ("probe", "run", "compiler")))
                date.fromisoformat(source["date"])
                if key == "autopar.fixed.chooser_decline":
                    self.assertEqual(cost["status"], "not_emitted")
                    self.assertNotIn("median", cost)
                    continue
                self.assertIn(source["turbo"], ("on", "off"))
                minimum, median, maximum = (cost[field] for field in ("min", "median", "max"))
                for value in (minimum, median, maximum):
                    self.assertTrue(type(value) in (int, float) and math.isfinite(value) and value > 0)
                self.assertTrue(minimum <= median <= maximum)


if __name__ == "__main__":
    unittest.main()
