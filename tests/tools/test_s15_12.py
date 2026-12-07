"""S15-12: the indirect-update census names each loop with its share of the profile.

Expected loops and shares come from existing profiles, not from the census:
  NPB-IS, NPB-EP, NPB-CG, zlib: S11-15 serial card PC profiles (docs/research/m4-baseline.md, region and
  function tables; 1201, 9798, 2976 and 121 PCs) and the S12-19 source mapping of the same NPB-IS capture
  (docs/research/s12-19-vec-triage.md). Two NPB-IS shares are derived ranges, as the S12-19 per-line rows
  were lost with the workstation move (the census note shows the derivation).
  HPCG and MilkyWay have no qualified profile: their share cell must say so.
Independently of the census, every indirect read-modify-write line in the NPB-IS source (corpus tarball)
must fall inside a census row. Held-out units (PB-adi, PB-durbin, bzip2, Q3, Q5, FFTW) must not appear.
"""
import re
import tarfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
NOTE = ROOT / 'docs/research/s15-12-indirect-updates.md'
SHARED = ROOT.parent / '_shared' if ROOT.parent.name == '.work' else ROOT / '.work/_shared'
NPB_TAR = SHARED / 'corpus/NPB3.4.2.tar.gz'

# (unit, file, first line, share as written in the profile source: number, 'a-b' range or 'no profile')
PROFILE = [
    ('NPB-IS', 'is.c', 685, '35.22'),        # rank bucket loop, 423/1201
    ('NPB-IS', 'is.c', 723, '6.08'),         # key population loop, 73/1201
    ('NPB-IS', 'is.c', 665, '4.7-5.7'),      # bucket population loop, derived
    ('NPB-IS', 'is.c', 549, '2.2-3.2'),      # full_verify scatter, derived
    ('NPB-EP', 'ep.f90', 188, '52.59'),      # scalar transform/call site, qq(l) tally inside
    ('NPB-CG', 'cg.f90', 813, '3.53'),       # sparse_ minus its setup search: 10.55 - 7.02
    ('zlib', 'deflate.h', 337, '33.88'),     # _tr_tally inside deflate_slow (function share)
    ('HPCG', 'ComputeProlongation_ref.cpp', 49, 'no profile'),
    ('MilkyWay-Nbody', 'nbody_histogram.c', 957, 'no profile'),
]
HELD_OUT = ('PB-adi', 'PB-durbin', 'bzip2', 'Q3', 'Q5', 'FFTW')
COLUMNS = ('unit', 'loop', 'share', 'work', 'update', 'gcc -O2', 'gcc -O3', 'vector form', 'modelled s',
           'whole-program')
WORK = re.compile(r'^(real work|initialization|verification|output|not compiled)\b')
# An array element updated in place (x[s]++, --x[s], x[s] += ...) whose subscript s reads another array or
# shifts a loaded value, or a store through a cursor that is itself an array element bumped in the subscript.
SUB = r'\w+\[((?:[^][\n]|\[[^][\n]*\])*)\]'
RMW = re.compile(r'(?:(?:\+\+|--)\s*%s|%s\s*(?:\+\+|--|\+=|-=))' % (SUB, SUB))
CURSOR = re.compile(r'\w+\[\s*\w+\[(?:[^][\n]|\[[^][\n]*\])*\]\s*(?:\+\+|--)\s*\]')


def indirect_rmw(code):
    if CURSOR.search(code):
        return True
    return any(('[' in (m[1] or m[2] or '')) or ('>>' in (m[1] or m[2] or '')) for m in RMW.finditer(code))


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


def loop_span(cell):
    """'is.c:685-689 ...' -> ('is.c', 685, 689)."""
    m = re.match(r'`?([\w.]+):(\d+)(?:-(\d+))?', cell)
    if not m:
        return None
    return m[1], int(m[2]), int(m[3] or m[2])


class Census(unittest.TestCase):
    def setUp(self):
        self.assertTrue(NOTE.is_file(), 'census note missing: %s' % NOTE)
        self.text = NOTE.read_text(encoding='utf8')
        self.rows = census_rows(self.text)
        self.assertTrue(self.rows, 'no census table')
        self.assertFalse([r['bad'] for r in self.rows if 'bad' in r], 'rows with wrong column count')

    def find(self, unit, name, line):
        hits = []
        for row in self.rows:
            span = loop_span(row['loop'])
            if row['unit'] == unit and span and span[0] == name and span[1] <= line <= span[2]:
                hits.append(row)
        return hits

    def test_every_profiled_loop_has_its_share(self):
        for unit, name, line, share in PROFILE:
            with self.subTest(unit=unit, loop='%s:%d' % (name, line)):
                hits = self.find(unit, name, line)
                self.assertTrue(hits, 'no census row')
                for row in hits:
                    self.assertTrue(row['share'].startswith(share), 'share %r, profile says %s' % (row['share'], share))
                    self.assertRegex(row['work'], WORK)
                    for col in ('update', 'gcc -O2', 'gcc -O3', 'vector form', 'modelled s', 'whole-program'):
                        self.assertTrue(row[col], col)

    def test_every_indirect_update_in_npb_is_is_listed(self):
        self.assertTrue(NPB_TAR.is_file(), 'corpus tarball missing: %s' % NPB_TAR)
        with tarfile.open(NPB_TAR) as t:
            src = t.extractfile('NPB3.4.2/NPB3.4-OMP/IS/is.c').read().decode('latin-1')
        lines = [n for n, text in enumerate(src.splitlines(), 1) if indirect_rmw(text.split('/*')[0])]
        self.assertGreaterEqual(len(lines), 4, 'scanner found too few sites: %s' % lines)
        for n in lines:
            with self.subTest(line=n):
                self.assertTrue(self.find('NPB-IS', 'is.c', n), 'is.c:%d not in the census' % n)

    def test_decision_per_vector_form_and_gate(self):
        head = re.search(r'^## Decision\n', self.text, re.M)
        self.assertTrue(head, 'no Decision section')
        body = self.text[head.end():]
        for form in ('lane privatization', 'scatter-then-gather check', 'permute-compare conflict mask',
                     'sort or bucket pass'):
            self.assertRegex(body, r'(?mi)^\| %s \| (go|no-go) \|' % re.escape(form))
        self.assertRegex(body, r'(?mi)^programs reaching 5% \(real work\): \d+\b')

    def test_no_held_out_unit(self):
        for name in HELD_OUT:
            self.assertNotRegex(self.text, r'\b%s\b' % re.escape(name))


if __name__ == '__main__':
    unittest.main()
