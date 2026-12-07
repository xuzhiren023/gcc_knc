"""S16-65 phase accounting for fresh program launches."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'tools'))
import s15_90 as panel


class PhaseAccounting(unittest.TestCase):
    def test_longer_setup_does_not_increase_kernel_time(self):
        second = 1_000_000_000
        runs = {}
        for arm, setup in [('one', 1), ('fixed60', 9)]:
            runs[arm] = [dict(
                output=b'result = 10\n', exit=0, timeout=False,
                wall_seconds=setup + 5, cpu_seconds=1, workers=1, peak_memory_kib=32,
                phase_intervals_ns=[
                    ('setup', 0, setup * second),
                    ('kernel', setup * second, (setup + 3) * second),
                    ('verify', (setup + 3) * second, (setup + 4) * second),
                    ('harness', (setup + 4) * second, (setup + 5) * second),
                ],
            )]
        rows = panel.evaluate(runs)
        for arm, setup in [('one', 1), ('fixed60', 9)]:
            with self.subTest(arm=arm):
                self.assertEqual(rows[arm].get('kernel_seconds'), 3)
                self.assertEqual(rows[arm]['setup_seconds'], setup)
                self.assertEqual(rows[arm]['wall_seconds'], setup + 5)


if __name__ == '__main__':
    unittest.main()
