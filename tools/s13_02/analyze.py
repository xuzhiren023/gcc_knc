#!/usr/bin/env python3
"""S13-02 phase 1: read the density batch's card output and apply the decision rules.

  analyze.py table CAPTURE...        per-region seconds by configuration, and the gain model
  analyze.py replay CAPTURE          print "<reference> <key=k,...>" for the mixed replay job
  analyze.py decide CAPTURE...       sweep and replay captures of every program -> the decision

Reads only; never starts a card job.
"""
import json
import math
import re
import statistics
import sys

DENSITY = ('s1', 's2', 's3', 's4')      # k threads on every core, core places: what a policy can pick
BASE = 's4'                              # today's default: four per core, spread over core places
MARKS = {'probe': (r'S13_PLACE', r'a^'),
         'NPB': (r'Verification\s*=\s*SUCCESSFUL', r'UNSUCCESSFUL|VERIFICATION FAILED'),
         'STREAM': (r'Solution Validates', r'Failed Validation'),
         'HPCG': (r'HPCG result is VALID', r'INVALID|Result=FAILED'),
         'MilkyWay-Nbody': (r'<search_likelihood>\s*-?\d[^<]*</search_likelihood>', r'search_likelihood>\s*(nan|-?inf)')}
MIN_SHARE, MIN_REGION_GAIN = 0.01, 0.03  # replay: region share of the run, and its own gain
GATE, GATE_PROGRAMS, LOSS = 0.05, 2, 0.02


def verified(program, lines):
    need, forbid = MARKS['NPB' if program.startswith('NPB-') else program]
    text = '\n'.join(lines)
    return bool(re.search(need, text, re.I)) and not re.search(forbid, text, re.I)


def parse(text):
    """Launcher records in order; a run counts only if it is closed, exited 0, has
    the region timer's total and the program's own verification line."""
    runs, run = [], None
    for line in text.splitlines():
        tag, _, rest = line.partition(' ')
        if tag == 'S13_BEGIN':
            run = dict(json.loads(rest), regions={}, total=None, lines=[], ok=False,
                       cause='truncated: no S13_RUN')
            runs.append(run)
        elif run is None:
            continue
        elif tag == 'S13_REGION':
            row = json.loads(rest)
            run['regions'][row['key']] = row
        elif tag == 'S13_TOTAL':
            run['total'] = json.loads(rest)
        elif tag == 'S13_RUN':
            run.update(json.loads(rest))
            if run['status']:
                run['cause'] = 'exit status %d' % run['status']
            elif run['total'] is None or run['total']['dropped']:
                run['cause'] = 'region totals missing or incomplete'
            elif not verified(run['program'], run['lines']):
                run['cause'] = 'verification line missing or failed'
            else:
                run.update(ok=True, cause=None)
            run = None
        else:
            run['lines'].append(line)
    return runs


def times(runs):
    """{config: {region key: median seconds}} plus 'outside' (wall less regions) and 'wall'."""
    samples = {}
    for run in runs:
        if run['ok']:
            row = {key: region['ns'] / 1e9 for key, region in run['regions'].items()}
            row['wall'] = run['wall_ns'] / 1e9
            row['outside'] = row['wall'] - run['total']['region_ns'] / 1e9
            samples.setdefault(run['config'], []).append(row)
    return {config: {key: statistics.median(r.get(key, 0.0) for r in rows) for key in rows[0]}
            for config, rows in samples.items()}


def total(row):
    return sum(value for key, value in row.items() if key != 'wall')


def gain(table, pool=None):
    """One setting per program against the best setting per region (a lower bound:
    it adds no cost for changing the team between regions)."""
    if BASE not in table:
        raise ValueError('no valid run of the default configuration ' + BASE)
    configs = [c for c in table if pool is None or c in pool]
    single = min(configs, key=lambda c: total(table[c]))
    regions = [k for k in table[single] if k not in ('wall', 'outside')]
    best = {k: min(configs, key=lambda c: table[c].get(k, math.inf)) for k in regions}
    return dict(base_s=total(table[BASE]), single=single, single_s=total(table[single]), best=best,
                oracle_s=table[single]['outside'] + sum(table[best[k]][k] for k in regions))


def replay(table):
    """The team size per region for the mixed job: 1-4 per core, core places, spread."""
    model = gain(table, pool=DENSITY)
    reference = table[model['single']]
    items = []
    for key in sorted(k for k in reference if k not in ('wall', 'outside')):
        choice = model['best'][key]
        if (reference[key] < MIN_SHARE * total(reference)
                or table[choice][key] > (1 - MIN_REGION_GAIN) * reference[key]):
            choice = model['single']
        items.append('%s=%s' % (key, choice[1]))
    return model['single'], ','.join(items)


def decide(rows):
    """rows: {program: base_s (default), single_s (best one setting), mixed_s (replay)}."""
    region = [r['single_s'] / r['mixed_s'] - 1 for r in rows.values()]
    program = [r['base_s'] / r['single_s'] - 1 for r in rows.values()]
    if sum(g >= GATE for g in region) >= GATE_PROGRAMS and min(region) >= -LOSS:
        return 'per-region'
    if sum(g >= GATE for g in program) >= GATE_PROGRAMS:
        return 'per-program'
    return 'no-go'


def main(argv):
    action, paths = argv[1], argv[2:]
    runs = [dict(r, path=path) for path in paths for r in parse(open(path, errors='replace').read())]
    for run in runs:
        if not run['ok']:
            print('INVALID %(program)s %(config)s rep %(rep)s: %(cause)s' % run)
    programs = sorted({r['program'] for r in runs})
    if action == 'replay':
        print(*replay(times(runs)))
        return 0
    rows = {}
    for name in programs:
        mine = [r for r in runs if r['program'] == name]
        # The replay job reruns the default and the reference beside the mixed
        # run; judge the mixed run only against those neighbours.
        paired = {r['path'] for r in mine if r['config'] == 'mixed' and r['ok']}
        if action == 'decide' and paired:
            mine = [r for r in mine if r['path'] in paired]
        table = times(mine)
        try:
            model, density = gain(table), gain(table, pool=DENSITY)
        except ValueError as error:
            print('%s: not analysed: %s' % (name, error))
            continue
        rows[name] = dict(base_s=model['base_s'], single_s=density['single_s'],
                          mixed_s=total(table['mixed']) if 'mixed' in table else density['single_s'])
        print('%s: default %.4f s; best one setting %s %.4f s (density only %s %.4f s); '
              'per-region bound %.4f s (density only %.4f s)%s' % (
                  name, model['base_s'], model['single'], model['single_s'], density['single'],
                  density['single_s'], model['oracle_s'], density['oracle_s'],
                  '; mixed replay %.4f s' % rows[name]['mixed_s'] if 'mixed' in table else ''))
        if action == 'table':
            configs = sorted(table)
            print('  region      ' + ''.join('%9s' % c for c in configs))
            for key in sorted(table[BASE], key=lambda k: -table[BASE][k]):
                print('  %-12s' % key + ''.join('%9.4f' % table[c].get(key, math.nan) for c in configs))
    if action == 'decide':
        print('DECISION ' + decide(rows))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
