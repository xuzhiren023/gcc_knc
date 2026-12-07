"""Check the shared configurations for the S17 timing oracle."""
import json
import unittest
from pathlib import Path


class ScorecardSettings(unittest.TestCase):
    def test_oracle_arms_and_order(self):
        settings_path = Path(__file__).resolve().parents[2] / 'tools' / 's17-scorecard.json'
        settings = json.loads(settings_path.read_text(encoding='utf-8'))
        self.assertEqual(settings['exactness_round'], 0)
        self.assertEqual(settings['timed_round_order'], ['forward', 'reverse', 'reverse', 'forward'])
        self.assertEqual(settings['timed_round_order_overrides'], {'HPCG-large': ['forward', 'reverse']})
        self.assertEqual(settings['forward'], ['C', 'E15', 'E30', 'E60', 'E120', 'E240', 'Eauto', 'F'])
        self.assertEqual(settings['arms']['C'], {'autopar': 'off', 'cores': 1, 'contexts_per_core': 1})
        for workers, cores, contexts in [(15, 15, 1), (30, 30, 1), (60, 60, 1), (120, 60, 2), (240, 60, 4)]:
            with self.subTest(workers=workers):
                self.assertEqual(settings['arms'][f'E{workers}'], {
                    'autopar': f'-ftree-parallelize-loops={workers}',
                    'cores': cores, 'contexts_per_core': contexts,
                })
        self.assertEqual(settings['arms']['Eauto']['autopar'], '-ftree-parallelize-loops')
        self.assertEqual(settings['arms']['F']['autopar'], 'adaptive')
        for arm in ('Eauto', 'F'):
            self.assertEqual((settings['arms'][arm]['cores'], settings['arms'][arm]['contexts_per_core']), (60, 4))
        self.assertEqual(settings['fixed'], ['E15', 'E30', 'E60', 'E120', 'E240'])
        self.assertEqual(settings['regret_candidates'], ['C', *settings['fixed']])


if __name__ == '__main__':
    unittest.main()
