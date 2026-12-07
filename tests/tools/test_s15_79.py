"""S15-79: judge packed serial A/B against the same jobs run alone (synthetic numbers, no card).

Rule (lead, on the ticket): packing passes for a job at K when its B/A moves by at most
max(2 x alone-vs-alone spread, 0.2%), capped at 0.5%; a class passes at K when every job in it passes."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'tools' / 's15_79'))
import pack  # noqa: E402


def slot(stage, k, job, a, b, status=0):
    """One P79R record as tools/s15_79/pack.sh prints it: ABBA runs, then ab's exit status."""
    lines = ['P79R stage=%d k=%d sub=0 slot=0 core=0 cpu=1 job=%s round=0' % (stage, k, job)]
    for rep, (ta, tb) in enumerate(zip(a, b)):
        lines += ['RUN A %d %.6f' % (rep, ta), 'RUN B %d %.6f' % (rep, tb)]
    lines += ['SUMMARY reps %d exact yes' % len(a), 'status %d' % status]
    return lines


class Judge(unittest.TestCase):
    def test_rule_twice_spread_floor_and_cap(self):
        self.assertTrue(pack.judge(delta=0.004, spread=0.010)['pass'])
        self.assertFalse(pack.judge(delta=0.006, spread=0.010)['pass'])  # over 0.5%
        self.assertTrue(pack.judge(delta=0.003, spread=0.002)['pass'])  # within twice its spread
        self.assertFalse(pack.judge(delta=0.003, spread=0.001)['pass'])  # over 2 x 0.1% and over 0.2%

    def test_zero_spread_uses_the_floor(self):
        self.assertTrue(pack.judge(delta=0.0, spread=0.0)['pass'])
        self.assertTrue(pack.judge(delta=0.0019, spread=0.0)['pass'])
        self.assertFalse(pack.judge(delta=0.0021, spread=0.0)['pass'])

    def test_report_from_driver_output(self):
        text = []
        # fannkuch: alone B/A 1.100 and 1.102; packed at K=4 1.101 but 3% slower in absolute time.
        # STREAM: alone B/A 1.010 and 1.012 (spread 0.2%); packed at K=4 1.030 (2% off): fails.
        for stage in (0, 2):
            text += slot(stage, 1, 'fannkuch', [1.0] * 3, [1.100 if stage == 0 else 1.102] * 3)
            r = 1.010 if stage == 0 else 1.012
            text += slot(stage, 1, 'STREAM', [7.0, 7.0, 7.0], [7.0 * r] * 3)
        text += slot(1, 4, 'fannkuch', [1.03] * 3, [1.03 * 1.101] * 3)
        text += slot(1, 4, 'STREAM', [8.0, 8.0, 8.0], [8.0 * 1.0313] * 3)
        rows = {(r['job'], r['k']): r for r in pack.report(pack.parse('\n'.join(text)),
                                                           {'fannkuch': 'compute', 'STREAM': 'memory'})}
        fk, st = rows['fannkuch', 4], rows['STREAM', 4]
        self.assertTrue(fk['pass'])
        self.assertAlmostEqual(fk['time'], 1.03, places=6)
        self.assertAlmostEqual(st['spread'], 0.002 / 1.011, places=6)
        self.assertAlmostEqual(st['delta'], 1.0313 / 1.011 - 1, places=6)
        self.assertFalse(st['pass'])
        self.assertEqual(pack.classes(rows.values()), {('compute', 4): True, ('memory', 4): False})

    def test_failed_or_inexact_slot_is_invalid(self):
        text = slot(0, 1, 'nbody', [1.0], [1.0]) + slot(1, 8, 'nbody', [1.0], [1.0], status=1)
        row, = pack.report(pack.parse('\n'.join(text)), {'nbody': 'compute'})
        self.assertFalse(row['pass'])
        self.assertEqual(row['invalid'], 1)


if __name__ == '__main__':
    unittest.main()
