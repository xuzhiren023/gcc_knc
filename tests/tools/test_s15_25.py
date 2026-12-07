"""S15-25: the alias-precision census covers every hot function in all three arms.

Checks docs/research/s15-25-alias.md: its census table has one row per (unit, hot function) of
tools/s15_25_alias.py HOT, and every row fills the default, relaxed and tightened cells."""
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'tools'))
import s15_25_alias as A  # noqa: E402

NOTE = ROOT / 'docs/research/s15-25-alias.md'
ARMS = ('Default', 'Relaxed', 'Tightened')


def census_rows():
    lines = NOTE.read_text(encoding='utf8').splitlines()
    header, rows = None, []
    for line in lines:
        if not line.lstrip().startswith('|'):
            header = None if rows else header
            continue
        cells = [c.strip() for c in line.strip().strip('|').split('|')]
        if header is None and all(a in cells for a in ('Unit', 'Hot function') + ARMS):
            header = cells
            continue
        if header and not re.fullmatch(r'[-: ]+', ''.join(cells)):
            rows.append(dict(zip(header, cells)))
    return rows


class Census(unittest.TestCase):
    def test_every_hot_function_has_all_three_arms(self):
        rows = census_rows()
        seen = {(r['Unit'], r['Hot function'].strip('`')) for r in rows}
        wanted = {(u, h) for u in A.UNITS for h in A.HOT[u]}
        self.assertEqual(wanted - seen, set(), 'hot functions without a census row')
        self.assertEqual(seen - wanted, set(), 'census rows that are not hot functions')
        for r in rows:
            for arm in ARMS:
                self.assertTrue(r.get(arm, '').strip(), '%s %s: empty %s cell' % (r['Unit'], r['Hot function'], arm))

    def test_no_held_out_unit(self):
        for u in A.UNITS:
            self.assertFalse(re.search(r'bzip2|Q3|Q5|adi$|durbin', u), u)


if __name__ == '__main__':
    unittest.main()
