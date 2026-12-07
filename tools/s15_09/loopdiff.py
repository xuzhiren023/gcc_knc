#!/usr/bin/env python3
"""S15-09 helper: innermost-loop shape of one function at -O2 and at a variant (static, per source line).

  python3 tools/s15_09/loopdiff.py VARIANT UNIT SOURCE-SUBSTRING FUNCTION [FUNCTION...]

Recompiles that unit's translation unit (flags from tools/s15_09_flags.py) and prints, for each
innermost loop (a backward branch to a label inside the function): first source line, instruction
count, loads/stores (memory operands), vector (zmm) instructions, x87 instructions and branches.
These are static counts, used to locate which loops a flag changed before modelling them."""
import os
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import s15_09_flags as F  # noqa: E402


def compile_asm(variant, job, out):
    cmd = [str(F.PREFIX) + job['driver'], *F.VARIANTS[variant], *job['args'], '-g1', '-S', job['source'], '-o', str(out)]
    if job['driver'] == 'gfortran':
        cmd += ['-J', str(out.parent)]
    subprocess.run(cmd, cwd=out.parent, check=True, capture_output=True, env=F.env())
    return out.read_text(errors='replace')


def body(asm, name):
    lines, inside = [], False
    for line in asm.splitlines():
        if re.match(r'^\s*\.type\s+%s,\s*@function' % re.escape(name), line):
            inside = True
            continue
        if inside and re.match(r'^\s*\.size\s+%s,' % re.escape(name), line):
            break
        if inside:
            lines.append(line.strip())
    return lines


def loops(lines):
    where = {}
    for i, l in enumerate(lines):
        m = re.match(r'^(\.L\w+):', l)
        if m:
            where[m.group(1)] = i
    spans = []
    for i, l in enumerate(lines):
        m = re.match(r'^j\w+\s+(\.L\w+)$', l)
        if m and m.group(1) in where and where[m.group(1)] < i:
            spans.append((where[m.group(1)], i))
    inner = [s for s in spans if not any(o != s and s[0] <= o[0] and o[1] <= s[1] for o in spans)]
    out = []
    for a, b in sorted(inner):
        src = None
        for l in lines[a:b + 1]:
            m = re.match(r'^\.loc\s+\d+\s+(\d+)', l)
            if m:
                src = int(m.group(1))
                break
        insns = [l for l in lines[a:b + 1] if l and not l.startswith(('.', '#')) and not l.endswith(':')]
        out.append(dict(line=src, n=len(insns), mem=sum('(' in l for l in insns),
                        vec=sum('zmm' in l for l in insns), x87=sum(l.startswith('f') for l in insns),
                        br=sum(l.startswith('j') for l in insns)))
    return out


def main():
    variant, unit, src, *names = sys.argv[1:]
    jobs = F.units()[unit]
    index = next(i for i, j in enumerate(jobs) if src in j['source'])
    job = jobs[index]
    work = F.OUT / 'loopdiff' / str(os.getpid())
    work.mkdir(parents=True, exist_ok=True)
    for earlier in jobs[:index]:  # Fortran modules the TU uses
        if earlier['driver'] == 'gfortran' and job['driver'] == 'gfortran':
            compile_asm('O2', earlier, work / 'module.s')
    asms = {v: compile_asm(v, job, work / (v + '.s')) for v in ('O2', variant)}
    for name in names:
        for v, asm in asms.items():
            ls = loops(body(asm, name))
            print('%s %-10s %s' % (name, v, ' '.join('L%s:n%d/m%d/v%d/x%d/b%d' % (
                x['line'], x['n'], x['mem'], x['vec'], x['x87'], x['br']) for x in ls)))



def batch(cases):
    """cases: lines 'VARIANT|UNIT|SOURCE-SUBSTRING|FUNCTION'. Prints the innermost loops that differ."""
    import collections
    for case in cases:
        variant, unit, src, name = [c.strip() for c in case.split('|')]
        jobs = F.units()[unit]
        index = next(i for i, j in enumerate(jobs) if src in j['source'])
        job = jobs[index]
        work = F.OUT / 'loopdiff' / str(os.getpid())
        work.mkdir(parents=True, exist_ok=True)
        for earlier in jobs[:index]:
            if earlier['driver'] == 'gfortran' and job['driver'] == 'gfortran':
                compile_asm('O2', earlier, work / 'module.s')
        sig = {}
        for v in ('O2', variant):
            ls = loops(body(compile_asm(v, job, work / (v + '.s')), name))
            sig[v] = collections.Counter('L%s:n%d/m%d/v%d/x%d/b%d' % (
                x['line'], x['n'], x['mem'], x['vec'], x['x87'], x['br']) for x in ls)
        only2 = sorted((sig['O2'] - sig[variant]).elements())
        onlyv = sorted((sig[variant] - sig['O2']).elements())
        print('%s | %s | %s | %s' % (variant, unit, name, 'same innermost loops (%d)' % sum(sig['O2'].values())
                                     if not only2 and not onlyv else 'O2 only: %s ; variant only: %s' % (
                                         ' '.join(only2), ' '.join(onlyv))), flush=True)


if __name__ == '__main__' and len(sys.argv) == 3 and sys.argv[1] == '--batch':
    batch([l for l in Path(sys.argv[2]).read_text().splitlines() if l.strip()])
    sys.exit(0)


if __name__ == '__main__':
    main()
