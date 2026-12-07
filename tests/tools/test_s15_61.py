"""S15-61: random-program differential testing (Csmith, YARPGen) has a complete record and a working comparator.

Checks the committed results file docs/research/s15-61-difftest.json and tools/s15_61_difftest.py:
  * the seed list is fixed and recorded per generator, with tool revisions and command lines;
  * every run seed has a host -O0 oracle checksum or a recorded exclusion;
  * the configuration matrix is exactly the ticket's five configurations, every cell has a known status,
    and every mismatch or ICE names a defect draft in the research note;
  * a planted mismatch is detected, a timeout is not a failure, and an ICE is classified as one;
  * collect reads card output into statuses and refuses missing programs, a wrong DONE count or a missing file.
"""
import copy
import importlib.util
import json
import re
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TOOL = ROOT / 'tools/s15_61_difftest.py'
DATA = ROOT / 'docs/research/s15-61-difftest.json'
NOTE = ROOT / 'docs/research/s15-61-random-differential.md'

PINS = {'csmith': '0ec6f1bad2df865beadf13c6e97ec6505887b0a5',
        'yarpgen': '1adb290f453505838f3aa33dc571f292b0c1810f'}
CONFIGS = {'knc-O0': '-O0', 'knc-O2': '-O2', 'knc-O3': '-O3 -march=knc',
           'knc-phinix': '-mphinix', 'gcc511-O2': '-O2'}
STATUS = re.compile(r'^(match|mismatch|ice|compile-error|crash|timeout|not-run:\S.*)$')
# Csmith prints a 32-bit checksum, YARPGen a 64-bit hash.
HEX8 = re.compile(r'^[0-9A-F]{8}([0-9A-F]{8})?$')


def load_tool():
    spec = importlib.util.spec_from_file_location('s15_61_difftest', TOOL)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class DiffTest(unittest.TestCase):
    def setUp(self):
        self.assertTrue(DATA.is_file(), 'results file missing: %s' % DATA)
        self.data = json.loads(DATA.read_text(encoding='utf8'))
        self.gens = self.data['generators']

    def run_seeds(self, g):
        r = self.gens[g]['run']
        return list(range(r['first'], r['first'] + r['count']))

    def test_seed_list_complete(self):
        self.assertEqual(set(self.gens), set(PINS))
        for g, info in self.gens.items():
            with self.subTest(generator=g):
                self.assertEqual(info['revision'], PINS[g])
                self.assertIn('{seed}', info['command'])
                c, r = info['compile'], info['run']
                self.assertGreater(c['count'], 0)
                self.assertGreater(r['count'], 0)
                self.assertEqual(r['first'], c['first'], 'run seeds must be a prefix of the compile range')
                self.assertLessEqual(r['count'], c['count'])
                if g == 'yarpgen':
                    self.assertGreater(c['first'], 0, 'YARPGen seed 0 means random')

    def test_oracle_complete(self):
        for g, info in self.gens.items():
            oracle = info['oracle']
            self.assertEqual(len(oracle), info['run']['count'], g)
            for seed, value in zip(self.run_seeds(g), oracle):
                with self.subTest(generator=g, seed=seed):
                    self.assertTrue(HEX8.match(value) or value.startswith('excluded:'), value)

    def test_matrix_complete(self):
        self.assertEqual(self.data['configurations'], CONFIGS)
        note = NOTE.read_text(encoding='utf8') if NOTE.is_file() else ''
        for g, info in self.gens.items():
            self.assertEqual(set(info['results']), set(CONFIGS), g)
            for cfg, cells in info['results'].items():
                self.assertEqual(len(cells), info['run']['count'], (g, cfg))
                for seed, cell in zip(self.run_seeds(g), cells):
                    with self.subTest(generator=g, config=cfg, seed=seed):
                        status = cell.split('|')[0]
                        self.assertRegex(status, STATUS)
                        if status in ('mismatch', 'ice'):
                            draft = cell.split('|')[1] if '|' in cell else ''
                            self.assertTrue(draft and draft in note, 'no defect draft for %s' % cell)
            for cell in info.get('compile_exceptions', []):
                self.assertRegex(cell['status'], STATUS)
                if cell['status'] == 'ice':
                    self.assertIn(cell.get('draft', '?'), note)

    def test_planted_mismatch_detected(self):
        tool = load_tool()
        data = copy.deepcopy(self.data)
        g = 'csmith'
        info = data['generators'][g]
        seeds = self.run_seeds(g)
        idx = next(i for i, v in enumerate(info['oracle']) if HEX8.match(v))
        planted = format(int(info['oracle'][idx], 16) ^ 1, '08X')
        raw = {cfg: [info['oracle'][i] if i != idx else
                     (planted if cfg == 'knc-O2' else 'timeout' if cfg == 'knc-O3' else info['oracle'][i])
                     for i in range(len(seeds))] for cfg in CONFIGS}
        found = tool.check(info['oracle'], raw, seeds)
        self.assertIn((seeds[idx], 'knc-O2', 'mismatch'), found)
        self.assertIn((seeds[idx], 'knc-O3', 'timeout'), found)
        self.assertEqual([f for f in found if f[2] == 'mismatch'], [(seeds[idx], 'knc-O2', 'mismatch')])
        self.assertFalse(tool.is_failure('timeout'))
        self.assertTrue(tool.is_failure('mismatch'))
        stderr = 'x.c:3:1: internal compiler error: in emit_move_insn, at expr.cc:1\n'
        self.assertEqual(tool.classify_compile(1, stderr), 'ice')
        self.assertEqual(tool.classify_compile(0, ''), 'ok')

    def test_collect_reads_card_output(self):
        """The real collect path on a synthetic card stdout file: statuses, and refusal of incomplete output."""
        tool = load_tool()
        good, bad = '1234ABCD', '1234ABCE'
        info = {'run': {'first': 1, 'count': 6}, 'oracle': [good] * 6,
                'results': {cfg: ['not-run:card pending'] * 6 for cfg in CONFIGS}}
        data = {'generators': {'csmith': info}}
        lines = ['RESULT p1 OK checksum = %s' % good, 'RESULT p2 OK checksum = %s' % bad, 'RESULT p3 TIMEOUT',
                 'RESULT p4 EXIT1 checksum = %s' % good, 'RESULT p5 OK', 'RESULT p6 OK checksum = %s' % good]
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / 'csmith-knc-O2.out'

            def write(body, done):
                out.write_text(''.join(l + '\n' for l in body + ['DONE %d' % done]))

            write(lines[:5], 5)
            with self.assertRaisesRegex(tool.CollectError, 'p6'):
                tool.collect_data(copy.deepcopy(data), Path(tmp))   # a program with no RESULT line
            write(lines, 7)
            with self.assertRaisesRegex(tool.CollectError, 'DONE'):
                tool.collect_data(copy.deepcopy(data), Path(tmp))   # the runner's count disagrees
            write(lines, 6)
            found = tool.collect_data(data, Path(tmp))
            self.assertEqual(info['results']['knc-O2'], ['match', 'mismatch', 'timeout', 'crash', 'crash', 'match'])
            self.assertEqual(info['results']['knc-O3'], ['not-run:card pending'] * 6, 'no .out yet: left pending')
            self.assertIn(('csmith', 2, 'knc-O2', 'mismatch'), found)
            self.assertIn(('csmith', 4, 'knc-O2', 'crash'), found)
            self.assertIn(('csmith', 5, 'knc-O2', 'crash'), found)
            out.unlink()
            with self.assertRaisesRegex(tool.CollectError, 'csmith-knc-O2.out'):
                tool.collect_data(data, Path(tmp))        # recorded results without their card output


if __name__ == '__main__':
    unittest.main()
