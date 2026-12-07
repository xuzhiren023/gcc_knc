"""S16-295: a T1 directive scope (NAME@1,3) that cannot apply is a test error, never a skipped check."""
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'tools'))
import check


class DirectiveScopeTest(unittest.TestCase):
    def test_valid_scopes(self):
        self.assertEqual(check.directive_scope('2', 4), [2])
        self.assertEqual(check.directive_scope('1,3,4', 4), [1, 3, 4])

    def test_bad_scopes_are_errors(self):
        for spec in ('0', '5', '01', '1.2', '1, 2', '', '1,', ',1', 'a', '1,0'):
            with self.assertRaises(RuntimeError, msg=spec):
                check.directive_scope(spec, 4)


if __name__ == '__main__':
    unittest.main()
