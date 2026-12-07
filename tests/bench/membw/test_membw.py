"""Small host correctness contract; run through tools/run.py, never on the card."""
import json
import os
from pathlib import Path
import subprocess
import shlex
import shutil
import signal
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
PROJECT = ROOT.parent.parent if ROOT.parent.name == '.work' else ROOT


class MemoryBandwidth(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # A private build directory: parallel tickets must not overwrite each
        # other's host binary (S15-29 saw a shared one replaced mid-run).
        cls.dir = Path(tempfile.mkdtemp(prefix='membw-host-'))
        # Cygwin appends .exe at link time; an older extensionless executable
        # can otherwise shadow the just-built program during subprocess exec.
        cls.binary = cls.dir / ('membw-host.exe' if sys.platform == 'cygwin' else 'membw-host')
        subprocess.run(['gcc', '-O2', '-std=gnu11', '-Wall', '-Wextra',
                        '-Werror', '-pthread', str(HERE / 'membw.c'),
                        '-o', str(cls.binary)], check=True)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.dir, ignore_errors=True)

    def run_case(self, *options, subset=False):
        result = subprocess.run([str(self.binary), '--mib', '1', '--passes', '2',
                                 '--repeats', '5', *options], text=True,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                timeout=45)
        self.assertEqual(result.returncode, 0, result.stderr)
        rows = [json.loads(line) for line in result.stdout.splitlines()]
        rows = [row for row in rows if row.get('kind') == 'result']
        self.assertEqual({r['workload'] for r in rows},
                         {'read', 'write', 'copy', 'triad', 'rmw', 'stencil'})
        for row in rows:
            self.assertTrue(row['valid'])
            self.assertEqual(row['samples'], 5)
            self.assertGreater(row['min_GBs'], 0)
            self.assertLessEqual(row['min_GBs'], row['median_GBs'])
            self.assertLessEqual(row['median_GBs'], row['max_GBs'])
            if not subset:
                self.assertEqual(row['threads'], row['allowed_cpus'])
            self.assertEqual(len(set(row['cpus'])), row['threads'])
            self.assertEqual(len(row['timings']), 5)
            rates = []
            for sample in row['timings']:
                self.assertGreater(sample['seconds'], 0)
                self.assertGreaterEqual(sample['wall_seconds'], sample['seconds'])
                self.assertGreaterEqual(sample['start_skew_seconds'], 0)
                rates.append(row['logical_bytes'] / sample['seconds'] / 1e9)
            self.assertAlmostEqual(sorted(rates)[2], row['median_GBs'], places=5)
        return rows

    def test_all_kernels_and_controls(self):
        self.run_case('--store', 'normal', '--pages', 'small')
        self.run_case('--store', 'ngo', '--pages', 'huge', '--placement', 'spread',
                      '--pf0', '8', '--pf1', '32', '--prefetch', 'exclusive',
                      '--fence', 'chunk', '--evict', 'both', '--offset-lines', '3',
                      '--padding-lines', '5', '--chunk-lines', '17',
                      '--schedule', 'cyclic', '--unroll', '4', '--split', '1',
                      '--read-chains', '4')
        self.run_case('--store', 'nr', '--placement', 'reverse', '--prefetch', 'l2',
                      '--fence', 'line', '--unroll', '8', '--chunk-lines', '31',
                      '--pass-fence', 'final', '--read-chains', '1')

    def test_alarm_kills_even_if_sigalrm_was_ignored_and_progress_is_visible(self):
        # S15-29 card attempt 2: case 1 ran past its 64 s alarm until the 18 min
        # deadline with nothing printed. An inherited SIG_IGN must not disable the
        # alarm, and line-buffered progress records must show how far it got.
        def ignore_alarm():
            signal.signal(signal.SIGALRM, signal.SIG_IGN)
        result = subprocess.run([str(self.binary), '--workload', 'read', '--mib', '64',
                                 '--passes', '1024', '--threads', '1', '--alarm', '2'],
                                text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                preexec_fn=ignore_alarm, timeout=60)
        self.assertIn(result.returncode, (-signal.SIGALRM, 128 + signal.SIGALRM))
        stages = [json.loads(s)['stage'] for s in result.stdout.splitlines()
                  if '"progress"' in s]
        self.assertEqual(stages[:2], ['allocated', 'initialized'])

    def test_invalid_configuration(self):
        for options in [('--repeats', '4'), ('--unroll', '0'), ('--mib', '0'),
                        ('--store', 'bogus'), ('--threads', '99999'),
                        ('--fence', 'none'), ('--offset-lines', '-1'),
                        ('--pass-fence', 'none'), ('--read-chains', '2'),
                        ('--alarm', '0'), ('--siblings', '0'), ('--chase-mib', '0'),
                        ('--init-team', 'bogus')]:
            result = subprocess.run([str(self.binary), *options],
                                    stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                    timeout=10)
            self.assertNotEqual(result.returncode, 0, options)

    def fake(self, *options, ok=True, timeout=60):
        # Host only: four fake siblings per core, so core selection is checkable.
        env = dict(os.environ, MEMBW_FAKE_SIBLINGS='4')
        result = subprocess.run([str(self.binary), *options], text=True, env=env,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                timeout=timeout)
        if not ok:
            self.assertNotEqual(result.returncode, 0, options)
            return None
        self.assertEqual(result.returncode, 0, result.stderr)
        rows = [json.loads(s) for s in result.stdout.splitlines()]
        row, = [r for r in rows if r['kind'] == 'result']
        self.assertTrue(row['valid'])
        return row

    def test_init_team_all_validates_every_class(self):
        # Helpers on every CPU initialize and check; three timed workers run.
        self.run_case('--init-team', 'all', '--threads', '3', '--schedule', 'cyclic',
                      '--chunk-lines', '7', subset=True)
        self.run_case('--init-team', 'all', '--threads', '2', '--read-chains', '4',
                      subset=True)
        row = self.fake('--workload', 'gemv', '--format', 'int8', '--mib', '1',
                        '--passes', '2', '--threads', '1', '--init-team', 'all')
        self.assertEqual(row['init_team'], 'all')

    def test_core_selection_chase_and_telemetry(self):
        probe = self.fake('--workload', 'read', '--mib', '1', '--passes', '1', '--threads', '1')
        m = probe['allowed_cpus'] // 4          # fake cores on this host
        self.assertGreaterEqual(m, 3)
        row = self.fake('--workload', 'read', '--mib', '32', '--passes', '8',
                        '--cores', '2', '--siblings', '2', '--init-team', 'all',
                        '--chase-core', str(m - 1), '--chase-mib', '8', '--cycles', '1')
        # Even spacing picks cores 0 and m//2; first siblings before second ones.
        half = m // 2
        self.assertEqual(row['cpus'], [0, 4 * half, 1, 4 * half + 1])
        self.assertEqual(row['timed_cores'], [0, half])
        self.assertEqual((row['siblings'], row['init_team']), (2, 'all'))
        self.assertEqual(row['team_threads'], probe['allowed_cpus'] - 1)
        self.assertEqual(len(row['telemetry']), 5)
        for t in row['telemetry']:
            self.assertGreaterEqual(t['finish_spread_seconds'], 0)
            self.assertLessEqual(t['worker_seconds_min'], t['worker_seconds_median'])
            self.assertLessEqual(t['worker_seconds_median'], t['worker_seconds_max'])
            for key in ('minor_faults', 'major_faults', 'voluntary_switches',
                        'involuntary_switches', 'tsc_GHz', 'cycles_GHz_median'):
                self.assertIn(key, t)
        self.assertIn('cycles_status', row)
        chase = row['chase']
        self.assertEqual((chase['cpu'], chase['core']), (4 * (m - 1), m - 1))
        self.assertEqual(len(chase['samples']), 5)
        self.assertTrue(any(s['batches'] > 0 and s['ns_median'] > 0
                            for s in chase['samples']))
        alone = self.fake('--workload', 'chase', '--chase-core', '0', '--chase-mib', '8',
                          '--chase-ms', '20')
        self.assertEqual(alone['workload'], 'chase')
        self.assertTrue(all(s['batches'] > 0 for s in alone['chase']['samples']))
        # Chase core inside the timed set, too many cores or siblings: refused.
        for bad in [('--cores', str(m), '--chase-core', str(m - 1)),
                    ('--cores', str(m + 1)), ('--cores', '1', '--siblings', '5')]:
            self.fake('--workload', 'read', '--mib', '1', '--passes', '1', *bad, ok=False)

    def test_gemv_formats_shapes_and_accounting(self):
        # Each run checks every row against the benchmark's scalar reference.
        # Partial row groups and cyclic worker partitions exercise cleanup.
        for fmt, width in [('fp32', 4), ('int8', 1), ('fp16', 2)]:
            for columns, streams, block, unroll, threads in [(4096, 1, 0, 1, 1),
                                                            (11008, 8, 256, 8, 1),
                                                            (4096, 2, 1024, 2, 0)]:
                with self.subTest(format=fmt, columns=columns):
                    result = subprocess.run(
                        [str(self.binary), '--workload', 'gemv', '--format', fmt,
                         '--columns', str(columns), '--row-streams', str(streams),
                         '--column-block', str(block), '--unroll', str(unroll),
                         '--mib', '1', '--passes', '2', '--repeats', '5',
                         '--threads', str(threads), '--schedule', 'cyclic',
                         '--chunk-lines', '5000', '--pf0', '8', '--pf1', '64'],
                        text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                        timeout=45)
                    self.assertEqual(result.returncode, 0, result.stderr)
                    records = [json.loads(s) for s in result.stdout.splitlines()]
                    row, = [r for r in records if r['kind'] == 'result']
                    self.assertEqual(row['workload'], 'gemv')
                    self.assertEqual(row['format'], fmt)
                    self.assertTrue(row['valid'])
                    self.assertEqual(row['columns'], columns)
                    self.assertEqual(row['samples'], 5)
                    matrix_bytes = row['rows'] * columns * width
                    self.assertGreaterEqual(matrix_bytes, 1024 * 1024)
                    self.assertLess(matrix_bytes, 1024 * 1024 + columns * width)
                    self.assertEqual(row['logical_bytes'], matrix_bytes * 2)
                    self.assertEqual(row['scale_bytes'], row['rows'] * 4
                                     if fmt == 'int8' else 0)
                    rates = sorted(row['logical_bytes'] / t['seconds'] / 1e9
                                   for t in row['timings'])
                    self.assertAlmostEqual(row['median_GBs'], rates[2], places=5)
                    self.assertAlmostEqual(row['median_GFLOPs'], rates[2] * 2 / width,
                                           places=5)

    def test_gemv_sweep_contract(self):
        result = subprocess.run(['sh', str(HERE / 'sweep.sh'), 'gemv-plan'],
                                text=True, stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE)
        self.assertEqual(result.returncode, 0, result.stderr)
        configs = []
        for i, line in enumerate(result.stdout.splitlines(), 1):
            words = shlex.split(line)
            self.assertEqual(words[:2], ['CASE', str(i)])
            c = dict(zip(words[2::2], words[3::2]))
            self.assertEqual((c['--mib'], c['--passes'], c['--repeats']),
                             ('2048', '32', '5'))
            self.assertEqual(c['--placement'], 'spread')
            configs.append(c)
        self.assertGreater(len(configs), 0)
        self.assertLess(len(configs) * 90 + 120, 90 * 60)
        self.assertEqual(configs[0]['--workload'], 'read')
        for fmt in ['fp32', 'int8', 'fp16']:
            group = [c for c in configs if c['--workload'] == 'gemv'
                     and c['--format'] == fmt]
            self.assertEqual({c['--threads'] for c in group}, {'60', '120', '180', '240'})
            self.assertEqual({c['--columns'] for c in group}, {'4096', '11008'})
            for key in ['--row-streams', '--column-block', '--pages', '--unroll']:
                self.assertGreater(len({c[key] for c in group}), 1, (fmt, key))
            self.assertTrue(any(c['--pf0'] == '0' for c in group))
            self.assertTrue(any(c['--pf1'] == '0' for c in group))
            # Every memory/prefetch setting has an earlier plain-read control.
            keys = ['--threads', '--pf0', '--pf1', '--pages', '--unroll']
            for c in group:
                earlier = configs[:configs.index(c)]
                self.assertTrue(any(r['--workload'] == 'read' and
                                    all(r[k] == c[k] for k in keys) for r in earlier))

    def test_second_sweep_budget_and_calibration(self):
        result = subprocess.run(['sh', str(HERE / 'sweep.sh'), 'second-plan'],
                                check=True, text=True, stdout=subprocess.PIPE)
        cases = result.stdout.splitlines()
        self.assertEqual(len(cases), 58)
        self.assertLess(len(cases) * 90 + 120, 90 * 60)
        configs = []
        for i, case in enumerate(cases, 1):
            words = shlex.split(case)
            self.assertEqual(words[:2], ['CASE', str(i)])
            configs.append(dict(zip(words[2::2], words[3::2])))
        self.assertEqual([c['--workload'] for c in configs[:3]], ['triad'] * 3)
        for i in range(0, 18, 3):
            self.assertEqual([(c['--mib'], c['--passes']) for c in configs[i:i+3]],
                             [('256', '8'), ('2048', '8'), ('2048', '32')])
        for c in configs[18:]:
            self.assertEqual((c['--mib'], c['--passes']), ('2048', '32'))
            self.assertNotEqual(c['--workload'], 'all')

    def test_third_sweep_budget_and_controls(self):
        result = subprocess.run(['sh', str(HERE / 'sweep.sh'), 'third-plan'],
                                check=True, text=True, stdout=subprocess.PIPE)
        cases = result.stdout.splitlines()
        self.assertEqual(len(cases), 58)
        self.assertLess(len(cases) * 90 + 120, 90 * 60)
        configs = []
        for i, case in enumerate(cases, 1):
            words = shlex.split(case)
            self.assertEqual(words[:2], ['CASE', str(i)])
            c = dict(zip(words[2::2], words[3::2]))
            configs.append(c)
            self.assertEqual((c['--mib'], c['--passes'], c['--repeats']),
                             ('2048', '32', '5'))
            self.assertEqual(c['--placement'], 'spread')
            self.assertNotEqual(c['--workload'], 'all')
        self.assertEqual([c['--workload'] for c in configs[:6]],
                         ['triad', 'read', 'write', 'copy', 'rmw', 'stencil'])
        self.assertEqual(configs[:6], configs[-6:])
        self.assertEqual((configs[0]['--threads'], configs[0]['--pf0'],
                          configs[0]['--pf1']), ('60', '8', '64'))
        for start, workload in zip(range(6, 26, 4),
                                   ['read', 'copy', 'triad', 'rmw', 'stencil']):
            group = configs[start:start+4]
            self.assertEqual([c['--workload'] for c in group], [workload] * 4)
            self.assertEqual([(c['--threads'], c['--pf0'], c['--pf1']) for c in group],
                             [('60', '16', '128'), ('60', '32', '256'),
                              ('120', '16', '128'), ('120', '32', '256')])
        reference = configs[26]
        self.assertEqual(reference, configs[51])
        self.assertEqual(reference['--threads'], '120')
        for c, keys in zip(configs[27:38],
                           [{'--prefetch'}, {'--pf0', '--pf1'}, {'--pf0', '--pf1'},
                            {'--pages'}, {'--schedule'}, {'--chunk-lines'},
                            {'--evict'}, {'--prefetch'}, {'--store'}, {'--store'},
                            {'--offset-lines'}]):
            changed = {k for k in reference.keys() | c.keys()
                       if reference.get(k) != c.get(k)}
            self.assertEqual(changed, keys)
        self.assertEqual([c['--evict'] for c in configs[46:51]],
                         ['none', 'l2', 'none', 'l2', 'both'])


class AddressPhaseSchedules(unittest.TestCase):
    """S15-30 (bandwidth P2): schedules that change only the order in which
    whole chunks are visited, with initialization ownership fixed separately."""
    LINES, THREADS, CHUNK, PCHUNK = 16384, 5, 1000, 500

    @classmethod
    def setUpClass(cls):
        MemoryBandwidth.setUpClass.__func__(cls)

    def trace(self, schedules, init):
        result = subprocess.run(
            [str(self.binary), '--trace', '1', '--mib', '1', '--threads', str(self.THREADS),
             '--chunk-lines', str(self.CHUNK), '--permute-lines', str(self.PCHUNK),
             '--schedule', schedules, '--init-schedule', init],
            text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=30)
        self.assertEqual(result.returncode, 0, result.stderr)
        out = {}
        for line in result.stdout.splitlines():
            row = json.loads(line)
            if row.get('kind') == 'trace':
                key = (row['role'], row['schedule'])
                out.setdefault(key, {})[row['worker']] = [tuple(r) for r in row['ranges']]
        return out

    def chunks(self, size):
        return [(lo, min(lo + size, self.LINES)) for lo in range(0, self.LINES, size)]

    def test_each_schedule_visits_every_line_exactly_once(self):
        t = self.trace('block,cyclic,rotate,permute', 'block')
        T, C = self.THREADS, self.chunks(self.CHUNK)
        timed = {s: t[('timed', s)] for s in ['block', 'cyclic', 'rotate', 'permute']}
        for s, workers in timed.items():
            self.assertEqual(sorted(workers), list(range(T)), s)
            flat = sorted(r for w in workers.values() for r in w)
            pos = 0
            for lo, hi in flat:
                self.assertEqual(lo, pos, s)
                self.assertGreater(hi, lo, s)
                pos = hi
            self.assertEqual(pos, self.LINES, s)
        for w in range(T):
            lo, end = self.LINES * w // T, self.LINES * (w + 1) // T
            self.assertEqual(timed['block'][w],
                             [(x, min(x + self.CHUNK, end)) for x in range(lo, end, self.CHUNK)])
            cyc = C[w::T]
            self.assertEqual(timed['cyclic'][w], cyc)
            j0 = w * len(cyc) // T
            self.assertEqual(timed['rotate'][w], cyc[j0:] + cyc[:j0])
        self.assertTrue(any(timed['rotate'][w] != timed['cyclic'][w] for w in range(T)))
        P = self.chunks(self.PCHUNK)
        dealt = [None] * len(P)
        for w in range(T):
            for n, r in enumerate(timed['permute'][w]):
                dealt[w + n * T] = r
        self.assertEqual(sorted(dealt), P)
        self.assertNotEqual(dealt, P)
        for s in timed:
            self.assertEqual(t[('init', s)], timed['block'], s)

    def test_same_initialization_follows_each_timed_schedule(self):
        t = self.trace('cyclic,permute', 'same')
        for s in ['cyclic', 'permute']:
            self.assertEqual(t[('init', s)], t[('timed', s)])
        t = self.trace('block,rotate', 'cyclic')
        cyclic = self.trace('cyclic', 'same')[('timed', 'cyclic')]
        self.assertEqual(t[('init', 'block')], cyclic)
        self.assertEqual(t[('init', 'rotate')], cyclic)

    def test_one_allocation_runs_every_schedule_with_validation(self):
        result = subprocess.run(
            [str(self.binary), '--mib', '1', '--passes', '3', '--repeats', '5',
             '--threads', str(self.THREADS), '--chunk-lines', str(self.CHUNK),
             '--permute-lines', str(self.PCHUNK), '--schedule', 'block,cyclic,rotate,permute',
             '--init-schedule', 'block', '--pages', 'huge'],
            text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=60)
        self.assertEqual(result.returncode, 0, result.stderr)
        records = [json.loads(s) for s in result.stdout.splitlines()]
        configs = [r for r in records if r['kind'] == 'config']
        self.assertEqual(len(configs), 1)
        self.assertEqual(configs[0]['schedules'], ['block', 'cyclic', 'rotate', 'permute'])
        self.assertEqual(configs[0]['init_schedule'], 'block')
        rows = [r for r in records if r['kind'] == 'result']
        self.assertEqual(sorted((r['workload'], r['schedule']) for r in rows),
                         sorted((w, s) for w in ['read', 'write', 'copy', 'triad', 'rmw', 'stencil']
                                for s in ['block', 'cyclic', 'rotate', 'permute']))
        for r in rows:
            self.assertTrue(r['valid'])
            self.assertEqual(r['init_schedule'], 'block')
            self.assertEqual(r['chunk_lines'], self.PCHUNK if r['schedule'] == 'permute' else self.CHUNK)
            self.assertEqual(len(r['timings']), 5)

    def test_invalid_schedule_options(self):
        for options in [('--schedule', 'bogus'), ('--schedule', 'block,block'),
                        ('--schedule', 'block,cyclic,rotate,permute,block'),
                        ('--schedule', 'block,'), ('--init-schedule', 'bogus'),
                        ('--permute-lines', '0'), ('--trace', '2'),
                        ('--workload', 'gemv', '--schedule', 'rotate')]:
            result = subprocess.run([str(self.binary), '--mib', '1', *options],
                                    stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=10)
            self.assertNotEqual(result.returncode, 0, options)

    def plan(self, *phase):
        result = subprocess.run(['sh', str(HERE / 'sweep.sh'), *phase], text=True,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        self.assertEqual(result.returncode, 0, result.stderr)
        configs = []
        for i, line in enumerate(result.stdout.splitlines(), 1):
            words = shlex.split(line)
            self.assertEqual(words[:2], ['CASE', str(i)])
            c = dict(zip(words[2::2], words[3::2]))
            self.assertEqual((c['--passes'], c['--repeats'], c['--placement'], c['--pages'],
                              c['--store'], c['--chunk-lines'], c['--permute-lines']),
                             ('32', '5', 'spread', 'huge', 'ngo', '4096', '32768'))
            configs.append(c)
        return configs

    def alarms(self, configs):
        return sum(90 * len(c['--schedule'].split(',')) for c in configs)

    def test_p2_session_cases_and_budget(self):
        c = self.plan('p2-plan')
        four = 'block,cyclic,rotate,permute'
        self.assertEqual([(x['--workload'], x['--threads'], x['--pf0'], x['--pf1'],
                           x['--schedule'], x['--init-schedule'], x['--mib']) for x in c],
                         [('read', '120', '8', '64', four, 'block', '2048'),
                          ('triad', '120', '8', '64', four, 'block', '2048'),
                          ('triad', '60', '16', '128', 'block,cyclic', 'block', '2048'),
                          ('triad', '120', '8', '64', 'block,cyclic', 'cyclic', '2048')])
        self.assertLessEqual(self.alarms(c) + 120, 20 * 60)

    def test_p2_confirmation_of_a_surviving_pair(self):
        for args, base in [(('read120', 'rotate'), ('read', '120', '8', '64')),
                           (('triad120', 'permute'), ('triad', '120', '8', '64')),
                           (('triad60', 'cyclic'), ('triad', '60', '16', '128'))]:
            c = self.plan('p2-confirm-plan', *args)
            pair = 'block,' + args[1]
            self.assertEqual([(x['--workload'], x['--threads'], x['--pf0'], x['--pf1'])
                              for x in c], [base] * 3)
            self.assertEqual([(x['--schedule'], x['--init-schedule'], x['--mib']) for x in c],
                             [(pair, 'block', '2048'), (pair, args[1], '2048'),
                              (pair, 'block', '1536')])
            self.assertLessEqual(self.alarms(c) + 120, 11 * 60)
        result = subprocess.run(['sh', str(HERE / 'sweep.sh'), 'p2-confirm-plan', 'read120', 'block'],
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        self.assertNotEqual(result.returncode, 0)


if __name__ == '__main__':
    if os.name == 'nt':
        tc = PROJECT / '.work/_shared/toolchain'
        env = os.environ.copy()
        env['PATH'] = str(tc / 'cygwin/bin') + os.pathsep + env.get('PATH', '')
        script = subprocess.check_output([str(tc / 'cygwin/bin/cygpath.exe'),
                                          '-u', str(Path(__file__))], text=True).strip()
        sys.exit(subprocess.call([str(tc / 'cygwin/bin/python3.12.exe'), script], env=env))
    unittest.main()
