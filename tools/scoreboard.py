#!/usr/bin/env python3
"""S15-64 family scoreboard: per-style geometric means, worst losses, equal-weight figure.

Supplementary only; ADR-0016's pass rule (median of units) is unchanged. Reads result
files (JSON list of {program, vs_gcc511, vs_o2}; null or missing = not measured) and
tools/corpus/styles.json (one style per program, per ADR-0016 Amendment 2). Held-out rows are counted but never
shown unless show_held_out is set (M5 head only).
"""
import argparse
import json
import math
from pathlib import Path

STYLES = ('H', 'S', 'N', 'C', 'G', 'B')
ROOT = Path(__file__).resolve().parents[1]
HELD_OUT = {'PB-adi', 'PB-durbin', 'bzip2', 'Q3', 'Q5', 'FFTW'}


def gmean(values):
    return math.exp(sum(math.log(v) for v in values) / len(values)) if values else None


def build(rows, styles, show_held_out=False, held_out=HELD_OUT):
    """Return {style: {count, gmean_gcc, gmean_o2, worst}} plus an equal-weight figure."""
    unknown = sorted({r['program'] for r in rows if r['program'] not in styles})
    if unknown:
        raise ValueError('programs without a style: ' + ', '.join(unknown))
    bad = sorted({s for s in styles.values() if s not in STYLES})
    if bad:
        raise ValueError('unknown style: ' + ', '.join(bad))
    out = {}
    for style in STYLES:
        mine = [r for r in rows if styles[r['program']] == style]
        shown = [r for r in mine if show_held_out or r['program'] not in held_out]
        entry = dict(count=len(mine), held_out_hidden=len(mine) - len(shown))
        for key, name in (('vs_gcc511', 'gmean_gcc'), ('vs_o2', 'gmean_o2')):
            vals = [r[key] for r in shown if r.get(key)]  # held-out values never reach any figure
            entry[name] = gmean(vals)
        measured = sorted((r for r in shown if r.get('vs_gcc511')), key=lambda r: r['vs_gcc511'])
        entry['worst'] = [(r['program'], r['vs_gcc511']) for r in measured[:3]]
        out[style] = entry
    for key, name in (('gmean_gcc', 'equal_weight_gcc'), ('gmean_o2', 'equal_weight_o2')):
        vals = [out[s][key] for s in STYLES if out[s][key]]
        out[name] = gmean(vals)  # over the styles that have visible data
        out['styles_used_' + key[6:]] = sum(1 for s in STYLES if out[s][key])
    return out


def render(board):
    lines = ['style  n  gmean vs GCC 5.1.1  gmean vs -O2  worst three (shown programs)']
    f = lambda v: '-' if v is None else '%.3f' % v
    for s in STYLES:
        e = board[s]
        worst = ', '.join('%s %.3f' % w for w in e['worst']) or '-'
        lines.append('%s  %2d  %s  %s  %s' % (s, e['count'], f(e['gmean_gcc']), f(e['gmean_o2']), worst))
    lines.append('Supplementary equal-weight (not the pass rule): vs GCC 5.1.1 %s over %d styles, '
                 'vs -O2 %s over %d styles (styles with visible data only)'
                 % (f(board['equal_weight_gcc']), board['styles_used_gcc'],
                    f(board['equal_weight_o2']), board['styles_used_o2']))
    return '\n'.join(lines)


def _median(values):
    values = sorted(values)
    n = len(values)
    return values[n // 2] if n % 2 else (values[n // 2 - 1] + values[n // 2]) / 2


def read_raw_results(text):
    """corpus.py raw-results.jsonl text -> [{program, vs_gcc511, vs_o2}].

    Passing serial rows only; median time per (program, compiler, flags). vs_gcc511 is the
    gcc-5.1.1 -O2 median over the gcc-knc -O2 median; vs_o2 is the gcc-knc -O2 median over
    the gcc-knc -O3 (no -mphinix) median. A ratio is None when either side is missing.
    """
    times = {}
    for line in text.splitlines():
        if not line.strip():
            continue
        r = json.loads(line)
        if r.get('check') != 'pass' or r.get('variant', 'serial') != 'serial':
            continue
        times.setdefault((r['program'], r['compiler'], tuple(r['flags'])), []).append(r['time_seconds'])
    med = {k: _median(v) for k, v in times.items()}

    def find(program, compiler, level):
        for (p, c, flags), m in sorted(med.items()):
            if p == program and c == compiler and level in flags and '-mphinix' not in flags                     and not ('-O3' in flags and level == '-O2'):
                return m
        return None
    out = []
    for program in sorted({k[0] for k in med}):
        donor, o2, o3 = find(program, 'gcc-5.1.1', '-O2'), find(program, 'gcc-knc', '-O2'), find(program, 'gcc-knc', '-O3')
        out.append(dict(program=program, vs_gcc511=donor / o2 if donor and o2 else None,
                        vs_o2=o2 / o3 if o2 and o3 else None))
    return out


def read_raw_results_file(path):
    path = Path(path)
    if 'm4-sealed' in path.resolve().parts:
        raise ValueError('refusing to read the sealed results file')
    return read_raw_results(path.read_text())


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('results', nargs='+', help='result JSON files, or raw-results.jsonl from corpus.py')
    ap.add_argument('--styles', default=str(ROOT / 'tools/corpus/styles.json'))
    ap.add_argument('--show-held-out', action='store_true', help='M5 head only')
    a = ap.parse_args(argv)
    styles = json.loads(Path(a.styles).read_text())
    rows = {}
    for path in a.results:
        loaded = read_raw_results_file(path) if path.endswith('.jsonl') else json.loads(Path(path).read_text())
        for r in loaded:
            rows.setdefault(r['program'], {}).update({k: v for k, v in r.items() if v is not None})
    print(render(build(list(rows.values()), styles, a.show_held_out)))


if __name__ == '__main__':
    main()
