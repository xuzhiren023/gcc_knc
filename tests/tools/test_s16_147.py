"""Refusal payloads captured with the S17B pre-entry compiler (4baa063d400)."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'tools'))
from devcorpus.classify import classify_ledger, classify_loop


# Dump payloads omit indentation. Opt-info payloads omit the location and severity.
FIXTURES = (
    ('P4', 'L', 'parloops2', 'FAILED: cannot analyze data dependencies'),  # N13
    ('P5', 'L', 'parloops2', 'FAILED: number of iterations not known'),  # B10
    ('V1', 'S', 'vect', 'not vectorized: unsupported control flow in loop.'),  # B10
    ('V4', 'S', 'vect', 'possible alias involving gather/scatter between sizes[_5] and sizes[_5]'),  # N7
    ('V5', 'S', 'vect', 'Loop costings may not be worthwhile.'),  # frozen S-arm cost refusal
    ('V8', 'S', 'vect', 'statement clobbers memory: _37 = sqrtf (ss_23);'),  # N11
    ('V12', 'S', 'slp', 'unsupported SLP instances'),  # N7
    ('U', 'S', 'vect', "couldn't vectorize loop"),  # N10
)


def diagnostic(fixture):
    _, arm, pass_name, message = fixture
    return {'arm': arm, 'pass': pass_name, 'message': message}


class ClassifierTest(unittest.TestCase):
    def test_frozen_refusals(self):
        for fixture in FIXTURES:
            expected = fixture[0]
            with self.subTest(bucket=expected):
                loop = {'diagnostics': [diagnostic(fixture)]}
                self.assertEqual(classify_loop(loop)['primary'], expected)

    def test_primary_uses_pass_order_with_overlapping_reasons(self):
        par, _, vect = FIXTURES[:3]
        loop = {'diagnostics': [diagnostic(vect), diagnostic(par)]}
        result = classify_loop(loop)
        self.assertEqual(result['primary'], 'P4')
        self.assertIn('V1', result['labels'])

    def test_joined_dump_reason(self):
        raw = '../lib/lz4.c:471:10: missed:   unsupported unaligned access'
        arm = {'diagnostics': ["missed: couldn't vectorize loop"],
               'reasons': [{'pass': 'vect', 'raw': raw}]}
        self.assertEqual(classify_loop({'arms': {'S': arm}})['primary'], 'V10')

    def test_outcomes_and_miss_denominator(self):
        messages = ('optimized: loop turned into non-loop; it never loops',
                    'Skipping loop 12 as inner loop of parallelized loop',
                    'missed: ' + FIXTURES[4][3], 'missed: ' + FIXTURES[-1][3])
        loops = [{'program': 'sample', 'arms': {'L': {'reasons': [
            {'pass': 'vect', 'raw': 'missed: Unknown alignment for access: a'},
            {'pass': stage, 'raw': message}]}}} for message, stage in
                 zip(messages, ('vect', 'parloops2', 'vect', 'vect'))]
        result = classify_ledger({'loops': loops, 'unlocated': [{}]}, {}, {})
        self.assertEqual([r['primary'] for r in result['loops']], ['eliminated', 'optimized', 'V5', 'U'])
        self.assertEqual(result['classification_summary']['unclassified_percent'], 50)


if __name__ == '__main__':
    unittest.main()
