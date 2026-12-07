"""S15-13: the strided/grouped-access census names each rejected loop with its profile share and stride.

1. The census parser classifies a fixture compiled by the installed gcc-knc-16.2.0-4 at -O2 -march=knc:
   four doubles of a 56-byte record are rejected with stride 7; a 24-byte vec3 record vectorizes (stride 3, not a
   rejection); a contiguous loop is not a strided access.
2. Every loop the census run lists as rejected for its strided or grouped access
   (.work/_shared/S15-13/census/summary.txt, outside git) has a row in the note's census table with a share cell,
   a work class and the stride the compiler saw.
3. The note decides gather and elementwise forms against the two-program 5% gate.
4. No held-out unit is named.
"""
import importlib.util
import os
import re
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
NOTE = ROOT / 'docs/research/s15-13-strided-groups.md'
TOOL = ROOT / 'tools/s15_13_census.py'
FIXTURE = ROOT / 'tools/s15_13/records.c'
SHARED = ROOT.parent / '_shared' if ROOT.parent.name == '.work' else ROOT / '.work/_shared'
SUMMARY = SHARED / 'S15-13/census/summary.txt'
GCC = SHARED / 'gcc-knc-16.2.0-4/bin/k1om-mpss-linux-gcc.exe'
HELD_OUT = ('PB-adi', 'PB-durbin', 'bzip2', 'Q3', 'Q5')
COLUMNS = ('unit', 'loop', 'share', 'work', 'stride', 'access', 'gcc -O2', 'gcc -O3', 'other blockers',
           'modelled s', 'whole-program')
WORK = re.compile(r'^(real work|initialization|verification|output|not run)\b')
REJECT = re.compile(r'^strided-reject (\S+) (O2|O3) ([^:\s]+):(\d+) (\S+) stride=([-\d,]+) ')


def load_tool():
    spec = importlib.util.spec_from_file_location('s15_13_census', TOOL)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def census_rows(text):
    head = re.search(r'^## Census\n', text, re.M)
    if not head:
        return []
    rows = []
    for line in text[head.end():].splitlines():
        if line.startswith('## '):
            break
        if line.startswith('|') and not re.match(r'^\|\s*(-|Unit\b)', line):
            cells = [c.strip() for c in line.strip().strip('|').split('|')]
            rows.append(dict(zip(COLUMNS, cells)) if len(cells) == len(COLUMNS) else {'bad': line})
    return rows


def loop_lines(cell):
    """'`stream.c:12,40` main' -> ('stream.c', {12, 40})."""
    m = re.match(r'`?([\w.+-]+):([\d,]+)', cell)
    return (m[1], {int(x) for x in m[2].split(',') if x}) if m else (None, set())


class Fixture(unittest.TestCase):
    def test_fixture_verdicts(self):
        self.assertTrue(TOOL.is_file(), 'census tool missing: %s' % TOOL)
        tool = load_tool()
        env = dict(os.environ)
        env['PATH'] = str(SHARED / 'toolchain/cygwin/bin') + os.pathsep + env.get('PATH', '')
        with tempfile.TemporaryDirectory() as tmp:
            dump = Path(tmp) / 'records.vect'
            subprocess.run([str(GCC), '-O2', '-march=knc', '-S', str(FIXTURE), '-o', str(Path(tmp) / 'r.s'),
                            '-fdump-tree-vect-details=' + str(dump)], check=True, env=env, capture_output=True)
            with open(dump, errors='replace') as fh:
                recs = {r['func']: tool.record('-', 'O2', r) for r in tool.merge(tool.parse(fh))
                        if tool.interesting(r)}
        self.assertIn('rec7', recs)
        self.assertTrue(tool.is_reject(recs['rec7']))
        self.assertEqual(recs['rec7']['strides'], [7])
        self.assertEqual(recs['rec7']['elem_bytes'], [8])
        self.assertIn('vec3', recs)
        self.assertFalse(tool.is_reject(recs['vec3']))
        self.assertEqual(recs['vec3']['strides'], [3])
        self.assertNotIn('flat', recs)


class Note(unittest.TestCase):
    def setUp(self):
        self.assertTrue(NOTE.is_file(), 'census note missing: %s' % NOTE)
        self.text = NOTE.read_text(encoding='utf8')
        self.rows = census_rows(self.text)
        self.assertTrue(self.rows, 'no census table')
        self.assertFalse([r['bad'] for r in self.rows if 'bad' in r], 'rows with wrong column count')

    def test_every_rejected_loop_has_share_and_stride(self):
        self.assertTrue(SUMMARY.is_file(), 'census summary missing: %s' % SUMMARY)
        seen = 0
        for line in SUMMARY.read_text().splitlines():
            m = REJECT.match(line)
            if not m:
                continue
            seen += 1
            unit, name, number, stride = m[1], m[3], int(m[4]), m[6]
            with self.subTest(loop='%s %s:%d' % (unit, name, number)):
                hits = [r for r in self.rows if r['unit'] == unit and loop_lines(r['loop']) [0] == name
                        and number in loop_lines(r['loop'])[1]]
                self.assertTrue(hits, 'no census row')
                for row in hits:
                    self.assertTrue(row['share'], 'share')
                    self.assertRegex(row['work'], WORK)
                    for s in stride.split(','):
                        if s != '-':
                            self.assertRegex(row['stride'], r'(?<![\d-])%s(?!\d)' % re.escape(s))
                    for col in ('access', 'gcc -O2', 'gcc -O3', 'modelled s', 'whole-program'):
                        self.assertTrue(row[col], col)
        self.assertGreater(seen, 0, 'summary lists no rejected loop')

    def test_decision_per_form_and_gate(self):
        head = re.search(r'^## Decision\n', self.text, re.M)
        self.assertTrue(head, 'no Decision section')
        body = self.text[head.end():]
        for form in ('grouped gather', 'elementwise'):
            self.assertRegex(body, r'(?mi)^\| %s \| (go|no-go) \|' % re.escape(form))
        self.assertRegex(body, r'(?mi)^programs reaching 5% \(real work\): \d+\b')

    def test_no_held_out_unit(self):
        for name in HELD_OUT:
            self.assertNotRegex(self.text, r'\b%s\b' % re.escape(name))


if __name__ == '__main__':
    unittest.main()
