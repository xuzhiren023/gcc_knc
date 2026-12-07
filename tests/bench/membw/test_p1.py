"""S15-29 sweep.sh p1 plan and the P1 decision rule; host only, never on the card."""
import importlib.util
import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location('p1_analyze', HERE / 'p1_analyze.py')
p1_analyze = importlib.util.module_from_spec(spec)
spec.loader.exec_module(p1_analyze)
WORK = 2 ** 31 * 32


def plan():
    out = subprocess.run(['sh', str(HERE / 'sweep.sh'), 'p1-plan'], check=True,
                         text=True, stdout=subprocess.PIPE).stdout
    cases = []
    for i, line in enumerate(out.splitlines(), 1):
        words = shlex.split(line)
        assert words[:2] == ['CASE', str(i)], line
        cases.append((words[1], dict(zip(words[2::2], words[3::2]))))
    return cases


def result(rate, chase_ns=None, ghz=1.238):
    row = {'kind': 'result', 'workload': 'read', 'valid': True, 'median_GBs': rate,
           'logical_bytes': WORK, 'cycles_status': 'ok',
           'timings': [{'seconds': WORK / rate / 1e9}] * 5,
           'telemetry': [{'finish_spread_seconds': 0.001, 'tsc_GHz': 1.232,
                          'cycles_GHz_median': ghz, 'minor_faults': 0,
                          'major_faults': 0}] * 5}
    if chase_ns is not None:
        row['chase'] = {'samples': [{'batches': 100, 'ns_median': chase_ns}] * 5}
    return row


def session(rates, chase, closing_ratio=1.0):
    """Synthetic `sweep.sh p1` output in the plan's order."""
    lines = []
    for tag, c in plan():
        lines.append('CASE %s %s' % (tag, ' '.join('%s %s' % kv for kv in c.items())))
        lines.append(json.dumps({'kind': 'config', 'page_bytes': 4096}))
        if c['--workload'] == 'chase':
            row = result(1.0, chase[0])
            row['workload'] = 'chase'
        else:
            key = (int(c['--cores']), int(c['--siblings']), '--chase-core' in c)
            ns = None if not key[2] else chase[1] if key[0] == 30 else chase[2]
            row = result(rates[key] * (closing_ratio if tag == '13' else 1), ns)
        lines.append(json.dumps(row))
    return '\n'.join(lines) + '\n'


def rates(**changes):
    r = {(60, 2, False): 186.0, (60, 1, False): 176.0, (45, 2, False): 140.0,
         (45, 1, False): 130.0, (30, 2, False): 95.0, (30, 1, False): 88.0,
         (15, 2, False): 48.0, (15, 1, False): 44.0, (59, 2, False): 184.0,
         (30, 2, True): 95.5, (59, 2, True): 183.0}
    for k, v in changes.items():
        n, s, chase = k.split('_')
        r[(int(n), int(s), chase == 'chase')] = v
    return r


class P1(unittest.TestCase):
    def test_p1_plan_matches_the_doc_and_budget(self):
        p1 = [c for _, c in plan()]
        self.assertEqual(len(p1), 13)
        reads = [c for c in p1 if c['--workload'] == 'read' and '--chase-core' not in c]
        self.assertEqual([(c['--cores'], c['--siblings']) for c in reads[:8]],
                         [(n, s) for n in ('60', '45', '30', '15') for s in ('2', '1')])
        chase = [c for c in p1 if '--chase-core' in c]
        self.assertEqual([c.get('--cores') for c in chase], [None, '30', '59'])
        self.assertEqual({c['--chase-core'] for c in chase}, {'59'})
        for c in p1:
            if c['--workload'] == 'read':
                self.assertEqual((c['--mib'], c['--passes'], c['--repeats'], c['--pages'],
                                  c['--pf0'], c['--pf1'], c['--init-team']),
                                 ('2048', '32', '5', 'small', '8', '64', 'all'))
        # Case alarms plus launch margin fit the doc's 15-minute window.
        self.assertLessEqual(sum(int(c['--alarm']) + 5 for c in p1), 15 * 60)
        self.assertEqual(p1[-1], p1[0])
        # No perf_event_open in p1: the prime suspect for the unkillable case 1.
        self.assertFalse(any(c.get('--cycles') == '1' for c in p1))

    def test_p1_runs_with_busybox_command_limits(self):
        # The card's BusyBox 1.27 head has no -c (first card attempt died on it).
        # Shims reject GNU-only forms; a fake binary stands in for membw.mic.
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            shims = tmp / 'bin'
            shims.mkdir()
            for name, bad in (('head', '-c*'), ('date', '+%s*')):
                real = shutil.which(name)
                (shims / name).write_text(
                    '#!/bin/sh\nfor a in "$@"; do case "$a" in %s) echo "%s: BusyBox 1.27 '
                    'rejects $a" >&2; exit 1;; esac; done\nexec %s "$@"\n' % (bad, name, real),
                    newline='\n')
                (shims / name).chmod(0o755)
            (tmp / 'membw.mic').write_text("#!/bin/sh\necho '{\"kind\":\"result\"}'\n",
                                           newline='\n')
            env = dict(os.environ, PATH=str(shims) + os.pathsep + os.environ['PATH'])
            out = subprocess.run(['sh', str(HERE / 'sweep.sh'), 'p1'], cwd=tmp, env=env,
                                 text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                 timeout=60)
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertNotIn('BusyBox 1.27 rejects', out.stderr)
        self.assertEqual(out.stdout.count('{"kind":"result"}'), 13)
        self.assertNotIn('SKIP', out.stdout)
        # Card clock state (micras, read-only) before and after every case.
        self.assertEqual(out.stdout.count('P1CLOCK before'), 13)
        self.assertEqual(out.stdout.count('P1CLOCK after'), 13)

    def decide(self, text):
        return p1_analyze.analyze(text)['p1']

    def test_outcome_a_starvation(self):
        p1 = self.decide(session(rates(), (280.0, 300.0, 330.0)))
        self.assertEqual(p1['outcome'], 'A')
        self.assertAlmostEqual(p1['S_half'], 95.0 / 186.0)
        self.assertAlmostEqual(p1['Lambda'], 330.0 / 280.0)

    def test_outcome_b_congestion(self):
        p1 = self.decide(session(rates(**{'30_2_none': 140.0, '30_2_chase': 140.5}),
                                 (280.0, 380.0, 500.0)))
        self.assertEqual(p1['outcome'], 'B')

    def test_outcome_c_and_intermediate(self):
        r = rates(**{'30_2_none': 140.0, '30_2_chase': 140.5})
        self.assertEqual(self.decide(session(r, (280.0, 290.0, 300.0)))['outcome'], 'C')
        self.assertEqual(self.decide(session(r, (280.0, 300.0, 380.0)))['outcome'],
                         'intermediate')

    def test_kill_rule(self):
        p1 = self.decide(session(rates(**{'59_2_chase': 175.0}), (280.0, 300.0, 500.0)))
        self.assertEqual(p1['outcome'], 'KILLED')
        self.assertTrue(any('3%' in reason for reason in p1['kill']))
        text = session(rates(), (280.0, 300.0, 330.0)).replace('"cycles_GHz_median": 1.238',
                                                              '"cycles_GHz_median": 1.1', 3)
        self.assertEqual(self.decide(text)['outcome'], 'KILLED')
        # micras core frequency set point differs across cases: killed.
        text = session(rates(), (280.0, 300.0, 330.0))
        lines = text.splitlines()
        lines.insert(0, 'P1CLOCK before 1')
        lines.insert(1, 'FILE /sys/class/micras/freq')
        lines.insert(2, '1100000 1238095 619047')
        lines.append('P1CLOCK after 13')
        lines.append('FILE /sys/class/micras/freq')
        lines.append('1238095 1238095 619047')
        self.assertEqual(self.decide('\n'.join(lines))['outcome'], 'KILLED')
        drift = self.decide(session(rates(), (280.0, 300.0, 330.0), closing_ratio=0.96))
        self.assertEqual(drift['outcome'], 'KILLED')
        self.assertAlmostEqual(drift['drift'], 0.04)


if __name__ == '__main__':
    if os.name == 'nt':
        tc = HERE.parents[2]
        tc = (tc.parent.parent if tc.parent.name == '.work' else tc) / '.work/_shared/toolchain'
        env = os.environ.copy()
        env['PATH'] = str(tc / 'cygwin/bin') + os.pathsep + env.get('PATH', '')
        script = subprocess.check_output([str(tc / 'cygwin/bin/cygpath.exe'),
                                          '-u', str(Path(__file__))], text=True).strip()
        sys.exit(subprocess.call([str(tc / 'cygwin/bin/python3.12.exe'), script], env=env))
    unittest.main()
