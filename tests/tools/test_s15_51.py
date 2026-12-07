"""S15-51: the ICC-for-KNC inference has a complete inventory and a ready ticket text for every new gap.

Checks only the shape the ticket asks for (docs/research/s15-51-icc-inference.md):
  * the "## Inventory" table has every column filled for every row, ids I01..In in order;
  * each row cites a source (an R-number from knc-references.md or a named local file) and a page, slide or
    HTML heading, states the ICC behaviour, the GCC-KNC verdict from a fixed vocabulary and a classification:
    match, ticketed or no-go with the ticket id, policy with the ADR, out of scope with a reason, or new with a
    gap id G<n>;
  * every gap id named by a "new" row has a "### Gap G<n>" section (and every such section is named by a row)
    with state ready for sprint s15, a model-first gate, acceptance, a knc-twin concept check that gives cycles
    per element and is marked unvalidated_scenario_estimate, and the knc-optimize rule it relies on.
It does not judge the inference or the compiler evidence; the lead reviews those.
"""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
NOTE = ROOT / 'docs/research/s15-51-icc-inference.md'

COLUMNS = ('id', 'source', 'page', 'ICC behaviour', 'shape', 'GCC-KNC verdict', 'classification')
SOURCE = re.compile(r'\bR\d\d[a-z]?\b|\b[a-z0-9]+(-[a-z0-9]+)+\.(txt|html|pdf)\b')
PAGE = re.compile(r'\bpp?\.\s*\d|\bslides? \d|\bheading\b', re.I)
VERDICT = re.compile(r'^(same|equivalent|partial|nothing|not applicable)\b', re.I)
CLASS = re.compile(r'^(match\b'
                   r'|ticketed\b.*\b(S\d+-\d+|E\d+-\d+)'
                   r'|no-go\b.*\bS\d+-\d+'
                   r'|policy\b.*\bADR-\d{4}'
                   r'|out of scope\b.*\S.*'
                   r'|new\b.*\bG\d+)', re.I)
GAP_REF = re.compile(r'^new\b.*?\b(G\d+)', re.I)
GAP = re.compile(r'^### Gap (G\d+)\b', re.M)


def section(text, title):
    head = re.search(r'^## %s\s*$' % re.escape(title), text, re.M)
    if not head:
        return ''
    rest = text[head.end():]
    nxt = re.search(r'^## ', rest, re.M)
    return rest[:nxt.start()] if nxt else rest


def table_rows(body):
    rows = []
    for line in body.splitlines():
        if not line.startswith('|') or re.match(r'^\|\s*(:?-+|ID\b)', line):
            continue
        cells = [c.strip() for c in line.strip().strip('|').split('|')]
        rows.append(dict(zip(COLUMNS, cells)) if len(cells) == len(COLUMNS) else {'bad': line})
    return rows


class Inference(unittest.TestCase):
    def setUp(self):
        self.assertTrue(NOTE.is_file(), 'inference note missing: %s' % NOTE)
        self.text = NOTE.read_text(encoding='utf8')
        self.rows = table_rows(section(self.text, 'Inventory'))

    def test_inventory_rows_are_complete(self):
        self.assertTrue(self.rows, 'no inventory table')
        self.assertFalse([r['bad'] for r in self.rows if 'bad' in r], 'rows with wrong column count')
        self.assertEqual([r['id'] for r in self.rows], ['I%02d' % i for i in range(1, len(self.rows) + 1)])
        for row in self.rows:
            with self.subTest(id=row['id']):
                self.assertFalse([c for c in COLUMNS if not row[c]], 'empty cell')
                self.assertRegex(row['source'], SOURCE)
                self.assertRegex(row['page'], PAGE)
                self.assertRegex(row['GCC-KNC verdict'], VERDICT)
                self.assertRegex(row['classification'], CLASS)

    def test_every_new_gap_has_a_ready_ticket_text(self):
        named = {GAP_REF.match(r['classification']).group(1) for r in self.rows
                 if 'classification' in r and GAP_REF.match(r['classification'])}
        heads = list(GAP.finditer(self.text))
        self.assertEqual(named, {m.group(1) for m in heads}, 'gap ids in rows and gap sections differ')
        for i, m in enumerate(heads):
            end = heads[i + 1].start() if i + 1 < len(heads) else len(self.text)
            nxt = re.search(r'^## ', self.text[m.end():end], re.M)
            body = self.text[m.end():m.end() + nxt.start()] if nxt else self.text[m.end():end]
            with self.subTest(gap=m.group(1)):
                self.assertRegex(body, r'(?m)^state: ready$')
                self.assertRegex(body, r'(?m)^sprint: s15$')
                self.assertRegex(body, r'(?m)^depth: (light|standard|deep)$')
                self.assertRegex(body, r'\*\*Model-first gate\.\*\*\s+\S')
                self.assertRegex(body, r'\*\*Acceptance\.\*\*\s+\S')
                check = re.search(r'\*\*Concept check \(knc-twin\)\.\*\*(.*?)(?=\n\*\*|\Z)', body, re.S)
                self.assertTrue(check, 'no knc-twin concept check')
                self.assertRegex(check.group(1), r'\d+(\.\d+)? cycles per')
                self.assertIn('unvalidated_scenario_estimate', check.group(1))
                self.assertRegex(body, r'\*\*KNC rule \(knc-optimize\)\.\*\*\s+Practice [A-Z]\d+')


if __name__ == '__main__':
    unittest.main()
