#!/usr/bin/env python3
"""S15-09 helper (Model M1): is a function's -O3 code identical to -O2 plus the inlining params, and
which single param reproduces it?

  python3 tools/s15_09/identity.py UNIT SOURCE-SUBSTRING FUNCTION[,FUNCTION...]
"""
import os
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import s15_09_flags as F  # noqa: E402


def functions(job, flags, work, tag):
    out = work / (tag + '.s')
    subprocess.run([str(F.PREFIX) + job['driver'], *flags, *job['args'], '-S', job['source'], '-o', str(out)],
                   cwd=work, check=True, capture_output=True, env=F.env())
    return F.functions(out.read_text(errors='replace'))


def main():
    unit, src, names = sys.argv[1], sys.argv[2], sys.argv[3].split(',')
    job = next(j for j in F.units()[unit] if src in j['source'])
    work = F.OUT / 'identity' / str(os.getpid())
    work.mkdir(parents=True, exist_ok=True)
    o2 = functions(job, F.VARIANTS['O2'], work, 'O2')
    o3 = functions(job, F.VARIANTS['O3'], work, 'O3')
    group = functions(job, F.VARIANTS['inline-params'], work, 'group')
    for n in names:
        print('%s: O3 == O2+group: %s; O3 == O2: %s' % (n, o3.get(n) == group.get(n) is not None, o3.get(n) == o2.get(n)))
    for p in F.PARAMS:
        f = functions(job, ['-O2', p], work, 'single')
        print(p, ' '.join('%s:%s' % (n, 'group' if f.get(n) == group.get(n) else ('O2' if f.get(n) == o2.get(n)
                                                                                  else 'other')) for n in names))


if __name__ == '__main__':
    main()
