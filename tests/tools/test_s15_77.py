"""S15-77: the fast-math arm table, the tolerance comparison, and a planted wrong output that must be rejected."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'tools'))
import s15_77 as T  # noqa: E402


def capture(key, outputs, ns):  # the driver's format: one launch per arm, stdout shown
    lines = ['S15D probe']
    for arm, text in outputs.items():
        lines += ['S15B key=%s cfg=%s' % (key, arm), 'S15T ns=%d exit=0 timeout=0' % ns[arm], 'S15O-BEGIN']
        lines += text.splitlines() + ['S15O-END', 'S15X key=%s cfg=%s' % (key, arm)]
    return '\n'.join(lines) + '\n'


class FastMath(unittest.TestCase):
    def test_arms_and_pairs(self):
        self.assertEqual(set(T.ARMS), {'gcc5-O2', 'gcc5-O3-ffm', 'knc-O3', 'knc-O3-ffm', 'knc-phinix', 'knc-phinix-ffm'})
        self.assertEqual((T.REFERENCE, T.BASELINE, T.ARMS['gcc5-O2']), ('knc-O3', 'gcc5-O2', ('donor', ['-O2'])))
        for arm, (compiler, flags) in T.ARMS.items():
            self.assertEqual('-ffast-math' in flags, arm in T.EXACT_OF, arm)
            if arm in T.EXACT_OF:  # the exact arm: same compiler without -ffast-math (GCC 5.1.1: its -O2 baseline)
                exact = T.ARMS[T.EXACT_OF[arm]]
                self.assertEqual(exact[0], compiler)
                self.assertNotIn('-ffast-math', exact[1])
                if compiler == 'knc':
                    self.assertEqual([f for f in flags if f not in T.FFM], exact[1])
        self.assertFalse({'bzip2', 'Q3', 'Q5', 'PB-adi', 'PB-durbin', 'FFTW'} & set(T.programs()))
        self.assertTrue({'tramp3d-v4', 'NPB-CG'} <= set(T.programs()))

    def test_tolerance(self):
        ref = 'energy -0.169075164 1.5D+08\nCORPUS_ENV x 1\nTime in seconds = 3.2\n'
        same = T.compare_text(ref, ref.replace('3.2', '9.9'), 'PB-gemm')
        self.assertEqual((same['ok'], same['inexact'], same['max_abs']), (True, 0, 0.0))
        close = T.compare_text(ref, ref.replace('-0.169075164', '-0.169075165'), 'PB-gemm')
        self.assertTrue(close['ok'])
        self.assertAlmostEqual(close['max_abs'], 1e-9)
        self.assertAlmostEqual(close['max_rel'], 1e-9 / 0.169075165, places=15)
        self.assertTrue(T.compare_text(ref, ref.replace('1.5D+08', '1.50000000001D+08'), 'PB-gemm')['ok'])
        wrong = T.compare_text(ref, ref.replace('-0.169075164', '-0.170075164'), 'PB-gemm')
        self.assertFalse(wrong['ok'])
        self.assertAlmostEqual(wrong['max_abs'], 1e-3)
        for bad in (ref.replace('energy', 'enerjy'), 'energy\n'):
            self.assertFalse(T.compare_text(ref, bad, 'PB-gemm')['ok'])

    def test_wrong_output_is_rejected_and_not_timed(self):
        good = ' Verification    =               SUCCESSFUL\n zeta = 8.5971775078648\n'
        outputs = {arm: good for arm in T.ARMS}
        outputs['knc-O3-ffm'] = good.replace('8.5971775078648', '8.5971775079648')  # within tolerance: a win
        outputs['knc-phinix-ffm'] = good.replace('SUCCESSFUL', 'UNSUCCESSFUL')  # own check fails
        outputs['gcc5-O3-ffm'] = good.replace('8.597', '8.697')  # passes the check, wrong value
        table = T.evaluate({'NPB-CG': T.parse_capture(capture('NPB-CG', outputs, dict(zip(T.ARMS, (10, 5, 8, 4, 8, 4)))))})
        row = table['NPB-CG']['knc-O3-ffm']
        self.assertEqual((row['ok'], row['speedup_vs_exact'], row['speedup_vs_gcc5']), (True, 2.0, 2.5))
        self.assertGreater(row['max_rel'], 0)
        for arm, why in (('knc-phinix-ffm', 'own check'), ('gcc5-O3-ffm', 'tolerance')):
            row = table['NPB-CG'][arm]
            self.assertEqual((row['ok'], row['speedup_vs_exact'], row['speedup_vs_gcc5']), (False, None, None), arm)
            self.assertIn(why, row['why'])

    def test_array_dump_failure_is_rejected(self):
        text = capture('PB-gemm', dict.fromkeys(T.ARMS, 'done\n'), dict.fromkeys(T.ARMS, 5))
        text += ('S77C key=PB-gemm ref=knc-O3 arm=knc-O3-ffm\nS15C pass values=4 inexact=1 worst_rel=2e-16 '
                 'worst_abs=4e-16\nS77V\nS15C pass values=4 inexact=1 worst_rel=2e-16 worst_abs=4e-16\n'
                 'S77C key=PB-gemm ref=knc-O3 arm=knc-phinix-ffm\nS15C pass values=4 inexact=4 worst_rel=0.5 '
                 'worst_abs=3\nS77V\nS15C fail array=C index=0 a=1 b=2\n')
        table = T.evaluate({'PB-gemm': T.parse_capture(text)})['PB-gemm']
        self.assertEqual([table['knc-O3-ffm'][k] for k in ('ok', 'max_abs', 'max_rel')], [True, 4e-16, 2e-16])
        self.assertEqual([table['knc-phinix-ffm'][k] for k in ('ok', 'max_abs')], [False, 3.0])
        self.assertIn('arrays', table['knc-phinix-ffm']['why'])


if __name__ == '__main__':
    unittest.main()
