"""S15-55 census scan: candidate fixed-shape small-matrix products in C, C++ and Fortran sources.

Two static patterns, printed as file:line. A hit is a candidate to check against a profile, not a hot region.
  nest      two nested loops with constant trip counts 2..8 and a multiply-add in the next lines
  unrolled  files with at least 8 lines of products whose factors have constant subscripts
            (a(1,2)*b(2,1), a[1][2]*b[2][1]) or tensor fields (.xx, .xy, ...), i.e. hand-unrolled blocks
Usage: python tools/s15_55_scan.py <dir-or-file>...
"""
import os
import re
import sys

C_FOR = re.compile(r'\bfor\s*\(([^;]*);\s*\w+\s*(<=|<)\s*(\d+)\s*;')
F_DO = re.compile(r'^\s*(?:\d+\s+)?do\s+\w+\s*=\s*[-\w]+\s*,\s*(\d+)\s*(?:$|,|!)', re.I)
MAC = re.compile(r'[+\-]=?.*\*|\*.*[+\-]')
PROD = re.compile(r'(\w+\(\s*\d\s*,\s*\d\s*\)|\w+\[\d\]\[\d\]|\.(?:xx|xy|xz|yy|yz|zz)\b)\s*\*', re.I)
EXT = ('.c', '.h', '.cc', '.cpp', '.hpp', '.f', '.f90', '.F', '.F90')


def trip(m, fortran):
    if fortran:
        return int(m.group(1))
    return int(m.group(3)) + (1 if m.group(2) == '<=' else 0)


def scan(path):
    fortran = path.lower().endswith(('.f', '.f90'))
    loop = F_DO if fortran else C_FOR
    try:
        lines = open(path, errors='replace').read().splitlines()
    except OSError:
        return
    for i, ln in enumerate(lines):
        m = loop.search(ln)
        if not m or not 2 <= trip(m, fortran) <= 8:
            continue
        for j in range(i + 1, min(i + 4, len(lines))):
            m2 = loop.search(lines[j])
            if m2 and 2 <= trip(m2, fortran) <= 8:
                if MAC.search(' '.join(lines[j + 1:j + 7])):
                    print(f'nest {path}:{i + 1}: {trip(m, fortran)}x{trip(m2, fortran)}: {ln.strip()[:60]}')
                break
    hits = [i for i, ln in enumerate(lines) if PROD.search(ln)]
    if len(hits) >= 8:
        print(f'unrolled {path}:{hits[0] + 1}: {len(hits)} lines: {lines[hits[0]].strip()[:60]}')


for root in sys.argv[1:]:
    if os.path.isfile(root):
        scan(root)
        continue
    for d, _, files in os.walk(root):
        for f in files:
            if f.endswith(EXT):
                scan(os.path.join(d, f))
