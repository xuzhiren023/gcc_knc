"""S15-36 (P8) analysis: the model numbers and the decision rules of card.sh p8 and burst.

    python analyze.py model
    python analyze.py p8|burst CARD_OUTPUT

Rules and thresholds are those of docs/research/bandwidth-p8-write.md, fixed before any card run.
"""
import json
import statistics
import sys

HUGE, SMALL = 2097152, 4096
THRESHOLD = {'gap': 1.05, 'agree': 0.05, 'drift': 0.03, 'metric': 1.05, 'extent': 0.05}
# Counted in .work/_shared/S15-36/bwprobe.s (build of this commit): instructions per 64-byte line in the steady loop.
INSTR_PER_LINE = {'wext': 12 / 4, 'cext': 35 / 32, 'sext': 17 / 8}
CLOCK_GHZ = 1.333          # micras freq with Turbo on (S15-33, S15-68 state rows) [R]
PIN_GBS = 352.0            # V: R01 p.27
WCHANNEL_GBS = 12.66       # R: S15-68 wconc1@8, one channel, NGO write, ECC on
WRITE_OUT = 16             # V: R02 p.68, L2 write-out buffer entries
RESIDENCE_NS = (349, 359)  # R/E: S15-68 table, 60 cores, residence at 16 entries (ECC on)


def model(workers=240, mib_per_worker=72):
    """Per-sample terms (ms) for equal written work; issue at one instruction per core cycle (E: in-order
    core, two pipes, a thread issues at most every other cycle; four threads keep about one per cycle)."""
    lines = workers * mib_per_worker * 16384
    nbytes = lines * 64
    out = {'bytes': nbytes, 'pins_ms': nbytes / PIN_GBS / 1e6, 'channels_ms': nbytes / (16 * WCHANNEL_GBS) / 1e6,
           'write_out_gbs': [60 * WRITE_OUT * 64 / ns for ns in RESIDENCE_NS]}
    for body, ipl in INSTR_PER_LINE.items():
        out['issue_ms_' + body] = lines / 60 * ipl / (CLOCK_GHZ * 1e9) * 1e3
    return out


def parse(text):
    """card.sh output -> list of probes: {'command', 'rows': {kind: [...]}, 'failed'}; plus state FILE values."""
    probes, state, current, path = [], {}, None, None
    for line in text.splitlines():
        if line.startswith('PROBE '):
            current = {'command': line[6:].split(), 'rows': {}, 'failed': False}
            probes.append(current)
        elif line.startswith('FAILED') and current is not None:
            current['failed'] = True
        elif line.startswith('FILE '):
            path = line[5:].strip()
        elif line.startswith('{'):
            row = json.loads(line)
            if 'kind' not in row:       # card_run's own record of the job
                state['card_run'] = row
            elif current is not None:
                current['rows'].setdefault(row['kind'], []).append(row)
        elif path and line.strip():
            state.setdefault(path, []).append(line.strip())
            path = None
    return probes, state


def pooled(cases, name):
    return [g for c in cases if c['name'] == name for g in c['gbs']]


def metrics(row):
    n = row['writers']
    env = statistics.median(row['gbs'])
    return {'envelope': env, 'worker_median': n * statistics.median(row['thread_gbs']),
            'slowest': n * statistics.median(row['thread_min_gbs']), 'finish_spread': statistics.median(row['finish_spread'])}


def compare(cases, a, b):
    """a against b: ratio of pooled medians; a win needs the threshold and non-overlapping samples."""
    x, y = pooled(cases, a), pooled(cases, b)
    ratio = statistics.median(x) / statistics.median(y)
    above, below = min(x) > max(y), max(x) < min(y)
    if ratio >= THRESHOLD['gap'] and above:
        outcome = 'higher'
    elif ratio <= 1 - THRESHOLD['agree'] and below:
        outcome = 'lower'
    elif abs(ratio - 1) < THRESHOLD['agree']:
        outcome = 'agree'
    else:
        outcome = 'overlap'
    return {'a': a, 'b': b, 'ratio': round(ratio, 4), 'a_median': round(statistics.median(x), 2),
            'b_median': round(statistics.median(y), 2), 'outcome': outcome}


def gates(probe, need, page):
    """None if the probe is complete and valid, else the reason (INVALID or INCOMPLETE)."""
    rows = probe['rows']
    if probe['failed'] or not rows.get('end') or rows.get('skip'):
        return 'INCOMPLETE: failed probe, skip row or missing end row'
    if not rows.get('config') or rows['config'][0]['page_bytes'] != page:
        return 'INVALID: page size is not %d' % page
    cases = rows.get('case', [])
    names = [c['name'] for c in cases]
    if any(names.count(n) < k for n, k in need.items()):
        return 'INCOMPLETE: missing case'
    if not all(c['valid'] for c in cases) or not all(e['valid'] for e in rows['end']):
        return 'INVALID: a case or the final check did not validate'
    return None


def p8_verdict(probes):
    if len(probes) != 2:
        return {'verdict': 'INCOMPLETE: expected two probes'}
    main, small = probes
    why = gates(main, {'wblock@60': 2, 'wext4!18': 2, 'cext4!18': 2, 'wext9!8': 2, 'cext9!8': 2}, HUGE)
    if why:
        return {'verdict': why}
    cases = main['rows']['case']
    refs = [statistics.median(c['gbs']) for c in cases if c['name'] == 'wblock@60']
    drift = abs(refs[-1] / refs[0] - 1)
    out = {'reference_wblock60': [round(r, 2) for r in refs], 'drift': round(drift, 4)}
    if drift > THRESHOLD['drift']:
        out['verdict'] = 'INVALID: the wblock@60 reference drifted %.1f%%' % (100 * drift)
        return out
    out['compare'] = {e: compare(cases, 'cext%d!%d' % (e, p), 'wext%d!%d' % (e, p)) for e, p in ((4, 18), (9, 8))}
    out['extent'] = {b: compare(cases, b + '9!8', b + '4!18') for b in ('wext', 'cext')}
    out['metrics'] = {c['name']: {k: round(v, 3) for k, v in metrics(c).items()} for c in cases if c['name'] != 'wblock@60'}
    # The C1 headline was a worker-median aggregate: how far each per-worker metric sits above the envelope.
    out['metric_over_envelope'] = {n: {'worker_median': round(m['worker_median'] / m['envelope'], 4),
                                       'slowest': round(m['slowest'] / m['envelope'], 4)} for n, m in out['metrics'].items()}
    small_why = gates(small, {'wext4!18': 2, 'cext4!18': 2}, SMALL)
    if small_why:
        out['small_pages'] = small_why
    else:
        sc = small['rows']['case']
        out['small_pages'] = {'compare': compare(sc, 'cext4!18', 'wext4!18'),
                              'small_over_huge': {b: round(statistics.median(pooled(sc, b + '4!18')) /
                                                           statistics.median(pooled(cases, b + '4!18')), 4) for b in ('wext', 'cext')},
                              'metric_over_envelope': {'cext4!18': round(metrics([c for c in sc if c['name'] == 'cext4!18'][0])['worker_median'] /
                                                                         statistics.median(pooled(sc, 'cext4!18')), 4)}}
    outcomes = [c['outcome'] for c in out['compare'].values()]
    if 'higher' in outcomes:
        out['verdict'] = 'GAP: the C1 body beats the current body by at least 5% without overlap; run card.sh burst'
    elif all(o == 'agree' for o in outcomes):
        out['verdict'] = 'KILLED: matched envelopes agree within 5%; the cadence hypothesis is dead and C1 is no evidence of write headroom'
    elif 'lower' in outcomes:
        out['verdict'] = 'NO GAP: the C1 body is slower than the current body; C1 is no evidence of write headroom'
    else:
        out['verdict'] = 'UNDECIDED: a difference of 5% or more with overlapping samples'
    return out


def burst_verdict(probes):
    if len(probes) != 1:
        return {'verdict': 'INCOMPLETE: expected one probe'}
    need = {n: 2 for n in ('wext4!18', 'cext4!18', 'sext4!18', 'wext16@60!18', 'cext16@60!18', 'sext16@60!18')}
    why = gates(probes[0], need, HUGE)
    if why:
        return {'verdict': why}
    cases = probes[0]['rows']['case']
    out = {'long_vs_short': {t: compare(cases, 'cext' + s, 'sext' + s) for t, s in (('240', '4!18'), ('60', '16@60!18'))},
           'long_vs_current': {t: compare(cases, 'cext' + s, 'wext' + s) for t, s in (('240', '4!18'), ('60', '16@60!18'))}}
    out['metrics'] = {c['name']: {k: round(v, 3) for k, v in metrics(c).items()} for c in cases}
    burst = [c['outcome'] for c in out['long_vs_short'].values()]
    gap = out['long_vs_current']['240']['outcome'] == 'higher'
    if not gap:
        out['verdict'] = 'NO-GO: the stage 1 gap does not reproduce at 240 threads'
    elif 'higher' in burst:
        out['verdict'] = 'GO: long register bursts beat short ones and the current body; producer cadence is the mechanism'
    else:
        out['verdict'] = 'GO (register source, not burst length): the register body beats the current body; burst length does not matter'
    return out


def main(argv):
    if argv[1:2] == ['model']:
        print(json.dumps(model(), indent=1))
        return 0
    if len(argv) != 3 or argv[1] not in ('p8', 'burst'):
        print(__doc__)
        return 2
    with open(argv[2]) as f:
        probes, state = parse(f.read())
    result = (p8_verdict if argv[1] == 'p8' else burst_verdict)(probes)
    run = state.pop('card_run', {})
    result['state'] = {k.rsplit('/', 1)[-1]: v for k, v in state.items()}
    result['state']['card_minutes'] = run.get('card_minutes')
    print(json.dumps(result, indent=1))
    print('VERDICT ' + result['verdict'])
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
