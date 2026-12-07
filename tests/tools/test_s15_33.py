"""S15-33 (bandwidth P5): the staged clock-sensitivity plan is complete and its rule is mechanical.

Checks docs/research/s15-33-clock-sensitivity.md has change, restore and restore-check commands that
use only the documented Turbo control, card job lines for every block, and a decision rule whose
thresholds are the ones tools/s15_33_clock.py applies; then checks that rule on synthetic blocks."""
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'tools'))
import s15_33_clock as C  # noqa: E402

NOTE = ROOT / 'docs/research/s15-33-clock-sensitivity.md'
BLOCK = ROOT / 'tools/s15_33_clockblock.sh'
FORBIDDEN = r'pwrenable|--ecc|micflash|set_power_limit|--pm\b|wrmsr|/dev/mem|scaling_setspeed|memfrequency|> */sys'


def section_code(title):
    text = NOTE.read_text(encoding='utf8')
    m = re.search(r'^#+ %s\n(.*?)(?=^#+ )' % re.escape(title), text, re.M | re.S)
    if not m:
        return ''
    return '\n'.join(re.findall(r'```[a-z]*\n(.*?)```', m.group(1), re.S))


def block(rates, khz=1238094, card=300.0, host=302.0):
    return {'rates': dict(rates), 'khz': {w: [khz] for w in rates}, 'card_seconds': card, 'host_seconds': host}


BASE = {'read': 185.0, 'write': 171.0, 'gemv_int8': 70.0, 'gemv_fp32': 125.0, 'c12_stream': 156.0, 'fma': 2286.0}


def scaled(factors, khz=1238094 * 1.0767, **kw):
    return block({w: v * factors.get(w, 1.0) for w, v in BASE.items()}, khz=round(khz), **kw)


class Plan(unittest.TestCase):
    def test_change_restore_check_use_only_turbo(self):
        change, restore, check = (section_code(t) for t in ('Change', 'Restore', 'Restore check'))
        for name, code in (('change', change), ('restore', restore), ('check', check)):
            self.assertIn('MicSmc.exe', code, name)
            self.assertNotRegex(code, FORBIDDEN, name)
        self.assertRegex(change, r'--turbo (enable|disable) mic0')
        self.assertRegex(restore, r'--turbo (enable|disable) mic0')
        self.assertIn('--turbo status mic0', check)
        self.assertNotRegex(BLOCK.read_text(encoding='utf8'), FORBIDDEN + r'|MicSmc|micctrl')

    def test_card_jobs_cover_every_block(self):
        jobs = section_code('Card jobs')
        for label in ('facts', 'A1', 'B', 'A2'):
            self.assertRegex(jobs, r'tools/card_run .*clockblock\.sh %s\b' % label)
        self.assertRegex(jobs, r'--benchmark --threads 240')

    def test_decision_rule_states_the_tool_thresholds(self):
        text = NOTE.read_text(encoding='utf8')
        rule = re.search(r'^## Decision rule\n(.*?)(?=^## )', text, re.M | re.S)
        self.assertTrue(rule, 'no Decision rule section')
        for name in ('DRIFT_MAX', 'TIMING_MAX', 'DF_MIN', 'KILL_E', 'BOUND_E', 'GO_GAIN', 'SLOWER_MAX'):
            self.assertIn('`%s` = %g' % (name, getattr(C, name)), rule.group(1), name)


class Rule(unittest.TestCase):
    def test_read_flat_while_fma_responds_kills_core_clock(self):
        a = block(BASE)
        r = C.decide(a, scaled({'read': 1.004, 'fma': 1.0767, 'gemv_int8': 1.06}), a)
        self.assertAlmostEqual(r['df'], 0.0767, places=3)
        self.assertEqual(r['verdicts']['read'], 'killed')
        self.assertEqual(r['verdicts']['gemv_int8'], 'supported')

    def test_no_distinct_operating_point(self):
        a = block(BASE)
        r = C.decide(a, block({w: v * 1.01 for w, v in BASE.items()}), a)
        self.assertEqual(r['status'], 'no-distinct-point')
        self.assertFalse(r['go'])

    def test_unrestored_baseline_blocks_a_verdict(self):
        a1 = block(BASE)
        a2 = block(dict(BASE, read=185.0 * 1.03))
        r = C.decide(a1, scaled({'fma': 1.0767}), a2)
        self.assertEqual(r['verdicts']['read'], 'unstable')
        self.assertFalse(r['go'])

    def test_card_clock_skew_is_corrected_from_host_time(self):
        # The card clock runs 7.67% fast at B: card-timed rates look unchanged, host time shows the gain.
        a = block(BASE)
        b = scaled({}, card=300.0 * 1.0767, host=302.0)
        r = C.decide(a, b, a)
        self.assertEqual(r['timing'], 'corrected')
        self.assertAlmostEqual(r['df'], 0.0767, places=2)
        self.assertEqual(r['verdicts']['fma'], 'supported')

    def test_throttle_or_slower_workload_is_no_go(self):
        a = block(BASE)
        b = scaled({'fma': 1.0767, 'gemv_int8': 1.06, 'write': 0.97})
        self.assertFalse(C.decide(a, b, a)['go'])
        ok = scaled({'fma': 1.0767, 'gemv_int8': 1.06})
        self.assertTrue(C.decide(a, ok, a)['go'])
        self.assertFalse(C.decide(a, ok, a, throttle_seen=True)['go'])

    def test_parser_reads_the_block_script_formats(self):
        text = '\n'.join([
            'CLOCK start=100.00', 'PHASE read start=101.00',
            '{"kind":"result","workload":"read","valid":true,"median_GBs":185.5}', 'PHASE_END t=150.00',
            'PHASE gemv_int8 start=150.00',
            '{"kind":"result","workload":"gemv","valid":true,"median_GBs":70.1,"format":"int8"}',
            'PHASE c12 start=200.00',
            'phase index=2 name=fma seconds=10 samples=9 work=2280.0 freq_khz=1238094',
            'phase index=3 name=stream seconds=10 samples=9 work=156.0 freq_khz=1238094',
            'phase index=4 name=fma seconds=10 samples=9 work=2290.0 freq_khz=1238094',
            'SAMPLE t=120.0 phase=read khz=1238094 micras_freq=x temp=x power=x', 'CLOCK end=400.00'])
        p = C.parse_block(text, host_seconds=301.5)
        self.assertEqual(p['card_seconds'], 300.0)
        self.assertEqual(p['rates']['read'], 185.5)
        self.assertEqual(p['rates']['gemv_int8'], 70.1)
        self.assertEqual(p['rates']['fma'], 2285.0)
        self.assertEqual(p['rates']['c12_stream'], 156.0)
        self.assertEqual(p['khz']['read'], [1238094])


if __name__ == '__main__':
    unittest.main()
