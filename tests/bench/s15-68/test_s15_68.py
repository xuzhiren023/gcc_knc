"""S15-68 host test: the delivery model, the probes' decision rules and the staged case lists.

Host only, never on the card:
    python tools/run.py --name S15-68-host --inputs tests/bench/s15-68 -- python tests/bench/s15-68/test_s15_68.py
"""
import importlib.util
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
PROJECT = ROOT.parent.parent if ROOT.parent.name == '.work' else ROOT
TC = PROJECT / '.work/_shared/toolchain'
spec = importlib.util.spec_from_file_location('analyze', HERE / 'analyze.py')
analyze = importlib.util.module_from_spec(spec)
spec.loader.exec_module(analyze)


def case(name, rate, spread=0.005, readers=120, writers=0, chase=None, valid=True, page=2097152):
    row = {'kind': 'case', 'name': name, 'valid': valid, 'readers': readers, 'writers': writers,
           'gbs': [rate * (1 + spread * d) for d in (-1, -0.5, 0, 0.5, 1)]}
    row['read_gbs'], row['write_gbs'] = (row['gbs'], [0] * 5) if readers else ([0] * 5, row['gbs'])
    if chase is not None:
        row.update(chase_ns=[chase] * 5, chase_page_bytes=page)
    return row


def probe(cases, depth=2.0, mu=12.0, period=16, page=2097152, chase_core=-1, end=True, scan=True, skip=()):
    """One card.sh probe as the driver prints it: PROBE line, config, scan and map rows, cases, end."""
    rows = [{'kind': 'config', 'page_bytes': page, 'chase_core': chase_core}]
    if scan:
        for phase in range(0, 62, 8):
            d = (phase - 37) % 62
            rows.append({'kind': 'scan', 'G': 62, 'M': 16, 'phase': phase, 'gbs': mu * 62 / max(d, 62 - d), 'valid': True})
        rows.append({'kind': 'map', 'G': 62, 'phase': 37, 'depth': depth, 'min_gbs': mu, 'map_found': depth >= 1.5})
        for classes, rate in ((16, mu), (8, mu * (1 if period == 8 else 2)), (32, mu * (0.5 if period == 32 else 1))):
            rows.append({'kind': 'scan', 'G': 62, 'M': classes, 'phase': 37, 'gbs': rate, 'valid': True})
    rows += [c for c in cases if c['name'] not in skip] + [{'kind': 'skip', 'name': name, 'why': 'test'} for name in skip]
    if end is not None:
        rows.append({'kind': 'end', 'valid': end})
    line = 'PROBE --mib 2048 ' + ('--scan ' if scan else '') + '--case ' + ' '.join(c['name'] for c in cases)
    return '\n'.join([line] + [json.dumps(r) for r in rows]) + '\n'


def map_cases(mu=12.0, block=188.0, wmu=11.0, closing=1.01):
    return [case('block', block), case('conc1@8', mu), case('conc1@16', 0.98 * mu), case('conc1@120', 0.6 * mu),
            case('conc2@16', 2 * mu), case('comb', min(16 * mu, block)), case('bank1@16', mu), case('bank16@16', 0.5 * mu),
            case('wblock@60', 172.0, readers=0, writers=60), case('wconc1@8', wmu, readers=0, writers=8),
            case('block', block * closing)]


def map_verdict(cases=None, **options):
    return analyze.map_verdict(analyze.parse(probe(map_cases() if cases is None else cases, **options)))


class Model(unittest.TestCase):
    def test_pool_and_queue_reproduce_the_delivery_curve(self):
        latency, n = analyze.model('queue')
        self.assertTrue(22 <= n <= 25, n)
        for cores, measured in analyze.P1_RATE.items():
            self.assertLess(abs(analyze.solve(cores, n, latency) / measured - 1), 0.05, cores)
        self.assertTrue(215 <= analyze.fit_queue()[2] <= 226)
        # More lines in flight pay less and less: the capacity, not the pool, sets the asymptote.
        gains = [analyze.solve(60, m, latency) for m in (24, 32, 48, 96)]
        self.assertEqual(gains, sorted(gains))
        self.assertLess(gains[-1], analyze.fit_queue()[2])
        self.assertLess(analyze.solve(60, 48, analyze.model('power')[0]), 250)

    def test_turbo_elasticity_needs_queueing_on_both_clocks(self):
        # S15-33 measured 0.41-0.45. All queueing memory-clocked gives at most core_share/(1+slope);
        # all queueing core-clocked gives at least slope/(1+slope).
        for slope in (1.47, 2.68):
            self.assertLess(analyze.clock_elasticity(292 / 477, 0, slope), 0.41)
            self.assertGreater(analyze.clock_elasticity(0, 1, slope), 0.45)

    def test_balance_loss_is_small_when_channels_are_saturated(self):
        self.assertGreater(analyze.balance_loss(k_sat=5.1), 0.94)
        self.assertLess(analyze.balance_loss(k_sat=7.2), 0.90)


class Rules(unittest.TestCase):
    def test_phase_fit_recovers_the_channel_phase(self):
        points = [(p, 14.0 * 62 / max((p - 37) % 62, 62 - (p - 37) % 62)) for p in range(0, 62, 8)]
        phase, mu, rms = analyze.vfit(points, 62)
        self.assertLess(abs(phase - 37), 0.6)
        self.assertLess(abs(mu - 14.0), 0.1)
        self.assertLess(rms, 0.01)

    def test_map_classes_for_reads_and_writes(self):
        bound = map_verdict()
        self.assertTrue(bound['valid'] and bound['verdict'].startswith('A'), bound)
        self.assertEqual((bound['period'], bound['servers']), (16, 16))
        self.assertTrue(bound['fronts_hurt'] and bound['bank_structure'] and bound['reference_ok'])
        self.assertLess(abs(bound['write']['ratio'] - 16 * 11 / 172), 0.01)
        self.assertTrue(bound['write']['verdict'].startswith('A'))
        self.assertTrue(map_verdict(map_cases(mu=20.0, wmu=14.0), mu=20.0)['verdict'].startswith('B'))
        middle = map_verdict(map_cases(mu=15.0, wmu=17.0), mu=15.0)
        self.assertTrue(middle['verdict'].startswith('C') and middle['write']['verdict'].startswith('B'))
        self.assertFalse(map_verdict(map_cases(block=150.0))['reference_ok'])

    def test_map_ratio_uses_the_period_the_scan_found(self):
        eight = map_verdict(map_cases(mu=24.0, wmu=22.0), mu=24.0, period=8)
        self.assertEqual((eight['period'], eight['servers']), (8, 8))
        self.assertLess(abs(eight['ratio'] - 8 * 24.0 / 188.0), 1e-9)       # 1.02, not 16 x 24 / 188 = 2.04
        self.assertTrue(eight['verdict'].startswith('A') and eight['write']['verdict'].startswith('A'))
        wide = map_verdict(map_cases(mu=24.0), mu=24.0, period=32)          # one class of 16 lies on two servers
        self.assertEqual((wide['period'], wide['servers']), (32, 16))

    def test_map_gates(self):
        self.assertTrue(map_verdict(depth=1.1)['verdict'].startswith('KILLED'))                 # scan finds no map
        self.assertTrue(analyze.map_verdict(analyze.parse(''))['verdict'].startswith('INCOMPLETE'))
        self.assertTrue(map_verdict(skip=('comb',))['verdict'].startswith('INCOMPLETE'))        # a skip row
        text = probe(map_cases()).replace(json.dumps(case('conc2@16', 24.0)) + '\n', '')
        self.assertIn('conc2@16', analyze.map_verdict(analyze.parse(text))['verdict'])          # a missing case
        self.assertTrue(map_verdict(end=None)['verdict'].startswith('INCOMPLETE'))
        self.assertTrue(map_verdict(end=False)['verdict'].startswith('INVALID'))
        self.assertTrue(map_verdict(page=4096)['verdict'].startswith('INVALID'))
        self.assertTrue(map_verdict(map_cases()[:-1])['verdict'].startswith('INCOMPLETE'))      # one block row only
        self.assertTrue(map_verdict(map_cases(closing=1.05))['verdict'].startswith('INVALID'))  # drift
        no_period = probe(map_cases()).replace('"M": 8, "phase": 37, "gbs": 24.0', '"M": 8, "phase": 37, "gbs": 16.8')
        self.assertTrue(analyze.map_verdict(analyze.parse(no_period))['verdict'].startswith('INCOMPLETE'))
        bad = map_cases()
        bad[3] = case('conc1@120', 7.0, valid=False)
        self.assertTrue(map_verdict(bad)['verdict'].startswith('INVALID'))

    def affine(self, comb=205.0, seg=176.0, w30=165.0, mix=160.0, **options):
        first = [case('block', 188.0), case('comb', comb), case('grp0', 186.0), case('grp4', 190.0), case('block', 188.5),
                 case('wblock@30', w30, writers=30, readers=0), case('wblock@60', 172.0, writers=60, readers=0),
                 case('rhalf@60', 100.0, readers=30), case('whalf@60', 90.0, readers=0, writers=30),
                 case('rwmix@60', mix), case('rwseg@60', seg), case('rwsegx@60', 158.0), case('rwmix@60', mix * 1.005)]
        second = [case('block', 175.0), case('comb', 176.0), case('grp0', 174.0), case('block', 175.5)]
        return analyze.affine_verdict(analyze.parse(probe(first, **options) + probe(second)))

    def test_affine_and_segregation_need_five_percent_without_overlap(self):
        go = self.affine()
        self.assertEqual(go['verdict'], 'GO channel-affine ownership; GO read/write segregation')
        self.assertTrue(go['teams'][0]['comb_wins'] and not go['teams'][1]['comb_wins'])
        self.assertLess(abs(go['rw']['mix_cost'] - (1 - 160 / 190)), 1e-9)
        self.assertEqual(go['write']['verdict'].split(':')[0], 'server-bound')
        no = self.affine(comb=194.0, seg=165.0, w30=120.0)
        self.assertEqual(no['verdict'], 'NO-GO channel-affine ownership; NO-GO read/write segregation')
        self.assertEqual(no['write']['verdict'], 'queueing like reads')

    def test_segregation_is_killed_when_the_mix_already_reaches_the_solo_sum(self):
        # 181 of 190 is 95.3%: nothing to recover, even if a segregated case is 5% faster.
        killed = self.affine(mix=181.0, seg=195.0)
        self.assertTrue(killed['rw']['nothing_to_recover'] and killed['rw']['seg_wins'])
        self.assertIn('KILLED read/write segregation', killed['verdict'])
        self.assertFalse(self.affine(mix=180.0, seg=195.0)['rw']['nothing_to_recover'])

    def test_affine_gates(self):
        self.assertTrue(self.affine(depth=1.2)['verdict'].startswith('INCOMPLETE'))     # this phase's own scan
        self.assertTrue(self.affine(page=4096)['verdict'].startswith('INVALID'))
        self.assertTrue(self.affine(skip=('rwseg@60',))['verdict'].startswith('INCOMPLETE'))

    def latency(self, page=2097152, **options):
        first = [case('idle/all', 0, chase=292.0, page=page)] + [case('idle/c%d' % c, 0, chase=285.0 + c) for c in range(16)]
        first += [case('block/all', 188.0, chase=477.0), case('conc1@16/c8', 14.0, chase=420.0),
                  case('wblock@59/all', 172.0, chase=300.0, readers=0, writers=59), case('block/all', 188.2, chase=480.0)]
        second = [case('idle/c%d' % c, 0, chase=280.0 + 2 * c) for c in range(16)]
        return analyze.latency_verdict(analyze.parse(probe(first, chase_core=59, **options) + probe(second, chase_core=29)))

    def test_latency_coupling_and_gates(self):
        out = self.latency()
        self.assertTrue(out['valid'])
        self.assertAlmostEqual(out['loaded_ratio'], 477 / 292)
        self.assertTrue(out['coupled'])
        self.assertFalse(out['write_congests_reads'])
        self.assertEqual(out['class_spread_ns'], [15.0, 30.0])
        self.assertEqual(out['core_29'][3], 286.0)
        self.assertTrue(self.latency(page=4096)['verdict'].startswith('INVALID'))       # the chase region's pages
        self.assertTrue(self.latency(depth=1.0)['verdict'].startswith('INCOMPLETE'))

    def pool(self, page=2097152, mix=16):
        latency, rows = 292.0, [{'kind': 'pool_config', 'threads': 1, 'page_bytes': page}]
        pools = {'p0': 8, 'p1': 8, 'mix01': mix}
        for k in (1, 2, 4, 6, 8, 10, 12, 16, 20, 24, 28, 32, 40, 48, 64, 96):
            rows.append({'kind': 'pool', 'thread': 0, 'class': 'ld', 'K': k, 'last_ns': 0, 'all_ns': k * latency, 'settled_ns': k * latency})
            if k <= 64:
                rows.append({'kind': 'pool', 'thread': 0, 'class': 'seq', 'K': k, 'last_ns': 0, 'all_ns': k * latency / 10, 'settled_ns': 0})
            for cls, n in pools.items():       # hints queue: the last line arrives after K/n latencies
                waves = max(1.0, k / n)
                rows.append({'kind': 'pool', 'thread': 0, 'class': cls, 'K': k, 'last_ns': latency * waves,
                             'all_ns': latency * waves + 4 * k, 'settled_ns': 4.0 * k})
        rows.append({'kind': 'end', 'valid': True})
        text = 'PROBE --pool 1 --alarm 120\n' + '\n'.join(json.dumps(r) for r in rows) + '\n'
        return analyze.pool_verdict(analyze.parse(text + probe([case('block@1', 4.7, readers=1)], scan=False)))

    def test_pool_rule_finds_a_second_pool(self):
        out = self.pool()
        classes = out['probe1_thread0']['classes']
        self.assertLess(abs(classes['p0']['n'] - 8), 0.5)
        self.assertLess(abs(classes['mix01']['n'] - 16), 1.0)
        self.assertTrue(out['new_pool'] and out['verdict'].startswith('GO'))
        self.assertLess(abs(out['probe1_thread0']['seq_lines_in_flight'] - 10), 0.01)
        self.assertEqual(out['one_core_streams_gbs'], [('block@1', 4.7)])
        self.assertTrue(self.pool(mix=9)['verdict'].startswith('NO-GO'))
        self.assertTrue(self.pool(page=4096)['verdict'].startswith('INVALID'))


    def fronts(self, both=13.5, one_channel=4.0, p2_core=5.4, p2_card=223.0, **options):
        one = lambda rate, extra=(): [case('block@1', rate, readers=1)] + list(extra) + [case('block@1', rate * 1.002, readers=1)]
        card = lambda grp: [case('block', 203.0), case('grp0', grp), case('comb', 217.0), case('block', 203.4)]
        text = probe([case('block', 203.0), case('conc1@16', 11.3), case('conc2x@16', both), case('conc2@16', 22.6),
                      case('block', 203.5)], scan=False, **options)
        text += probe(one(5.33, [case('conc1@1', 5.3, readers=1), case('block', 5.33, readers=2), case('conc2', 5.3, readers=2),
                                 case('conc1', one_channel, readers=2), case('bank1', 4.2, readers=2), case('bank8', 4.1, readers=2),
                                 case('conc2', 5.31, readers=2)]), scan=False)
        text += probe(one(p2_core, [case('block', p2_core * 0.99, readers=2)]), scan=False)
        text += probe(one(5.2, [case('block', 5.25, readers=2)]), scan=False)
        text += probe(card(223.0), scan=False) + probe(card(p2_card), scan=False) + probe(card(221.0), scan=False)
        return analyze.fronts_verdict(analyze.parse(text))

    def test_fronts_period_front_effect_and_far_class(self):
        out = self.fronts()
        self.assertEqual(out['verdict'], 'period 16; front effect; far-hint class changes nothing on one core, NO-GO on the card')
        self.assertLess(abs(out['period']['ratio'] - 13.5 / 22.6), 1e-9)
        self.assertEqual(self.fronts(both=22.0)['period']['period'], 32)
        self.assertIsNone(self.fronts(both=18.5)['period']['period'])
        self.assertEqual(self.fronts(one_channel=5.2)['fronts']['effect'], 'no front effect')
        self.assertEqual(self.fronts(one_channel=4.8)['fronts']['effect'], 'unclear')
        opened = self.fronts(p2_core=9.0, p2_card=240.0)
        self.assertTrue(opened['far']['p2']['opens_pool'] and opened['far']['p2']['card_wins'])
        self.assertFalse(opened['far']['e1']['opens_pool'])
        self.assertIn('opens the pool on one core, GO on the card', opened['verdict'])
        self.assertTrue(self.fronts(page=4096)['verdict'].startswith('INVALID'))
        self.assertTrue(self.fronts(skip=('conc2@16',))['verdict'].startswith('INCOMPLETE'))


    def fixed(self, comb60=214.0, comb48=195.0, shuffled=199.0, grp48=190.0, **options):
        def team(threads, block, cases):
            def one(name, rate, passes, per_class=None):
                row = case(name, rate, readers=threads)
                row['fixed_passes'] = passes
                row['finish_spread'] = [0.03] * 5
                row['thread_class'] = [-1] * threads if name.startswith('block') else [t % 16 for t in range(threads)]
                row['thread_gbs'] = [rate / threads * (0.9 if t == 0 else 1.0) for t in range(threads)]
                return row
            return ([one('block!32', block, 32)] + [one(n, r, 32) for n, r in cases]
                    + [one('block!32', block * 1.003, 32), one('block', block * 1.02, 0), one('comb', cases[-1][1] * 1.03, 0)])
        text = probe(team(120, 200.0, [('grp0!32', 203.0), ('comb!32', comb60)]), scan=False, **options)
        text += probe(team(96, 180.0, [('grp0!32', grp48), ('comb!32', comb48)]), scan=False)
        text += probe(team(112, 195.0, [('comb!32', 206.0)]), scan=False)
        text += probe(team(120, 200.0, [('grp0!32', 196.0), ('comb!32', shuffled)]), scan=False)
        text += probe(team(96, 180.0, [('grp0!32', 178.0), ('comb!32', 181.0)]), scan=False)
        text += probe(team(120, 200.0, [('grp0!32', 201.0), ('comb!32', 205.0)]), scan=False)
        return analyze.fixed_verdict(analyze.parse(text))

    def test_fixed_work_rule_needs_a_win_and_a_dead_control(self):
        go = self.fixed()
        self.assertEqual(go['verdict'], 'GO channel-affine ownership on fixed work')
        entry = go['60x2 true map']
        self.assertEqual(entry['best_fixed'], 'comb!32')
        self.assertLess(abs(entry['comb!32']['gain'] - 0.07), 1e-9)
        self.assertLess(abs(entry['comb!32']['slowest_thread_bound'] - 214.0 * 0.9), 1e-6)
        self.assertEqual(entry['comb!32']['threads_per_class'], [7, 8])
        self.assertNotIn('class_min', entry['block!32'])
        self.assertTrue(go['control_passes'])
        self.assertTrue(self.fixed(comb60=206.0)['verdict'].startswith('GO'))            # 56 x 2 still wins
        self.assertTrue(self.fixed(comb48=186.0)['verdict'].startswith('GO'))            # grp0 still wins at 48 x 2
        self.assertTrue(self.fixed(comb48=186.0, grp48=185.0)['verdict'].startswith('PARTIAL: fixed-work win only near'))
        self.assertTrue(self.fixed(comb60=203.0)['verdict'].startswith('GO'))            # 56 x 2 carries the full card
        self.assertTrue(self.fixed(comb60=203.0, comb48=186.0, grp48=185.0)['verdict'].startswith('GO') is False)
        self.assertTrue(self.fixed(shuffled=212.0)['verdict'].startswith('NO-GO: the wrong-map control'))
        self.assertTrue(self.fixed(page=4096)['verdict'].startswith('INVALID'))


class Staging(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dir = Path(tempfile.mkdtemp(prefix='s15-68-host-'))
        cls.binary = cls.dir / ('bwprobe-host.exe' if sys.platform == 'cygwin' else 'bwprobe-host')
        subprocess.run(['gcc', '-O2', '-std=gnu11', '-Wall', '-Wextra', '-Werror', '-pthread', str(HERE / 'bwprobe.c'),
                        '-lrt', '-o', str(cls.binary)], check=True)
        plan = subprocess.run(['sh', str(HERE / 'card.sh'), 'plan'], check=True, text=True, stdout=subprocess.PIPE).stdout
        cls.probes, phase = [], None
        for line in plan.splitlines():
            if line.startswith('PHASE '):
                phase = line.split()[1]
            elif line.startswith('PROBE '):
                cls.probes.append((phase, shlex.split(line)[1:]))

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.dir, ignore_errors=True)

    def test_card_script_uses_only_busybox_safe_commands(self):
        code = '\n'.join(line for line in (HERE / 'card.sh').read_text().splitlines() if not line.lstrip().startswith('#'))
        self.assertIsNone(re.search(r'(^|[\s;|&(`])(head|tail|date|seq|awk|sed|grep|wc|printf|sleep|expr|cut|tr)\s', code))
        self.assertNotIn('[[', code)
        self.assertNotIn('$((', code)
        self.assertEqual([p for p, _ in self.probes], ['map', 'affine', 'affine', 'latency', 'latency', 'pool', 'pool', 'pool'] + ['fronts'] * 7 + ['fixed'] * 6)

    def test_every_staged_case_runs_and_validates_on_the_host(self):
        """The exact case lists of card.sh, at the card's thread counts, on a small array with fake page frames."""
        total = 0
        for phase, words in self.probes:
            if '--pool' in words:
                continue
            flags = [w for w in words[:words.index('--case')] if w not in ('--scan', '--shuffle-map')]
            option = dict(zip(flags[0::2], flags[1::2]))
            cases = words[words.index('--case') + 1:]
            command = [str(self.binary), '--mib', '16', '--pages', 'small', '--fake-pfn', '--run', '62', '--phase', '5',
                       '--cores', option['--cores'], '--siblings', option['--siblings'], '--seconds', '0.01', '--repeats', '1',
                       '--period', option.get('--period', '16'), '--far', option.get('--far', 'p1')]
            command += ['--shuffle-map'] if '--shuffle-map' in words else []
            cases = [c.replace('!32', '!2') for c in cases]      # the same cases with two passes of fixed work
            if '--chase-core' in option:
                command += ['--chase-core', option['--chase-core'], '--chase-mib', '1']
            result = subprocess.run(command + ['--case'] + cases, text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                    timeout=600, env=dict(os.environ, BWPROBE_FAKE_CPUS='240', BWPROBE_FAKE_SIBLINGS='4'))
            self.assertEqual(result.returncode, 0, result.stderr[-500:] + result.stdout[-500:])
            rows = analyze.parse(result.stdout)
            self.assertEqual(rows['skip'], [], phase)
            self.assertEqual([r['name'] for r in rows['case']], cases)
            self.assertTrue(all(r['valid'] for r in rows['case']) and rows['end'][0]['valid'])
            lines = 16 * 16384
            for r in rows['case']:
                name = r['name'].split('/')[0].split('!')[0].split('~')[0].split('@')[0]
                self.assertEqual(r['fixed_passes'], 2 if '!' in r['name'] else 0)
                self.assertEqual(len(r['thread_gbs']), r['readers'] + r['writers'])
                if name in ('block', 'wblock', 'comb', 'wcomb', 'rwmix', 'rwseg', 'rwsegx', 'qcomb') or name.lstrip('q').startswith('grp'):
                    self.assertEqual(r['owned_lines'], lines, r['name'])       # every line has exactly one owner
                elif name in ('conc1', 'wconc1') or name.startswith('bank'):
                    self.assertLess(abs(r['owned_lines'] / lines - 1 / int(option.get('--period', '16'))), 0.01, r['name'])
                elif name in ('rhalf', 'whalf', 'rset', 'wset', 'conc8'):
                    self.assertLess(abs(r['owned_lines'] / lines - 0.5), 0.01, r['name'])
                if '/' in r['name']:
                    self.assertEqual(len(r['chase_ns']), 1)
            total += len(cases)
        self.assertGreater(total, 165)

    def test_scan_finds_no_map_without_channels_and_pool_mode_reports_every_class(self):
        env = dict(os.environ, BWPROBE_FAKE_CPUS='16', BWPROBE_FAKE_SIBLINGS='2')
        scan = subprocess.run([str(self.binary), '--mib', '8', '--pages', 'small', '--fake-pfn', '--seconds', '0.01', '--repeats', '1',
                               '--scan', '--scan-seconds', '0.01', '--case', 'comb'], text=True, stdout=subprocess.PIPE, timeout=300, env=env)
        rows = analyze.parse(scan.stdout)
        self.assertEqual(scan.returncode, 0)
        self.assertEqual(len(rows['map']), 1)
        self.assertGreaterEqual(len(rows['scan']), 2 * 8 + 2)
        pool = subprocess.run([str(self.binary), '--pool', '2'], text=True, stdout=subprocess.PIPE, timeout=300, env=env)
        rows = analyze.parse(pool.stdout)
        self.assertEqual(pool.returncode, 0)
        self.assertEqual({r['class'] for r in rows['pool']}, {'ld', 'seq', 'p0', 'p1', 'p2', 'nta', 'e0', 'e1', 'mix01', 'mixe'})
        self.assertEqual({r['thread'] for r in rows['pool']}, {0, 1})
        self.assertEqual(rows['pool_config'][0]['threads'], 2)
        self.assertTrue(analyze.pool_verdict(rows)['verdict'].startswith('INCOMPLETE'))     # not a card.sh output


if __name__ == '__main__':
    if os.name == 'nt':     # the host compiler and sh are the project toolchain's Cygwin ones (as build.py)
        env = dict(os.environ, PATH=str(TC / 'cygwin/bin') + os.pathsep + os.environ.get('PATH', ''))
        script = subprocess.check_output([str(TC / 'cygwin/bin/cygpath.exe'), '-u', str(Path(__file__))], text=True).strip()
        sys.exit(subprocess.call([str(TC / 'cygwin/bin/python3.12.exe'), script] + sys.argv[1:], env=env))
    unittest.main()
