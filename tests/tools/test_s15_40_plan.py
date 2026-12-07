"""S15-40 acceptance: the minimal-kernel plan is executable and reversible on paper.

The plan is a document, so this checks its command blocks, not a boot: there
is a switch block, a restore block that undoes every file the switch block
changes, a restore check, read-only blocks that change nothing, and a
numeric decision rule.
"""
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[2]
PLAN = ROOT / 'docs' / 'research' / 's15-40-minimal-kernel.md'
ROLES = ('readonly-host', 'readonly-card', 'switch', 'restore', 'restore-check')
# Commands that change the card, the host MPSS state or a file.
MUTATING = (
    r'micctrl(\.exe)?\s+(-r|-b|-g|--stop|--start|--shutdown|--resetdefaults|--addssh|--addcifs|--removecifs)\b',
    r'\b(Copy-Item|Set-Content|Out-File|Remove-Item|Move-Item|Add-Content)\b',
    r'\bmicflash\b',
    r'>\s*/(proc|sys|etc)/',
    r'\b(insmod|modprobe|rmmod|reboot|halt|poweroff|kill|killall)\b',
)
FORBIDDEN_ANYWHERE = (r'--resetdefaults', r'\bmicflash(\.exe)?\s+-update', r'\bgit\s+stash\b')


def blocks(text):
    """Return {role: body} for fenced blocks whose first line is '# S15-40 <role>'."""
    found = {}
    for body in re.findall(r'```[a-z]*\n(.*?)```', text, flags=re.S):
        first = body.split('\n', 1)[0]
        match = re.fullmatch(r'# S15-40 ([a-z-]+)', first.strip())
        if match:
            found.setdefault(match.group(1), []).append(body)
    return {role: '\n'.join(parts) for role, parts in found.items()}


def commands(body):
    return [line for line in body.splitlines() if line.strip() and not line.lstrip().startswith('#')]


class Plan(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.text = PLAN.read_text(encoding='utf-8') if PLAN.exists() else ''
        cls.blocks = blocks(cls.text)

    def test_every_role_has_commands(self):
        self.assertTrue(PLAN.exists(), f'{PLAN} is missing')
        for role in ROLES:
            self.assertIn(role, self.blocks, f'no "# S15-40 {role}" block')
            self.assertTrue(commands(self.blocks[role]), f'{role} block has no command')

    def test_readonly_blocks_change_nothing(self):
        for role in ('readonly-host', 'readonly-card', 'restore-check'):
            for line in commands(self.blocks.get(role, '')):
                for pattern in MUTATING:
                    self.assertIsNone(re.search(pattern, line), f'{role} mutates: {line}')

    def test_switch_backs_up_before_it_edits_and_restore_undoes_it(self):
        switch = commands(self.blocks.get('switch', ''))
        restore = '\n'.join(commands(self.blocks.get('restore', '')))
        edited = set()
        saved = set()
        for line in switch:
            backup = re.search(r'Copy-Item\s+"?\$mpss\\([\w.\\-]+)"?\s+"?\$save\\', line)
            if backup:
                saved.add(backup.group(1))
            target = re.search(r'(?:Copy-Item\s+\S+\s+|-Path\s+|\.Save\()"?\$mpss\\([\w.\\-]+)', line)
            if target and not backup:
                self.assertIn(target.group(1), saved, f'edited before backup: {line}')
                edited.add(target.group(1))
        self.assertTrue(edited, 'switch block edits no MPSS file through $mpss')
        for name in edited:
            self.assertRegex(restore, r'Copy-Item\s+"?\$save\\' + re.escape(name) + r'"?\s+"?\$mpss\\' + re.escape(name),
                             f'restore does not put back {name}')
        for body, role in ((self.blocks.get('switch', ''), 'switch'), (self.blocks.get('restore', ''), 'restore')):
            order = [m.group(1) for m in re.finditer(r'micctrl(?:\.exe)?\s+(-r|-w|-b)\b', body)]
            self.assertEqual(order[:4], ['-r', '-w', '-b', '-w'], f'{role}: reset, wait, boot, wait expected')

    def test_restore_check_compares_with_the_saved_state(self):
        check = self.blocks.get('restore-check', '')
        for needle in ('/proc/cmdline', 'uname -r', 'micctrl', 'Compare-Object'):
            self.assertIn(needle, check, f'restore check lacks {needle}')

    def test_no_forbidden_command(self):
        for role, body in self.blocks.items():
            for line in commands(body):
                for pattern in FORBIDDEN_ANYWHERE:
                    self.assertIsNone(re.search(pattern, line), f'{role}: {line}')

    def test_decision_rule_is_numeric(self):
        match = re.search(r'^## Decision rule\n(.*?)(?=^## |\Z)', self.text, flags=re.S | re.M)
        self.assertIsNotNone(match, 'no "## Decision rule" section')
        rule = match.group(1)
        self.assertRegex(rule, r'\b5%', 'the 5% kill threshold from P12 is missing')
        self.assertRegex(rule, r'(?i)\bno-go\b')
        self.assertRegex(rule, r'(?i)\bgo\b')

    def test_decision_rule_covers_the_band_between_the_thresholds(self):
        match = re.search(r'^## Decision rule\n(.*?)(?=^## |\Z)', self.text, flags=re.S | re.M)
        rule = match.group(1) if match else ''
        band = re.search(r'between 1% and 5%[^\n]*(?:\n(?!\d+\. )[^\n]*)*', rule)
        self.assertIsNotNone(band, 'no rule for a mean lost time between 1% and 5%')
        self.assertRegex(band.group(0), r'(?i)stage 1 runs')
        self.assertRegex(band.group(0), r'(?i)stage 2 (does not|is skipped)')


if __name__ == '__main__':
    unittest.main()
