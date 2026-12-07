"""S15-09: the per-flag table covers every -O2/-O3 optimizer difference the installed GCC 16.2 reports.

Runs the installed compiler's `-Q --help=optimizers` at -O2 and -O3 (KNC is the default target) and
checks that docs/research/s15-09-o3-flags.md has one table row per differing flag, with a decision."""
import os
import re
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SHARED = ROOT.parent / '_shared' if ROOT.parent.name == '.work' else ROOT / '.work/_shared'
CC = SHARED / 'gcc-knc-16.2.0-4/bin/k1om-mpss-linux-gcc.exe'
NOTE = ROOT / 'docs/research/s15-09-o3-flags.md'


def optimizers(level):
    env = dict(os.environ)
    env['PATH'] = str(SHARED / 'toolchain/cygwin/bin') + os.pathsep + env.get('PATH', '')
    text = subprocess.run([str(CC), '-march=knc', level, '-Q', '--help=optimizers'], env=env,
                          capture_output=True, text=True, check=True).stdout
    states = {}
    for line in text.splitlines():
        m = re.match(r'\s+(-f[\w-]+)(=\S*)?\s+(.*)$', line)
        if m:
            states[m.group(1)] = m.group(3).strip()
    return states


def table_rows():
    rows = {}
    for line in NOTE.read_text(encoding='utf8').splitlines():
        cells = [c.strip() for c in line.strip().strip('|').split('|')]
        if line.lstrip().startswith('|') and cells and re.fullmatch(r'`-f[\w-]+`', cells[0]):
            rows[cells[0].strip('`')] = cells
    return rows


class FlagTable(unittest.TestCase):
    def test_every_o2_o3_difference_has_a_row_and_a_decision(self):
        o2, o3 = optimizers('-O2'), optimizers('-O3')
        differences = sorted(f for f in o3 if o2.get(f) != o3[f])
        self.assertGreaterEqual(len(differences), 10, differences)  # GCC 16.2 reports 13 for KNC
        rows = table_rows()
        for flag in differences:
            with self.subTest(flag=flag):
                self.assertIn(flag, rows)
                self.assertRegex(rows[flag][-1], r'^(yes|no)\b', rows[flag])


if __name__ == '__main__':
    unittest.main()
