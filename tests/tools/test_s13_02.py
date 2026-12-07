"""Host checks for the S13-02 per-region density batch; no card execution."""
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
TOOLS = ROOT / 'tools/s13_02'


def load(name):
    spec = importlib.util.spec_from_file_location(name, TOOLS / (name + '.py'))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def run_text(program, config, rep, regions, outside, mark='Verification = SUCCESSFUL',
             status=0, total=True, close=True):
    """One launcher record: regions is {key: seconds}."""
    lines = ['S13_BEGIN ' + json.dumps(dict(program=program, config=config, rep=rep,
                                            threads=60, cores=60)), mark]
    for order, (key, seconds) in enumerate(regions.items()):
        lines.append('S13_REGION ' + json.dumps(dict(
            key=key, order=order, entry='GOMP_parallel', count=10,
            ns=int(seconds * 1e9), max_ns=1, threads=0)))
    spent = sum(regions.values())
    if total:
        lines.append('S13_TOTAL ' + json.dumps(dict(
            process_ns=int((spent + outside) * 1e9), region_ns=int(spent * 1e9),
            regions=len(regions), dropped=0, clock_ns=50)))
    if close:
        lines.append('S13_RUN ' + json.dumps(dict(
            wall_ns=int((spent + outside) * 1e9), status=status)))
    return '\n'.join(lines) + '\n'


# Region a is bandwidth-like (best at one per core), b needs four per core.
SHAPE = {'s1': dict(a=1.0, b=4.0), 's2': dict(a=1.2, b=2.4),
         's3': dict(a=1.4, b=2.1), 's4': dict(a=1.6, b=2.0),
         'c2': dict(a=0.9, b=5.0)}


def sweep(program='NPB-CG', shape=SHAPE, reps=3):
    return ''.join(run_text(program, config, rep, regions, 0.5)
                   for rep in range(reps) for config, regions in shape.items())


class Analyze(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.analyze = load('analyze')

    def test_parse_accepts_only_complete_verified_runs(self):
        a = self.analyze
        good = a.parse(run_text('NPB-CG', 's1', 0, dict(a=1.0), 0.5))
        self.assertEqual([r['ok'] for r in good], [True])
        self.assertEqual(good[0]['regions']['a']['count'], 10)
        for bad in (dict(status=1), dict(total=False), dict(close=False),
                    dict(mark='Verification = UNSUCCESSFUL'), dict(mark='noise')):
            with self.subTest(bad=bad):
                runs = a.parse(run_text('NPB-CG', 's1', 0, dict(a=1.0), 0.5, **bad))
                self.assertEqual([r['ok'] for r in runs], [False])
                self.assertTrue(runs[0]['cause'])

    def test_other_programs_have_their_own_marks(self):
        a = self.analyze
        for program, mark, wrong in (
                ('STREAM', 'Solution Validates: avg error less than 1.0e-13', 'Failed Validation'),
                ('HPCG', 'Final Summary::HPCG result is VALID with a GFLOP/s rating of=1', 'INVALID'),
                ('MilkyWay-Nbody', '<search_likelihood>-2357.2</search_likelihood>', 'nan')):
            self.assertTrue(a.parse(run_text(program, 's1', 0, dict(a=1.0), 0.5, mark=mark))[0]['ok'])
            self.assertFalse(a.parse(run_text(program, 's1', 0, dict(a=1.0), 0.5, mark=wrong))[0]['ok'])

    def test_gain_separates_one_setting_from_per_region(self):
        a = self.analyze
        gain = a.gain(a.times(a.parse(sweep())))
        self.assertAlmostEqual(gain['base_s'], 4.1)            # s4: 1.6 + 2.0 + 0.5
        self.assertEqual(gain['single'], 's3')                 # 1.4 + 2.1 + 0.5
        self.assertAlmostEqual(gain['single_s'], 4.0)
        self.assertAlmostEqual(gain['oracle_s'], 0.9 + 2.0 + 0.5)   # c2 for a, s4 for b
        self.assertEqual(gain['best'], dict(a='c2', b='s4'))
        density = a.gain(a.times(a.parse(sweep())), pool=a.DENSITY)
        self.assertAlmostEqual(density['oracle_s'], 1.0 + 2.0 + 0.5)
        self.assertEqual(density['best'], dict(a='s1', b='s4'))

    def test_failed_runs_do_not_enter_a_median(self):
        a = self.analyze
        text = sweep() + run_text('NPB-CG', 's4', 9, dict(a=0.001, b=0.001), 0.0, status=1)
        self.assertAlmostEqual(a.gain(a.times(a.parse(text)))['base_s'], 4.1)

    def test_missing_baseline_is_an_error(self):
        a = self.analyze
        with self.assertRaises(ValueError):
            a.gain(a.times(a.parse(sweep(shape={'s1': SHAPE['s1']}))))

    def test_replay_table_changes_only_regions_that_matter(self):
        a = self.analyze
        shape = {c: dict(r, tiny=0.001 * (5 - int(c[1]))) for c, r in SHAPE.items()}
        reference, table = a.replay(a.times(a.parse(sweep(shape=shape))))
        self.assertEqual(reference, 's3')
        # a gains 29% at one per core, b 5% at four; tiny is under 1% of the run.
        self.assertEqual(table, 'a=1,b=4,tiny=3')

    def test_decision_rules(self):
        a = self.analyze
        row = lambda base, single, mixed: dict(base_s=base, single_s=single, mixed_s=mixed)
        self.assertEqual(a.decide({'p': row(10, 10, 9.4), 'q': row(10, 9, 8.5), 'r': row(5, 5, 5)}), 'per-region')
        self.assertEqual(a.decide({'p': row(10, 9, 8.5), 'q': row(10, 9, 8.5), 'r': row(5, 5, 5.2)}), 'per-program')
        self.assertEqual(a.decide({'p': row(10, 9, 9), 'q': row(10, 9, 8.9), 'r': row(5, 5, 5)}), 'per-program')
        self.assertEqual(a.decide({'p': row(10, 9.8, 9.7), 'q': row(10, 10, 10)}), 'no-go')


class Wrapper(unittest.TestCase):
    """The region timer, built for the host with the same --wrap link as the card."""
    SOURCE = r'''
#include <omp.h>
#include <stdio.h>
int main(void) { int i, r; double s = 0;
  for (r = 0; r < 3; r++) {
#pragma omp parallel
    {
#pragma omp single
      printf("A %d\n", omp_get_num_threads());
#pragma omp parallel
      { s += 0; }
    } }
#pragma omp parallel for reduction(+:s) schedule(dynamic) num_threads(2)
  for (i = 0; i < 1000; i++) s += omp_get_num_threads();
  printf("B %g\n", s / 1000);
  return 0; }
'''

    def test_counts_regions_and_sets_one_team_size(self):
        stage = load('stage')
        cygwin = stage.corpus.SHARED / 'toolchain/cygwin/bin'
        env = dict(os.environ, PATH=str(cygwin) + os.pathsep + os.environ['PATH'],
                   OMP_NUM_THREADS='4')
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / 't.c').write_text(self.SOURCE)
            subprocess.run([str(cygwin / 'gcc'), '-O2', '-fopenmp', 't.c',
                            str(TOOLS / 'region_wrap.c'), *stage.WRAP_FLAGS, '-o', 't.exe'],
                           cwd=folder, env=env, check=True)

            def once(**extra):
                out = subprocess.run([str(Path(folder) / 't.exe')], cwd=folder, text=True,
                                     env=dict(env, **extra), check=True,
                                     stdout=subprocess.PIPE).stdout.split('\n')
                rows = [json.loads(line.split(' ', 1)[1]) for line in
                        (Path(folder) / 's13_regions.out').read_text().splitlines()]
                return out, rows

            out, rows = once()
            self.assertEqual(out[:4], ['A 4', 'A 4', 'A 4', 'B 2'])
            # The nested region is not a region of its own.
            self.assertEqual([(r['count'], r['threads']) for r in rows[:-1]], [(3, 0), (1, 2)])
            self.assertEqual(rows[-1]['regions'], 2)
            self.assertLessEqual(rows[-1]['region_ns'], rows[-1]['process_ns'])
            table = '%s=3,%s=3' % (rows[0]['key'], rows[1]['key'])
            out, rows = once(S13_REGION_THREADS=table, S13_CORES='1')
            # An explicit num_threads clause is the program's choice and stays.
            self.assertEqual(out[:4], ['A 3', 'A 3', 'A 3', 'B 2'])
            self.assertEqual([r['threads'] for r in rows[:-1]], [3, 2])


class Launcher(unittest.TestCase):
    """The card launcher on the host, with two pretended cores and a stand-in workload."""
    SOURCE = r'''
#include <omp.h>
#include <stdio.h>
#include <stdlib.h>
static const char *e(const char *n) { return getenv(n) ? getenv(n) : "unset"; }
int main(void) {
  printf("S13_ENV %s|%s|%s\n", e("OMP_PLACES"), e("OMP_PROC_BIND"), e("OMP_NUM_THREADS"));
  printf("S13_KNC %s\n", e("GOMP_KNC_THREADS_PER_CORE"));
#pragma omp parallel
  {
#pragma omp single
    puts("in");
  }
  puts(" Verification    =               SUCCESSFUL");
  return 0; }
'''

    def test_sweep_and_replay_records(self):
        stage, analyze = load('stage'), load('analyze')
        cygwin = stage.corpus.SHARED / 'toolchain/cygwin/bin'
        env = dict(os.environ, PATH=str(cygwin) + os.pathsep + os.environ['PATH'], S13_FAKE_CORES='2')
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / 't.c').write_text(self.SOURCE)
            for command in (['-fopenmp', 't.c', str(TOOLS / 'region_wrap.c'), *stage.WRAP_FLAGS, '-o', 'workload'],
                            [str(TOOLS / 'density_launch.c'), '-o', 'launch']):
                subprocess.run([str(cygwin / 'gcc'), '-O2', '-Wall', '-Werror', *command],
                               cwd=folder, env=env, check=True)

            def launch(*arguments):
                return analyze.parse(subprocess.run(
                    [str(Path(folder) / 'launch.exe'), *arguments], cwd=folder, env=env, text=True,
                    check=True, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL).stdout)

            runs = launch('sweep', '2', '30', 'NPB-T')
            self.assertEqual(len(runs), 23)                       # 11 x 2 and the unset default
            self.assertEqual({r['cause'] for r in runs}, {None})
            seen = {r['config']: (r['threads'], r['lines'][0]) for r in runs}
            self.assertEqual(seen['s2'], (4, 'S13_ENV {1,2,3,4},{5,6,7,8}|spread|4'))
            self.assertEqual(seen['p2'], (4, 'S13_ENV {1},{2},{5},{6}|close|4'))
            self.assertEqual(seen['c1'], (2, 'S13_ENV {1},{2},{3},{4},{5},{6},{7},{8}|close|2'))
            self.assertEqual(seen['p4'][1], 'S13_ENV {1},{2},{3},{4},{5},{6},{7},{8}|close|8')
            self.assertEqual(seen['d0'], (8, 'S13_ENV unset|unset|unset'))
            self.assertNotEqual([r['config'] for r in runs[:11]], [r['config'] for r in runs[12:]])
            key = next(iter(runs[0]['regions']))
            runs = launch('replay', '1', '30', 'NPB-T', 's1', key + '=1')
            self.assertEqual([(r['config'], r['regions'][key]['threads']) for r in runs],
                             [('s4', 0), ('s1', 0), ('mixed', 2)])
            runs = launch('list', '1', '30', 'NPB-T', 'c3,p1')
            self.assertEqual([(r['config'], r['threads']) for r in runs], [('c3', 6), ('p1', 2)])
            # Phase 2: the default itself, the density variable alone, OMP_NUM_THREADS against
            # that variable, and OMP_PLACES alone.
            runs = launch('list', '1', '30', 'NPB-T', 'd0,k1,k3,n3,t0')
            self.assertEqual([(r['config'], r['threads'], r['lines'][:2]) for r in runs], [
                ('d0', 8, ['S13_ENV unset|unset|unset', 'S13_KNC unset']),
                ('k1', 2, ['S13_ENV unset|unset|unset', 'S13_KNC 1']),
                ('k3', 6, ['S13_ENV unset|unset|unset', 'S13_KNC 3']),
                ('n3', 6, ['S13_ENV unset|unset|6', 'S13_KNC 1']),
                ('t0', 8, ['S13_ENV threads|unset|unset', 'S13_KNC unset'])])


class Phase2(unittest.TestCase):
    def test_libgomp_default_density(self):
        """tests/regress/s13_02/density_host.c against the lane's card.h (KNC_GCC_SLOT)."""
        stage = load('stage')
        import storage                                   # tools/, on the path once stage is loaded
        tree = stage.corpus.SHARED / storage.GCC_SLOTS[storage.gcc_slot()][0]
        cygwin = stage.corpus.SHARED / 'toolchain/cygwin/bin'
        env = dict(os.environ, PATH=str(cygwin) + os.pathsep + os.environ['PATH'])
        with tempfile.TemporaryDirectory() as folder:
            subprocess.run([str(cygwin / 'gcc'), '-std=gnu11', '-O2', '-Wall',
                            '-I' + str(tree / 'libgomp/config/linux/knc'),
                            str(ROOT / 'tests/regress/s13_02/density_host.c'), '-o', 'density'],
                           cwd=folder, env=env, check=True)
            result = subprocess.run([str(Path(folder) / 'density.exe')], env=env, text=True,
                                    stdout=subprocess.PIPE)
        lines = result.stdout.splitlines()
        self.assertEqual((result.returncode, lines[-1]), (0, 'PASS density: 0 failed'),
                         [line for line in lines if line.startswith('FAIL')])

    def test_confirming_batch(self):
        stage = load('stage')
        # card_run refuses a name listed twice (the phase 1 MilkyWay pilot).
        names = stage.file_list('MilkyWay-Nbody', ['workload', 'milkyway-nbody', 'params.lua',
                                                   'milkyway-nbody', 'libgomp.so.1'], new_libgomp=True)
        self.assertEqual(names, ['.work/_shared/S13-02/MilkyWay-Nbody/workload',
                                 '.work/_shared/S13-02/MilkyWay-Nbody/milkyway-nbody',
                                 '.work/_shared/S13-02/MilkyWay-Nbody/params.lua',
                                 '.work/_shared/S13-02/libgomp-new/libgomp.so.1'])
        jobs = [line for line in stage.confirm_lines() if line.startswith('python tools/card_run')]
        self.assertEqual(len(jobs), 9)             # probe, five short, EP class B, HPCG, MilkyWay
        self.assertIn(' list 5 120 NPB-EP-B d0,s4,s2,s1 ', ' '.join(jobs))
        self.assertIn(' list 1 1200 MilkyWay-Nbody s4,s2 ', ' '.join(jobs))
        self.assertTrue(all('--file-list $S/files2-' in job and '$OUT/new-' in job for job in jobs))
        self.assertIn(' list 1 30 probe d0,k1,k2,k3,k4,n3,n4,t0,s4 ', jobs[0])
        self.assertIn(' list 5 40 NPB-MG d0,s4,s2,s1 ', ' '.join(jobs))
        self.assertIn(' list 1 900 HPCG s4,s2,s1 ', ' '.join(jobs))


if __name__ == '__main__':
    unittest.main()
