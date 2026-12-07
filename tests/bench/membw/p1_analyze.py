"""S15-29 (bandwidth P1) analysis of a `sweep.sh p1` output and its decision rule.

    python p1_analyze.py P1_OUTPUT

The rule is docs/research/s15-29-delivery-curve.md, fixed before the card run.
"""
import json
import re
import shlex
import statistics
import sys

READ_CASES = [(n, s) for n in (60, 45, 30, 15) for s in (2, 1)]


def parse(text):
    cases, pmus, current = [], [], None
    lines = text.splitlines()
    # micras core frequency set point (first field, kHz) around every case.
    freqs = [float(lines[i + 1].split()[0]) for i, line in enumerate(lines[:-1])
             if line.strip() == 'FILE /sys/class/micras/freq' and lines[i + 1].split()]
    for line in lines:
        if line.startswith('CASE '):
            words = shlex.split(line)
            current = {'tag': words[1], 'args': dict(zip(words[2::2], words[3::2])),
                       'config': None, 'result': None, 'status': 'missing'}
            cases.append(current)
        elif line.startswith(('SKIP ', 'FAILED ')) and current is not None:
            current['status'] = line.split()[0].lower()
        elif line.startswith('PMU '):
            pmus.append(line.split('/')[-1])
        elif line.startswith('{') and current is not None:
            try:
                row = json.loads(line)
            except ValueError:
                continue
            if row.get('kind') == 'config':
                current['config'] = row
            elif row.get('kind') == 'result':
                current['result'] = row
                current['status'] = 'ok' if row.get('valid') else 'invalid'
    return cases, pmus, freqs


def median(values):
    values = [v for v in values if v is not None]
    return statistics.median(values) if values else None


def chase_ns(row):
    return median(s.get('ns_median') for s in row.get('chase', {}).get('samples', []))


def telemetry(row, key):
    return median(t.get(key) for t in row.get('telemetry', []))


def spread(values):
    values = [v for v in values if v is not None]
    return (max(values) - min(values)) / min(values) if len(values) > 1 else None


def key_of(args):
    chase = '--chase-core' in args and args['--chase-core'] != 'none'
    if args.get('--workload') == 'chase':
        return ('chase',)
    return (int(args.get('--cores', 0)), int(args.get('--siblings', 1)), chase)


def p1_decision(cases, freqs=()):
    out = {'kill': [], 'notes': [], 'micras_kHz': list(freqs)}
    p1 = {}
    for c in cases:                     # first occurrence; case 13 repeats case 1
        p1.setdefault(key_of(c['args']), c)
    again = [c for c in cases if key_of(c['args']) == (60, 2, False)]
    drift = None
    if len(again) > 1 and all(c['status'] == 'ok' for c in again[::len(again) - 1]):
        a, b = again[0]['result']['median_GBs'], again[-1]['result']['median_GBs']
        drift = abs(b - a) / a
    out['drift'] = drift
    need = [(n, s, False) for n, s in READ_CASES] + [('chase',), (30, 2, True),
                                                     (59, 2, False), (59, 2, True)]
    bad = [str(k) for k in need if k not in p1 or p1[k]['status'] != 'ok']
    if bad:
        out.update(outcome='INCOMPLETE', missing=bad)
        return out
    row = {k: p1[k]['result'] for k in need}
    B = {k: row[k]['median_GBs'] for k in need if k != ('chase',)}
    out['B'] = {'%sx%s%s' % (k[0], k[1], '+chase' if k[2] else ''): v for k, v in B.items()}
    L0, L30, L59 = chase_ns(row[('chase',)]), chase_ns(row[(30, 2, True)]), chase_ns(row[(59, 2, True)])
    if None in (L0, L30, L59):
        out.update(outcome='INCOMPLETE', missing=['chase latency samples'])
        return out
    # Kill rule 1: the probe changes stream throughput by over 3%.
    for n in (30, 59):
        delta = abs(B[(n, 2, True)] - B[(n, 2, False)]) / B[(n, 2, False)]
        out['perturbation_%d' % n] = delta
        if delta > 0.03:
            out['kill'].append('chase changes %d-core throughput by %.1f%% (over 3%%)' % (n, 100 * delta))
    # Kill rule 2: clocks differ across the cases.
    reads = [k for k in need if k != ('chase',)]
    cyc = [telemetry(row[k], 'cycles_GHz_median') for k in reads]
    tsc = [telemetry(row[k], 'tsc_GHz') for k in reads]
    out['cycles_GHz'] = cyc
    if all(v is None for v in cyc):
        out['notes'].append('core cycles not collected (%s); clocks from micras and TSC'
                            % row[(60, 2, False)].get('cycles_status'))
    elif spread(cyc) is not None and spread(cyc) > 0.02:
        out['kill'].append('cycles-GHz differ by %.1f%% across cases (over 2%%)' % (100 * spread(cyc)))
    if spread(freqs) is not None and spread(freqs) > 0.02:
        out['kill'].append('micras core frequency differs by %.1f%% across cases (over 2%%)'
                           % (100 * spread(freqs)))
    elif not freqs:
        out['notes'].append('micras core frequency not recorded')
    if spread(tsc) is not None and spread(tsc) > 0.01:
        out['kill'].append('TSC-GHz differ by %.1f%% across cases (over 1%%)' % (100 * spread(tsc)))
    # Kill rule 3: work or pages differ.
    if len({row[k]['logical_bytes'] for k in reads}) != 1:
        out['kill'].append('logical bytes differ between read cases')
    pages = {(p1[k]['config'] or {}).get('page_bytes') for k in reads}
    if pages != {4096}:
        out['kill'].append('read pages are not all small: %s' % sorted(map(str, pages)))
    # Kill rule 4: drift between opening and closing read references.
    if drift is None:
        out['notes'].append('closing repeat of 60x2 missing: drift not checked')
    elif drift > 0.03:
        out['kill'].append('closing read reference drifts %.1f%% (over 3%%)' % (100 * drift))
    S_half = B[(30, 2, False)] / B[(60, 2, False)]
    Lam = L59 / L0
    out.update(S_half=S_half, Lambda=Lam, L0=L0, L30=L30, L59=L59,
               G={n: B[(n, 2, False)] / B[(n, 1, False)] for n in (60, 45, 30, 15)},
               efficiency={n: B[(n, 2, False)] / (n / 60 * B[(60, 2, False)]) for n in (45, 30, 15)},
               n_eff=B[(59, 2, True)] * 1e9 * L59 * 1e-9 / (59 * 64),
               finish_spread=max(median(t['finish_spread_seconds'] / (row[k]['logical_bytes'] / row[k]['median_GBs'] / 1e9)
                                        for t in row[k].get('telemetry', [])) or 0 for k in reads))
    if out['G'][15] >= 1.2 and out['G'][60] <= 1.06:
        out['notes'].append('second sibling helps only while unloaded (supports B)')
    if out['finish_spread'] > 0.05:
        out['notes'].append('finish spread over 5%% of the envelope: imbalance is a measured loss')
    if out['kill']:
        out['outcome'] = 'KILLED'
    elif S_half <= 0.60 and Lam <= 1.3:
        out['outcome'] = 'A'
    elif S_half >= 0.70 and Lam >= 1.5:
        out['outcome'] = 'B'
    elif S_half >= 0.70 and Lam < 1.3:
        out['outcome'] = 'C'
    else:
        out['outcome'] = 'intermediate'
    return out


NEXT = {'A': 'core-side starvation: P4 and per-core concurrency first; P2/P3 lower',
        'B': 'shared-path congestion: P2 then P3, P6/P5 as owner diagnostics; P4 deprioritized',
        'C': 'plateau without visible queueing: P5 and P13; check siblings and clocks',
        'intermediate': 'no reordering; P2 and P4 as planned',
        'KILLED': 'interpretation killed: fix the named cause (for the chase: fewer batches) and repeat only the affected cases',
        'INCOMPLETE': 'not decided: required cases missing or invalid'}


def analyze(text):
    cases, pmus, freqs = parse(text)
    gbox = [p for p in pmus if re.search('gbox|uncore|imc', p, re.I)]
    p1 = p1_decision(cases, freqs)
    return {'cases': cases, 'drift': p1['drift'], 'p1': p1,
            'gbox': ('registered but unverified (%s); not used' % ', '.join(gbox)) if gbox
            else 'unavailable (no verified GBOX interface)'}


def main(path):
    text = open(path, encoding='utf8', errors='replace').read()
    report = analyze(text)
    print('%-12s %-8s %10s %10s %8s %8s  %s' % ('case', 'status', 'median', 'min', 'chase', 'GHz', 'options'))
    for c in report['cases']:
        r = c['result'] or {}
        ns = chase_ns(r) if r.get('chase') else None
        ghz = telemetry(r, 'cycles_GHz_median') if r else None
        opts = ' '.join('%s %s' % kv for kv in c['args'].items()
                        if kv[0] in ('--workload', '--threads', '--cores', '--siblings',
                                     '--chase-core', '--pages', '--pf0', '--pf1', '--schedule'))
        print('%-12s %-8s %10s %10s %8s %8s  %s' % (
            c['tag'], c['status'],
            '%.2f' % r['median_GBs'] if 'median_GBs' in r else '-',
            '%.2f' % r['min_GBs'] if 'min_GBs' in r else '-',
            '%.0f' % ns if ns else '-', '%.3f' % ghz if ghz else '-', opts))
    print('GBOX channel counters:', report['gbox'])
    print('read reference drift:', '-' if report['drift'] is None else '%.2f%%' % (100 * report['drift']))
    p1 = report['p1']
    if 'S_half' in p1:
        print('P1 S_half=%.3f Lambda=%.2f L0/L30/L59=%.0f/%.0f/%.0f ns n_eff=%.1f lines/core'
              % (p1['S_half'], p1['Lambda'], p1['L0'], p1['L30'], p1['L59'], p1['n_eff']))
        print('P1 sibling gain G:', ' '.join('%d:%.3f' % kv for kv in sorted(p1['G'].items())))
        print('P1 efficiency vs linear from 60x2:', ' '.join('%d:%.3f' % kv for kv in sorted(p1['efficiency'].items())))
        print('P1 perturbation 30/59: %.2f%% / %.2f%%; max median finish spread %.2f%%'
              % (100 * p1['perturbation_30'], 100 * p1['perturbation_59'], 100 * p1['finish_spread']))
    for reason in p1.get('kill', []):
        print('P1 KILL:', reason)
    for note in p1.get('notes', []):
        print('P1 note:', note)
    if p1.get('missing'):
        print('P1 missing:', ', '.join(p1['missing']))
    print('P1 OUTCOME: %s - %s' % (p1['outcome'], NEXT[p1['outcome']]))


if __name__ == '__main__':
    main(sys.argv[1])
