"""S16-286: profile-run.sh sizes repeat counts from measured single-run time and refuses a plan over its cap."""
import os
from pathlib import Path
import shutil
import subprocess
import unittest

SCRIPT = Path(__file__).resolve().parents[2] / "tools/corpus/profile-run.sh"


def plan(*args, budget=None):
    env = dict(os.environ, PROFILE_PLAN_ONLY="1")
    if budget is not None:
        env["PROFILE_BUDGET"] = str(budget)
    return subprocess.run([shutil.which("sh"), str(SCRIPT), *map(str, args)], env=env,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=60)


class ProfileRunPlan(unittest.TestCase):
    def test_counts_come_from_single_run_time(self):
        # S16-215 serial times: B3 13.64 s, C4 14.78 s, C1 0.77 s (the sampled run), N1 28.19 s.
        answer = plan(600, "B3", 13.64, "C4", 14.78, "C1", 0.77, "N1", 28.19)
        self.assertEqual(answer.returncode, 0, answer.stdout + answer.stderr)
        self.assertIn("S280PROF PLAN id=B3 n=2 single=13.64 predicted=31.37", answer.stdout)
        self.assertIn("S280PROF PLAN id=C4 n=2 ", answer.stdout)
        self.assertIn("S280PROF PLAN id=C1 n=38 ", answer.stdout)
        self.assertIn("S280PROF PLAN id=N1 n=1 ", answer.stdout)
        self.assertNotIn("BEGIN", answer.stdout)

    def test_plan_over_cap_is_refused_before_any_run(self):
        # S16-280 job A: B3 at 278 runs was 3792 s against a 1200 s cap.
        answer = plan(1200, "B3", 13.64, budget=278 * 13.64)
        self.assertEqual(answer.returncode, 2, answer.stdout + answer.stderr)
        self.assertIn("S280PROF PLAN id=B3 n=278 ", answer.stdout)
        self.assertIn("S280PROF REFUSED", answer.stdout)

    def test_malformed_time_is_refused(self):
        for args in (("B3", "x"), ("B3",), ("B3", 0)):
            with self.subTest(args=args):
                answer = plan(600, *args)
                self.assertEqual(answer.returncode, 2, answer.stdout)
                self.assertIn("S280PROF REFUSED usage", answer.stdout)


if __name__ == "__main__":
    unittest.main()
