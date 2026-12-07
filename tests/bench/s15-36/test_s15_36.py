"""S15-36 (P8) host test: the decision rules on synthetic outputs and the staged case lists on the host.

Host only, never on the card:
    python tools/run.py --name S15-36-host --inputs tests/bench/s15-36 tests/bench/s15-68/bwprobe.c -- python tests/bench/s15-36/test_s15_36.py
"""
import importlib.util
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
PROJECT = ROOT.parent.parent if ROOT.parent.name == '.work' else ROOT
TC = PROJECT / '.work/_shared/toolchain'
spec = importlib.util.spec_from_file_location('analyze', HERE / 'analyze.py')
analyze = importlib.util.module_from_spec(spec)
spec.loader.exec_module(analyze)


def case(name, rate, spread=0.005, writers=240, valid=True, worker=1.10, slowest=1.02):
    gbs = [rate * (1 + spread * d) for d in (-1, -0.5, 0, 0.5, 1)]
    return {'kind': 'case', 'name': name, 'valid': valid, 'readers': 0, 'writers': writers, 'gbs': gbs,
            'thread_gbs': [rate * worker / writers] * writers, 'thread_min_gbs': [rate * slowest / writers] * 5,
            'finish_spread': [0.05] * 5}


def probe(cases, page=analyze.HUGE, end=True):
    rows = [{'kind': 'config', 'page_bytes': page}] + cases + ([{'kind': 'end', 'valid': end}] if end is not None else [])
    return '\n'.join(['PROBE --case ' + ' '.join(c['name'] for c in cases)] + [json.dumps(r) for r in rows]) + '\n'


def p8(c4=180.0, c9=180.0, w=180.0, closing=180.0, spread=0.005, page=analyze.HUGE, drop=()):
    main = [case('wblock@60', 180.0, writers=60)]
    for name, rate in (('wext4!18', w), ('cext4!18', c4), ('wext9!8', w), ('cext9!8', c9)) * 2:
        if name not in drop:
            main.append(case(name, rate, spread))
    main.append(case('wblock@60', closing, writers=60))
    small = [case(n, 170.0) for n in ('wext4!18', 'cext4!18', 'cext4!18', 'wext4!18')]
    probes, _ = analyze.parse('STATE before\nFILE /sys/class/micras/freq\n1333333\n' + probe(main, page) + probe(small, analyze.SMALL))
    return analyze.p8_verdict(probes)


def burst(c240=200.0, s240=200.0, w240=180.0):
    rows = []
    for t, s in (('240', '4!18'), ('60', '16@60!18')):
        for body, rate in (('cext', c240), ('sext', s240), ('wext', w240)) * 2:
            rows.append(case(body + s, rate, writers=int(t)))
    return analyze.burst_verdict(analyze.parse(probe(rows))[0])


class Rules(unittest.TestCase):
    def test_model_terms(self):
        m = analyze.model()
        self.assertAlmostEqual(m['pins_ms'], 18119393280 / 352e6, places=3)
        self.assertLess(max(m['issue_ms_wext'], m['issue_ms_cext']), 0.15 * m['channels_ms'])   # issue does not bind
        self.assertGreater(m['issue_ms_wext'], 2.5 * m['issue_ms_cext'])

    def test_p8_outcomes(self):
        self.assertTrue(p8(c4=182.0, c9=178.0)['verdict'].startswith('KILLED'))
        self.assertTrue(p8(c4=195.0)['verdict'].startswith('GAP'))                  # one extent is enough
        self.assertTrue(p8(c4=165.0, c9=165.0)['verdict'].startswith('NO GAP'))
        self.assertTrue(p8(c4=193.0, spread=0.1)['verdict'].startswith('UNDECIDED'))  # 7% but overlapping samples
        result = p8(c4=182.0)
        self.assertAlmostEqual(result['metric_over_envelope']['cext4!18']['worker_median'], 1.10, places=3)

    def test_p8_gates(self):
        self.assertTrue(p8(closing=190.0)['verdict'].startswith('INVALID: the wblock@60 reference drifted'))
        self.assertTrue(p8(page=analyze.SMALL)['verdict'].startswith('INVALID: page size'))
        self.assertTrue(p8(drop=('cext9!8',))['verdict'].startswith('INCOMPLETE'))

    def test_burst_outcomes(self):
        self.assertTrue(burst()['verdict'].startswith('GO (register source'))
        self.assertTrue(burst(c240=212.0)['verdict'].startswith('GO: long register bursts'))
        self.assertTrue(burst(w240=198.0)['verdict'].startswith('NO-GO'))


class Staging(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dir = Path(tempfile.mkdtemp(prefix='s15-36-host-'))
        cls.binary = cls.dir / ('bwprobe-host.exe' if sys.platform == 'cygwin' else 'bwprobe-host')
        subprocess.run(['gcc', '-O2', '-std=gnu11', '-Wall', '-Wextra', '-Werror', '-pthread', str(HERE.parent / 's15-68/bwprobe.c'),
                        '-lrt', '-o', str(cls.binary)], check=True)
        plan = subprocess.run(['sh', str(HERE / 'card.sh'), 'plan'], check=True, text=True, stdout=subprocess.PIPE).stdout
        cls.probes, phase = [], None
        for line in plan.splitlines():
            if line.startswith('PHASE '):
                phase = line.split()[1]
            elif line.startswith('PROBE '):
                cls.probes.append((phase, shlex.split(line)[1:]))

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.dir, ignore_errors=True)

    def run_probe(self, words, extra_env=None):
        """A staged probe on the host: same array, cases and thread counts; one sample, one pass of fixed work."""
        flags = words[:words.index('--case')]
        option = dict(zip(flags[0::2], flags[1::2]))
        cases = [re.sub(r'!\d+$', '!1', c) for c in words[words.index('--case') + 1:]]
        command = [str(self.binary), '--mib', option['--mib'], '--pages', 'small', '--fake-pfn', '--cores', option['--cores'],
                   '--siblings', option['--siblings'], '--seconds', '0.01', '--repeats', '1', '--case'] + cases
        env = dict(os.environ, BWPROBE_FAKE_CPUS='240', BWPROBE_FAKE_SIBLINGS='4', **(extra_env or {}))
        result = subprocess.run(command, text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=900, env=env)
        return result, cases, analyze.parse('PROBE host\n' + result.stdout)[0][0]['rows']

    def test_card_script_is_busybox_safe_and_staged_as_planned(self):
        code = '\n'.join(line for line in (HERE / 'card.sh').read_text().splitlines() if not line.lstrip().startswith('#'))
        self.assertIsNone(re.search(r'(^|[\s;|&(`])(head|tail|date|seq|awk|sed|grep|wc|printf|sleep|expr|cut|tr)\s', code))
        self.assertNotIn('[[', code)
        self.assertNotIn('$((', code)
        self.assertEqual([p for p, _ in self.probes], ['p8', 'p8', 'burst'])
        self.assertEqual([w[w.index('--pages') + 1] for _, w in self.probes], ['huge', 'small', 'huge'])

    def test_every_staged_case_writes_exactly_its_extent_and_validates(self):
        for phase, words in self.probes:
            result, cases, rows = self.run_probe(words)
            self.assertEqual(result.returncode, 0, result.stderr[-500:] + result.stdout[-500:])
            self.assertNotIn('skip', rows, phase)
            self.assertEqual([r['name'] for r in rows['case']], cases)
            self.assertTrue(all(r['valid'] for r in rows['case']) and rows['end'][0]['valid'])
            for r in rows['case']:
                m = re.match(r'([wcs])ext(\d+)(?:@(\d+))?!1$', r['name'])
                if not m:
                    self.assertEqual(r['name'], 'wblock@60')
                    self.assertEqual((r['writers'], r['owned_lines']), (60, int(words[words.index('--mib') + 1]) * 16384))
                    continue
                threads = int(m.group(3) or 240)
                self.assertEqual(r['writers'], threads)
                self.assertEqual(r['owned_lines'], threads * int(m.group(2)) * 16384, r['name'])   # equal written work per pass
                self.assertEqual(r['fixed_passes'], 1)

    def test_a_register_writer_that_misses_one_line_fails_the_check(self):
        words = next(w for p, w in self.probes if p == 'p8' and 'huge' in w)
        words = words[:words.index('--case') + 1] + ['wext4!18', 'cext4!18']
        line = 5 * 4 * 16384 + 4099        # inside worker 5's 4 MiB extent
        result, _, rows = self.run_probe(words, {'BWPROBE_DROP_LINE': str(line)})
        self.assertEqual(result.returncode, 1)
        self.assertEqual([r['valid'] for r in rows['case']], [True, False])
        self.assertFalse(rows['end'][0]['valid'])     # a failed case fails the whole probe


if __name__ == '__main__':
    if os.name == 'nt':     # the host compiler and sh are the project toolchain's Cygwin ones (as build.py)
        env = dict(os.environ, PATH=str(TC / 'cygwin/bin') + os.pathsep + os.environ.get('PATH', ''))
        script = subprocess.check_output([str(TC / 'cygwin/bin/cygpath.exe'), '-u', str(Path(__file__))], text=True).strip()
        sys.exit(subprocess.call([str(TC / 'cygwin/bin/python3.12.exe'), script] + sys.argv[1:], env=env))
    unittest.main()
