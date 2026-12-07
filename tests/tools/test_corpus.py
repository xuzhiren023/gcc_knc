"""S11-11 host contract; no compilers, source extraction, or card jobs.

tools/corpus.py exposes make_plan(repetitions=3, extra_flags=None, core_count=...),
parse_results(JSONL_text), and summarize(plan, results). Plans are ordered lists
of launch dictionaries. extra_flags maps compiler names to additional flag sets,
each represented by a list of arguments; the baseline pair remains present.

Result rows add time_seconds, check (pass/fail/error), and an optional cause to
the launch identity below. Summary partitions contain one row per comparison
(program, threads, input, donor flags, candidate flags), including failed rows
with speedup=None. Speedup is the median of paired donor/candidate time ratios;
each partition's headline median weights each complete comparison equally.
Missing, duplicate, mismatched and failed launches must be reported, not dropped.
Program identity, not a supplied held_out label, controls the partition.
"""
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'tools'))
import corpus


DONOR = 'gcc-5.1.1'
CANDIDATE = 'gcc-knc'
# ADR-0016 C adds Q3, Q5 and FFTW to the sealed units.
HELD_OUT = {'PB-adi', 'PB-durbin', 'bzip2', 'Q3', 'Q5', 'FFTW'}
SERIAL = {'PB-' + name for name in (
    'gemm', 'atax', 'cholesky', 'ludcmp', 'jacobi-2d', 'heat-3d', 'adi', 'durbin'
)} | {'zlib', 'SQLite', 'bzip2'}
OPENMP = {'STREAM', 'NPB-CG', 'NPB-EP', 'NPB-MG', 'NPB-IS', 'HPCG'}
# S14-56: the seven M5 votes (Q1/Q2 counts once).
M5 = {'Q1/Q2', 'Q3', 'Q4', 'Q5', 'Q6', 'MilkyWay-Nbody', 'WRF'}
# Full uses the probed core count; 3100/5100 use card_run's compute cores (S11-18).
DENSITY_CORES = {'full': 60, '3100': 56, '5100': 59}


def fixture(program, donor_times=(10, 20, 30), knc_times=(5, 10, 15), threads=1):
    """Independent synthetic observations, deliberately unequal across runs."""
    plan, results = [], []
    for run, (donor, knc) in enumerate(zip(donor_times, knc_times)):
        for compiler, seconds in ((DONOR, donor), (CANDIDATE, knc)):
            job = dict(program=program, compiler=compiler, flags=['-O2'],
                       run=run, threads=threads, input='fixture-seed-11',
                       held_out=program in HELD_OUT)
            plan.append(job)
            results.append(dict(job, time_seconds=seconds, check='pass'))
            if program.startswith('PB-'):
                results[-1]['checksum'] = [dict(array='A', count=2, sum=3.,
                                                abs=3., squares=5., weighted=8.)]
    return plan, results


class CorpusPlan(unittest.TestCase):
    def test_complete_baseline_and_interleaved_repetitions(self):
        plan = corpus.make_plan(repetitions=3, core_count=60)
        self.assertEqual({row['program'] for row in plan}, SERIAL | OPENMP | M5)
        groups = {}
        for row in plan:
            self.assertEqual(row['held_out'], row['program'] in HELD_OUT)
            self.assertIn('-O2', row['flags'])
            self.assertTrue(row['input'])
            if row['compiler'] == CANDIDATE:
                self.assertIn('-march=knc', row['flags'])
            groups.setdefault((row['profile'], row['program'], row['threads'], row['panel']), []).append(row)
        for profile, cores in DENSITY_CORES.items():
            for program in SERIAL | OPENMP | M5:
                # S11-18 OpenMP side panel at 1x/2x/4x cores; S14-56 WRF dm+sm 8x15.
                expected = ({1, cores, 2 * cores, 4 * cores} if program in OPENMP
                            else {120} if program == 'WRF' else {1})
                self.assertEqual({threads for p, name, threads, _ in groups
                                  if p == profile and name == program}, expected)
        for (_, _, _, panel), rows in groups.items():
            if panel != 'primary':
                # The donor toolchain has no OpenMP runtime: GCC-KNC only, one launch per run.
                self.assertEqual([(r['compiler'], r['run']) for r in rows],
                                 [(CANDIDATE, run) for run in range(3)])
                continue
            self.assertEqual(len(rows), 6)
            seen_runs = set()
            for offset in range(0, len(rows), 2):
                pair = rows[offset:offset + 2]
                self.assertEqual({row['compiler'] for row in pair}, {DONOR, CANDIDATE})
                self.assertEqual(pair[0]['run'], pair[1]['run'])
                self.assertEqual(pair[0]['input'], pair[1]['input'])
                seen_runs.add(pair[0]['run'])
            self.assertEqual(len(seen_runs), 3)
            # Each compiler gets at least one first position (ADR-0010).
            self.assertEqual({row['compiler'] for row in rows[::2]}, {DONOR, CANDIDATE})

    def test_extra_flags_preserve_baseline_and_frozen_inputs(self):
        baseline = corpus.make_plan(repetitions=3, core_count=60)
        extended = corpus.make_plan(repetitions=3, extra_flags={
            DONOR: [['-O3']], CANDIDATE: [['-O3', '-mphinix']]}, core_count=60)
        # Launch positions shift when extra flag sets interleave; the identity must not.
        position = lambda row: {k: v for k, v in row.items() if k != 'launch_order'}
        extended_rows = [position(row) for row in extended]
        for row in baseline:
            self.assertIn(position(row), extended_rows)
        for compiler, option in ((DONOR, '-O3'), (CANDIDATE, '-mphinix')):
            extra = [row for row in extended if row['compiler'] == compiler
                     and option in row['flags']]
            self.assertEqual({row['program'] for row in extra}, SERIAL | OPENMP | M5)
        frozen = {(row['program'], row['threads']): row['input'] for row in baseline}
        for row in extended:
            self.assertEqual(row['input'], frozen[row['program'], row['threads']])

    def test_card_core_count_is_required_and_controls_density(self):
        with self.assertRaises(ValueError):
            corpus.make_plan()
        plan = corpus.make_plan(core_count=59)
        for profile, cores in dict(DENSITY_CORES, full=59).items():
            self.assertEqual({r['threads'] for r in plan
                              if r['program'] == 'STREAM' and r['profile'] == profile},
                             {1, cores, 2 * cores, 4 * cores})


class CorpusResults(unittest.TestCase):
    def test_json_lines_preserve_failure_and_launch_metadata(self):
        _, rows = fixture('NPB-CG', threads=240)
        rows[1].update(time_seconds=None, check='error', cause='missing libgfortran')
        text = '\n'.join(json.dumps(row) for row in rows) + '\n'
        self.assertEqual(corpus.parse_results(text), rows)

    def test_malformed_json_and_invalid_success_timings_are_rejected(self):
        with self.assertRaises(ValueError):
            corpus.parse_results('{broken JSON}\n')
        for seconds in (None, 0, -1, float('nan'), float('inf')):
            with self.subTest(seconds=seconds):
                _, rows = fixture('zlib')
                rows[0]['time_seconds'] = seconds
                with self.assertRaises(ValueError):
                    corpus.parse_results(json.dumps(rows[0]) + '\n')

    def test_paired_ratios_not_ratio_of_unpaired_medians(self):
        plan, rows = fixture('PB-gemm', (10, 20, 30), (1, 10, 3))
        report = corpus.summarize(plan, list(reversed(rows)))
        self.assertEqual(report['failures'], [])
        self.assertEqual(len(report['development']), 1)
        self.assertAlmostEqual(report['development'][0]['speedup'], 10)
        self.assertAlmostEqual(report['median_speedup'], 10)

    def test_held_out_programs_cannot_change_development_median(self):
        plan, rows = [], []
        for program, speedup in [('PB-gemm', 2), ('zlib', 1), ('SQLite', 4),
                                 ('PB-adi', 100), ('PB-durbin', 100), ('bzip2', 100)]:
            jobs, observations = fixture(program, (speedup,) * 3, (1,) * 3)
            plan.extend(jobs)
            rows.extend(observations)
        # Untrusted result labels cannot leak a held-out program into development.
        for row in rows:
            row['held_out'] = False
        report = corpus.summarize(plan, rows)
        self.assertEqual({row['program'] for row in report['held_out']}, {'PB-adi', 'PB-durbin', 'bzip2'})
        self.assertEqual({row['program'] for row in report['development']},
                         {'PB-gemm', 'zlib', 'SQLite'})
        self.assertAlmostEqual(report['median_speedup'], 2)
        self.assertAlmostEqual(report['held_out_median_speedup'], 100)

    def test_thread_and_flag_comparisons_remain_separate(self):
        plan, rows = [], []
        for threads, flags, ratio in ((60, ['-O2'], 2), (240, ['-O2'], 4),
                                      (240, ['-O3', '-mphinix'], 8)):
            jobs, observations = fixture('STREAM', (8,) * 3, (8 / ratio,) * 3, threads)
            for row in jobs + observations:
                if row['compiler'] == CANDIDATE:
                    row['flags'] = list(flags)
            # A donor launch can be reused for comparisons to extra candidates.
            for target, source in ((plan, jobs), (rows, observations)):
                for row in source:
                    if row not in target:
                        target.append(row)
                    elif row['compiler'] != DONOR:
                        self.fail('fixture duplicated a candidate')
        report = corpus.summarize(plan, rows)
        self.assertEqual(report['failures'], [])
        self.assertEqual(sorted(row['speedup'] for row in report['development']), [2, 4, 8])

    def test_failed_or_missing_runs_are_listed_and_not_cherry_picked(self):
        for mode in ('check', 'build', 'missing', 'duplicate', 'input'):
            with self.subTest(mode=mode):
                plan, rows = fixture('zlib')
                if mode == 'check':
                    rows[1].update(check='fail', cause='round trip mismatch')
                elif mode == 'build':
                    rows[1].update(check='error', time_seconds=None,
                                   cause='compiler rejected source')
                elif mode == 'missing':
                    rows.pop(1)
                elif mode == 'duplicate':
                    rows.append(dict(rows[1]))
                else:
                    rows[1]['input'] = 'different-input'
                report = corpus.summarize(plan, rows)
                self.assertTrue(report['failures'])
                self.assertEqual(len(report['development']), 1)
                self.assertIsNone(report['development'][0]['speedup'])
                self.assertIsNone(report['median_speedup'])

    def test_empty_results_report_every_planned_program(self):
        first, _ = fixture('zlib')
        second, _ = fixture('bzip2')
        report = corpus.summarize(first + second, [])
        self.assertTrue(report['failures'])
        self.assertEqual([row['program'] for row in report['development']], ['zlib'])
        self.assertEqual([row['program'] for row in report['held_out']], ['bzip2'])
        self.assertIsNone(report['median_speedup'])
        self.assertIsNone(report['held_out_median_speedup'])

    def test_polybench_tolerance_and_missing_output_fail_closed(self):
        for value, passes in ((3. + 1e-9, True), (3.01, False), (float('nan'), False)):
            plan, rows = fixture('PB-gemm')
            rows[1]['checksum'][0]['sum'] = value
            report = corpus.summarize(plan, rows)
            self.assertEqual(report['development'][0]['speedup'] is not None, passes)
            self.assertEqual(bool(report['failures']), not passes)
        plan, rows = fixture('PB-gemm')
        del rows[1]['checksum']
        self.assertIsNone(corpus.summarize(plan, rows)['median_speedup'])
