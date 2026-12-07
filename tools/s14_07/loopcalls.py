#!/usr/bin/env python3
"""S14-07: static count of calls inside each loop of a k1om object or binary.

Reads `objdump -dr` text on stdin. A loop is a backward branch inside one function;
its body is [branch target, branch]. Prints, per function, the calls to the named
functions inside each loop and outside every loop.
"""
import re
import sys
from collections import Counter

WATCH = (sys.argv[1].split(',') if len(sys.argv) > 1 else ['exp', 'log', 'pow', 'q_steps']) + ['indirect']
FUNC = re.compile(r'^([0-9a-f]+) <(.+)>:$')
INSN = re.compile(r'^\s*([0-9a-f]+):\s+(?:[0-9a-f]{2} )+\s*(\S+)\s*(.*)$')
RELOC = re.compile(r'^\s*([0-9a-f]+): R_\S+\s+(\S+?)(?:[-+]0x[0-9a-f]+)?$')


def parse(lines):
    funcs, cur = {}, None
    for line in lines:
        m = FUNC.match(line)
        if m:
            cur = m[2]
            funcs[cur] = []
            continue
        if cur is None:
            continue
        r = RELOC.match(line)
        if r and funcs[cur] and funcs[cur][-1][1].startswith('call'):
            addr, op, _ = funcs[cur][-1]
            funcs[cur][-1] = (addr, op, r[2])
            continue
        m = INSN.match(line)
        if m:
            target = re.search(r'<([^>+@]+)', m[3])
            funcs[cur].append((int(m[1], 16), m[2], m[3] if m[2].startswith('j') else
                               target[1] if target else m[3]))
    return funcs


def main():
    funcs = parse(sys.stdin.read().splitlines())
    for name, insns in funcs.items():
        insns = [(a, op, 'indirect' if op.startswith('call') and t.startswith('*') else t)
                 for a, op, t in insns]
        calls = [(a, t) for a, op, t in insns if op.startswith('call') and t.split('@')[0] in WATCH]
        if not calls:
            continue
        loops = []
        addrs = {a for a, _, _ in insns}
        for a, op, t in insns:
            if op.startswith('j'):
                m = re.match(r'([0-9a-f]+)', t)
                if m and int(m[1], 16) in addrs and int(m[1], 16) <= a:
                    loops.append((int(m[1], 16), a))
        inside = set()
        print(name)
        for lo, hi in sorted(loops):
            c = Counter(t.split('@')[0] for a, t in calls if lo <= a <= hi)
            inside |= {a for a, t in calls if lo <= a <= hi}
            print('  loop %x-%x: %s' % (lo, hi, dict(sorted(c.items())) or '{}'))
        c = Counter(t.split('@')[0] for a, t in calls if a not in inside)
        print('  outside loops: %s' % (dict(sorted(c.items())) or '{}'))


if __name__ == '__main__':
    main()
