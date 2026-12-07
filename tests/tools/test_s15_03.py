"""S15-03: the staged card list names every case, its command and decision rule; binaries lint clean."""
import re
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SHARED = ROOT.parent / '_shared' if ROOT.parent.name == '.work' else ROOT / '.work/_shared'
STAGE = SHARED / 'S15-03'
E02 = ['ctl_alu', 'ctl_vec', 'ctl_dep', 'c1_vst_v', 'c2_ld_vst', 'c3_jmp_v',
       'c4_x87_sc', 'c5_vpf', 'c6_sst_alu']
G07 = ['g07_t1', 'g07_t4']


def sections():
    text = (STAGE / 'README.md').read_text(encoding='utf8')
    parts = re.split(r'^### ', text, flags=re.M)[1:]
    return {p.split('\n', 1)[0].strip(): p for p in parts}


class StagedList(unittest.TestCase):
    def test_every_case_has_one_full_profile_command_rule_and_effect(self):
        found = sections()
        for case in E02 + G07:
            with self.subTest(case=case):
                self.assertIn(case, found)
                body = found[case]
                lines = [l for l in body.splitlines() if 'tools/card_run' in l]
                # lead 2026-11-18: one --benchmark line per case, full profile only
                self.assertEqual(len(lines), 1, lines)
                self.assertIn('--benchmark', lines[0])
                self.assertNotRegex(lines[0], r'--profile (3100|5100)')
                self.assertRegex(lines[0], r'diag\.mic')
                self.assertRegex(body, r'(?m)^Decision rule: \S')
                self.assertRegex(body, r'(?m)^Changes: \S')
                self.assertRegex(body, r'(?m)^Expected card time: \S')

    def test_binaries_lint_clean(self):
        for job in ('e02', 'g07'):
            binary = STAGE / job / 'diag.mic'
            self.assertTrue(binary.is_file(), str(binary))
            r = subprocess.run([sys.executable, str(ROOT / 'tools/knc_lint'), str(binary)],
                               capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_encoding_record_present(self):
        text = (STAGE / 'e02' / 'encodings.txt').read_text(encoding='utf8')
        for case in E02:
            self.assertIn(case, text)


if __name__ == '__main__':
    unittest.main()
