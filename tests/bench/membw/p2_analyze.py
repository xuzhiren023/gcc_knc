"""S15-30 (bandwidth P2) analysis: address-phase schedules in one fixed allocation.

    python p2_analyze.py p2.out [confirm-*.out ...]

Reads the card output of `sweep.sh p2` and any `sweep.sh p2-confirm LABEL SCHEDULE`
runs (CASE lines, config and result JSON records). Prints one row per case and
schedule, the reference drift check, the decision rule written in
docs/research/s15-30-address-phases.md before the run, and the confirmation lines
to run next. Host-only; reads files, writes nothing.
"""
import json
import shlex
import sys

# Historical references (decimal GB/s, medians), same configurations as the P2 cases.
REFERENCE = {
    'read120': (189.061677, 'S11-09 read case 8, 120 threads, 2 MiB pages, pf 8/64'),
    'triad120': (73.639763, 'S11-06 sweep 3 case 27, 120 threads, block'),
    'triad60': (167.119326, 'S11-06 sweep 3 case 15, 60 threads, pf 16/128 (class winner)'),
}
CYCLIC_HISTORY = 147.868845  # sweep 3 case 32: triad120 cyclic, cyclic-owned initialization
DRIFT = 0.03      # reference drift that forces a new baseline
WIN = 0.05        # minimum gain, and non-overlapping samples
RECOVERED = 1.5   # triad120 cyclic/block ratio counted as the historical recovery (2.01x)
LOSS = 0.05       # mixed-stream loss that disqualifies a read win


def label_of(args):
    return '%s%s' % (args['--workload'], args['--threads'])


def parse(paths):
    cases = []
    for path in paths:
        current = None
        for line in open(path, encoding='utf8', errors='replace'):
            line = line.strip()
            if line.startswith('CASE '):
                words = shlex.split(line)
                args = dict(zip(words[2::2], words[3::2]))
                current = {'file': path, 'case': int(words[1]), 'args': args,
                           'label': label_of(args), 'init': args.get('--init-schedule', 'same'),
                           'mib': int(args['--mib']), 'pages': None, 'rows': {}}
                cases.append(current)
            elif line.startswith('{') and current is not None:
                try:
                    record = json.loads(line)
                except ValueError:
                    continue
                if record.get('kind') == 'config':
                    current['pages'] = record.get('page_bytes')
                elif record.get('kind') == 'result' and record.get('valid'):
                    current['rows'][record.get('schedule', 'block')] = record
    return cases


def rate(row):
    return row['median_GBs'] if row else None


def better(case, schedule):
    """Gain of schedule over block in the same allocation, and whether it is a win."""
    b, x = case['rows'].get('block'), case['rows'].get(schedule)
    if not b or not x:
        return None, False
    gain = x['median_GBs'] / b['median_GBs'] - 1
    return gain, gain >= WIN and x['min_GBs'] > b['max_GBs']


def find(cases, label, init='block', mib=2048, first=True):
    hits = [c for c in cases if c['label'] == label and c['init'] == init and c['mib'] == mib]
    return (hits[0] if first else hits[-1]) if hits else None


def main(paths):
    cases = parse(paths)
    if not cases:
        print('no CASE records found')
        return 2
    print('%-24s %-4s %-9s %-7s %-7s %10s %10s %10s %8s' %
          ('file:case', 'MiB', 'label', 'init', 'sched', 'median', 'min', 'max', 'x block'))
    invalid = []
    for c in cases:
        if c['pages'] != 2097152:
            invalid.append(c)
        for s, r in c['rows'].items():
            b = c['rows'].get('block')
            ratio = r['median_GBs'] / b['median_GBs'] if b else float('nan')
            print('%-24s %-4d %-9s %-7s %-7s %10.2f %10.2f %10.2f %8.3f' %
                  ('%s:%d' % (c['file'].split('/')[-1][-18:], c['case']), c['mib'], c['label'],
                   c['init'], s, r['median_GBs'], r['min_GBs'], r['max_GBs'], ratio))
    for c in invalid:
        print('INVALID case %s:%d: page_bytes %s, not 2 MiB pages; excluded' %
              (c['file'], c['case'], c['pages']))
    cases = [c for c in cases if c not in invalid]

    print('\nReferences (block, first fixed allocation):')
    drift = False
    for label, (ref, what) in REFERENCE.items():
        c = find(cases, label)
        r = rate(c['rows'].get('block')) if c else None
        if r is None:
            print('  %-9s missing' % label)
            continue
        d = r / ref - 1
        drift |= label != 'triad120' and abs(d) > DRIFT
        print('  %-9s %.2f vs %.2f (%s): %+.1f%%' % (label, r, ref, what, 100 * d))
    if drift:
        print('  DRIFT over 3% on a class reference: this session is the new baseline; '
              'compare schedules only inside each allocation.')

    print('\nDecision rule (written before the run):')
    read = find(cases, 'read120')
    t120 = find(cases, 'triad120')
    t60 = find(cases, 'triad60')
    own = find(cases, 'triad120', init='cyclic')
    survivors = []
    if read:
        for s in ('cyclic', 'rotate', 'permute'):
            g, win = better(read, s)
            if g is None:
                continue
            loss = []
            g120, _ = better(t120, s) if t120 else (None, False)
            if g120 is not None and g120 < -LOSS:
                loss.append('triad120 %+.1f%%' % (100 * g120))
            g60, _ = better(t60, s) if t60 else (None, False)
            if g60 is not None and g60 < -LOSS:
                loss.append('triad60 %+.1f%%' % (100 * g60))
            verdict = 'WIN' if win and not loss else 'win traded for mixed loss' if win else 'no win'
            print('  read120 %-7s %+.1f%% vs block: %s%s' %
                  (s, 100 * g, verdict, ' (' + ', '.join(loss) + ')' if loss else ''))
            if win and not loss:
                survivors.append(('read120', s))
    winner60 = rate(t60['rows'].get('block')) if t60 else None
    if t60:
        g, win = better(t60, 'cyclic')
        if g is not None:
            print('  triad60 cyclic %+.1f%% vs triad60 block (class winner): %s' %
                  (100 * g, 'WIN' if win else 'no win'))
            if win:
                survivors.append(('triad60', 'cyclic'))
    if t120:
        b = rate(t120['rows'].get('block'))
        for s in ('cyclic', 'rotate', 'permute'):
            x = t120['rows'].get(s)
            if not x or not b:
                continue
            over = x['median_GBs'] / winner60 - 1 if winner60 else None
            text = '  triad120 %-7s %.2f = %.2fx block' % (s, x['median_GBs'], x['median_GBs'] / b)
            if over is not None:
                text += ', %+.1f%% vs triad60 block' % (100 * over)
                if over >= WIN and x['min_GBs'] > t60['rows']['block']['max_GBs']:
                    text += ': MIXED WIN over the class winner'
                    survivors.append(('triad120', s))
            print(text)
        cyc = t120['rows'].get('cyclic')
        if cyc and b:
            ratio = cyc['median_GBs'] / b
            mine = own['rows'].get('cyclic') if own else None
            if ratio >= RECOVERED:
                print('  Cyclic recovery reproduces with block-owned initialization (%.2fx): the '
                      'timing schedule causes it; investigate schedule/translation, not ownership.' % ratio)
            elif mine and mine['median_GBs'] / b >= RECOVERED:
                print('  Cyclic recovers only with cyclic-owned initialization (%.2fx vs %.2fx): '
                      'investigate ownership/mapping.' % (mine['median_GBs'] / b, ratio))
            else:
                print('  Cyclic recovery does not reproduce (%.2fx block-owned%s; history %.2f GB/s): '
                      'record as not reproduced on this image.' %
                      (ratio, ', %.2fx cyclic-owned' % (mine['median_GBs'] / b) if mine else '',
                       CYCLIC_HISTORY))
            rot = t120['rows'].get('rotate')
            if rot:
                d = rot['median_GBs'] / cyc['median_GBs'] - 1
                print('  rotate vs cyclic (same ownership, different phase) %+.1f%%: %s' % (100 * d,
                      'timing phase matters beyond ownership' if abs(d) > 0.10
                      else 'phase rotation adds nothing to cyclic ownership'))
            perm = t120['rows'].get('permute')
            if perm and ratio >= RECOVERED:
                pr = perm['median_GBs'] / b
                if pr < 1.2:
                    print('  Permuted 2 MiB chunks stay collapsed (%.2fx): equal offsets inside the '
                          '2 MiB page carry the conflict (H1 supported).' % pr)
                elif pr >= 0.9 * ratio:
                    print('  Permuted 2 MiB chunks recover like cyclic (%.2fx): H1 (2 MiB-offset '
                          'coincidence) refuted; the concurrent window, not the page offset, matters.' % pr)
                else:
                    print('  Permuted 2 MiB chunks recover partly (%.2fx): H1 neither supported nor refuted.' % pr)
        if own:
            ob = own['rows'].get('block')
            if ob and b:
                print('  triad120 block with cyclic-owned init %.2f vs block-owned %.2f (%+.1f%%)' %
                      (ob['median_GBs'], b, 100 * (ob['median_GBs'] / b - 1)))

    confirms = [c for c in cases if c is not read and c is not t120 and c is not t60 and c is not own]
    if survivors and not confirms:
        print('\nRun next, one line per surviving pair (sweep.sh p2-confirm), cap 11 min each:')
        for label, s in survivors:
            print('  python tools/card_run --benchmark --threads 240 --timeout 660 --file '
                  '.work/_shared/S15-30/membw.mic .work/_shared/S15-30/sweep.sh p2-confirm %s %s'
                  % (label, s))
    if not survivors:
        print('\nNO-GO for a broad default: no schedule gained 5% over its class reference in the '
              'fixed allocation (kill rule).')
        return 0

    if confirms:
        print('\nConfirmation (fresh mapping, reversed ownership, 1536 MiB):')
        verdicts = []
        for label, s in survivors:
            checks = []
            for init, mib, name in (('block', 2048, 'fresh mapping'), (s, 2048, 'reversed ownership'),
                                    ('block', 1536, '1536 MiB')):
                c = [x for x in confirms if x['label'] == label and x['init'] == init
                     and x['mib'] == mib and s in x['rows']]
                if not c:
                    checks.append((name, None, False))
                    continue
                g, win = better(c[-1], s)
                checks.append((name, g, win))
            ok = all(win for _, _, win in checks)
            verdicts.append(ok)
            print('  %s %s: %s -> %s' % (label, s, ', '.join(
                '%s %s' % (n, 'missing' if g is None else '%+.1f%%%s' % (100 * g, '' if w else ' (fail)'))
                for n, g, w in checks), 'GO: write the phase 2 ticket with these numbers' if ok
                else 'NO-GO: gain disappears or is unconfirmed'))
        if not any(verdicts):
            print('NO-GO for a broad default (kill rule: gain disappears with a fresh mapping/size).')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
