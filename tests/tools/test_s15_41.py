"""S15-41: the controller-policy source inventory is complete, and any staged plan is reversible.

Checks docs/research/s15-41-controller-policy.md:
- the source table lists every source the ticket names, each with a status (read / partial /
  missing) and, when missing, where it would come from;
- the knob table gives a verdict for each of the four policy classes named by P13;
- every row of the plan table (if the note stages any change) has a check, a change and a
  restore command, and a documented range."""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
NOTE = ROOT / 'docs/research/s15-41-controller-policy.md'

# Sources the ticket and the bandwidth note name, matched by document number or identifier.
REQUIRED_SOURCES = ('328207-001', '328209-004', '328205-016', '330991-001',
                    'libmicmgmt', 'MPSS_Users_Guide', 'mpss-src-3.8.6')
STATUSES = ('read', 'partial', 'missing')
KNOBS = ('Row scheduling', 'Channel interleaving', 'Prefetch trigger', 'Refresh')
VERDICTS = ('documented', 'not documented', 'source missing')


def tables():
    """Every markdown table in the note, as a list of row dicts keyed by header cell."""
    out, header, rows = [], None, []
    for line in NOTE.read_text(encoding='utf8').splitlines() + ['']:
        if not line.lstrip().startswith('|'):
            if header:
                out.append(rows)
            header, rows = None, []
            continue
        cells = [c.strip() for c in line.strip().strip('|').split('|')]
        if header is None:
            header = cells
        elif not re.fullmatch(r'[-: ]+', ''.join(cells)):
            rows.append(dict(zip(header, cells)))
    return out


def table_with(*columns):
    for t in tables():
        if t and all(c in t[0] for c in columns):
            return t
    return None


class Inventory(unittest.TestCase):
    def test_every_source_listed_with_status(self):
        t = table_with('Source', 'Status', 'Where from')
        self.assertIsNotNone(t, 'no source table with Source / Status / Where from')
        for ident in REQUIRED_SOURCES:
            hits = [r for r in t if ident in r['Source']]
            self.assertTrue(hits, 'source %s not listed' % ident)
        for r in t:
            status = r['Status'].lower()
            self.assertIn(status, STATUSES, '%s: status %r' % (r['Source'], r['Status']))
            if status == 'missing':
                self.assertTrue(r['Where from'].strip(' -'), '%s: missing with no origin' % r['Source'])

    def test_every_knob_has_a_verdict(self):
        t = table_with('Knob', 'Verdict', 'Evidence')
        self.assertIsNotNone(t, 'no knob table with Knob / Verdict / Evidence')
        seen = {r['Knob']: r for r in t}
        for k in KNOBS:
            self.assertIn(k, seen, 'knob %s has no row' % k)
            self.assertIn(seen[k]['Verdict'].lower(), VERDICTS, k)
            self.assertTrue(seen[k]['Evidence'].strip(' -'), '%s: no evidence' % k)

    def test_plan_rows_are_reversible(self):
        knobs = table_with('Knob', 'Verdict', 'Evidence') or []
        documented = [r['Knob'] for r in knobs if r['Verdict'].lower() == 'documented']
        plan = table_with('Setting', 'Check', 'Change', 'Restore', 'Documented range')
        if documented:
            self.assertIsNotNone(plan, 'documented knobs %s but no plan table' % documented)
        for r in plan or []:
            for col in ('Check', 'Change', 'Restore', 'Documented range'):
                self.assertTrue(r[col].strip(' -'), '%s: empty %s' % (r['Setting'], col))


if __name__ == '__main__':
    unittest.main()
