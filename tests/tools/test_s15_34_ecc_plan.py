"""S15-34: host contract for the ECC on/off/on plan. Reads files only; never touches the card."""
import re
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PROJECT = ROOT.parent.parent if ROOT.parent.name == '.work' else ROOT
PLAN = ROOT / 'docs/research/knc-ecc-p6-plan.md'
STAGE = PROJECT / '.work/_shared/S15-34'
SCRIPTS = [STAGE / 'ecc_probe.sh', STAGE / 'ecc_jobs.sh']


def section(text, title):
    m = re.search(r'^## ' + re.escape(title) + r'\n(.*?)(?=^## |\Z)', text, re.S | re.M)
    assert m, 'missing section: ' + title
    return m.group(1)


class EccPlan(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.text = PLAN.read_text(encoding='utf-8')

    def test_read_only_checks(self):
        s = section(self.text, 'Read-only checks')
        for need in ('micinfo', 'micctrl -s', 'ECC Mode', 'GDDR Size', 'ecc_probe.sh'):
            self.assertIn(need, s)

    def test_off_restore_and_check_commands(self):
        self.assertIn('--ecc disable', section(self.text, 'Switch off'))
        self.assertIn('--ecc enable', section(self.text, 'Restore to on'))
        chk = section(self.text, 'Restore check')
        for need in ('ECC Mode', 'Enabled', 'GDDR Size', 'MemTotal'):
            self.assertIn(need, chk)

    def test_decision_rule_precedes_runs_and_has_thresholds(self):
        s = section(self.text, 'Decision rule')
        for need in ('5%', '3%', 'interaction', 'kill', 'owner'):
            self.assertIn(need, s.lower() if need.islower() else s)
        self.assertLess(self.text.index('## Decision rule'), self.text.index('## Switch off'))

    def test_card_minutes_total(self):
        s = section(self.text, 'Card minutes')
        self.assertRegex(s, r'Total[^\n]*45 minutes')

    def test_staged_scripts_parse_and_write_nothing(self):
        sh = shutil.which('sh')
        for p in SCRIPTS:
            self.assertTrue(p.is_file(), str(p))
            body = p.read_text(encoding='utf-8')
            if sh:
                subprocess.run([sh, '-n', str(p)], check=True)
            for bad in (r'sysctl\s+-w', r'>\s*/(proc|sys)/', r'\bmount\b', r'\breboot\b',
                        r'\bmicctrl\b', r'\bmicsmc\b', r'\bmicflash\b', r'\bssh\b'):
                self.assertIsNone(re.search(bad, body, re.I), (p.name, bad))


if __name__ == '__main__':
    unittest.main()
