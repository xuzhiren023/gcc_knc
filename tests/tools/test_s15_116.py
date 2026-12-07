"""S15-116: the exactness comparison and the kill rule of the intersection race must be able to fail.

Host only (no card job). The prototype (.work/_shared/S15-116/src/isect.c) runs solo merge, solo gallop and the
serial adaptive merge/gallop on the same inputs and compares every arm's output with the merge output.
  1. the self-check passes: every arm equals merge, including duplicates, an empty side and an empty result;
  2. it rejects a planted difference and a missing output;
  3. the summary applies the kill rule (virtual oracle under 15% faster than the best adaptive control: KILL)
     and refuses a run with a failed comparison.
"""
import subprocess
import sys
import unittest

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TOOL = ROOT / 'tools/s15_116.py'
ARMS = {'merge', 'gallop', 'a4', 'a8', 'a16'}


def tool(*args, stdin=None):
    return subprocess.run([sys.executable, str(TOOL), *args], capture_output=True, text=True, input=stdin)


def line(seed, merge, gallop, a8, check='EQUAL'):
    return ('S116 n=2048 dist=C M=64 q=0.05 pre=0 seed=%d out=9 check=%s merge=%d gallop=%d a4=%d a8=%d a16=%d\n'
            % (seed, check, merge, gallop, a8 + 50, a8, a8 + 50))


class Oracle(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        built = tool('host')
        assert built.returncode == 0, 'host build failed: ' + built.stdout[-800:] + built.stderr[-800:]

    def test_every_arm_equals_merge(self):
        done = tool('selfcheck')
        self.assertEqual(done.returncode, 0, done.stdout[-1500:] + done.stderr[-500:])
        cases = [dict(f.split('=', 1) for f in l.split()[1:]) for l in done.stdout.splitlines() if l.startswith('CASE ')]
        self.assertTrue(cases, done.stdout[-500:])
        self.assertEqual({c['check'] for c in cases}, {'EQUAL'})
        self.assertEqual({c['arm'] for c in cases}, ARMS)
        self.assertTrue([c for c in cases if c['dist'] == 'dup' and int(c['out']) > 0], 'no duplicate case')
        self.assertTrue([c for c in cases if c['out'] == '0'], 'no empty result')
        self.assertTrue([c for c in cases if c['nb'] == '0'], 'no empty side')

    def test_rejects_a_planted_difference_and_a_missing_output(self):
        for plant, word in (('diff', 'DIFFER'), ('missing', 'MISSING')):
            done = tool('selfcheck', '--plant', plant)
            self.assertNotEqual(done.returncode, 0, plant)
            self.assertIn(word, done.stdout, plant)

    def test_kill_rule(self):
        near = ''.join(line(s, 1000, 2000, 1100) for s in range(5))   # oracle 9% under the control
        far = ''.join(line(s, 2000, 1000, 1250) for s in range(5))    # oracle 20% under the control
        self.assertIn('VERDICT KILL', tool('summary', '-', stdin=near).stdout)
        self.assertIn('VERDICT SURVIVE', tool('summary', '-', stdin=far).stdout)
        bad = tool('summary', '-', stdin=far + line(9, 2000, 1000, 1250, check='DIFFER'))
        self.assertNotEqual(bad.returncode, 0)
        self.assertNotIn('VERDICT', bad.stdout)


if __name__ == '__main__':
    unittest.main()
