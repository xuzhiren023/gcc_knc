"""S15-27: decoupled access/execute (helper thread on a sibling context), census, model and probe.

What must hold:
- The research note has a census row for every latency candidate region in the development units' existing
  profiles (docs/research/m4-baseline.md region table, ADR-0016 amendment 1 for MilkyWay, S12-07/S12-30 for
  HPCG), each classed by its dominant term and given a helper-thread verdict. Held-out units never appear.
- The note carries the model comparison (1 worker, 1 worker with in-thread prefetch, 1 worker + 1 helper,
  2 workers) per loop shape, a go/no-go against the 5%-on-two-programs gate, and exact card_run lines.
- The probe tools/s15_27_dae.c builds on the host and its check mode passes: every variant of every loop shape
  gives the same result as the plain worker, and the helper never runs further ahead than its lead bound.
"""
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
NOTE = ROOT / 'docs/research/s15-27-dae.md'
PROBE = ROOT / 'tools/s15_27_dae.c'

# (unit, region as named by its profile source)
REGIONS = [
    ('NPB-CG', 'indexed reduction'),         # m4-baseline: 84.24% of PCs
    ('NPB-CG', 'sparse setup search'),       # 7.02%
    ('NPB-IS', 'rank bucket loop'),          # 35.22%
    ('NPB-IS', 'random generator function'), # 43.38%
    ('HPCG', 'SpMV/SymGS'),                  # S11-28, S12-07, S12-30 A/B
    ('STREAM', 'vector loops'),              # 55% of PCs
    ('zlib', 'deflate_slow'),                # 33.88% (hash-chain walk)
    ('SQLite', 'sqlite3VdbeExec'),           # 29.48% (b-tree search inside)
    ('MilkyWay', 'tree walk'),               # ADR-0016 amendment 1, S14-48
]
SHAPES = ('indirect', 'scatter', 'chase')
VARIANTS = ('1W', '1W+pf', '1W+1H', '2W')
CLASS = re.compile(r'^(memory-latency|L2-latency|issue|bandwidth|compute|cache-resident)\b', re.I)
VERDICT = re.compile(r'^(candidate|no gain|not applicable)\b', re.I)
HELD_OUT = ('PB-adi', 'PB-durbin', 'adi', 'durbin', 'bzip2', 'Q3', 'Q5')
COLUMNS = ('unit', 'region', 'share', 'shape', 'class', 'evidence', 'helper')


def table_rows(text, heading, columns):
    head = re.search(r'^## %s\n' % re.escape(heading), text, re.M)
    if not head:
        return None
    rows = []
    for line in text[head.end():].splitlines():
        if line.startswith('## '):
            break
        if line.startswith('|') and not re.match(r'^\|\s*(-|%s\b)' % re.escape(columns[0].capitalize()), line, re.I):
            cells = [c.strip() for c in line.strip().strip('|').split('|')]
            rows.append(dict(zip(columns, cells)) if len(cells) == len(columns) else {'bad': line})
    return rows


class Note(unittest.TestCase):
    def setUp(self):
        self.assertTrue(NOTE.is_file(), 'research note missing: %s' % NOTE)
        self.text = NOTE.read_text(encoding='utf8')

    def test_census_has_a_classed_row_for_every_candidate_region(self):
        rows = table_rows(self.text, 'Census', COLUMNS)
        self.assertIsNotNone(rows, 'no Census section')
        self.assertFalse([r['bad'] for r in rows if 'bad' in r], 'rows with wrong column count')
        for unit, region in REGIONS:
            with self.subTest(unit=unit, region=region):
                hits = [r for r in rows if r['unit'] == unit and r['region'] == region]
                self.assertTrue(hits, 'no census row')
                for row in hits:
                    self.assertRegex(row['class'], CLASS)
                    self.assertRegex(row['helper'], VERDICT)
                    self.assertTrue(row['evidence'], 'evidence empty')

    def test_model_compares_the_four_variants_per_shape(self):
        head = re.search(r'^## Model\n', self.text, re.M)
        self.assertTrue(head, 'no Model section')
        body = self.text[head.end():]
        body = body[:re.search(r'^## ', body, re.M).start()] if re.search(r'^## ', body, re.M) else body
        for shape in SHAPES:
            for variant in VARIANTS:
                with self.subTest(shape=shape, variant=variant):
                    self.assertRegex(body, r'(?m)^\| %s \| %s \|' % (shape, re.escape(variant)))

    def test_decision_and_staged_card_lines(self):
        head = re.search(r'^## Decision\n', self.text, re.M)
        self.assertTrue(head, 'no Decision section')
        self.assertRegex(self.text[head.end():], r'(?mi)^verdict: (go|no-go)\b')
        lines = re.findall(r'(?m)^python tools/card_run .*s15-27-dae\.mic.*$', self.text)
        self.assertTrue(lines, 'no staged card_run line')
        for line in lines:
            self.assertIn('--benchmark', line)
            self.assertIn('--timeout', line)

    def test_no_held_out_unit(self):
        for name in HELD_OUT:
            self.assertNotRegex(self.text, r'\b%s\b' % re.escape(name))


class Probe(unittest.TestCase):
    def test_host_check_mode_passes(self):
        self.assertTrue(PROBE.is_file(), 'probe source missing: %s' % PROBE)
        cc = shutil.which('gcc')
        if not cc:
            self.skipTest('no host gcc on PATH')
        with tempfile.TemporaryDirectory() as tmp:
            exe = os.path.join(tmp, 'dae-host')
            subprocess.run([cc, '-O2', '-std=gnu11', '-Wall', '-Werror', '-pthread', str(PROBE), '-o', exe, '-lm'],
                           check=True)
            run = subprocess.run([exe, '--check'], capture_output=True, text=True, timeout=120)
        self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
        out = run.stdout
        self.assertRegex(out, r'(?m)^PASS S15-27 check$')
        for shape in SHAPES:
            with self.subTest(shape=shape):
                checks = re.findall(r'(?m)^CHECK %s (\S+) result=(\S+) lead_max=(-?\d+) lead_bound=(\d+) '
                                    r'coverage=([\d.]+)$' % shape, out)
                self.assertEqual({c[0] for c in checks}, {'1W', '1W+pf', '1W+1H', '2W'})
                self.assertEqual(len({c[1] for c in checks}), 1, 'variants disagree: %s' % checks)
                for name, _, lead_max, bound, coverage in checks:
                    if name == '1W+1H':
                        self.assertLessEqual(int(lead_max), int(bound))
                        # Where the helper's slice is far cheaper than the worker's work (indirect, scatter) it
                        # must hint nearly every element before the worker reaches it; a coarse position publish
                        # leaves most of each row unhinted (first card run 2026-11-19: lead 32 against
                        # 132-element rows). A chain helper pays the chain latency like the worker, so its low
                        # coverage is the mechanism under test, not a defect.
                        # Host threads sit on different cores of an out-of-order CPU, so the position line moves
                        # between caches and a host worker overlaps its own misses: the indirect helper reads
                        # 0.5-0.9 here (on the card's shared-L1 siblings it should be near 1). The check rows
                        # are 528 long, so a head-of-row helper reads below 0.25; 0.4 separates the two.
                        floor = {'indirect': 0.4, 'scatter': 0.8}.get(shape)
                        if floor:
                            self.assertGreaterEqual(float(coverage), floor, 'helper coverage %s' % coverage)


if __name__ == '__main__':
    unittest.main()
