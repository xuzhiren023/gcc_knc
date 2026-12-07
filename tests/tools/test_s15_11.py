"""S15-11: the staged card list names the huge-page facts job and both probes, each with one command,
a decision rule and an expected time; timed jobs are exclusive; root changes are only a proposal."""
import re
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SHARED = ROOT.parent / '_shared' if ROOT.parent.name == '.work' else ROOT / '.work/_shared'
STAGE = SHARED / 'S15-11'
JOBS = {'facts': False, 'column': True, 'streams': True}   # job -> timed


def readme():
    return (STAGE / 'README.md').read_text(encoding='utf8')


def sections():
    parts = re.split(r'^### ', readme(), flags=re.M)[1:]
    return {p.split('\n', 1)[0].strip(): p for p in parts}


class StagedList(unittest.TestCase):
    def test_every_job_has_one_command_rule_effect_and_time(self):
        found = sections()
        for job, timed in JOBS.items():
            with self.subTest(job=job):
                self.assertIn(job, found)
                body = found[job]
                lines = [l for l in body.splitlines() if 'tools/card_run' in l]
                self.assertEqual(len(lines), 1, lines)
                self.assertRegex(lines[0], r'hugeprobe\.mic %s\b' % job)
                if timed:
                    self.assertIn('--benchmark', lines[0])
                self.assertRegex(body, r'(?m)^Decision rule: \S')
                self.assertRegex(body, r'(?m)^Changes: \S')
                self.assertRegex(body, r'(?m)^Expected card time: \S')

    def test_card_lines_change_no_os_setting(self):
        text = readme()
        runs = [l for l in text.splitlines() if 'tools/card_run' in l]
        for line in runs:
            self.assertNotRegex(line, r'echo|sysctl|mount|nr_hugepages|nr_overcommit')
        # the read-only fact commands and the root proposal are separate, named sections
        self.assertRegex(text, r'(?m)^## Read-only card facts')
        self.assertRegex(text, r'(?m)^## Proposal for the owner \(root, not run\)')

    def test_probe_lints_clean(self):
        binary = STAGE / 'hugeprobe.mic'
        self.assertTrue(binary.is_file(), str(binary))
        r = subprocess.run([sys.executable, str(ROOT / 'tools/knc_lint'), str(binary)],
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)


if __name__ == '__main__':
    unittest.main()
