"""Aggregate the S16-65 collector TSV and executable audit; print phase/wall speedups."""
import csv
import json
from collections import Counter, defaultdict
from statistics import geometric_mean
from s16_65 import OUT, SIZES, UNITS, key

RESEARCH = set('NPB-CG NPB-MG NPB-EP NPB-IS HPCG tramp3d-v4 bullet MilkyWay-Nbody'.split())
KERNELS = set(UNITS) - RESEARCH - {'SQLite', 'zlib', 'clox'}


def aggregate(directory):
    audit = json.loads((directory / 'branch-audit.json').read_text())
    cases = defaultdict(lambda: defaultdict(list))
    with (directory / 'ablation-arms.tsv').open() as source:
        for row in csv.DictReader(source, delimiter='\t'):
            unit, size, arm = (row[k] for k in ('unit', 'size', 'arm'))
            if arm == 'F':
                continue
            binary = 'E60' if arm == 'D' else arm
            image = f'build/{key(unit, size)}/{binary}/bin.{binary}'
            if row['status'] == 'exact':
                if audit[f'card/{unit}-{size}/bin.original']['sites'] or audit[image]['sites']:
                    row['status'] = 'quarantined'
            if row['status'] == 'unavailable':
                row['status'] = 'incomplete' if image in audit else 'build failed'
            cases[unit, size][arm].append(row)
    totals, comparisons, speeds = Counter(), Counter(), {}
    for case, arms in cases.items():
        times = {}
        for arm, rows in arms.items():
            states = {r['status'] for r in rows}
            totals[next(iter(states)) if len(states) == 1 else 'mixed'] += 1
            comparisons.update(r['status'] for r in rows)
            if states == {'exact'}:
                times[arm] = tuple(geometric_mean(float(r[m + '_median']) for r in rows)
                                   for m in ('compute', 'wall'))
        if 'C' in times:
            speeds[case] = {a: tuple(c / t for c, t in zip(times['C'], pair)) for a, pair in times.items()}
    return speeds, totals, comparisons


def summarize(directory=OUT):
    speeds, totals, comparisons = aggregate(directory)
    print('Configurations', dict(totals), 'workload comparisons', dict(comparisons))
    for size in SIZES:
        for label, population in [('A', set(UNITS)), ('B', RESEARCH), ('C', KERNELS)]:
            selections = []
            for unit in sorted(population):
                arms = speeds.get((unit, size), {})
                best = max((a for a in arms if a.startswith('E')), key=lambda a: arms[a][1], default=None)
                if best:
                    selections.append(arms[best])
                    print(label, size, unit, best, *arms[best])
            denominator = 50 if label == 'A' else len(population)
            print(label, size, len(selections), '/', denominator, *map(geometric_mean, zip(*selections)))


if __name__ == '__main__':
    summarize()
