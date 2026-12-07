"""S15-28: the oracle table covers every development unit with -O2, today's -mphinix and the oracle best.

docs/research/s15-28-oracle.json is the table's data (card measurements only; a prediction is not a row).
Every development corpus unit (tools/corpus.py PROGRAMS minus HELD_OUT) must have three measured serial
times with their capture, exact results for the two non-baseline arms, and a best arm that is no slower
than the other two. Held-out units must not appear. WRF alone may be recorded as not measured, with the
reason (its M5 unit, S15-02, is not merged)."""
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'tools'))
import corpus  # noqa: E402

DATA = ROOT / 'docs/research/s15-28-oracle.json'
NOTE = ROOT / 'docs/research/s15-28-autotune.md'
DEVELOPMENT = set(corpus.PROGRAMS) - set(corpus.HELD_OUT)
MAY_BE_UNMEASURED = {'WRF'}


def problems(units):
    """Why this table is not a complete oracle table; empty when it is."""
    out = []
    for name in sorted(set(units) & set(corpus.HELD_OUT)):
        out.append(name + ': held-out unit in the table')
    for name in sorted(set(units) - set(corpus.PROGRAMS)):
        out.append(name + ': not a corpus unit')
    for name in sorted(DEVELOPMENT):
        row = units.get(name)
        if row is None:
            out.append(name + ': no row')
            continue
        if 'not_measured' in row:
            if name not in MAY_BE_UNMEASURED or not row['not_measured'].strip():
                out.append(name + ': not measured')
            continue
        for arm in ('o2', 'mphinix', 'best'):
            cell = row.get(arm) or {}
            if not (isinstance(cell.get('seconds'), (int, float)) and cell['seconds'] > 0):
                out.append('%s: no measured %s time' % (name, arm))
            if not str(cell.get('source', '')).strip():
                out.append('%s: %s has no capture' % (name, arm))
            if arm != 'o2' and cell.get('exact') is not True:
                out.append('%s: %s results not shown equal to -O2' % (name, arm))
        if not str((row.get('best') or {}).get('settings', '')).strip():
            out.append(name + ': best arm has no settings')
        times = [(row.get(arm) or {}).get('seconds') for arm in ('o2', 'mphinix', 'best')]
        if all(isinstance(t, (int, float)) for t in times) and times[2] > min(times[:2]):
            out.append(name + ': best is slower than -O2 or -mphinix')
    return out


GOOD = {'seconds': 2.0, 'source': 'capture.txt', 'exact': True, 'settings': '-O2'}


def full_table():
    return {name: dict(o2=dict(GOOD), mphinix=dict(GOOD), best=dict(GOOD)) for name in DEVELOPMENT}


class Checker(unittest.TestCase):
    """The check itself can fail: each defect below is reported."""

    def test_full_table_passes(self):
        self.assertEqual(problems(full_table()), [])

    def test_defects_are_reported(self):
        cases = {
            'missing unit': lambda t: t.pop('zlib'),
            'held-out unit': lambda t: t.update(bzip2=t['zlib']),
            'no mphinix time': lambda t: t['zlib']['mphinix'].pop('seconds'),
            'inexact best': lambda t: t['zlib']['best'].update(exact=False),
            'best slower': lambda t: t['zlib']['best'].update(seconds=3.0),
            'unmeasured non-WRF': lambda t: t.update({'NPB-CG': {'not_measured': 'no time'}}),
            'no capture': lambda t: t['zlib']['o2'].update(source=''),
        }
        for label, damage in cases.items():
            table = full_table()
            damage(table)
            self.assertTrue(problems(table), label)

    def test_wrf_may_be_unmeasured_with_a_reason(self):
        table = full_table()
        table['WRF'] = {'not_measured': 'S15-02 not merged'}
        self.assertEqual(problems(table), [])


class Reader(unittest.TestCase):
    """tools/s15_28/oracle.py: captures to table."""

    def setUp(self):
        import importlib.util
        import tempfile
        spec = importlib.util.spec_from_file_location('oracle', ROOT / 'tools/s15_28/oracle.py')
        self.oracle = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.oracle)
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.out = Path(self.tmp.name)

    def capture(self, job, unit, a, b, exact):
        (self.out / ('%s__%s.txt' % (job, unit))).write_text(
            'RUN A 0 %g\nSUMMARY reps 5 medianA %g medianB %g B/A %.4f minA 1 minB 1 exact %s\n{"x": 1}\n'
            % (a, a, b, b / a, exact))

    def test_best_is_the_fastest_exact_arm_by_chained_ratio(self):
        self.capture('phinix', 'Q4', 2.0, 1.8, 'yes')      # -mphinix 0.90 of -O2
        self.capture('tpc1', 'Q4', 1.8, 1.62, 'yes')       # 0.90 of -mphinix: 0.81 of -O2
        self.capture('noprefetch', 'Q4', 1.8, 0.9, 'no')   # faster, but results differ
        row = self.oracle.table(self.out)['Q4']
        self.assertEqual(row['best']['settings'], '-mphinix --param=knc-threads-per-core=1')
        self.assertAlmostEqual(row['best']['seconds'], 1.62)
        self.assertEqual(problems({'Q4': row}) and [p for p in problems({'Q4': row}) if p.startswith('Q4')], [])

    def test_inexact_mphinix_cannot_be_best_and_is_reported(self):
        self.capture('phinix', 'Q4', 2.0, 1.0, 'no')
        row = self.oracle.table(self.out)['Q4']
        self.assertEqual(row['best']['settings'], '-O2 -march=knc')
        self.assertIn('Q4: mphinix results not shown equal to -O2', problems({'Q4': row}))

    def test_a_later_exactness_launch_settles_mphinix(self):
        self.capture('phinix', 'NPB-IS', 2.0, 1.0, 'no')   # the first checker compared printed build flags
        self.capture('exact', 'NPB-IS', 2.1, 1.1, 'yes')
        row = self.oracle.table(self.out)['NPB-IS']
        self.assertTrue(row['mphinix']['exact'])
        self.assertAlmostEqual(row['mphinix']['seconds'], 1.0)  # timings stay those of the batch
        self.capture('exact', 'NPB-IS', 2.1, 1.1, 'no')
        self.assertFalse(self.oracle.table(self.out)['NPB-IS']['mphinix']['exact'])

    def test_a_capture_whose_only_differences_are_environment_lines_is_exact(self):
        self.capture('phinix', 'NPB-CG', 2.0, 2.1, 'no')
        diff = ('MISMATCH out.B.0\n'
                'DIFF out.B.0 A0: ORPUS_ENV linked 0060a000-0060b000 rw-p /var/volatile/tmp/claude/x/workl\n'
                'DIFF out.B.0 it: ORPUS_ENV linked 0060b000-0060c000 rw-p /var/volatile/tmp/claude/x/workl\n')
        tail = 'SUMMARY reps 1 medianA 2 medianB 2 B/A 1.0000 minA 2 minB 2 exact no\n'
        path = self.out / 'exact__NPB-CG.txt'
        path.write_text(diff + tail)
        self.assertTrue(self.oracle.table(self.out)['NPB-CG']['mphinix']['exact'])
        path.write_text(diff + 'DIFF out.B.0 A0:  Zeta 17.1302350540\nDIFF out.B.0 it:  Zeta 17.1302350541\n' + tail)
        self.assertFalse(self.oracle.table(self.out)['NPB-CG']['mphinix']['exact'])  # a number differs
        path.write_text('MISMATCH out.B.0\n' + tail)
        self.assertFalse(self.oracle.table(self.out)['NPB-CG']['mphinix']['exact'])  # no lines shown: unknown
        path.write_text(diff + 'MISMATCH err.B.0\n' + tail)
        self.assertFalse(self.oracle.table(self.out)['NPB-CG']['mphinix']['exact'])  # a mismatch not explained

    def test_q1_q2_is_the_sum_of_its_two_programs(self):
        self.capture('phinix', 'Q1', 3.0, 2.0, 'yes')
        self.capture('phinix', 'Q2', 1.0, 1.0, 'yes')
        row = self.oracle.table(self.out)['Q1/Q2']
        self.assertAlmostEqual(row['o2']['seconds'], 4.0)
        self.assertAlmostEqual(row['mphinix']['seconds'], 3.0)
        self.capture('phinix', 'Q2', 1.0, 1.0, 'no')
        self.assertFalse(self.oracle.table(self.out)['Q1/Q2']['mphinix']['exact'])

    def test_unit_without_a_capture_has_no_row(self):
        self.assertEqual(set(self.oracle.table(self.out)), {'WRF'})


CYGWIN = (ROOT.parent / '_shared' if ROOT.parent.name == '.work' else ROOT / '.work/_shared') / 'toolchain/cygwin/bin'


@unittest.skipUnless((CYGWIN / 'gcc.exe').exists(), 'no project toolchain')
class AbChecker(unittest.TestCase):
    """tools/s15_09/ab.c on the host: what counts as a result difference between two programs."""

    def run_ab(self, a_lines, b_lines, extra=()):
        import os
        import subprocess
        import tempfile
        env = dict(os.environ, PATH=str(CYGWIN) + os.pathsep + os.environ.get('PATH', ''))
        with tempfile.TemporaryDirectory() as tmp:
            subprocess.run([str(CYGWIN / 'gcc.exe'), '-O1', '-std=gnu99', '-o', 'ab.exe',
                            str(ROOT / 'tools/s15_09/ab.c')], cwd=tmp, env=env, check=True)
            for name, lines in (('a.sh', a_lines), ('b.sh', b_lines)):
                Path(tmp, name).write_text('#!/bin/sh\n' + '\n'.join(lines) + '\n', newline='\n')
            return subprocess.run([str(Path(tmp, 'ab.exe')), *extra, '1', './a.sh', './b.sh'], cwd=tmp, env=env,
                                  capture_output=True, text=True).stdout

    def test_build_flags_and_rate_lines_are_not_results(self):
        out = self.run_ab(['echo " FFLAGS = -O2 -march=knc"', 'echo "Copy: 5912.3 0.027"', 'echo "zeta 1.5"'],
                          ['echo " FFLAGS = -mphinix"', 'echo "Copy: 6000.1 0.026"', 'echo "zeta 1.5"'])
        self.assertIn('exact yes', out)

    def test_environment_and_program_path_lines_are_not_results(self):
        # S15-28 rerun 2: the only differing lines on NPB-CG, MG and EP (Fortran output drops the first letter).
        out = self.run_ab(['echo "ORPUS_ENV linked 0060a000-0060b000 rw-p 0000a000 00:0c 1168577   /var/volatile/tmp/claude/claude-ff/workl"',
                           'echo "/var/volatile/tmp/claude/claude-ca/workload.A"', 'echo " Zeta 17.130235054029"'],
                          ['echo "ORPUS_ENV linked 0060b000-0060c000 rw-p 0000b000 00:0c 1168578   /var/volatile/tmp/claude/claude-ff/workl"',
                           'echo "/var/volatile/tmp/claude/claude-ca/workload.B"', 'echo " Zeta 17.130235054029"'])
        self.assertIn('exact yes', out)

    def test_a_different_value_is_reported_with_both_lines(self):
        out = self.run_ab(['echo "zeta 1.5000000000001"'], ['echo "zeta 1.5000000000002"'])
        self.assertIn('exact no', out)
        self.assertIn('DIFF out.B.0 A0: zeta 1.5000000000001', out)
        self.assertIn('DIFF out.B.0 it: zeta 1.5000000000002', out)

    def test_result_file_is_compared_by_content(self):
        same = self.run_ab(['printf abc > r.bin'], ['printf abc > r.bin'], ['-k', 'r.bin'])
        other = self.run_ab(['printf abc > r.bin'], ['printf abd > r.bin'], ['-k', 'r.bin'])
        none = self.run_ab(['printf abc > r.bin'], ['true'], ['-k', 'r.bin'])
        self.assertIn('exact yes', same)
        self.assertIn('MISMATCH r.bin.B.0', other)
        self.assertIn('MISMATCH r.bin.B.0 missing', none)


class OracleTable(unittest.TestCase):
    def test_table_covers_every_development_unit(self):
        self.assertTrue(DATA.exists(), 'no oracle table: %s' % DATA.name)
        self.assertEqual(problems(json.loads(DATA.read_text())['units']), [])

    def test_note_has_a_row_per_unit(self):
        self.assertTrue(NOTE.exists(), 'no research note: %s' % NOTE.name)
        text = NOTE.read_text(encoding='utf-8')
        self.assertEqual([u for u in sorted(DEVELOPMENT) if '| %s |' % u not in text], [])


if __name__ == '__main__':
    unittest.main()
