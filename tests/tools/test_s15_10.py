"""S15-10: the loop-nest census lists every profiled region above 1% of a development dense unit.

The expected regions come from existing profiles, not from the census:
  PB-* and NPB-CG: S11-15 card PC profiles (docs/research/m4-baseline.md, pilot table and region table);
  NPB-MG: S11-15 OpenMP function PC shares (same file; unqualified, but the only MG profile);
  WRF: PhiWeather routine shares quoted on S12-26 (critical-path share, their build).
Library and output PCs (libc, corpus_fprintf) are not loop nests of the unit and are not listed.
Held-out units (PB-adi, PB-durbin, bzip2, Q3, Q5) must not appear.
"""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
NOTE = ROOT / 'docs/research/s15-10-loop-nests.md'

# (unit, profile region as named by its source, share %)
PROFILE = [
    ('PB-gemm', 'vector GEMM inner loop', 84.26),
    ('PB-gemm', 'GEMM setup/outer/scalar path', 1.54),
    ('PB-atax', 'matrix initialization', 77.42),
    ('PB-atax', 'strict reduction', 16.13),
    ('PB-atax', 'vector update', 5.38),
    ('PB-cholesky', 'matrix initialization', 96.38),
    ('PB-cholesky', 'factorization reduction', 2.97),
    ('PB-ludcmp', 'matrix initialization', 60.65),
    ('PB-ludcmp', 'factorization reduction A', 19.48),
    ('PB-ludcmp', 'factorization reduction B', 18.34),
    ('PB-jacobi-2d', 'unrolled stencil A', 42.65),
    ('PB-jacobi-2d', 'unrolled stencil B', 38.24),
    ('PB-heat-3d', 'stencil A', 26.53),
    ('PB-heat-3d', 'stencil B', 36.73),
    ('NPB-CG', 'indexed reduction', 84.24),
    ('NPB-CG', 'sparse setup search', 7.02),
    ('NPB-MG', 'resid_', 23.08),
    ('NPB-MG', 'rprj3_', 11.54),
    ('NPB-MG', 'psinv_', 8.97),
    ('WRF', 'mp_thompson', 5.81),
    ('WRF', 'advect_scalar_pd', 2.54),
    ('WRF', 'mynnedmf', 2.27),
    ('WRF', 'rk_update_scalar', 2.00),
    ('WRF', 'advance_uv', 1.76),
]
TRANSFORMS = ('interchange', 'unroll-and-jam', 'distribution/fusion', 'tiling')
HELD_OUT = ('PB-adi', 'PB-durbin', 'bzip2', 'Q3', 'Q5')
# Columns of the census table, in order.
COLUMNS = ('unit', 'region', 'share', 'nest', 'interchange', 'unroll-and-jam',
           'distribution/fusion', 'tiling', 'gcc -O2', 'gcc -O3', 'modelled gain')
VERDICT = re.compile(r'^(applies|legal, no gain|illegal|n/a)\b', re.I)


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


class Census(unittest.TestCase):
    def setUp(self):
        self.assertTrue(NOTE.is_file(), 'census note missing: %s' % NOTE)
        self.text = NOTE.read_text(encoding='utf8')
        self.rows = census_rows(self.text)

    def test_every_profiled_region_above_one_percent_has_a_complete_row(self):
        self.assertFalse([r['bad'] for r in self.rows if 'bad' in r], 'rows with wrong column count')
        for unit, region, share in PROFILE:
            if share <= 1.0:
                continue
            with self.subTest(unit=unit, region=region):
                hits = [r for r in self.rows if r['unit'] == unit and r['region'] == region]
                self.assertTrue(hits, 'no census row')
                for row in hits:
                    self.assertTrue(row['nest'], 'nest location empty')
                    for t in TRANSFORMS:
                        self.assertRegex(row[t], VERDICT, t)
                    for col in ('gcc -O2', 'gcc -O3', 'modelled gain'):
                        self.assertTrue(row[col], col)

    def test_go_no_go_per_transformation_and_graphite(self):
        head = re.search(r'^## Decision\n', self.text, re.M)
        self.assertTrue(head, 'no Decision section')
        body = self.text[head.end():]
        for t in TRANSFORMS:
            self.assertRegex(body, r'(?mi)^\| %s \| (go|no-go) \|' % re.escape(t))
        self.assertRegex(body, r'(?mi)^graphite: (available|not available)\b')

    def test_no_held_out_unit(self):
        for name in HELD_OUT:
            self.assertNotRegex(self.text, r'\b%s\b' % re.escape(name))


if __name__ == '__main__':
    unittest.main()
