#!/usr/bin/env python3
"""S15-08: apply the phase 1 decision rule (docs/research/s15-08-memcpy.md) to the card captures.

  python tools/s15_08/analyze.py [OUT_DIR]     (default .work/_shared/S15-08/out)

Prints the probe ratio table (glibc ticks / best IMCI ticks per size, 1 and 4 threads) and, per profiled
unit, the mem* share and the predicted saving. Saving per size class = in-call ticks x (1 - 1/ratio), with
the ratio interpolated in log2 size; below 64 B the measured short-length rows (probe-small.txt) when
present, else the 64 B ratio capped at 2x; above 1 MiB the 1 MiB ratio.
'best' uses the best IMCI row at any offset (an upper bound on the saving); 'al' uses the aligned rows.
"""
import json
import math
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[2]
SHARED = ROOT.parent / '_shared' if ROOT.parent.name == '.work' else ROOT / '.work/_shared'
OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else SHARED / 'S15-08/out'
TSC_GHZ = 1.2351  # PROBE_END of the same window
PLAIN = {'zlib': 1.3, 'SQLite': 1.8, 'Q1': 0.03, 'Q4': 0.05, 'STREAM': 9.4, 'PB-heat-3d': 0.5, 'PB-ludcmp': 18,
         'NPB-IS': 11.6, 'NPB-MG': 21.4, 'NPB-EP': 97.5, 'MilkyWay-Nbody': 159, 'NPB-CG': 29.8, 'PB-atax': 0.9,
         'PB-cholesky': 12.5, 'PB-gemm': 2, 'PB-jacobi-2d': 0.7, 'Q2': 1, 'Q6': 1}  # tools/s15_08/stage.py


def probe():
    rows = {}
    files = [OUT / 'probe.txt'] + ([OUT / 'probe-small.txt'] if (OUT / 'probe-small.txt').exists() else [])
    lines = [l for f in files for l in f.read_text().splitlines()]
    for line in lines:
        if line.startswith('PROBE op='):
            f = dict(x.split('=', 1) for x in line.split()[1:])
            if f['check'] != 'ok':
                continue
            rows[(f['op'], f['var'], f['align'], int(f['size']), int(f['threads']))] = float(f['ticks_per_call_med'])
    return rows


def ratios(rows, op, threads, aligned_only):
    sizes = sorted({k[3] for k in rows})
    out = {}
    for s in sizes:
        best = None
        for (o, var, al, size, t), v in rows.items():
            if o != op or size != s or t != threads or var == 'glibc' or (aligned_only and al != 'al'):
                continue
            g = rows.get((op, 'glibc', al, s, threads))
            if g and (best is None or g / v > best):
                best = g / v
        out[s] = best
    return out


def ratio_at(table, n):
    sizes = sorted(table)
    if sizes[0] < 64 and n < 64:  # measured short lengths (--small): linear in length
        for a, b in zip(sizes, sizes[1:]):
            if a <= n <= b:
                return table[a] + (n - a) / (b - a) * (table[b] - table[a])
    if n <= sizes[0]:
        return min(table[sizes[0]], 2.0)
    if n >= sizes[-1]:
        return table[sizes[-1]]
    for a, b in zip(sizes, sizes[1:]):
        if a <= n <= b:
            w = (math.log2(n) - math.log2(a)) / (math.log2(b) - math.log2(a))
            return table[a] + w * (table[b] - table[a])


def profile(path):
    text = path.read_text(errors='replace')
    begin = re.search(r'^MEMSTAT begin (.*)$', text, re.M)
    if not begin or '\nMEMSTAT end' not in text:
        status = re.search(r'"program_exit_code": (\d+)', text)
        return None, 'no report (program exit %s)' % (status.group(1) if status else '?')
    head = dict(x.split('=') for x in begin.group(1).split())
    hist = [dict(x.split('=') for x in m.split()) for m in re.findall(r'^MEMSTAT hist (.*)$', text, re.M)]
    funcs = [dict(x.split('=') for x in m.split()) for m in re.findall(r'^MEMSTAT (func=.*)$', text, re.M)]
    sites = [dict(x.split('=') for x in m.split()) for m in re.findall(r'^MEMSTAT site (.*)$', text, re.M)]
    return dict(head=head, hist=hist, funcs=funcs, sites=sites), ''


def main():
    rows = probe()
    tables = {(op, t, al): ratios(rows, op, t, al) for op in ('copy', 'set') for t in (1, 4) for al in (False, True)}
    print('probe: glibc / best IMCI ticks per call (best offset | aligned rows), 1 and 4 threads')
    for s in sorted(tables[('copy', 1, False)]):
        print('  %8d  copy %5.2f|%5.2f  %5.2f|%5.2f   set %5.2f|%5.2f  %5.2f|%5.2f   glibc copy al 1t %8.1f set %8.1f' % (
            s, tables[('copy', 1, False)][s], tables[('copy', 1, True)][s], tables[('copy', 4, False)][s],
            tables[('copy', 4, True)][s], tables[('set', 1, False)][s], tables[('set', 1, True)][s],
            tables[('set', 4, False)][s], tables[('set', 4, True)][s], rows[('copy', 'glibc', 'al', s, 1)],
            rows[('set', 'glibc', 'al', s, 1)]))
    print('\nunit: run s (plain s), mem* share of ticks, predicted saving best|al, const-size share of in-call ticks')
    result = {}
    for path in sorted(OUT.glob('*.txt')):
        unit = path.stem
        if unit.startswith('probe'):
            continue
        p, why = profile(path)
        if not p:
            print('  %-15s %s' % (unit, why))
            result[unit] = None
            continue
        total = int(p['head']['total_ticks'])
        calls = int(p['head']['calls'])
        net = total - calls * int(p['head']['rdtsc_pair_min'])
        incall = int(p['head']['in_call_ticks']) - calls * int(p['head']['rdtsc_pair_min'])
        save = {}
        for al in (False, True):
            s = 0.0
            for h in p['hist']:
                c, b, t = int(h['calls']), int(h['bytes']), int(h['ticks'])
                if not c:
                    continue
                op = 'set' if h['func'] in ('memset', 'bzero') else 'copy'
                r = ratio_at(tables[(op, 1, al)], b / c)
                s += max(t - c * int(p['head']['rdtsc_pair_min']), 0) * (1 - 1 / r)
            save[al] = s / net if net else 0
        fixed = sum(int(x['ticks']) for x in p['sites'] if x['min'] == x['max'])
        secs = total / TSC_GHZ / 1e9
        result[unit] = dict(seconds=secs, plain=PLAIN.get(unit), share=incall / net if net else 0, calls=calls,
                            saving_best=save[False], saving_al=save[True],
                            fixed_site_share=fixed / max(int(p['head']['in_call_ticks']), 1))
        print('  %-15s %7.2f s (%6s)  share %6.2f%%  saving %6.2f%% | %6.2f%%  calls %9d  fixed-size sites %5.1f%%' % (
            unit, secs, PLAIN.get(unit), 100 * result[unit]['share'], 100 * save[False], 100 * save[True], calls,
            100 * result[unit]['fixed_site_share']))
    passing = [u for u, r in result.items() if r and r['saving_best'] >= 0.05]
    print('\nunits at or above 5% predicted saving (best offset):', passing or 'none')
    print('gate (two units):', 'PASS' if len(passing) >= 2 else 'FAIL')
    print(json.dumps({'passing': passing, 'missing': [u for u, r in result.items() if r is None]}))


if __name__ == '__main__':
    main()
