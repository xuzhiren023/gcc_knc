"""S15-83: the parloops refusal classifier on sample dump lines, the exact output comparison (planted mismatch),
and collect: an arm counts only with verified output."""
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path[:0] = [str(Path(__file__).resolve().parents[2] / 'tools'), str(Path(__file__).resolve().parent)]
import s15_83 as T  # noqa: E402
from test_s15_77 import capture  # noqa: E402

HEAD = 'Trying loop 1 as candidate\nloop 1 is innermost\n'
SAMPLES = {  # lines as gcc-knc-16.2.0-5 -fdump-tree-parloops-details prints them
    'parallel': HEAD + '  SUCCESS: may be parallelized\nt.c:11:65: optimized: parallelizing inner loop 1\n',
    'fp_reduction': HEAD + 't.c:4:8: note: detected reduction: s_10 = _4 + s_14;\narg of phi to exit:   value s_10 '
    'used outside loop\n  checking if it is part of reduction pattern:\n  FAILED: it is not a part of reduction.\n',
    'alias': HEAD + 'analyze_innermost: success.\n) -> dependence analysis failed\n    (don\'t know)\n'
    '  FAILED: data dependencies exist across iterations\n',
    'call': HEAD + 't.c:6:80: missed: statement clobbers memory: _6 = ext (_4);\n'
    '  FAILED: cannot analyze data dependencies\n',
    'indirect': HEAD + 'analyze_innermost: success.\nanalyze_innermost: t.c:8:98: missed: failed: evolution of base is '
    'not affine.\n    (don\'t know)\n  FAILED: data dependencies exist across iterations\n',
    'exit': HEAD + 'loop is !single_dom_exit\n',
    'outer': 'Trying loop 1 as candidate\nloop 1 is not innermost\nloop NOT innermost\nanalyze_innermost: success.\n'
    '  FAILED: data dependencies exist across iterations\n',
    'cost': HEAD,
    'other': HEAD + '  FAILED: scalar dependency between iterations\n',
}


class SerialShape(unittest.TestCase):
    def test_nested_samples_belong_once_to_outermost_candidate(self):
        outer = dict(func='kernel', nbb=4, taken=[], lines=[('nest.c', 10), ('nest.c', 12)])
        inner = dict(func='kernel', nbb=1, taken=['knc-par60'], lines=[('nest.c', 12)])
        symbols = '0x100\nkernel\nnest.c:10\n0x104\nkernel\nnest.c:12\n'
        with mock.patch.object(T.subprocess, 'run', return_value=mock.Mock(stdout=symbols)):
            shares = T.attribute(Path('program'), {0x100: 2, 0x104: 8}, [outer, inner])
        self.assertEqual(shares, {0: 1.0})

    def test_refusal_classes(self):
        for want, block in SAMPLES.items():
            self.assertEqual(T.classify(block)[0], want, block)
        self.assertEqual(T.classify(HEAD + '  FAILED: number of iterations not known\n')[0], 'exit')
        self.assertEqual(T.classify(SAMPLES['other'])[1], 'FAILED: scalar dependency between iterations')
        self.assertEqual(set(SAMPLES), set(T.CLASSES))

    def test_planted_mismatch_is_rejected(self):
        ref = 'Triad: 1.5 MB/s\nsum = 3.14159265358979\nVerification = SUCCESSFUL\n'
        self.assertTrue(T.exact(ref, ref.replace('1.5 MB/s', '9.9 MB/s'), 'STREAM')['ok'])  # timing lines are not results
        planted = T.exact(ref, ref.replace('358979', '358978'), 'STREAM')  # one unit in the last place
        self.assertFalse(planted['ok'])
        self.assertIn('3.14159265358978', planted['why'])
        self.assertFalse(T.exact(ref, ref + 'extra 1\n', 'STREAM')['ok'])
        self.assertTrue(T.exact(ref, ref + 'e/claude-1/rt.knc/libgcc_s.so.1\n', 'STREAM')['ok'])  # cut maps line
        self.assertFalse(T.exact('1.0\n', '1.00\n', 'nbody')['ok'])  # same value, different text: still a mismatch

    def test_arms_keep_exact_results(self):
        self.assertEqual(T.ARMS[T.REFERENCE], ('knc', ['-O3', '-march=knc', '-g']))
        for arm, (_, flags) in T.ARMS.items():
            self.assertFalse([f for f in flags if 'fast-math' in f or 'associative' in f or 'unsafe' in f], arm)
        self.assertFalse({'bzip2', 'Q3', 'Q5', 'PB-adi', 'PB-durbin', 'FFTW'} & set(T.programs()))

    def collect(self, change=lambda out, verdicts: None):
        """One STREAM capture (test_s15_77's driver format plus array verdicts) through collect -> the report."""
        out = {a: 'sum = 3.5' for a in T.ARMS if a != T.CENSUS}
        verdicts = {a: ['S15C pass identical bytes=8'] for a in out if a != T.REFERENCE}
        change(out, verdicts)
        text = capture('STREAM', out, {a: 10 ** 9 * (1 + list(T.ARMS).index(a)) for a in out}) + ''.join(
            'S77C key=STREAM ref=knc-ser arm=%s\n%s\nS77V\n%s\n' % (a, v, v) for a, vs in verdicts.items() for v in vs)
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(T, 'OUT', Path(tmp)), \
                mock.patch.object(T, 'CARD', Path(tmp) / 'card'), mock.patch('builtins.print'):
            (Path(tmp) / 'census.json').write_text('{"STREAM": {"loops": [], "messages": {}}}')
            (Path(tmp) / 'STREAM.txt').write_text(text, newline='\n')
            T.collect([str(Path(tmp) / 'STREAM.txt')])
            return (Path(tmp) / 'report.md').read_text()

    def test_collect_counts_only_verified_arms(self):
        self.assertIn('0 output mismatches', self.collect())
        self.assertIn('par60 0.333', self.collect())
        cases = {  # what the card left out or changed for knc-par60 -> how collect's first line must start
            'no output shown': ('UNVERIFIED', lambda out, v: out.update({'knc-par60': ''})),
            'no array verdict': ('UNVERIFIED', lambda out, v: v.pop('knc-par60')),
            'the arm never ran': ('UNVERIFIED', lambda out, v: (out.pop('knc-par60'), v.pop('knc-par60'))),
            'an earlier array verdict failed': ('BUG', lambda out, v: v['knc-par60'].insert(0, 'S15C fail 1 / 2')),
            'same tokens, other bytes': ('BUG', lambda out, v: out.update({'knc-par60': 'sum =  3.5'})),
        }
        for case, (label, change) in cases.items():
            report = self.collect(change)
            self.assertRegex(report.splitlines()[0], '^%s STREAM STREAM knc-par60: ' % label, case)
            self.assertNotIn('par60 0.333', report, case)  # an arm without verified output has no speedup
            self.assertIn('par120 0.250', report, case)


if __name__ == '__main__':
    unittest.main()
