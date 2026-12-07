"""S15-68 analysis: the request-pool delivery model and the decision rules of the staged probes.

    python analyze.py model                     the first-principles numbers quoted in the note
    python analyze.py map|affine|latency|pool|fronts|fixed CARD_OUTPUT

Rules and thresholds are those of docs/research/bandwidth-moonshot-2.md, fixed before any card run.
"""
import json
import math
import statistics
import sys

# S15-29 (R): cores x 2 siblings -> GB/s; chase latency ns at 0, 30 and 59 loaded cores.
P1_RATE = {15: 70.48, 30: 130.36, 45: 168.84, 60: 188.24}
P1_LATENCY = {0: 292.0, 130.27: 339.0, 187.57: 477.0}
PIN_GBS = 352.0            # V: R01 p.27
CHANNELS = 16
PAGE_BYTES = 2097152
REFERENCE = {'block': 188.24, 'wblock@60': 170.97}      # R: S15-29 read 60x2; third sweep NGO write, 60 threads
THRESHOLD = {'map_depth': 1.5, 'bound': 1.15, 'headroom': 1.5, 'win': 1.05, 'fronts': 0.8, 'bank': 1.25,
             'coupling': 1.3, 'server': 0.9, 'queue': 0.75, 'new_pool': 1.25, 'reference': 0.95, 'drift': 0.03,
             'same_server': 0.75, 'two_servers': 0.9, 'front_effect': 0.85, 'pool_opens': 1.15, 'control': 0.03}


# ---- delivery model: a fixed pool of n lines per core meets a latency that rises with load ----
def latency_queue(b, l0, a, c):
    """Idle latency plus one shared queue of capacity c GB/s (M/M/1 shape)."""
    return l0 + a * b / (c - b) if b < c else math.inf


def fit_queue(points=P1_LATENCY):
    """The two loaded chase points fix (a, c) exactly; returns l0, a, c."""
    (b0, l0), (b1, l1), (b2, l2) = sorted(points.items())
    assert b0 == 0
    k = (l2 - l0) / (l1 - l0) * b1 / b2          # = (c - b1) / (c - b2)
    c = (k * b2 - b1) / (k - 1)
    return l0, (l1 - l0) * (c - b1) / b1, c


def fit_power(points=P1_LATENCY):
    """Same two points as L = l0 + s * B**p (no hard capacity); returns l0, s, p."""
    (b0, l0), (b1, l1), (b2, l2) = sorted(points.items())
    p = math.log((l2 - l0) / (l1 - l0)) / math.log(b2 / b1)
    return l0, (l2 - l0) / b2 ** p, p


def solve(cores, n, latency, hi=PIN_GBS):
    """B with cores * n * 64 B in flight: B * L(B) = cores * n * 64 (GB/s and ns)."""
    lo = 0.0
    for _ in range(80):
        mid = (lo + hi) / 2
        if mid * latency(mid) < cores * n * 64:
            lo = mid
        else:
            hi = mid
    return lo


def model(kind='queue'):
    """Returns (latency function, pool n fitted at 60 cores)."""
    if kind == 'queue':
        l0, a, c = fit_queue()
        latency = lambda b: latency_queue(b, l0, a, c)
    else:
        l0, s, p = fit_power()
        latency = lambda b: l0 + s * b ** p
    return latency, P1_RATE[60] * latency(P1_RATE[60]) / (60 * 64)


def clock_elasticity(core_share, queue_core_share, slope):
    """d ln B / d ln f when `core_share` of loaded latency and `queue_core_share` of its load
    sensitivity are core-clocked; slope = d ln L / d ln B at the operating point."""
    return (core_share + queue_core_share * slope) / (1 + slope)


def balance_loss(threads=120, channels=CHANNELS, k_sat=5.1):
    """Fluid estimate: threads sit on a random channel; a channel serves at most k_sat threads' worth.
    Returns delivered / balanced capacity (1 = no loss from momentary imbalance)."""
    p, total = 1.0 / channels, 0.0
    for k in range(threads + 1):
        prob = math.comb(threads, k) * p ** k * (1 - p) ** (threads - k)
        total += prob * min(k, k_sat)
    return total / min(threads * p, k_sat)


# ---- card output ----
KINDS = ('case', 'scan', 'map', 'pool', 'skip', 'config', 'pool_config', 'end')


def parse(text):
    """Rows by kind; each carries the 1-based number of the card.sh PROBE line it follows."""
    rows = {kind: [] for kind in KINDS}
    rows.update(probe=[], failed=0)
    for line in text.splitlines():
        if line.startswith('FAILED'):
            rows['failed'] += 1
        if line.startswith('PROBE '):
            words = line.split()[1:]
            rows['probe'].append({'cases': words[words.index('--case') + 1:] if '--case' in words else [],
                                  'scan': '--scan' in words, 'pool': '--pool' in words})
        if not line.startswith('{'):
            continue
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if row.get('kind') in KINDS:
            row['invocation'] = len(rows['probe'])
            rows[row['kind']].append(row)
    return rows


def med(row, key='gbs'):
    return statistics.median(row[key]) if row and row.get(key) else None


def find(rows, name, invocation=None, last=False):
    hits = [r for r in rows['case'] if r['name'] == name and r['valid']
            and (invocation is None or r['invocation'] == invocation)]
    return (hits[-1] if last else hits[0]) if hits else None


def beats(candidate, reference, factor=THRESHOLD['win']):
    """A win: median at least factor times the reference and samples that do not overlap."""
    return (candidate is not None and reference is not None and med(candidate) >= factor * med(reference)
            and min(candidate['gbs']) > max(reference['gbs']))


def gate(rows, no_map='INCOMPLETE'):
    """What must hold before any number is read. Returns None, or the INVALID / INCOMPLETE / KILLED verdict."""
    if not rows['probe']:
        return 'INCOMPLETE: no PROBE line (not a card.sh output)'
    pages = [r.get('page_bytes') for r in rows['config'] + rows['pool_config']]
    pages += [r['chase_page_bytes'] for r in rows['case'] if 'chase_page_bytes' in r]
    if any(page != PAGE_BYTES for page in pages):
        return 'INVALID: a region is not on 2 MiB pages'
    if any(not r['valid'] for r in rows['case'] + rows['scan'] + rows['end']):
        return 'INVALID: a result failed its own validation'
    if rows['failed'] or rows['skip']:
        return 'INCOMPLETE: %d failed probe(s), %d skipped case(s)' % (rows['failed'], len(rows['skip']))
    for number, probe in enumerate(rows['probe'], 1):
        mine = lambda kind: [r for r in rows[kind] if r['invocation'] == number]
        if len(mine('end')) != 1 or len(mine('pool_config' if probe['pool'] else 'config')) != 1:
            return 'INCOMPLETE: probe %d has no config or end row' % number
        missing = [name for name in probe['cases'] if name not in [r['name'] for r in mine('case')]]
        if missing or len(mine('case')) != len(probe['cases']):
            return 'INCOMPLETE: probe %d lacks case(s) %s' % (number, ' '.join(missing) or '(repeats)')
        if probe['scan'] and (len(mine('map')) != 1 or mine('map')[0]['depth'] < THRESHOLD['map_depth']):
            depth = mine('map')[0]['depth'] if mine('map') else float('nan')
            return '%s: the scan of probe %d did not find the interleave (depth %.2f < %.1f)' % (
                no_map, number, depth, THRESHOLD['map_depth'])
    return None


def reference(rows, name, invocation):
    """The opening and the closing row of a reference case; None unless they are two distinct rows."""
    first, last = find(rows, name, invocation), find(rows, name, invocation, last=True)
    return (first, last) if first is not None and first is not last else None


def vfit(points, run):
    """Phase and one-channel rate from a phase scan: T(d) = mu * run / max(d, run - d)."""
    best = None
    for half in range(2 * run):
        phase = half / 2
        shape = [run / max((p - phase) % run, run - (p - phase) % run) for p, _ in points]
        mu = math.exp(statistics.mean(math.log(t / s) for (_, t), s in zip(points, shape)))
        err = sum(math.log(t / (mu * s)) ** 2 for (_, t), s in zip(points, shape))
        if best is None or err < best[2]:
            best = (phase, mu, err)
    return best[0], best[1], math.sqrt(best[2] / len(points))


def classify(ratio):
    return ('A server-bound: the servers at their own rate explain the plateau' if ratio <= THRESHOLD['bound']
            else 'B headroom: the limit is upstream of the controllers' if ratio >= THRESHOLD['headroom']
            else 'C intermediate')


def map_verdict(rows):
    stop = gate(rows, no_map='KILLED')
    out = {'valid': stop is None}
    if rows['map']:
        m = rows['map'][0]
        scan = [(r['phase'], r['gbs']) for r in rows['scan'] if r['G'] == m['G'] and r['M'] == 16]
        out.update(G=m['G'], phase=m['phase'], depth=m['depth'], fit=vfit(scan, m['G']) if len(scan) > 2 else None)
    if stop:
        return dict(out, verdict=stop)
    period = {r['M']: r['gbs'] for r in rows['scan'] if r['G'] == m['G'] and r['phase'] == m['phase']}
    t8, t16, t32 = period.get(8), min(g for _, g in scan), period.get(32)
    out['period'] = (32 if t32 and t32 / t16 <= 0.7 else 8 if t8 and t8 / t16 <= 1.3
                     else 16 if t8 and t32 and t8 / t16 >= 1.5 and t32 / t16 >= 0.85 else None)
    out['period_points'] = {'8': t8, '16': t16, '32': t32}
    blocks = reference(rows, 'block', 1)
    single = [med(find(rows, 'conc1@%d' % n)) for n in (8, 16) if find(rows, 'conc1@%d' % n)]
    if out['period'] is None or not blocks or not single:
        return dict(out, valid=False, verdict='INCOMPLETE: no period from the 8- and 32-class points, or no two block rows, or no conc1 case')
    # One class of 16 lies on one server when the period is 8 or 16, and on two when it is 32.
    servers = min(out['period'], CHANNELS)
    block, mu = med(blocks[0]), max(single)
    out.update(servers=servers, block=block, mu=mu, ratio=servers * mu / block, per_class={}, fronts={}, bank={},
               drift=med(blocks[1]) / block - 1, reference_ok=block >= THRESHOLD['reference'] * REFERENCE['block'])
    if abs(out['drift']) > THRESHOLD['drift']:
        return dict(out, valid=False, verdict='INVALID: the closing block differs from the opening one by over 3%')
    writes = [med(find(rows, 'wconc1@%d' % n)) for n in (8, 16) if find(rows, 'wconc1@%d' % n)]
    if writes and find(rows, 'wblock@60'):
        wblock = med(find(rows, 'wblock@60'))
        out['write'] = {'block': wblock, 'mu': max(writes), 'ratio': servers * max(writes) / wblock,
                        'reference_ok': wblock >= THRESHOLD['reference'] * REFERENCE['wblock@60'],
                        'verdict': classify(servers * max(writes) / wblock)}
    for name, k in (('conc1@8', 1), ('conc2@16', 2), ('conc2x@16', 2), ('conc4@32', 4), ('conc8@60', 8), ('conc8@120', 8),
                    ('comb@60', 16), ('comb', 16), ('wconc1@8', 1), ('wconc2@16', 2), ('wcomb@60', 16)):
        if find(rows, name):
            out['per_class'][name] = med(find(rows, name)) / k
    for n in (2, 4, 8, 16, 32, 60, 120):
        if find(rows, 'conc1@%d' % n):
            out['fronts'][n] = med(find(rows, 'conc1@%d' % n))
    for r in rows['case']:
        if r['name'].startswith('bank'):
            out['bank'][int(r['name'][4:].split('@')[0])] = med(r)
    if 8 in out['fronts'] and 120 in out['fronts']:
        out['front_ratio'] = out['fronts'][120] / out['fronts'][8]
        out['fronts_hurt'] = out['front_ratio'] <= THRESHOLD['fronts']
    if out['bank']:
        out['bank_spread'] = max(out['bank'].values()) / min(out['bank'].values())
        out['bank_structure'] = out['bank_spread'] >= THRESHOLD['bank']
    out['verdict'] = classify(out['ratio'])
    return out


def affine_verdict(rows):
    stop = gate(rows)
    out = {'valid': stop is None, 'teams': []}
    if stop:
        return dict(out, verdict=stop)
    for inv in range(1, len(rows['probe']) + 1):
        blocks = reference(rows, 'block', inv)
        comb = find(rows, 'comb', inv)
        if not blocks or not comb:
            return dict(out, valid=False, verdict='INCOMPLETE: probe %d lacks two block rows or comb' % inv)
        block, block2 = blocks
        groups = {r['name']: med(r) for r in rows['case'] if r['invocation'] == inv and r['name'].startswith('grp')}
        best = max(groups, key=groups.get) if groups else None
        out['teams'].append({
            'threads': block['readers'], 'block': med(block), 'drift': med(block2) / med(block) - 1,
            'comb': med(comb), 'comb_gain': med(comb) / med(block) - 1,
            'comb_wins': beats(comb, block) and beats(comb, block2),
            'grp_best': best, 'grp_gain': groups[best] / med(block) - 1 if best else None,
            'grp_amplitude': (max(groups.values()) - min(groups.values())) / statistics.mean(groups.values()) if groups else None,
            'grp_wins': bool(best) and beats(find(rows, best, inv), block) and beats(find(rows, best, inv), block2)})
        if abs(out['teams'][-1]['drift']) > THRESHOLD['drift']:
            return dict(out, valid=False, verdict='INVALID: block drifts by over 3% inside probe %d' % inv)
    mixes = reference(rows, 'rwmix@60', 1)
    seg, segx = find(rows, 'rwseg@60'), find(rows, 'rwsegx@60')
    solo = [find(rows, 'rhalf@60'), find(rows, 'whalf@60')]
    if not mixes or not seg or not segx or not all(solo):
        return dict(out, valid=False, verdict='INCOMPLETE: read/write cases missing')
    mix, mix2 = mixes
    better = seg if med(seg) >= med(segx) else segx
    solo_sum = med(solo[0]) + med(solo[1])
    out['rw'] = {'solo_read': med(solo[0]), 'solo_write': med(solo[1]), 'solo_sum': solo_sum, 'mix': med(mix),
                 'mix_read': med(mix, 'read_gbs'), 'mix_write': med(mix, 'write_gbs'),
                 'seg': med(seg), 'segx': med(segx), 'mix_cost': 1 - med(mix) / solo_sum,
                 'drift': med(mix2) / med(mix) - 1, 'seg_gain': med(better) / med(mix) - 1,
                 'nothing_to_recover': med(mix) >= THRESHOLD['reference'] * solo_sum,
                 'seg_wins': beats(better, mix) and beats(better, mix2)}
    curve = {n: med(find(rows, 'wblock@%d' % n)) for n in (15, 30, 45, 60) if find(rows, 'wblock@%d' % n)}
    if 30 in curve and 60 in curve:
        half = curve[30] / curve[60]
        out['write'] = {'gbs': curve, 'per_core': {n: v / n for n, v in curve.items()}, 's_half': half,
                        'verdict': 'server-bound: half the cores already fill the write path' if half >= THRESHOLD['server']
                        else 'queueing like reads' if half <= THRESHOLD['queue'] else 'intermediate'}
    wins = [t for t in out['teams'] if t['comb_wins'] or t['grp_wins']]
    out['verdict'] = ('GO channel-affine ownership' if wins else 'NO-GO channel-affine ownership') + (
        '; KILLED read/write segregation: the mix is within 5% of the solo sum' if out['rw']['nothing_to_recover']
        else '; GO read/write segregation' if out['rw']['seg_wins'] else '; NO-GO read/write segregation')
    return out


def latency_verdict(rows):
    stop = gate(rows)
    out = {'valid': stop is None}
    if stop:
        return dict(out, verdict=stop)
    lat = lambda name, inv=None: med(find(rows, name, inv), 'chase_ns')
    for config in rows['config']:
        inv = config['invocation']
        classes = {c: lat('idle/c%d' % c, inv) for c in range(16) if find(rows, 'idle/c%d' % c, inv)}
        if classes:
            out['core_%d' % config['chase_core']] = classes
            out.setdefault('class_spread_ns', []).append(max(classes.values()) - min(classes.values()))
    blocks = reference(rows, 'block/all', 1)
    idle = lat('idle/all')
    if not blocks or not idle:
        return dict(out, valid=False, verdict='INCOMPLETE: idle/all or two block/all rows missing')
    loaded = med(blocks[0], 'chase_ns')
    out.update(idle=idle, loaded=loaded, loaded_ratio=loaded / idle, loaded_gbs=med(blocks[0]),
               drift=med(blocks[1]) / med(blocks[0]) - 1, loaded_closing=med(blocks[1], 'chase_ns'))
    for name, key in (('comb/all', 'comb'), ('wblock@59/all', 'write_load'), ('conc1@16/c0', 'victim_same'),
                      ('conc1@16/c1', 'victim_next'), ('conc1@16/c8', 'victim_far')):
        if lat(name):
            out[key] = lat(name)
            out[key + '_gbs'] = med(find(rows, name))
    if 'victim_far' in out and 'core_59' in out and 8 in out['core_59']:
        out['coupling'] = out['victim_far'] / out['core_59'][8]
        out['coupled'] = out['coupling'] >= THRESHOLD['coupling']
    if 'write_load' in out:
        out['write_congests_reads'] = out['write_load'] / idle >= THRESHOLD['coupling']
    out['verdict'] = 'read against idle x%.2f under read load%s' % (
        out['loaded_ratio'], ', x%.2f under write load' % (out['write_load'] / idle) if 'write_load' in out else '')
    return out


def fronts_verdict(rows):
    """Follow-up phase: the period, two fronts from one core, and the far-hint class."""
    stop = gate(rows)
    out = {'valid': stop is None}
    if stop:
        return dict(out, verdict=stop)
    if len(rows['probe']) != 7:
        return dict(out, valid=False, verdict='INCOMPLETE: seven probes expected')
    drifts = {}
    for inv, name in ((1, 'block'), (2, 'block@1'), (2, 'conc2'), (3, 'block@1'), (4, 'block@1'), (5, 'block'), (6, 'block'), (7, 'block')):
        pair = reference(rows, name, inv)
        if not pair:
            return dict(out, valid=False, verdict='INCOMPLETE: probe %d lacks two %s rows' % (inv, name))
        drifts['%d:%s' % (inv, name)] = med(pair[1]) / med(pair[0]) - 1
    if max(abs(d) for d in drifts.values()) > THRESHOLD['drift']:
        return dict(out, valid=False, drift=drifts, verdict='INVALID: a reference drifts by over 3%')
    case = lambda name, inv: find(rows, name, inv)
    # 1. Half of one 16-class, both halves of it, and halves of two different 16-classes.
    half, both, two = (med(case(name, 1)) for name in ('conc1@16', 'conc2x@16', 'conc2@16'))
    out['period'] = {'half': half, 'both_halves': both, 'two_classes': two, 'ratio': both / two,
                     'period': 16 if both / two <= THRESHOLD['same_server'] else 32 if both / two >= THRESHOLD['two_servers'] else None}
    # 2. One core, two siblings: two fronts on two channels against two fronts on one channel.
    apart, together = reference(rows, 'conc2', 2), case('conc1', 2)
    ratio = med(together) / med(apart[0])
    out['fronts'] = {'one_thread_block': med(case('block@1', 2)), 'one_thread_one_channel': med(case('conc1@1', 2)),
                     'two_channels': med(apart[0]), 'one_channel': med(together), 'ratio': ratio,
                     'adjacent_runs': med(case('bank1', 2)), 'eight_runs_apart': med(case('bank8', 2)),
                     'effect': ('front effect' if ratio <= THRESHOLD['front_effect'] and max(together['gbs']) < min(apart[0]['gbs'] + apart[1]['gbs'])
                                else 'no front effect' if ratio >= THRESHOLD['reference'] else 'unclear')}
    # 3-4. The far-hint class on one core; 5-7. on the whole card.
    base = [case('block@1', 2), case('block', 2)]
    base = max(base, key=med)
    out['far'] = {'one_core_p1': med(base)}
    opens = wins = False
    for inv, card, name in ((3, 6, 'p2'), (4, 7, 'e1')):
        best = max((r for r in rows['case'] if r['invocation'] == inv), key=med)
        gain = {c: med(case(c, card)) / med(case(c, 5)) - 1 for c in ('block', 'grp0', 'comb')}
        win = any(beats(case(c, card), case(c, 5)) for c in ('grp0', 'comb'))
        out['far'][name] = {'one_core_best': med(best), 'one_core_case': best['name'], 'one_core_ratio': med(best) / med(base),
                            'opens_pool': beats(best, base, THRESHOLD['pool_opens']), 'card_gain': gain, 'card_wins': win}
        opens, wins = opens or out['far'][name]['opens_pool'], wins or win
    out['far']['card_p1'] = {c: med(case(c, 5)) for c in ('block', 'grp0', 'comb')}
    out['verdict'] = 'period %s; %s; far-hint class %s on one core, %s on the card' % (
        out['period']['period'], out['fronts']['effect'], 'opens the pool' if opens else 'changes nothing',
        'GO' if wins else 'NO-GO')
    return out


def spread(row):
    """Per-thread and per-class rates of a case: the review asked for them beside every sum."""
    rates, classes = row['thread_gbs'], row['thread_class']
    by_class = {}
    for rate, cls in zip(rates, classes):
        by_class[cls] = by_class.get(cls, 0.0) + rate
    out = {'gbs': med(row), 'thread_min': min(rates), 'thread_max': max(rates),
           'slowest_thread_bound': len(rates) * min(rates), 'finish_spread': statistics.median(row['finish_spread'])}
    if -1 not in by_class:
        out.update(class_min=min(by_class.values()), class_max=max(by_class.values()),
                   threads_per_class=sorted({classes.count(c) for c in by_class}))
    return out


FIXED_PROBES = (('60x2', 'true'), ('48x2', 'true'), ('56x2', 'true'), ('60x2', 'shuffled'), ('48x2', 'shuffled'), ('60x2', 'phase 31'))


def fixed_verdict(rows):
    """Review probe: fixed work (time to the last finisher), class queues, wrong-map controls."""
    stop = gate(rows)
    out = {'valid': stop is None}
    if stop:
        return dict(out, verdict=stop)
    if len(rows['probe']) != len(FIXED_PROBES):
        return dict(out, valid=False, verdict='INCOMPLETE: six probes expected')
    wins, gains = {}, {}
    for inv, (team, kind) in enumerate(FIXED_PROBES, 1):
        blocks = reference(rows, 'block!32', inv)
        if not blocks:
            return dict(out, valid=False, verdict='INCOMPLETE: probe %d lacks two block!32 rows' % inv)
        if abs(med(blocks[1]) / med(blocks[0]) - 1) > THRESHOLD['drift']:
            return dict(out, valid=False, verdict='INVALID: block!32 drifts by over 3%% in probe %d' % inv)
        entry = {'block!32': spread(blocks[0]), 'block!32 closing': med(blocks[1])}
        best = None
        for row in rows['case']:
            if row['invocation'] != inv or row['name'].startswith('block!'):
                continue
            entry[row['name']] = spread(row)
            base = blocks[0] if row['fixed_passes'] else find(rows, 'block', inv)
            entry[row['name']]['gain'] = med(row) / med(base) - 1
            if row['fixed_passes']:
                entry[row['name']]['wins'] = beats(row, blocks[0]) and beats(row, blocks[1])
                if best is None or med(row) > med(best):
                    best = row
        entry['best_fixed'] = best['name']
        wins[(team, kind)] = entry[best['name']]['wins']
        gains[(team, kind)] = entry[best['name']]['gain']
        out['%s %s map' % (team, kind)] = entry
    control = all(gains[(team, 'shuffled')] <= THRESHOLD['control'] and gains[(team, 'shuffled')] <= gains[(team, 'true')] / 3
                  for team in ('60x2', '48x2'))
    full = wins[('60x2', 'true')] or wins[('56x2', 'true')]
    out.update(control_passes=control, fixed_gain={'%s %s' % k: v for k, v in gains.items()})
    out['verdict'] = ('NO-GO: the wrong-map control also gains' if not control and (full or wins[('48x2', 'true')])
                      else 'GO channel-affine ownership on fixed work' if full and wins[('48x2', 'true')]
                      else 'PARTIAL: fixed-work win only with equal cores per class (48 x 2)' if wins[('48x2', 'true')]
                      else 'PARTIAL: fixed-work win only near the full card' if full
                      else 'NO-GO: no fixed-work case beats block by 5%')
    return out


def slope(points):
    xs, ys = zip(*points)
    mx, my = statistics.mean(xs), statistics.mean(ys)
    return sum((x - mx) * (y - my) for x, y in points) / sum((x - mx) ** 2 for x in xs)


def pool_verdict(rows):
    """Per request class on one core: how many hinted lines are in flight at once."""
    stop = gate(rows)
    out = {'valid': stop is None}
    if stop:
        return dict(out, verdict=stop)
    for inv, thread in sorted({(r['invocation'], r['thread']) for r in rows['pool']}):
        mine = [r for r in rows['pool'] if r['invocation'] == inv and r['thread'] == thread]
        curve = lambda cls, key: [(r['K'], r[key]) for r in mine if r['class'] == cls]
        latency = max(slope([p for p in curve('ld', 'all_ns') if p[0] >= 4]), 1e-9)
        classes = {}
        for cls in sorted({r['class'] for r in mine} - {'ld', 'seq'}):
            last, settled = dict(curve(cls, 'last_ns')), dict(curve(cls, 'settled_ns'))
            hit = settled[2] / 2                                        # ns per line once it has arrived
            arrived = {k: k - max(0.0, settled[k] - k * hit) / latency for k in settled}
            flat = max(k for k in last if last[k] <= 1.25 * last[1])
            tail = slope([(k, v) for k, v in last.items() if k >= 32])
            classes[cls] = {'flat': flat, 'accepted_of_96': arrived[96], 'hit_ns': hit, 'last_ns_at_96': last[96],
                            'queued': latency / tail if tail > 0.02 * latency else None}
            classes[cls]['n'] = min(arrived[96], classes[cls]['queued'] or 96) if arrived[96] >= 90 else arrived[96]
        seq = dict(curve('seq', 'all_ns'))
        out['probe%d_thread%d' % (inv, thread)] = {'latency_ns': latency, 'classes': classes,
                                                   'seq_lines_in_flight': 64 * latency / seq[64] if 64 in seq else None}
    first = out.get('probe1_thread0', {}).get('classes', {})
    if not first:
        return dict(out, valid=False, verdict='INCOMPLETE: no single-thread pool rows')
    single = max(v['n'] for k, v in first.items() if not k.startswith('mix'))
    mixed = max([v['n'] for k, v in first.items() if k.startswith('mix')] or [0])
    out.update(single_max=single, mixed_max=mixed, new_pool=mixed >= THRESHOLD['new_pool'] * single,
               verdict='GO two-class stream: mixing classes holds more lines in flight' if mixed >= THRESHOLD['new_pool'] * single
               else 'NO-GO: no class mix beats the best single class')
    out['one_core_streams_gbs'] = [(r['name'], round(med(r), 3)) for r in rows['case']]
    return out


def main(argv):
    if len(argv) == 2 and argv[1] == 'model':
        report = {}
        for kind in ('queue', 'power'):
            latency, n = model(kind)
            report[kind] = {'n_per_core': round(n, 2),
                            'curve': {c: round(solve(c, n, latency), 1) for c in P1_RATE},
                            'pool': {m: round(solve(60, m, latency), 1) for m in (24, 32, 38, 48)},
                            'slope_at_188': round((math.log(latency(189.0)) - math.log(latency(187.5))) / math.log(189.0 / 187.5), 2)}
        report['queue']['capacity_gbs'] = round(fit_queue()[2], 1)
        report['balance_delivered_fraction'] = {k: round(balance_loss(k_sat=k), 3) for k in (5.1, 7.2)}
        print(json.dumps(report, indent=1))
        return 0
    verdicts = {'map': map_verdict, 'affine': affine_verdict, 'latency': latency_verdict, 'pool': pool_verdict,
                'fronts': fronts_verdict, 'fixed': fixed_verdict}
    if len(argv) != 3 or argv[1] not in verdicts:
        print(__doc__)
        return 2
    with open(argv[2], encoding='utf8', errors='replace') as f:
        print(json.dumps(verdicts[argv[1]](parse(f.read())), indent=1, default=str))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
