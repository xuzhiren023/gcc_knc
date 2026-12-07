"""S15-91: a parallel arm counts only when its output and its final vectors equal the serial arm's. A planted
difference and a missing output must both be rejected, and a rejected arm gets no speedup."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'tools'))
import s15_91 as T  # noqa: E402

GOOD = '1.274224148'


def capture(arms):  # the card driver's format; arms: {arm: (stdout or None, vector verdict or None, wall ns)}
    lines = ['S91J start']
    for arm, (out, vec, ns) in arms.items():
        lines += ['S91B key=spectral-1000 arm=%s rep=0' % arm, 'S91T wall_ns=%d cpu_ns=%d rss_kb=900 exit=0 timeout=0' % (ns, ns)]
        lines += [] if out is None else ['S91O-BEGIN', out, '', 'S91O-END']
        lines += ['S91E team=60 work_ms=2120'] + (['S91V ' + vec] if vec else []) + ['S91X']
    return '\n'.join(lines) + '\n'


def problems(arms, arm='hand60'):
    runs = T.parse(capture(arms))
    return T.verdicts(runs)[('spectral-1000', arm)], T.table(runs)[('spectral-1000', arm)]


class Exact(unittest.TestCase):
    SER = {'ser': (GOOD, 'same bytes=16000', 2138000000)}

    def test_equal_arm_counts(self):
        bad, row = problems(dict(self.SER, hand60=(GOOD, 'same bytes=16000', 100000000)))
        self.assertEqual(bad, [])
        self.assertAlmostEqual(row['speedup'], 21.38)
        self.assertEqual((row['team'], row['seconds'], row['cpu']), ('60', 0.1, 0.1))

    def test_planted_difference_is_a_bug(self):
        for out, vec in (('1.274224149', 'same bytes=16000'), (GOOD, 'differ at=8'), (GOOD + '\nextra', 'same bytes=16000')):
            bad, row = problems(dict(self.SER, hand60=(out, vec, 100000000)))
            self.assertTrue(bad and bad[0].startswith('BUG'), (out, vec, bad))
            self.assertIsNone(row['speedup'])

    def test_missing_output_is_rejected(self):
        for out, vec in ((None, 'same bytes=16000'), ('', 'same bytes=16000'), (GOOD, None), (GOOD, 'missing')):
            bad, row = problems(dict(self.SER, hand60=(out, vec, 100000000)))
            self.assertTrue(bad and bad[0].startswith('UNVERIFIED'), (out, vec, bad))
            self.assertIsNone(row['speedup'])
        bad, row = problems({'hand60': (GOOD, 'same bytes=16000', 100000000)})  # no serial launch to compare with
        self.assertTrue(bad and bad[0].startswith('UNVERIFIED'))
        self.assertIsNone(row['speedup'])
        self.assertTrue(T.verdicts(T.parse(capture(self.SER)), expected=[('spectral-1000', 'par60')])[('spectral-1000', 'par60')])


if __name__ == '__main__':
    unittest.main()
