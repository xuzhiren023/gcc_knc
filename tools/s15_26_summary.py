#!/usr/bin/env python3
"""S15-26: read the quad captures and print, per job, each arm's time relative to
base in the same round (median, range), with every run's verification.

Usage: python tools/s15_26_summary.py [capture directory]
A ratio below 1 is faster than base.  An arm counts only if every one of its runs
verified: NPB-CG prints 'Verification = SUCCESSFUL' and the same Zeta as base;
HPCG prints a VALID result with no FAILED test.
"""
from pathlib import Path
import re
import statistics
import sys

ROOT = Path(__file__).resolve().parents[1]
PROJECT = ROOT.parent.parent if ROOT.parent.name == '.work' else ROOT
capture = Path(sys.argv[1]) if len(sys.argv) > 1 else PROJECT / '.work/_shared/S15-26/capture'
for path in sorted(capture.glob('*.out')):
    text = path.read_text(errors='replace')
    times, good, zeta = {}, {}, {}
    for arm, rnd, last in re.findall(r'^QUAD_TIME arm=(\S+) round=(\d+) copies=\d+ last=([0-9.]+)', text, re.M):
        times[arm, int(rnd)] = float(last)
    for arm, rnd, copy, body in re.findall(
            r'^QUAD_OUT_BEGIN arm=(\S+) round=(\d+) copy=(\d+)\n(.*?)^QUAD_OUT_END', text, re.M | re.S):
        if path.name.startswith('NPB-CG'):
            ok = bool(re.search(r'Verification\s*=\s*SUCCESSFUL', body)) and 'UNSUCCESSFUL' not in body
            value = re.search(r'Zeta\s+is\s+(\S+)', body)
            zeta.setdefault(arm, set()).add(value[1] if value else None)
        else:
            ok = 'HPCG result is VALID' in body and 'Result=FAILED' not in body and 'INVALID' not in body
        good[arm, int(rnd)] = good.get((arm, int(rnd)), True) and ok
    complete = 'QUAD_DONE ok' in text
    print('%s: %s' % (path.name, 'complete' if complete else 'INCOMPLETE OR FAILED'))
    for arm in sorted({a for a, _ in times}, key=lambda a: (a != 'base', a)):
        rounds = sorted(r for a, r in times if a == arm and ('base', r) in times)
        ratios = [times[arm, r] / times['base', r] for r in rounds]
        verified = all(good.get((arm, r), False) for r in rounds)
        same = not zeta or zeta.get(arm) == zeta.get('base')
        if not ratios:
            continue
        print('  %-9s median %.4f  min %.4f  max %.4f  seconds %s  %s' % (
            arm, statistics.median(ratios), min(ratios), max(ratios),
            ' '.join('%.2f' % times[arm, r] for r in rounds),
            'verified' if verified and same else 'NOT VERIFIED'))
