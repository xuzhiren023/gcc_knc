"""S15-52 phase 1: compiler-generated prefetch helper thread, applied only to loops that fit.

What must hold:
- The research note has a census row for every candidate S15-27 named (NPB-IS rank's three passes, NPB-CG
  sparse_ assembly, zlib's hash insert, MilkyWay's tree build, the histogram loops) with a share, a fit
  verdict and a predicted gain; held-out units never appear.
- The note states the fit rule (compile-time and run-time parts), the design (outlined slice, runtime,
  flags, costs) for both answers to the owner's serial question, a decision rule fixed before the card run,
  exact card_run lines, and the phase 2 ticket text. An ADR draft sits beside it (engineers do not edit
  docs/adr/).
- The probe tools/s15_52_probe.c builds on the host and its check mode passes: every variant of every case
  gives the plain loop's result bit for bit, the helper never runs further ahead than its lead bound, and
  the sweep the lead asked for is present (in-thread distance 16-128 against the helper lead, at one and
  two workers per core).
"""
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
NOTE = ROOT / 'docs/research/s15-52-helper-prefetch.md'
ADR = ROOT / 'docs/research/s15-52-adr-draft.md'
PROBE = ROOT / 'tools/s15_52_probe.c'

REGIONS = [
    ('NPB-IS', 'rank count pass'),
    ('NPB-IS', 'rank scatter pass'),
    ('NPB-IS', 'rank per-bucket pass'),
    ('NPB-IS', 'full_verify scatter'),
    ('NPB-CG', 'sparse_ assembly'),
    ('zlib', 'hash insert'),
    ('MilkyWay', 'tree build'),
    ('knc-boinc', 'histogram loops'),
]
COLUMNS = ('unit', 'region', 'share', 'shape', 'footprint', 'fit', 'gain')
FIT = re.compile(r'^(fits|no)\b')
HELD_OUT = ('PB-adi', 'PB-durbin', 'adi', 'durbin', 'bzip2', 'Q3', 'Q5')
SECTIONS = ('Census', 'Model', 'Fit rule', 'Design', 'Costs', 'Twin check', 'Card probe', 'Decision rule',
            'Phase 2 ticket text')


def section(text, heading):
    head = re.search(r'^## %s\n' % re.escape(heading), text, re.M)
    if not head:
        return None
    body = text[head.end():]
    nxt = re.search(r'^## ', body, re.M)
    return body[:nxt.start()] if nxt else body


class Note(unittest.TestCase):
    def setUp(self):
        self.assertTrue(NOTE.is_file(), 'research note missing: %s' % NOTE)
        self.text = NOTE.read_text(encoding='utf8')

    def test_sections(self):
        for name in SECTIONS:
            with self.subTest(section=name):
                self.assertIsNotNone(section(self.text, name), 'no section')

    def test_census_rows(self):
        body = section(self.text, 'Census') or ''
        rows = []
        for line in body.splitlines():
            if line.startswith('|') and not re.match(r'^\|\s*(-|Unit\b)', line):
                cells = [c.strip() for c in line.strip().strip('|').split('|')]
                self.assertEqual(len(cells), len(COLUMNS), 'wrong column count: ' + line)
                rows.append(dict(zip(COLUMNS, cells)))
        for unit, region in REGIONS:
            with self.subTest(unit=unit, region=region):
                hits = [r for r in rows if r['unit'] == unit and r['region'] == region]
                self.assertTrue(hits, 'no census row')
                for row in hits:
                    self.assertRegex(row['fit'], FIT)
                    self.assertTrue(row['share'] and row['gain'], 'share or gain empty')

    def test_rule_design_and_flags(self):
        rule = section(self.text, 'Fit rule') or ''
        self.assertRegex(rule, r'(?i)compile time')
        self.assertRegex(rule, r'(?i)run time')
        design = section(self.text, 'Design') or ''
        for word in ('-mknc-helper-prefetch', '-mphinix', 'outlin', 'clamp', 'sibling', 'bit-identical'):
            with self.subTest(word=word):
                self.assertIn(word, design)
        self.assertRegex(design, r'(?i)if the owner counts')   # both answers to the serial question

    def test_card_lines_and_decision_rule(self):
        lines = re.findall(r'(?m)^python tools/card_run .*s15-52-probe\.mic.*$', self.text)
        self.assertTrue(lines, 'no staged card_run line')
        for line in lines:
            self.assertIn('--benchmark', line)
            self.assertIn('--timeout', line)
        self.assertRegex(section(self.text, 'Decision rule') or '', r'1\.10')

    def test_no_held_out_unit(self):
        for path in (NOTE, ADR):
            text = path.read_text(encoding='utf8') if path.is_file() else ''
            for name in HELD_OUT:
                self.assertNotRegex(text, r'\b%s\b' % re.escape(name))

    def test_adr_draft(self):
        self.assertTrue(ADR.is_file(), 'ADR draft missing: %s' % ADR)
        text = ADR.read_text(encoding='utf8')
        for head in ('Context', 'Decision', 'Consequences'):
            self.assertRegex(text, r'(?m)^## %s' % head)


class Probe(unittest.TestCase):
    def test_host_check_mode(self):
        self.assertTrue(PROBE.is_file(), 'probe source missing: %s' % PROBE)
        cc = shutil.which('gcc')
        if not cc:
            self.skipTest('no host gcc on PATH')
        with tempfile.TemporaryDirectory() as tmp:
            exe = os.path.join(tmp, 'probe-host')
            subprocess.run([cc, '-O2', '-std=gnu11', '-Wall', '-Werror', '-pthread', str(PROBE), '-o', exe],
                           check=True)
            run = subprocess.run([exe, '--check'], capture_output=True, text=True, timeout=300)
        self.assertEqual(run.returncode, 0, run.stdout[-3000:] + run.stderr[-3000:])
        out = run.stdout
        self.assertRegex(out, r'(?m)^PASS S15-52 check$')
        checks = re.findall(r'(?m)^CHECK (\S+) (\S+) result=(\S+) lead_max=(-?\d+) lead_bound=(\d+) '
                            r'coverage=([\d.]+)$', out)
        by_case = {}
        for case, variant, result, lead_max, bound, coverage in checks:
            by_case.setdefault(case, {})[variant] = (result, int(lead_max), int(bound), float(coverage))
        self.assertEqual(set(by_case), {'is-count', 'is-scatter', 'is-bucket', 'hist-64k', 'hist-512k',
                                        'hist-4m', 'hist-64m', 'gather-1m', 'gather-16m'})
        for case, variants in by_case.items():
            with self.subTest(case=case):
                self.assertEqual(len({v[0] for v in variants.values()}), 1, 'variants disagree: %s' % variants)
                for name, (_, lead_max, bound, _) in variants.items():
                    if 'H' in name:
                        self.assertLessEqual(lead_max, bound, name)
        # The sweep the lead asked for (S15-27 final note): in-thread distance 16-128 against the helper
        # lead, at one and two workers per core, on the scatter.
        scatter = by_case['is-scatter']
        want = ['1W', '2W'] + ['%dW+pf%d' % (w, d) for w in (1, 2) for d in (16, 32, 64, 128)]
        want += ['%dW+pf2-%d' % (w, d) for w in (1, 2) for d in (16, 32, 64)]
        want += ['1W+H%d' % d for d in (16, 32, 64, 128)] + ['2W+2H%d' % d for d in (16, 32, 64)]
        self.assertEqual(sorted(scatter), sorted(want))
        # A helper that cannot see the worker's position hints only part of the stream (S15-27 run 1).
        self.assertGreaterEqual(scatter['1W+H32'][3], 0.5, 'helper coverage')


if __name__ == '__main__':
    unittest.main()
