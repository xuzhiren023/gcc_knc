#!/usr/bin/env python3
"""S15-28: read the card captures and write the oracle table.

  python tools/s15_28/oracle.py            writes docs/research/s15-28-oracle.json and prints the table rows

Per unit: -O2 and -mphinix are the two medians of the `phinix` job (one ABBA run). A candidate measured
against -mphinix in another job is placed by chaining the two paired ratios; its seconds are the -O2
median times that chained ratio, and are labelled so. A candidate counts only when every job on its
chain printed `exact yes`. EARLIER holds candidates measured by earlier tickets with their own pairs.
The best arm is the fastest exact candidate, -O2 and -mphinix included. Nothing is predicted here."""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SHARED = ROOT.parent / '_shared' if ROOT.parent.name == '.work' else ROOT / '.work/_shared'
OUT = SHARED / 'S15-28/card/out'
DATA = ROOT / 'docs/research/s15-28-oracle.json'
UNITS = ['PB-gemm', 'PB-atax', 'PB-cholesky', 'PB-ludcmp', 'PB-jacobi-2d', 'PB-heat-3d', 'STREAM', 'NPB-CG',
         'NPB-EP', 'NPB-MG', 'NPB-IS', 'HPCG', 'zlib', 'SQLite', 'Q1/Q2', 'Q4', 'Q6', 'MilkyWay-Nbody']
ARMS = {'tpc1': '-mphinix --param=knc-threads-per-core=1', 'noprefetch': '-mphinix -fno-prefetch-loop-arrays',
        'lto': '-mphinix -flto'}
# Paired ratios against -O2 from earlier tickets (B/A, exact results shown there).
EARLIER = {
    'PB-cholesky': [dict(settings='-O2 -march=knc, linked -mknc-huge-alloc', ratio=10.39 / 11.14,
                         source='docs/research/s15-14-huge-alloc.md (six pairs, arrays identical)')],
    'PB-ludcmp': [dict(settings='-O2 -march=knc, linked -mknc-huge-alloc', ratio=16.10 / 17.65,
                       source='docs/research/s15-14-huge-alloc.md (six pairs, arrays identical)')],
    'zlib': [dict(settings='-O2 -march=knc -fprofile-use (training run on other data)', ratio=1 / 1.0084,
                  source='docs/research/s9-18-pgo.md (S11-17, ten pairs, 7120)')],
}
WRF = 'no M5 WRF unit is merged (S15-02 in review); a WRF build and run is hours per arm'


def slug(unit):
    return re.sub(r'[^A-Za-z0-9.-]+', '-', unit)


def explained(text):
    """Offline re-check of a capture that printed `exact no` (lead, 2026-11-19): true when ab showed every
    differing line (fewer than its limit of six pairs per file, and for every mismatched file) and each is
    a corpus-environment record or the program's own path, which tools/s15_09/ab.c now drops."""
    mismatched = re.findall(r'(?m)^MISMATCH (\S+)$', text)
    shown = {}
    for name, line in re.findall(r'(?m)^DIFF (\S+) (?:A0|it): (.*)$', text):
        shown.setdefault(name, []).append(line)
    if not mismatched or set(mismatched) != set(shown):
        return False
    return all(len(lines) < 12 and all('ORPUS_ENV' in l or '/workload.' in l for l in lines)
               for lines in shown.values())


def summary(job, unit, out=None):
    if unit == 'Q1/Q2':  # two programs, staged as two jobs: the unit's time is their sum
        parts = [summary(job, q, out) for q in ('Q1', 'Q2')]
        if None in parts:
            return None
        a, b = sum(p['a'] for p in parts), sum(p['b'] for p in parts)
        return dict(a=a, b=b, ratio=b / a, min_ratio=sum(p['a'] * p['min_ratio'] for p in parts) / a,
                    exact=all(p['exact'] for p in parts),
                    source=' and '.join(p['source'] for p in parts))
    path = (out or OUT) / ('%s__%s.txt' % (job, slug(unit)))
    if not path.exists():
        return None
    lines = [l for l in path.read_text(errors='replace').splitlines() if l.startswith('SUMMARY')]
    if not lines:
        return None
    exact = None
    if 'exact no' in lines[-1]:
        exact = explained(path.read_text(errors='replace'))
    m = re.search(r'medianA (\S+) medianB (\S+) B/A (\S+) minA (\S+) minB (\S+) exact (yes|no)', lines[-1])
    return dict(a=float(m.group(1)), b=float(m.group(2)), ratio=float(m.group(3)),
                min_ratio=float(m.group(5)) / float(m.group(4)), exact=m.group(6) == 'yes' or bool(exact),
                source='.work/_shared/S15-28/card/out/' + path.name)


def table(out=None):
    units = {'WRF': {'not_measured': WRF}}
    for unit in UNITS:
        base = summary('phinix', unit, out)
        if base is None:
            continue
        again = summary('exact', unit, out)  # one more A/B launch with the fixed checker (stage.py exact)
        if again:
            base = dict(base, exact=again['exact'], source=base['source'] + '; results: ' + again['source'])
        o2 = base['a']
        row = dict(o2=dict(seconds=o2, source=base['source']),
                   mphinix=dict(seconds=base['b'], ratio=round(base['ratio'], 4),
                                ratio_of_minima=round(base['min_ratio'], 4), exact=base['exact'],
                                source=base['source']))
        candidates = [dict(settings='-O2 -march=knc', ratio=1.0, exact=True, source=base['source']),
                      dict(settings='-mphinix', ratio=base['b'] / o2, exact=base['exact'], source=base['source'])]
        for job, settings in ARMS.items():
            s = summary(job, unit, out)
            if s:
                candidates.append(dict(settings=settings, ratio=base['b'] / o2 * s['ratio'],
                                       ratio_to_mphinix=round(s['ratio'], 4),
                                       ratio_of_minima_to_mphinix=round(s['min_ratio'], 4),
                                       exact=base['exact'] and s['exact'], source=s['source'],
                                       chained='-O2 median x two paired ratios'))
        candidates += [dict(c, exact=True, chained='-O2 median x the earlier paired ratio')
                       for c in EARLIER.get(unit, [])]
        best = min((c for c in candidates if c['exact']), key=lambda c: c['ratio'])
        row['best'] = dict(best, seconds=o2 * best['ratio'], ratio=round(best['ratio'], 4))
        row['candidates'] = [dict(c, ratio=round(c['ratio'], 4)) for c in candidates]
        units[unit] = row
    return units


def rows(units):
    out = ['| Unit | -O2, s | -mphinix, s | -mphinix / -O2 | Best / -O2 | Best / -mphinix | Best settings |',
           '| --- | ---: | ---: | ---: | ---: | ---: | --- |']
    for unit in UNITS:
        r = units.get(unit)
        if r is None:
            out.append('| %s | not run | | | | | |' % unit)
            continue
        out.append('| %s | %.4g | %.4g | %.3f%s | %.3f | %.3f | `%s` |' % (
            unit, r['o2']['seconds'], r['mphinix']['seconds'], r['mphinix']['ratio'],
            '' if r['mphinix']['exact'] else ' (not exact)', r['best']['ratio'],
            r['best']['seconds'] / r['mphinix']['seconds'], r['best']['settings']))
    return out


def main():
    units = table()
    DATA.write_text(json.dumps(dict(units=units), indent=1) + '\n')
    print('\n'.join(rows(units)))
    missing = [u for u in UNITS if u not in units]
    if missing:
        print('no capture yet: ' + ', '.join(missing), file=sys.stderr)


if __name__ == '__main__':
    main()
