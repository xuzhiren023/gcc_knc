#!/usr/bin/env python3
"""S15-04 phase 1: x87 loop census over compiler assembly (-S output).

For every innermost loop (a backward jump range) of every function it counts x87 instructions,
fxch, stack drops (fstp %st(0)), and stack-slot traffic: loads of a slot never stored in the loop
(invariant reloads), slots both stored and loaded in the loop (round trips: accumulators, spill
pairs), indexed stack addressing (small local arrays), and fsqrt/fdiv.
Usage: s15_04_census.py FILE.s [...]  (prints one row per innermost loop that has x87 code)
"""
import re
import sys
from collections import defaultdict

LABEL = re.compile(r'^(\.?[A-Za-z_$][\w$.]*):')
INSN = re.compile(r'^\s+([a-z][\w.]*)\s*(.*)$')
SLOT = re.compile(r'(-?\d*)\((%rsp|%rbp|%esp|%ebp)(?:,(%\w+),(\d))?\)')
STORE = re.compile(r'^fst|^fist|^fbstp')
JUMP = re.compile(r'^j[a-z]+$|^jmp$')
NOT_X87 = {'fnstsw', 'fnstcw', 'fldcw', 'fnstenv', 'fldenv', 'fwait'}


def parse(path):
    funcs, cur = {}, None
    for line in open(path, errors='replace'):
        line = line.split('#')[0].rstrip()
        if line.startswith('\t.type') and '@function' in line:
            cur = line.split()[1].rstrip(',')
            funcs[cur] = []
            continue
        if cur is None:
            continue
        if line.startswith('\t.size'):
            cur = None
            continue
        m = LABEL.match(line)
        if m:
            funcs[cur].append(('L', m.group(1), ''))
            continue
        m = INSN.match(line)
        if m and not m.group(1).startswith('.'):
            funcs[cur].append(('I', m.group(1), m.group(2)))
    return funcs


def loops(items):
    pos = {n: i for i, (k, n, _) in enumerate(items) if k == 'L'}
    found = set()
    for i, (k, op, arg) in enumerate(items):
        if k == 'I' and JUMP.match(op):
            t = arg.strip()
            if t in pos and pos[t] < i:
                found.add((pos[t], i))
    return sorted(found)


def analyze(items):
    rows = []
    ls = loops(items)
    for (a, b) in ls:
        if any(a <= c and d <= b and (c, d) != (a, b) for (c, d) in ls):
            continue  # not innermost
        depth = sum(1 for (c, d) in ls if c <= a and b <= d)
        r = defaultdict(int)
        loads, stores = defaultdict(int), defaultdict(int)
        for k, op, arg in items[a:b + 1]:
            if k != 'I':
                continue
            r['insn'] += 1
            if not op.startswith('f') or op in NOT_X87:
                continue
            r['x87'] += 1
            if op == 'fxch':
                r['fxch'] += 1
            if op.startswith('fstp') and arg.strip() == '%st(0)':
                r['drop'] += 1
            if op == 'fsqrt':
                r['fsqrt'] += 1
            if op.startswith('fdiv'):
                r['fdiv'] += 1
            m = SLOT.search(arg)
            if m:
                key = (m.group(1) or '0') + ('+idx' if m.group(3) else '')
                if m.group(3):
                    r['idx_slot'] += 1
                (stores if STORE.match(op) else loads)[key] += 1
        body = [(op, arg) for k, op, arg in items[a:b + 1] if k == 'I']
        for i, (op, arg) in enumerate(body):
            if op.startswith('fstp') and SLOT.search(arg) and not arg.strip().startswith('%st'):
                for op2, arg2 in body[i + 1:i + 4]:
                    if op2.startswith(('fld', 'fild')) and arg2.strip() == arg.strip():
                        r['round_pairs'] += 1
                        break
        rt = [k for k in loads if k in stores]
        r['rt_slots'] = len(rt)
        r['rt_loads'] = sum(loads[k] for k in rt)
        r['rt_stores'] = sum(stores[k] for k in rt)
        inv = [k for k in loads if k not in stores]
        r['inv_slots'] = len(inv)
        r['inv_loads'] = sum(loads[k] for k in inv)
        r['store_only'] = sum(1 for k in stores if k not in loads)
        r['depth'] = depth
        r['label'] = items[a][1]
        if r['x87']:
            rows.append(dict(r))
    return rows


def main(files):
    cols = ['depth', 'insn', 'x87', 'fxch', 'drop', 'inv_slots', 'inv_loads', 'rt_slots', 'rt_loads', 'rt_stores',
            'store_only', 'idx_slot', 'round_pairs', 'fsqrt', 'fdiv']
    print('file\tfunc\tloop\t' + '\t'.join(cols))
    for f in files:
        for name, items in parse(f).items():
            for row in analyze(items):
                print('%s\t%s\t%s\t%s' % (f.split('/')[-1], name, row['label'],
                                          '\t'.join(str(row.get(c, 0)) for c in cols)))


if __name__ == '__main__':
    main(sys.argv[1:])
