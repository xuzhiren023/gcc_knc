"""S15-63: every whole program has source, pin, licence, build status and a verified output.

Reads bench/whole_programs/manifest.json, the record the engineer writes after the owner approves
the downloads (.work/_shared/S15-63/DOWNLOADS-PROPOSAL.md). Red until that file exists.
"""
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'tools'))
import s15_63  # noqa: E402
MANIFEST = ROOT / 'bench' / 'whole_programs' / 'manifest.json'
PROGRAMS = ['clox', 'nbody', 'fannkuch-redux', 'spectral-norm', 'tramp3d-v4', 'bullet']
CONFIGS = ['gcc5-O2', 'knc-O2', 'knc-O3-march=knc', 'knc-mphinix']
BUILD_STATUS = {'built', 'failed', 'excluded'}


class WholePrograms(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = json.loads(MANIFEST.read_text()) if MANIFEST.exists() else {}

    def test_manifest_lists_all_programs(self):
        self.assertTrue(MANIFEST.exists(), 'bench/whole_programs/manifest.json is missing')
        self.assertEqual(sorted(self.data.get('programs', {})), sorted(PROGRAMS))

    def test_each_program_has_source_pin_licence(self):
        for name in PROGRAMS:
            p = self.data.get('programs', {}).get(name, {})
            for key in ('source_url', 'pin', 'licence'):
                self.assertTrue(p.get(key), f'{name}: {key} missing')
            self.assertRegex(p.get('pin', ''), r'[0-9a-f]{12,}|llvmorg-\d', f'{name}: pin is not exact')
            self.assertTrue((ROOT / p.get('licence_file', '/nonexistent')).exists()
                            or (s15_63.shared_dir(ROOT) / 'S15-63' / p.get('licence_file', '/nonexistent')).exists(),
                            f'{name}: licence_file not on disk')

    def test_each_program_has_build_status_per_config(self):
        for name in PROGRAMS:
            builds = self.data.get('programs', {}).get(name, {}).get('builds', {})
            self.assertEqual(sorted(builds), sorted(CONFIGS), f'{name}: configs')
            for cfg, b in builds.items():
                self.assertIn(b.get('status'), BUILD_STATUS, f'{name}/{cfg}')
                if b['status'] == 'failed':
                    self.assertTrue(b.get('cause'), f'{name}/{cfg}: failed build needs a cause')

    def test_each_program_has_verified_output(self):
        for name in PROGRAMS:
            v = self.data.get('programs', {}).get(name, {}).get('output_check', {})
            self.assertIn(v.get('kind'), {'expect-comments', 'exact', 'fpcmp', 'host-reference'}, name)
            self.assertIs(v.get('verified'), True, f'{name}: output not verified')
            self.assertTrue(v.get('reference'), f'{name}: no reference named')
            if name == 'nbody':
                self.assertEqual(v.get('kind'), 'exact', 'n-body is checked to all printed digits')



class CardFilesAreLF(unittest.TestCase):
    def test_write_lf_converts_and_refuses_cr(self):
        import sys, tempfile
        sys.path.insert(0, str(ROOT / 'tools'))
        import s15_63
        cr, lf = chr(13), chr(10)
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / 'x.plan'
            s15_63.write_lf(f, 'a' + cr + lf + 'b' + lf)
            self.assertEqual(f.read_bytes(), b'a' + bytes([10]) + b'b' + bytes([10]))
            with self.assertRaises(SystemExit):
                s15_63.write_lf(f, 'a' + cr + 'b' + lf)


class VerifyIsStrict(unittest.TestCase):
    def setUp(self):
        self.w = next(w for w in s15_63.workloads() if w['id'] == 'nbody-1000')
        good = s15_63.reference_text(self.w).splitlines()
        self.good = dict(key='nbody-1000', cfg='c', exit=0, timeout=False, ns=1, stdout=good)
        self.bad = dict(self.good, stdout=good[:-1] + [good[-1] + '1'])

    def test_planted_wrong_output_fails_verify(self):
        self.assertTrue(s15_63.verify(self.w, self.good))
        self.assertFalse(s15_63.verify(self.w, self.bad))

    def test_a_configuration_is_verified_only_if_every_run_is(self):
        self.assertTrue(s15_63.config_verified(self.w, [self.good, self.good]))
        self.assertFalse(s15_63.config_verified(self.w, [self.good, self.bad]))

    def test_runs_from_the_lost_stdout_driver_do_not_verify_anything(self):
        lost = dict(self.good, stdout=[], legacy=True)
        self.assertFalse(s15_63.config_verified(self.w, [lost]))
        self.assertTrue(s15_63.config_verified(self.w, [lost, self.good]))
