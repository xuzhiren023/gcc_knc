"""S15-62 hard cases with little headroom: every program has source, pin, licence, build status and a result
check that reads the real result and rejects a planted wrong one (including a printed failure with exit code 0).

The manifest is written by tools/s15_62.py (inventory, build, collect) into the shared area, outside git.
Breadth only: these programs are never used to tune GCC-KNC.
"""
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'tools'))
import s15_62  # noqa: E402

MANIFEST = Path(os.environ.get('S15_62_MANIFEST', s15_62.MANIFEST))


# ------------------------------------------------------------------------------------------- fixtures

def demo_run(jt, problem, steps=695, fes=1365, jes=30, error='0.21E-03', warning=False):
    lines = ['', ' Solution with jt =%3d' % jt, '', ' header', '', '']
    rows = 4 if problem == 1 else 5
    lines += [' 0.84609E+01     0.16731E+01    -0.464E-01     2     4    0.209E+00    0.311E+00'] * rows
    if warning:
        lines += ['', ' Warning: value at root exceeds 1.0d-2', '']
    lines += ['', '', ' Final statistics for this run:', ' rwork size =  52   iwork size =  22',
              ' number of steps =%5d' % steps, ' number of f-s   =%5d' % fes, ' (excluding J-s) =%5d' % fes,
              ' number of J-s   =%5d' % jes,
              (' max. error at root =  %s' if problem == 1 else ' error overrun =  %s') % error]
    return lines


def demo_output(nerr=0, p1=None, p2=None):
    lines = ['Demonstration program for DLSODA package', '', ' Problem 1:   Van der Pol oscillator:']
    for jt in (1, 2):
        lines += (p1 or {}).get(jt) or demo_run(jt, 1)
    lines += ['', '-' * 80, '', ' Problem 2: ydot = A * y , where  A is a banded lower triangular matrix']
    for jt in (4, 5):
        lines += (p2 or {}).get(jt) or demo_run(jt, 2, steps=105, fes=225, jes=3, error='0.99E+00')
    lines += ['', '', ' Number of errors encountered =%3d' % nerr]
    return '\n'.join(lines) + '\n'


def timed_line(problem=1, jt=2, istate=2, nst=695, nfe=1365, nje=30, err=2.1e-4, ns=1000):
    return 'S62D prob=%d jt=%d istate=%d nst=%d nfe=%d nje=%d err= %.17e ns=%d' % (
        problem, jt, istate, nst, nfe, nje, err, ns)


def quad_line(case=1, result=2.0, abserr=1e-14, neval=231, ier=0, ns=1000):
    return 'S62Q case=%d result= %.17e abserr= %.17e neval=%d ier=%d ns=%d' % (case, result, abserr, neval, ier, ns)


def program(name='olden/treeadd', **changes):
    record = dict(name=name, suite=name.split('/')[0], source_url='https://example.invalid/x', pin='abc',
                  licence='MIT', check='reference output',
                  builds={c: dict(status='built', binary='x') for c in s15_62.CONFIGS},
                  verified={c: 'pass' for c in s15_62.CONFIGS})
    record.update(changes)
    return record


def manifest(*programs):
    return dict(programs=list(programs) if programs else [program(n) for n in s15_62.UNITS])


# ------------------------------------------------------------------------------------------- manifest

class ManifestCheckerTest(unittest.TestCase):
    def test_complete_manifest_passes(self):
        self.assertEqual(s15_62.check_manifest(manifest()), [])

    def test_unit_list_is_the_ticket_list(self):
        self.assertEqual(len(s15_62.UNITS), 19)
        for name in ('odepack/dlsoda-vdp', 'odepack/dlsoda-linear', 'quadpack/qags-invsqrt', 'quadpack/qag-oscill',
                     'olden/treeadd', 'olden/bisort', 'olden/mst', 'olden/health', 'olden/perimeter', 'olden/em3d',
                     'olden/tsp', 'ptrdist/anagram', 'ptrdist/ks', 'ptrdist/ft', 'ptrdist/yacr2', 'ptrdist/bc',
                     'fhourstones/fhourstones', 'fhourstones/fhourstones3.1', 'minisat/minisat'):
            self.assertIn(name, s15_62.UNITS)
        self.assertEqual(set(s15_62.CONFIGS), {'gcc-5.1.1-O2', 'gcc-knc-O2', 'gcc-knc-O3', 'gcc-knc-phinix'})

    def test_missing_source_pin_or_licence_fails(self):
        for field in ('source_url', 'pin', 'licence'):
            programs = [program(n) for n in s15_62.UNITS]
            programs[0][field] = ''
            problems = s15_62.check_manifest(manifest(*programs))
            self.assertTrue(any(field in p for p in problems), field)

    def test_missing_or_unexplained_failed_build_fails(self):
        programs = [program(n) for n in s15_62.UNITS]
        del programs[3]['builds']['gcc-knc-O3']
        self.assertTrue(s15_62.check_manifest(manifest(*programs)))
        programs = [program(n) for n in s15_62.UNITS]
        programs[3]['builds']['gcc-knc-phinix'] = dict(status='failed')
        self.assertTrue(s15_62.check_manifest(manifest(*programs)))

    def test_unverified_result_fails(self):
        for state in ('pending', 'fail', None):
            programs = [program(n) for n in s15_62.UNITS]
            programs[5]['verified']['gcc-knc-O2'] = state
            self.assertTrue(s15_62.check_manifest(manifest(*programs)), state)

    def test_missing_extra_or_held_out_unit_fails(self):
        programs = [program(n) for n in s15_62.UNITS]
        self.assertTrue(s15_62.check_manifest(manifest(*programs[1:])))
        for name in ('bzip2', 'md', 'q3', 'smallpt', 'q5', 'adi', 'durbin', 'fftw'):
            self.assertTrue(s15_62.check_manifest(manifest(*(programs + [program('x/' + name)]))), name)


# ------------------------------------------------------------------------------------------- DLSODA

class DlsodaCheckTest(unittest.TestCase):
    def test_good_demo_passes_and_reads_counts(self):
        result = s15_62.check_dlsoda_demo(demo_output(), 0)
        self.assertEqual(result['problems'], [])
        self.assertEqual(result['counts'][(1, 2)], dict(nst=695, nfe=1365, nje=30))
        self.assertEqual(result['counts'][(2, 5)], dict(nst=105, nfe=225, nje=3))

    def test_printed_errors_with_exit_zero_fail(self):
        self.assertTrue(s15_62.check_dlsoda_demo(demo_output(nerr=1), 0)['problems'])
        self.assertTrue(s15_62.check_dlsoda_demo(demo_output(p1={2: demo_run(2, 1, warning=True)}), 0)['problems'])
        solver_message = demo_output().replace(' Problem 2:', ' DLSODA-  At T (=R1), MXSTEP (=I1) steps\n Problem 2:')
        self.assertTrue(s15_62.check_dlsoda_demo(solver_message, 0)['problems'])

    def test_error_above_threshold_fails(self):
        self.assertTrue(s15_62.check_dlsoda_demo(demo_output(p1={1: demo_run(1, 1, error='0.20E-01')}), 0)['problems'])
        self.assertTrue(s15_62.check_dlsoda_demo(
            demo_output(p2={4: demo_run(4, 2, steps=105, fes=207, jes=3, error='0.20E+04')}), 0)['problems'])

    def test_truncated_or_nonzero_exit_fails(self):
        text = demo_output()
        self.assertTrue(s15_62.check_dlsoda_demo(text[:text.index(' Problem 2:')], 0)['problems'])
        self.assertTrue(s15_62.check_dlsoda_demo(text.replace('number of J-s   =    3', 'number of J-s   = ***'),
                                                 0)['problems'])
        self.assertTrue(s15_62.check_dlsoda_demo(text, 2)['problems'])

    def test_timed_solve_checks_status_error_and_counts(self):
        good = timed_line()
        self.assertEqual(s15_62.check_timed_dlsoda([good, good], 0, 'odepack/dlsoda-vdp')['problems'], [])
        for bad in (timed_line(istate=-1), timed_line(err=2e-2), timed_line(nst=696)):
            self.assertTrue(s15_62.check_timed_dlsoda([good, bad], 0, 'odepack/dlsoda-vdp')['problems'], bad)
        self.assertTrue(s15_62.check_timed_dlsoda([timed_line(2, 5, nst=105, nfe=225, nje=3, err=1.5e3)], 0,
                                                  'odepack/dlsoda-linear')['problems'])
        self.assertTrue(s15_62.check_timed_dlsoda([], 0, 'odepack/dlsoda-vdp')['problems'])


# ------------------------------------------------------------------------------------------- QUADPACK

class QuadpackCheckTest(unittest.TestCase):
    def test_good_results_pass(self):
        self.assertEqual(s15_62.check_quadpack([quad_line()], 0, 'quadpack/qags-invsqrt')['problems'], [])
        exact = 2 / 3 ** 0.5
        self.assertEqual(s15_62.check_quadpack([quad_line(2, exact, 1e-13, 183)], 0,
                                               'quadpack/qag-oscill')['problems'], [])

    def test_printed_failure_with_exit_zero_fails(self):
        for ier in (1, 2, 4, 6):
            self.assertTrue(s15_62.check_quadpack([quad_line(ier=ier)], 0, 'quadpack/qags-invsqrt')['problems'], ier)

    def test_wrong_value_or_loose_estimate_fails(self):
        self.assertTrue(s15_62.check_quadpack([quad_line(result=2 + 1e-6)], 0, 'quadpack/qags-invsqrt')['problems'])
        self.assertTrue(s15_62.check_quadpack([quad_line(abserr=1e-3)], 0, 'quadpack/qags-invsqrt')['problems'])
        self.assertTrue(s15_62.check_quadpack([quad_line(), quad_line(neval=252)], 0,
                                              'quadpack/qags-invsqrt')['problems'])
        self.assertTrue(s15_62.check_quadpack([quad_line(case=2)], 0, 'quadpack/qags-invsqrt')['problems'])
        self.assertTrue(s15_62.check_quadpack([], 0, 'quadpack/qags-invsqrt')['problems'])
        self.assertTrue(s15_62.check_quadpack([quad_line()], 1, 'quadpack/qags-invsqrt')['problems'])


# ------------------------------------------------------------------------------------------- LLVM

class ReferenceCheckTest(unittest.TestCase):
    REF = 'Treeadd with 22 levels\nReceived result of 4194303\nexit 0\n'

    def test_exact_output_passes(self):
        self.assertEqual(s15_62.check_reference('Treeadd with 22 levels\nReceived result of 4194303\n', 0,
                                                self.REF, 0.0, 0.0), [])

    def test_changed_digit_or_exit_fails(self):
        self.assertTrue(s15_62.check_reference('Treeadd with 22 levels\nReceived result of 4194304\n', 0,
                                               self.REF, 0.0, 0.0))
        self.assertTrue(s15_62.check_reference('Treeadd with 22 levels\nReceived result of 4194303\n', 1,
                                               self.REF, 0.0, 0.0))
        self.assertTrue(s15_62.check_reference('Treeadd with 22 levels\n', 0, self.REF, 0.0, 0.0))

    def test_float_tolerance_is_the_tests_own(self):
        ref = 'stay: 13.22 units\nexit 0\n'
        self.assertEqual(s15_62.check_reference('stay: 13.2201 units\n', 0, ref, 0.0, 0.001), [])
        self.assertTrue(s15_62.check_reference('stay: 13.30 units\n', 0, ref, 0.0, 0.001))

    def test_llvm_units_build_like_the_reference_build(self):
        # The references come from a Release build (minisat's reference ends 'exit 10', which only an NDEBUG
        # build returns) run on LF input files.
        for unit in s15_62.LLVM_UNITS:
            self.assertIn('-DNDEBUG', s15_62.binaries()[unit.replace('/', '-')][2], unit)
        self.assertEqual(s15_62.crlf_inputs(), [])

    def test_stage_refuses_crlf_inputs_before_writing(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            (tmp / 'd').mkdir()
            (tmp / 'd/a.in').write_bytes(b'1 2\r\n3 4\r\n')
            (tmp / 'd/b.in').write_bytes(b'1 2\n3 4\n')
            card = tmp / 'card'
            card.mkdir()
            (card / 'old').write_text('kept')
            units = {'x/y': ('d', [], [], None, ['a.in', 'b.in'], 0, 0, False, 'c', [], 0, 1)}
            with mock.patch.multiple(s15_62, LLVM=tmp, LLVM_UNITS=units, CARD=card):
                with self.assertRaises(SystemExit) as refused:
                    s15_62.stage()
            self.assertIn('a.in', str(refused.exception.code))
            self.assertNotIn('b.in', str(refused.exception.code))
            self.assertEqual(sorted(p.name for p in card.iterdir()), ['old'])

    def test_hashed_reference(self):
        import hashlib
        out = 'line\n'
        ref = hashlib.md5((out + 'exit 0\n').encode()).hexdigest() + '\n'
        self.assertEqual(s15_62.check_reference(out, 0, ref, 0.0, 0.0, hashed=True), [])
        self.assertTrue(s15_62.check_reference('lime\n', 0, ref, 0.0, 0.0, hashed=True))


# ------------------------------------------------------------------------------------------- counts

class CountIdentityTest(unittest.TestCase):
    def test_knc_configs_must_agree_unless_explained(self):
        same = {c: dict(nst=695, nfe=1365) for c in s15_62.CONFIGS}
        self.assertEqual(s15_62.count_problems(same, {}), [])
        donor_differs = dict(same, **{'gcc-5.1.1-O2': dict(nst=700, nfe=1370)})
        self.assertEqual(s15_62.count_problems(donor_differs, {}), [])
        knc_differs = dict(same, **{'gcc-knc-O3': dict(nst=696, nfe=1365)})
        self.assertTrue(s15_62.count_problems(knc_differs, {}))
        self.assertEqual(s15_62.count_problems(knc_differs, {'gcc-knc-O3': 'contraction differs (dump shows)'}), [])


class ManifestTest(unittest.TestCase):
    def test_every_program_is_complete(self):
        self.assertTrue(MANIFEST.is_file(), 'no manifest at %s' % MANIFEST)
        problems = s15_62.check_manifest(json.loads(MANIFEST.read_text()))
        self.assertEqual(problems, [], '\n'.join(problems[:40]))


if __name__ == '__main__':
    unittest.main()
