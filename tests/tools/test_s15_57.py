"""S15-57 breadth suites: every program has source, version, licence, build status and a verified output.

The manifest is written by tools/s15_57.py (inventory, build, collect) into the shared area, outside git.
Breadth check only: these suites are never used to tune GCC-KNC.
"""
import json
import os
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'tools'))
import s15_57  # noqa: E402

MANIFEST = Path(os.environ.get('S15_57_MANIFEST', ROOT.parent / '_shared/S15-57/manifest.json'))


def program(**changes):
    record = dict(suite='tsvc2', name='s000', category='control',
                  builds={c: dict(status='built', binary='x') for c in s15_57.SERIAL_CONFIGS},
                  verified={c: 'pass' for c in s15_57.SERIAL_CONFIGS},
                  check='per-loop checksum, fpcmp vs GCC 5.1.1')
    record.update(changes)
    return record


def manifest(*programs, **suite_changes):
    suite = dict(source_url='https://example.invalid/tsvc', version='abc', licence='NCSA')
    suite.update(suite_changes)
    return dict(suites={'tsvc2': suite}, programs=list(programs))


class CheckerTest(unittest.TestCase):
    def test_complete_record_passes(self):
        self.assertEqual(s15_57.check_manifest(manifest(program())), [])

    def test_missing_suite_fields_fail(self):
        for field in ('source_url', 'version', 'licence'):
            problems = s15_57.check_manifest(manifest(program(), **{field: ''}))
            self.assertTrue(any(field in p for p in problems), field)

    def test_missing_build_status_fails(self):
        builds = {c: dict(status='built', binary='x') for c in s15_57.SERIAL_CONFIGS[1:]}
        self.assertTrue(s15_57.check_manifest(manifest(program(builds=builds))))

    def test_failed_build_needs_a_reason(self):
        builds = {c: dict(status='built', binary='x') for c in s15_57.SERIAL_CONFIGS}
        builds[s15_57.SERIAL_CONFIGS[1]] = dict(status='failed')
        self.assertTrue(s15_57.check_manifest(manifest(program(builds=builds))))

    def test_unverified_or_wrong_output_fails(self):
        for state in ('pending', 'fail', None):
            verified = {c: 'pass' for c in s15_57.SERIAL_CONFIGS}
            verified[s15_57.SERIAL_CONFIGS[1]] = state
            self.assertTrue(s15_57.check_manifest(manifest(program(verified=verified))), state)

    def test_held_out_programs_are_refused(self):
        for name in ('adi', 'durbin', 'smallpt', 'bzip2', 'md', 'fftw'):
            self.assertTrue(s15_57.check_manifest(manifest(program(name=name))), name)

    def test_empty_suite_fails(self):
        self.assertTrue(s15_57.check_manifest(manifest()))


class GraphiteArmTest(unittest.TestCase):
    def graphite_program(self, changed, verified_graphite):
        builds = {c: dict(status='built', binary='x') for c in s15_57.SERIAL_CONFIGS + s15_57.GRAPHITE_CONFIGS}
        verified = {c: 'pass' for c in s15_57.SERIAL_CONFIGS}
        verified.update({c: verified_graphite for c in s15_57.GRAPHITE_CONFIGS})
        return program(builds=builds, verified=verified, graphite=dict(nests=2, binary_differs=changed, changed=changed))

    def test_unchanged_program_needs_no_run(self):
        self.assertEqual(s15_57.check_manifest(manifest(self.graphite_program(False, None))), [])

    def test_changed_program_needs_verified_outputs(self):
        self.assertTrue(s15_57.check_manifest(manifest(self.graphite_program(True, None))))
        self.assertEqual(s15_57.check_manifest(manifest(self.graphite_program(True, 'pass'))), [])

    def test_graphite_build_status_required(self):
        record = self.graphite_program(False, None)
        del record['builds'][s15_57.GRAPHITE_CONFIGS[1]]
        self.assertTrue(s15_57.check_manifest(manifest(record)))


class ValidationTrapTest(unittest.TestCase):
    """Lead note 2026-11-19 14:58: what each check really reads."""

    def setUp(self):
        sys.path.insert(0, str(ROOT / 'tools/s15_57'))
        import s15_57_collect
        self.c = s15_57_collect

    def test_bots_status_word_is_parsed_whole(self):
        ok = dict(stdout=['Program = fib', 'Verification        = successful'])
        bad = dict(stdout=['Verification        = UNSUCCESSFUL'])
        self.assertTrue(self.c.bots_successful(ok))
        self.assertFalse(self.c.bots_successful(bad))
        self.assertFalse(self.c.bots_successful(dict(stdout=['Verification = Not requested'])))

    def test_printed_failure_with_exit_zero_fails(self):
        p = dict(suite='rodinia', outputs=['result.txt'])
        run = dict(exit=0, timeout=False, stdout=['error opening a db'], stderr=[], kept={'result.txt': 10})
        self.assertFalse(self.c.suite_check(p, [run]))
        run.update(stdout=['Computation Done'])
        self.assertTrue(self.c.suite_check(p, [run]))

    def test_empty_or_missing_output_fails(self):
        p = dict(suite='polybench', outputs=['arrays.bin'])
        for kept in ({'arrays.bin': 0}, {'arrays.bin': None}, {}):
            run = dict(exit=0, timeout=False, stdout=[], stderr=[], kept=kept)
            self.assertFalse(self.c.suite_check(p, [run]), kept)

    def test_tsvc_reduction_result_is_compared_at_full_precision(self):
        p = dict(binary_key='tsvc2.all', name='s311')
        line = 's311	     0.500	%f	%a	%a'
        same = 1.0 + 2 ** -20  # differs below %f's six decimals
        runs = {('tsvc2.all', 'a'): [dict(stdout=[line % (1.0, 1.0, 2.5)])],
                ('tsvc2.all', 'b'): [dict(stdout=[line % (1.0, 1.0, 2.5)])],
                ('tsvc2.all', 'c'): [dict(stdout=[line % (1.0, 1.0, 9.5)])],
                ('tsvc2.all', 'd'): [dict(stdout=[line % (same, same, 2.5)])]}
        line = line.replace('%f', '%s')
        self.assertTrue(self.c.tsvc_agrees(p, runs, 'a', 'b', [0.0, 0.0]))
        self.assertFalse(self.c.tsvc_agrees(p, runs, 'a', 'c', [0.0, 1e-3]))  # checksum equal, reduction differs
        self.assertFalse(self.c.tsvc_agrees(p, runs, 'a', 'd', [0.0, 0.0]))

    # Card round 1 (2026-11-22) found these check faults; each made a correct run fail.
    def test_zero_error_report_is_not_a_failure(self):
        run = dict(stdout=['relative error=0.000000e+00', 'Verification        = successful'], stderr=[])
        self.assertFalse(self.c.failure_text(run))  # BOTS fft
        self.assertTrue(self.c.failure_text(dict(stdout=['relative error=1.5e-03'], stderr=[])))

    def test_llvm_reference_holds_stderr_too(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            ref = Path(d, 'linpack.reference_output')
            ref.write_text('Rolled Single Precision Linpack\nnorm 1.5\nexit 0\n')
            p = dict(reference=str(ref), hash=False, tol=[0.0, 1e-4])
            run = dict(stdout=[], stderr=['Rolled Single Precision Linpack', 'norm 1.5'], exit=0)
            self.assertTrue(self.c.llvm_verified(p, run))
            run['stderr'] = ['Rolled Single Precision Linpack', 'norm 2.5']
            self.assertFalse(self.c.llvm_verified(p, run))

    def test_rerun_supersedes_earlier_runs_and_capped_stdout_keeps_its_tail(self):
        import tempfile
        block = ('S15B key=bots.concom cfg=gcc-knc-O2\nS15T ns=5 exit=0 timeout=0\nS15O-BEGIN\n%s\n\nS15O-END\n%s'
                 'S15E-BEGIN\n\nS15E-END\nS15X key=bots.concom cfg=gcc-knc-O2\n')
        with tempfile.TemporaryDirectory() as d:
            Path(d, 'r1-bots-x1.out').write_text(block % ('Adding node 1', ''))
            Path(d, 'y-r1-bots-x1.out').write_text(block % ('Adding node 1', 'S15O-TAIL\nVerification        = successful\n'
                                                                             'S15O-TAIL-END\n'))
            runs, _ = self.c.parse(sorted(Path(d).glob('*.out')))
        have = runs[('bots.concom', 'gcc-knc-O2')]
        self.assertEqual(len(have), 1)
        self.assertTrue(self.c.bots_successful(have[0]))

    def test_knc_openmp_job_stages_libgomp(self):
        import s15_57_stage as st
        unit = dict(binary_key='rodinia.bfs', inputs=[], builds={c: dict(binary='/x/%s' % c) for c in s15_57.CONFIGS})
        names = [n for _, n in st.unit_files(unit, list(s15_57.OMP_CONFIGS))]
        self.assertIn('libgomp.so.1', names)
        self.assertNotIn('libgomp.so.1', [n for _, n in st.unit_files(unit, list(s15_57.SERIAL_CONFIGS))])

    def test_tsvc_build_copy_prints_hex_and_reduction(self):
        text = (s15_57.OUT / 'build/tsvc2-src/tsvc.c')
        if not text.is_file():
            self.skipTest('TSVC build copy not made on this host')
        source = text.read_text()
        self.assertIn(s15_57.TSVC_PRINT[1], source)
        self.assertIn('s15_dummy_s', (s15_57.OUT / 'build/tsvc2-src/dummy.c').read_text())


class CardDriverTest(unittest.TestCase):
    """The card runs BusyBox 1.19.4: it rejects head -c and od -A, and has no timeout, stat or base64
    (docs/card-run.md; S15-63 lost every shown stdout to 'head: invalid option -c')."""
    REJECTED = [r'\bhead\s+-c', r'\bhead\s+-\d', r'\btail\s+-c', r'\bod\s+-A', r'(^|[;|&(]\s*)timeout\s',
                r'\bstat\s', r'\bbase64\b', r'\bsleep\s+\d*\.\d', r'\bsed\s+-i', r'\breadlink\s+-f', r'--\w']

    def test_driver_uses_only_busybox_forms(self):
        import re
        text = (ROOT / 'tools/s15_57/driver.sh').read_text()
        code = [l.split('#', 1)[0] for l in text.splitlines() if not l.lstrip().startswith('#')]
        found = [(l.strip(), p) for l in code for p in self.REJECTED if re.search(p, l)]
        self.assertEqual(found, [])


class PackTest(unittest.TestCase):
    """card_run --pack (S15-81): only compute-bound serial programs share the card; memory-heavy stay exclusive."""

    def unit(self, suite, name, key=None):
        return dict(suite=suite, name=name, binary_key=key or '%s.%s' % (suite, name))

    def test_memory_heavy_and_openmp_units_stay_exclusive(self):
        sys.path.insert(0, str(ROOT / 'tools/s15_57'))
        import s15_57_classes
        self.c = s15_57_classes
        memory =[self.unit('polybench', 'ludcmp'), self.unit('polybench', 'gemm'), self.unit('tsvc2', 's000', 'tsvc2.all'),
                  self.unit('rodinia', 'lavaMD'), self.unit('bots', 'sort'), self.unit('llvm', 'x', 'llvm.Shootout.heapsort'),
                  self.unit('llvm', 'x', 'llvm.New.unclassified')]
        for unit in memory:
            self.assertEqual(self.c.card_class(unit)[0], self.c.MEMORY, unit)
        self.assertEqual(self.c.card_class(self.unit('embench', 'crc32'), omp=True)[0], self.c.MEMORY)
        for unit in (self.unit('embench', 'crc32'), self.unit('polybench', 'jacobi-1d'), self.unit('bots', 'nqueens'),
                     self.unit('llvm', 'x', 'llvm.Misc.pi')):
            cls, reason = self.c.card_class(unit)
            self.assertEqual(cls, self.c.COMPUTE, unit)
            self.assertTrue(reason)

    def test_driver_runs_in_the_current_directory_when_packed(self):
        import shutil
        import subprocess
        import tempfile
        sh = shutil.which('sh')
        if sh is None:
            self.skipTest('no POSIX sh on this host')
        with tempfile.TemporaryDirectory() as staged, tempfile.TemporaryDirectory() as job:
            shutil.copy(ROOT / 'tools/s15_57/driver.sh', staged)
            Path(job, 'p.plan').write_text('cmp|x|a|b|stdout|text|0|0\ndrop|x\n')
            out = subprocess.run([sh, str(Path(staged, 'driver.sh')), 'p.plan', 'here'], cwd=job,
                                 capture_output=True, text=True, timeout=60).stdout
            self.assertIn('S15F key=x ref=a cfg=b file=stdout', out)  # the plan was read in the job's directory

    def test_pack_deadline_covers_every_wave_at_its_slowest_limit(self):
        # pack-1 (2026-11-21): a 4x-low guess in wave 1 pushed the pack past a deadline of 3x its estimate
        sys.path.insert(0, str(ROOT / 'tools/s15_57'))
        import s15_57_stage as st
        run = 'run|k|c|b|-|-|-|0|0|%d|'

        def job(limit, seconds=1.0):
            return dict(lines=[run % limit] * 3, seconds=seconds)
        jobs = [job(3600)] + [job(300)] * (st.PACK_K - 1) + [job(300, 50.0)] * 5
        self.assertEqual(st.pack_deadline(jobs), 3 * 3600 + 3 * 300 + 600)
        self.assertEqual(st.pack_wall(jobs), 1.0 + 50.0)

    def test_staged_pack_manifests_are_accepted_by_card_run(self):
        from importlib.machinery import SourceFileLoader
        card = s15_57.OUT / 'card'
        packs = sorted(card.glob('*.pack')) if card.is_dir() else []
        if not packs:
            self.skipTest('no packed staging on this host')
        # this branch predates S15-81: use the card_run that has --pack (the checkout this worktree belongs to)
        for i, runner in enumerate((ROOT / 'tools/card_run', ROOT.parents[1] / 'tools/card_run')):
            card_run = SourceFileLoader('card_run_s15_57_%d' % i, str(runner)).load_module() if runner.is_file() else None
            if hasattr(card_run, 'pack_manifest'):
                break
        else:
            self.skipTest('no card_run with --pack here')
        for path in packs:
            names = card_run.pack_manifest(path)
            listed = {Path(l).name for l in (card / (path.stem + '.list')).read_text().split()}
            for line in path.read_text().splitlines():
                name, _, command, links = line.split('|')
                self.assertEqual(command, '/bin/sh driver.sh %s.plan here' % name)
                self.assertLessEqual({l.split(':')[0] for l in links.split()}, listed, name)
            self.assertTrue(names)


class CollectEntryTest(unittest.TestCase):
    """External review 2026-11-22, through collect_outputs (the collector's normal entry point)."""

    def setUp(self):
        import tempfile
        sys.path.insert(0, str(ROOT / 'tools/s15_57'))
        import s15_57_collect
        self.c = s15_57_collect
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.saved = (s15_57.OUT, s15_57.MANIFEST)
        s15_57.OUT, s15_57.MANIFEST = self.dir, self.dir / 'manifest.json'

    def tearDown(self):
        s15_57.OUT, s15_57.MANIFEST = self.saved
        self.tmp.cleanup()

    def prog(self, suite, name, **kw):
        record = s15_57.program(suite, name, suite, [], **kw)
        record.update(binary_key='%s.%s' % (suite, name.replace('/', '.')), verified={}, times={},
                      builds={c: dict(status='built', binary='x') for c in record['configs']})
        return record

    def ref(self, text):
        path = self.dir / ('ref%d' % len(list(self.dir.glob('ref*'))))
        path.write_text(text)
        return str(path)

    @staticmethod
    def launch(key, cfg, ns=10 ** 9, out=(), err=(), code=0):
        return ('S15B key=%s cfg=%s\nS15T ns=%d exit=%d timeout=0\nS15O-BEGIN\n%s\n\nS15O-END\nS15E-BEGIN\n%s\n\nS15E-END\n'
                'S15X key=%s cfg=%s\n' % (key, cfg, ns, code, '\n'.join(out), '\n'.join(err), key, cfg))

    def collect(self, programs, files):
        s15_57.write_manifest(programs)
        paths = []
        for name, text in files.items():
            paths.append(self.dir / name)
            paths[-1].write_text(text)
        self.c.collect_outputs(paths)
        data = json.loads((self.dir / 'manifest.json').read_text())
        return {p['binary_key']: p for p in data['programs']}, json.loads((self.dir / 'report.json').read_text())

    def test_non_finite_values_and_bit_exact_signed_zero(self):
        progs = [self.prog('llvm', 'A/inf', reference=self.ref('1.0\nexit 0\n'), tol=[0.0, 1e-3], show=True),
                 self.prog('llvm', 'A/neg', reference=self.ref('-inf\nexit 0\n'), tol=[0.0, 1e-3], show=True),
                 self.prog('llvm', 'A/zero', reference=self.ref('0.0\nexit 0\n'), tol=[0.0, 0.0], show=True)]
        text = self.launch('llvm.A.inf', 'gcc-knc-O2', out=['inf']) + self.launch('llvm.A.neg', 'gcc-knc-O2', out=['inf'])
        text += self.launch('llvm.A.zero', 'gcc-knc-O2', out=['-0.0'])
        got, _ = self.collect(progs, {'r1-llvm-1.out': text})
        for key in ('llvm.A.inf', 'llvm.A.neg', 'llvm.A.zero'):
            self.assertEqual(got[key]['verified']['gcc-knc-O2'], 'fail', key)

    def test_llvm_oracle_and_graphite_check_read_the_same_output(self):
        # one observed output (stderr, then stdout) for both the reference check and Graphite's exact check
        p = self.prog('llvm', 'B/two', reference=self.ref('result 1\nexit 0\n'), tol=[0.0, 0.0], show=True)
        p['graphite'] = dict(nests=1, changed=True)
        for c in s15_57.GRAPHITE_CONFIGS:
            p['builds'][c] = dict(status='built', binary='x')
        text = self.launch('llvm.B.two', 'gcc-knc-O3', out=['result 1'])
        text += self.launch('llvm.B.two', 'gcc-knc-O3-graphite', out=['result 1'], err=['note'])
        got, _ = self.collect([p], {'g1-llvm-1.out': text})
        self.assertEqual(got['llvm.B.two']['verified']['gcc-knc-O3'], 'pass')
        self.assertEqual(got['llvm.B.two']['verified']['gcc-knc-O3-graphite'], 'fail')  # stderr differs

    def test_every_output_file_needs_its_own_comparison(self):
        p = self.prog('rodinia', 'two', outputs=['a.txt', 'b.txt'], tol=[0.0, 0.0])
        files = {}
        for rnd in ('r1', 'r2'):
            text = ''.join(self.launch('rodinia.two', c) for c in s15_57.SERIAL_CONFIGS)
            text = text.replace('S15X', 'S15K kept file=a.txt bytes=4\nS15K kept file=b.txt bytes=4\nS15X')
            text += 'S15F key=rodinia.two ref=gcc-5.1.1-O2 cfg=gcc-knc-O2 file=a.txt\nS15C pass identical\n' * 2
            files = {'%s-rodinia-1.out' % rnd: text}
        got, _ = self.collect([p], files)
        self.assertEqual(got['rodinia.two']['verified']['gcc-knc-O2'], 'fail')  # b.txt was never compared

    def test_rerun_comparisons_supersede_the_failed_original_comparisons(self):
        # The first OpenMP launch lacked libgomp. Its missing-output comparison must not
        # invalidate a later successful rerun of the same reference and candidate.
        reference, config = s15_57.OMP_CONFIGS
        p = self.prog('rodinia', 'bfs', outputs=['result.txt'], omp_args=[], tol=[0.0, 0.0])
        launches = ''.join(self.launch(p['binary_key'], cfg) for cfg in (reference, config))
        launches = launches.replace('S15X', 'S15K kept file=result.txt bytes=4\nS15X')
        comparison = ('S15F key=rodinia.bfs ref=%s cfg=%s file=result.txt\nS15C %%s\n'
                      % (reference, config))
        for old, new, expected in (('fail missing-output', 'pass identical', 'pass'),
                                   ('pass identical', 'fail token=0 a=1 b=2', 'fail')):
            with self.subTest(old=old, new=new):
                got, report = self.collect([p], {
                    'r1-rodinia-omp-x1.out': launches + comparison % old,
                    'y-r1-rodinia-omp-x1.out': launches + comparison % new,
                })
                self.assertEqual(got[p['binary_key']]['verified'][config], expected)
                if expected == 'pass':
                    self.assertEqual(report['configs'][config]['programs'], 1)

    def test_speedup_pairs_matched_rounds_and_report_has_three_summaries(self):
        progs = [self.prog('llvm', 'C/%s' % n, reference=self.ref('ok\nexit 0\n'), show=True) for n in 'xyz']
        progs.append(self.prog('tsvc2', 's000', binary_key='tsvc2.all'))
        files = {}
        for rnd in ('r1', 'r2', 'g1', 'g2'):
            text = ''
            for n, cand in (('x', 2), ('y', 1), ('z', 1)):
                text += self.launch('llvm.C.%s' % n, 'gcc-5.1.1-O2', ns=(10 if rnd[0] == 'r' else 5) * 10 ** 9, out=['ok'])
                if rnd[0] == 'r':
                    text += self.launch('llvm.C.%s' % n, 'gcc-knc-O2', ns=10 * 10 ** 9 // cand, out=['ok'])
            files['%s-llvm-1.out' % rnd] = text
        _, report = self.collect(progs, files)
        summary = report['configs']['gcc-knc-O2']
        speed = {r['name']: r['speedup'] for r in report['rows'] if r['config'] == 'gcc-knc-O2'}
        self.assertAlmostEqual(speed['C/x'], 2.0)  # r1/r1 and r2/r2 ratios, not 5 s over 5 s
        self.assertAlmostEqual(speed['C/y'], 1.0)
        for name in ('all', 'excluding_tsvc2', 'suite_vote'):
            self.assertIn(name, summary['summaries'])
        self.assertEqual((summary['verified'], summary['planned']), (3, 4))
        self.assertEqual(summary['below_0.95'], [])


class CardCompareTest(unittest.TestCase):
    """The card-side comparison (s15tool cmp) had the same non-finite and signed-zero faults as the collector."""

    def test_s15tool_compares_non_finite_values_and_signed_zero(self):
        import shutil
        import subprocess
        import tempfile
        cc = shutil.which('cc') or shutil.which('gcc')
        if cc is None:
            self.skipTest('no host C compiler')
        with tempfile.TemporaryDirectory() as d:
            tool = str(Path(d, 's15tool'))
            subprocess.run([cc, '-O2', str(ROOT / 'tools/s15_57/s15tool.c'), '-lm', '-o', tool], check=True)

            def same(a, b, abstol, reltol):
                Path(d, 'a').write_text(a + '\n')
                Path(d, 'b').write_text(b + '\n')
                out = subprocess.run([tool, 'cmp', 'text', abstol, reltol, str(Path(d, 'a')), str(Path(d, 'b'))],
                                     capture_output=True, text=True).stdout
                return 'S15C pass' in out
            self.assertFalse(same('1.0', 'inf', '0', '1e-3'))
            self.assertFalse(same('-inf', 'inf', '0', '1e-3'))
            self.assertTrue(same('inf', 'inf', '0', '0'))
            self.assertFalse(same('0.0', '-0.0', '0', '0'))
            self.assertTrue(same('0.0', '-0.0', '0', '1e-3'))
            self.assertTrue(same('1.0', '1.0005', '0', '1e-3'))


class ContractionOffTest(unittest.TestCase):
    """Lead 2026-11-22: the six round 1 mismatches rerun with -ffp-contract=off on both sides."""

    def test_both_sides_are_rebuilt_without_contraction_and_checked_like_round_1(self):
        for config in s15_57.FPC_VS_DONOR + s15_57.FPC_VS_O3:
            self.assertIn('-ffp-contract=off', s15_57.CONFIGS[config]['flags'])
        gram = dict(binary_key='polybench.gramschmidt', tol=[1e-08, 1e-06])
        self.assertEqual(s15_57.fpc_pairs(gram), [('gcc-5.1.1-O2-fpc', 'gcc-knc-O2-fpc', [1e-08, 1e-06], False),
                                                  ('gcc-5.1.1-O2-fpc', 'gcc-knc-phinix-fpc', [1e-08, 1e-06], False)])
        seidel = dict(binary_key='polybench.seidel-2d', tol=[1e-08, 1e-06])
        self.assertEqual(s15_57.fpc_pairs(seidel), [('gcc-knc-O3-fpc', 'gcc-knc-O3-graphite-fpc', [0.0, 0.0], True)])
        self.assertEqual(s15_57.fpc_pairs(dict(binary_key='polybench.gemm', tol=[0, 0])), [])


class ManifestTest(unittest.TestCase):
    def test_every_program_is_complete(self):
        self.assertTrue(MANIFEST.is_file(), 'no manifest at %s' % MANIFEST)
        data = json.loads(MANIFEST.read_text())
        self.assertEqual(set(data['suites']), set(s15_57.SUITES))
        problems = s15_57.check_manifest(data)
        self.assertEqual(problems, [], '\n'.join(problems[:40]))


if __name__ == '__main__':
    unittest.main()
