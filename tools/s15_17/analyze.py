#!/usr/bin/env python3
"""S15-17: medians over repeats of the s15_launch captures.

  python analyze.py CAPTURE.out [...]

One row per (file, case, configuration, libgomp build) with the median of each numeric field over the
repeats.  Cases: the probe's S15 lines; run (S15RUN wall_us); npb_time (NPB "Time in seconds");
first_region_ms and process_ms / region_ms (S13-02 region timer: max entry of the first region, totals);
verified (NPB "Verification = SUCCESSFUL" 1, else 0); likelihood (MilkyWay search_likelihood, with its
min and max over the repeats, which must agree between builds).  With two libgomp builds, the A/B table
gives B/A of the medians of the main field of each case.
"""
import json
from pathlib import Path
import re
import statistics
import sys

PREFIX = re.compile(r'^rep=(\d+) cfg=(\S+) lib=(\S+) (.*)$')
FIELD = re.compile(r'(\w+)=(-?[0-9.]+)\b')


def rows(path):
    data = {}

    def add(case, cfg, lib, fields):
        for key, value in fields.items():
            data.setdefault((case, cfg, lib), {}).setdefault(key, []).append(float(value))

    for line in Path(path).read_text(errors='replace').splitlines():
        if line.startswith('S15RUN '):
            f = dict(re.findall(r'(\w+)=(\S+)', line))
            add('run', f['cfg'], f['lib'], {'wall_ms': float(f['wall_us']) / 1e3, 'status': f['status']})
            continue
        m = PREFIX.match(line)
        if not m:
            continue
        _, cfg, lib, rest = m.groups()
        if rest.startswith('S15 case='):
            case = rest.split()[1].split('=', 1)[1]
            add(case, cfg, lib, dict(FIELD.findall(rest.split(None, 2)[2] if ' ' in rest else '')))
        elif 'Verification' in rest:
            add('verified', cfg, lib, {'ok': 1 if 'UNSUCCESSFUL' not in rest and 'SUCCESSFUL' in rest else 0})
        elif 'search_likelihood' in rest:
            m2 = re.search(r'-?[0-9.]+(?:e-?[0-9]+)?', rest.split('search_likelihood', 1)[1])
            if m2:
                add('likelihood', cfg, lib, {'value': m2.group(0)})
        elif 'Time in seconds' in rest:
            add('npb_time', cfg, lib, {'s': rest.split('=')[-1].strip()})
        elif rest.startswith('S13_REGION ') and json.loads(rest.split(' ', 1)[1])['order'] == 0:
            add('first_region_ms', cfg, lib, {'max': json.loads(rest.split(' ', 1)[1])['max_ns'] / 1e6})
        elif rest.startswith('S13_TOTAL '):
            t = json.loads(rest.split(' ', 1)[1])
            add('process_region_ms', cfg, lib, {'process': t['process_ns'] / 1e6, 'region': t['region_ns'] / 1e6})
    return data


MAIN = ('us', 'total_us', 'wall_ms', 's', 'max', 'grow_us', 'process')


def main():
    for path in sys.argv[1:]:
        print('#', path)
        data = rows(path)
        for (case, cfg, lib), fields in sorted(data.items()):
            text = ' '.join('%s=%.4g' % (k, statistics.median(v)) for k, v in fields.items())
            if case == 'likelihood':
                text += ' min=%.12g max=%.12g' % (min(fields['value']), max(fields['value']))
            n = max(len(v) for v in fields.values())
            print('%-34s %-10s %-3s n=%d %s' % (case, cfg, lib, n, text))
        libs = sorted({lib for _, _, lib in data})
        if len(libs) > 1:
            print('# A/B: %s over %s' % (libs[-1], libs[0]))
            for (case, cfg, lib), fields in sorted(data.items()):
                other = data.get((case, cfg, libs[0]))
                key = next((k for k in MAIN if k in fields), None)
                if lib == libs[-1] and other and key and key in other and statistics.median(other[key]):
                    print('%-34s %-10s %s B/A=%.3f (%.4g -> %.4g)' % (
                        case, cfg, key, statistics.median(fields[key]) / statistics.median(other[key]),
                        statistics.median(other[key]), statistics.median(fields[key])))


if __name__ == '__main__':
    main()
