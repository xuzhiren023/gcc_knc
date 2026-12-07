"""Card accounting from a small shared-ledger fixture."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]


class CardLedgerReportTest(unittest.TestCase):
    def test_ticket_and_sprint_totals(self):
        scratch = ROOT / '.scratch'
        scratch.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=scratch) as directory:
            root = Path(directory)
            tickets = root / 'tickets'
            tickets.mkdir()
            for number, state in [(1, 'done'), (2, 'rejected'), (3, 'doing')]:
                ticket = f'S16-{number:02}'
                (tickets / f'{ticket}.md').write_text(
                    f'---\nid: {ticket}\nsprint: s16\nstate: {state}\n---\n', encoding='utf8')

            def event(job, kind, second, **fields):
                time_key = {'queued': 'queuedTime', 'start': 'startTime', 'finish': 'endTime'}[kind]
                return {'project': 'gcc-knc', 'jobId': job, 'event': kind,
                        time_key: f'2026-11-28T16:00:{second:02}Z', **fields}

            turn = 'claude-turn-gcc-knc-fixture'
            rows = [
                event(turn, 'queued', 0, purpose='lead queue: .work/_shared/S16-01/out.txt'),
                event('measurement', 'start', 4, timingValid=True),
                event('packed-child', 'start', 4, parentJobId='measurement'),
                event('unattributed', 'finish', 17, startTime='2026-11-28T16:00:13Z', outcome='success'),
                event('packed-child', 'finish', 19, parentJobId='measurement', outcome='success'),
                event('measurement', 'finish', 19, outcome='success'),
                event(turn, 'finish', 20, outcome='done'),
                event('bad-archive', 'start', 21, ticket='S16-01', submitTime='2026-11-28T16:00:19Z'),
                event('bad-archive', 'finish', 36, outcome='infrastructure-failure'),
                event('diagnosis', 'start', 37, ticket='S16-02', category='repeated-diagnosis'),
                event('diagnosis', 'finish', 40, outcome='success'),
                event('calibration', 'start', 41, ticket='S16-03', category='calibration'),
                event('calibration', 'finish', 43, outcome='success'),
                event('acceptance', 'start', 44, ticket='S16-03', category='acceptance'),
                event('acceptance', 'finish', 49, outcome='success'),
                event('foreign', 'start', 45, project='phiweather', ticket='S16-03'),
                event('foreign', 'finish', 55, project='phiweather', outcome='success'),
            ]
            ledger = root / 'jobs.jsonl'
            fixture = ''.join(json.dumps(row) + '\n' for row in rows)
            ledger.write_text(fixture, encoding='utf8')
            report = subprocess.run(
                [sys.executable, str(ROOT / 'tools/card_ledger_report.py'), '--ledger', str(ledger),
                 '--tickets', str(tickets), '--sprint', 'S16'], capture_output=True, text=True)
            self.assertEqual(report.returncode, 0, report.stderr)
            lines = report.stdout.splitlines()
            self.assertIn('S16-01 approved jobs=2 card-s=30.000 wait-s=6.000 (2/2 known)', lines)
            self.assertIn('S16-02 rejected jobs=1 card-s=3.000 wait-s=n/a (0/1 known)', lines)
            self.assertIn('S16-03 open jobs=2 card-s=7.000 wait-s=n/a (0/2 known)', lines)
            self.assertIn('S16 approved=1 rejected=1 open=1 jobs=5 card-s=40.000 wait-s=6.000 (2/5 known)', lines)
            self.assertIn('  successful-measurement jobs=1 card-s=15.000', lines)
            self.assertIn('  failed-infrastructure jobs=1 card-s=15.000', lines)
            self.assertIn('  repeated-diagnosis jobs=1 card-s=3.000', lines)
            self.assertIn('  calibration jobs=1 card-s=2.000', lines)
            self.assertIn('  acceptance jobs=1 card-s=5.000', lines)
            self.assertIn('Approved tickets=1 approved-card-min=0.500 card-min-per-approved-ticket=0.667', lines)
            self.assertIn('Unattributed (S16 window) jobs=1 card-s=4.000', lines)
            self.assertEqual(ledger.read_text(encoding='utf8'), fixture)
