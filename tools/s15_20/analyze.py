#!/usr/bin/env python3
"""S15-20: read the s15_launch captures of park_probe and of the A/B programs.

  python analyze.py CAPTURE.out [...]

For park_probe check (S20 lines): per configuration and libgomp build, whether every run passed
(got, masks, CPUs, sums, threadprivate), the largest count of kernel thread IDs, and whether the
place of every thread number in every region (sig) is the same in all builds and repeats.  Then the
medians and B/A of everything else, from tools/s15_17/analyze.py (staged beside this file as
analyze_s15_17.py).
"""
import importlib.util
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
BASE = HERE / 'analyze_s15_17.py'
if not BASE.is_file():
    BASE = HERE.parent / 's15_17/analyze.py'       # In the repository.
spec = importlib.util.spec_from_file_location('analyze_s15_17', BASE)
base = importlib.util.module_from_spec(spec)
spec.loader.exec_module(base)

LINE = re.compile(r'^rep=(\d+) cfg=(\S+) lib=(\S+) S20 case=(\w+) (.*)$')


def check(path):
    """{cfg: {lib: {'ok': [..], 'tids': [..], 'sig': {(rep, i): sig}}}} from the S20 lines."""
    table = {}
    for line in Path(path).read_text(errors='replace').splitlines():
        m = LINE.match(line)
        if not m:
            continue
        rep, cfg, lib, case, rest = m.groups()
        f = dict(re.findall(r'(\w+)=(\S+)', rest))
        entry = table.setdefault(cfg, {}).setdefault(lib, {'ok': [], 'tids': [], 'max': [], 'sig': {}})
        if case == 'seq':
            entry['sig'][(int(rep), int(f['i']))] = (f['n'], f['sig'])
        elif case == 'check':
            entry['ok'].append(int(f['ok']))
            entry['tids'].append(int(f['tids']))
            entry['max'].append(int(f['max']))
    return table


def report(table):
    bad = False
    for cfg, libs in sorted(table.items()):
        for lib, e in sorted(libs.items()):
            ok = bool(e['ok']) and all(e['ok'])
            bad |= not ok
            print('check %-10s %-3s runs=%d all_ok=%d largest_team=%d kernel_threads=%d..%d' % (
                cfg, lib, len(e['ok']), ok, max(e['max'], default=0), min(e['tids'], default=0),
                max(e['tids'], default=0)))
        # The place of each thread number: one value per region index over builds and repeats.
        by_region = {}
        for lib, e in libs.items():
            for (rep, i), value in e['sig'].items():
                by_region.setdefault(i, set()).add(value)
        differing = sorted(i for i, values in by_region.items() if len(values) > 1)
        bad |= bool(differing) or not by_region
        print('check %-10s places of every thread number equal in all builds and repeats: %s' % (
            cfg, 'yes (%d regions)' % len(by_region) if by_region and not differing
            else 'NO, regions %s' % differing))
    return bad


def main():
    bad = False
    for path in sys.argv[1:]:
        table = check(path)
        if table:
            print('#', path)
            bad |= report(table)
    base.main()
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())
