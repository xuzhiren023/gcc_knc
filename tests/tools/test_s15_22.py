"""S15-22: the recent-research survey has a complete ranked table and a ticket draft with a gate for each top row.

Checks only the shape the ticket asks for (docs/research/s15-22-research-survey.md):
  * the "## Ranked survivors" table has every column filled for every row, at most 15 rows, ranks 1..N;
  * each row names a 2023-2026 venue/year and an http(s) link, a KNC fit verdict, a GCC 16 status,
    a gain class from a fixed vocabulary and a model-first estimate that carries a number;
  * the top 3-5 ranks each have a "### Draft D<n> (rank <r>)" section, state ready for sprint s15 (lead note
    2026-11-19 08:00 EST), with a model-first gate, acceptance, a knc-twin concept check that gives cycles per
    element (marked unvalidated where the twin says so) and the knc-optimize rule it relies on.
It does not judge the research itself; the lead reviews that.
"""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
NOTE = ROOT / 'docs/research/s15-22-research-survey.md'

COLUMNS = ('rank', 'idea', 'paper', 'venue, year', 'link', 'what it does', 'KNC fit',
           'GCC 16', 'existing tickets', 'gain class', 'model-first estimate')
FIT = re.compile(r'^(yes|partial)\b', re.I)
GCC = re.compile(r'^(no|partial|yes)\b', re.I)
GAIN = re.compile(r'^(large|medium|small|enabler)\b', re.I)
YEAR = re.compile(r'\b(2023|2024|2025|2026)\b')
LINK = re.compile(r'https?://\S+')
DRAFT = re.compile(r'^### Draft D(\d+) \(rank (\d+)\)', re.M)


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
        if not line.startswith('|') or re.match(r'^\|\s*(:?-+|Rank\b)', line):
            continue
        cells = [c.strip() for c in line.strip().strip('|').split('|')]
        rows.append(dict(zip(COLUMNS, cells)) if len(cells) == len(COLUMNS) else {'bad': line})
    return rows


class Survey(unittest.TestCase):
    def setUp(self):
        self.assertTrue(NOTE.is_file(), 'survey note missing: %s' % NOTE)
        self.text = NOTE.read_text(encoding='utf8')
        self.rows = table_rows(section(self.text, 'Ranked survivors'))

    def test_ranked_table_is_complete(self):
        self.assertTrue(self.rows, 'no ranked survivors table')
        self.assertFalse([r['bad'] for r in self.rows if 'bad' in r], 'rows with wrong column count')
        self.assertLessEqual(len(self.rows), 15)
        self.assertEqual([r['rank'] for r in self.rows], [str(i) for i in range(1, len(self.rows) + 1)])
        for row in self.rows:
            with self.subTest(rank=row['rank']):
                self.assertFalse([c for c in COLUMNS if not row[c]], 'empty cell')
                self.assertRegex(row['venue, year'], YEAR)
                self.assertRegex(row['link'], LINK)
                self.assertRegex(row['KNC fit'], FIT)
                self.assertRegex(row['GCC 16'], GCC)
                self.assertRegex(row['gain class'], GAIN)
                self.assertRegex(row['model-first estimate'], r'\d')

    def test_top_ranks_have_ticket_drafts_with_gate(self):
        drafts = list(DRAFT.finditer(self.text))
        ranks = sorted(int(m.group(2)) for m in drafts)
        self.assertTrue(3 <= len(ranks) <= 5, 'need 3-5 drafts, found %d' % len(ranks))
        self.assertEqual(ranks, list(range(1, len(ranks) + 1)), 'drafts must cover the top ranks')
        for i, m in enumerate(drafts):
            end = drafts[i + 1].start() if i + 1 < len(drafts) else len(self.text)
            nxt = re.search(r'^## ', self.text[m.end():end], re.M)
            body = self.text[m.end():m.end() + nxt.start()] if nxt else self.text[m.end():end]
            with self.subTest(draft=m.group(0)):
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
