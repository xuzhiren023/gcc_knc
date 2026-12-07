#!/usr/bin/env python3
"""S16-184 phase 2: join the S16-148 loop ledger to S16-149 loop seconds.

Usage: small_loops_ledger.py --shared ../_shared [--min-s 0.05] > summary.txt
Writes .scratch/s184-lines.tsv (one row per program/file/line) and prints tables.
Held-out units are not in the ledger (46 development programs); nothing to filter.
"""
import argparse, csv, json, collections, os
csv.field_size_limit(10**9)
ap = argparse.ArgumentParser()
ap.add_argument('--shared', default='../_shared')
ap.add_argument('--min-s', type=float, default=0.05)
ap.add_argument('--out', default='.scratch/s184-lines.tsv')
a = ap.parse_args()
S = a.shared
led = list(csv.DictReader(open(f'{S}/S16-148/wave0/ledger.tsv'), delimiter='\t'))
sec = collections.defaultdict(lambda: [0.0, 0.0, 0])
for r in csv.DictReader(open(f'{S}/S16-149/loop-seconds.tsv'), delimiter='\t'):
    k = (r['program'], r['file'], r['line'])
    if r['exclusive_cpu_s'] != '':
        sec[k][0] += float(r['exclusive_cpu_s'])
        sec[k][1] = max(sec[k][1], float(r['inclusive_cpu_s'] or 0))
        sec[k][2] = 1
tgt = {}
for r in csv.DictReader(open(f'{S}/S16-149/programs.tsv'), delimiter='\t'):
    if r['phase'] == 'screen' and r['target_cpu_s']:
        tgt[r['program']] = float(r['target_cpu_s'])
lines = {}
for r in led:
    k = (r['program'], r['file'], r['line'])
    d = lines.setdefault(k, dict(st=r['stratum'], dom=r['domain'], L=set(), S=set(), ctx=False))
    arms = json.loads(r['arms'])
    for arm in 'LS':
        d[arm].update(arms.get(arm, {}).get('diagnostics', []))
    if '_loopfn' in r['inline_context']:
        d['ctx'] = True
def flags(d):
    L = ' | '.join(d['L']); A = L + ' | ' + ' | '.join(d['S'])
    f = {}
    f['par'] = 'parallelizing' in L
    f['excess'] = 'excess precision' in L
    f['sib'] = 'two or more consecutive inner loops' in A
    f['mn'] = 'multiple nested loops' in A
    f['vec'] = 'loop vectorized' in A
    f['ctl'] = 'unsupported control flow' in A
    f['never'] = 'never loops' in A
    return f
rows = []
for k, d in lines.items():
    f = flags(d); ex, inc, ok = sec.get(k, [0, 0, 0])
    rows.append(dict(prog=k[0], file=k[1], line=k[2], st=d['st'], ex=ex, inc=inc, ok=ok, **f))
with open(a.out, 'w') as o:
    o.write('program\tfile\tline\tstratum\texcl_s\tincl_s\tpar\texcess\tsib\tmn\tvec\tctl\n')
    for r in sorted(rows, key=lambda r: -r['inc']):
        if r['ok']:
            o.write('\t'.join(str(x) for x in [r['prog'], r['file'], r['line'], r['st'], round(r['ex'], 4), round(r['inc'], 4), int(r['par']), int(r['excess']), int(r['sib']), int(r['mn']), int(r['vec']), int(r['ctl'])]) + '\n')
STR = 'NSHCGB'
def tab(title, pred, secfield):
    print(f'\n{title} (min {a.min_s} s {secfield})')
    print('stratum  programs  lines  seconds   share_of_stratum_target')
    tot = collections.Counter(); 
    for st in STR:
        sel = [r for r in rows if r['st'] == st and r['ok'] and r[secfield] >= a.min_s and pred(r)]
        ps = sorted({r['prog'] for r in sel}); s = sum(r[secfield] for r in sel)
        t = sum(tgt.get(p, 0) for p in {r['prog'] for r in rows if r['st'] == st})
        print(f'{st}        {len(ps):3d}     {len(sel):4d}   {s:7.2f}   {s / t * 100 if t else 0:5.1f}%   {",".join(ps)}')
for st in STR:
    ps = {r['prog'] for r in rows if r['st'] == st}
    print(st, 'programs', len(ps), 'target_s', round(sum(tgt.get(p, 0) for p in ps), 1), 'attributed excl_s', round(sum(r['ex'] for r in rows if r['st'] == st), 1))
tab('ALL hot loop lines', lambda r: True, 'ex')
tab('(a) hot nests with sibling inner loops, serial (no parallelizing diag)', lambda r: (r['sib'] or r['mn']) and not r['par'], 'inc')
tab('(a) same, parallelized already', lambda r: (r['sib'] or r['mn']) and r['par'], 'inc')
tab('(b) serial nests with >=2 consecutive inner loops (sibling run parents)', lambda r: r['sib'] and not r['par'], 'inc')
tab('(d) hot serial loops, not parallelized, not vectorized, excl seconds', lambda r: not r['par'] and not r['vec'] and not (r['sib'] or r['mn']), 'ex')
tab('(d) subset: control flow refusal', lambda r: not r['par'] and not r['vec'] and r['ctl'] and not (r['sib'] or r['mn']), 'ex')
tab('hot serial excess-precision refusals (x87 carried)', lambda r: r['excess'], 'ex')

# (b) proxy: runs of >=2 hot serial loop lines in one file within 40 lines (nesting/disjointness unknown, upper bound)
print('\n(b) proxy runs: adjacent hot serial lines (excl>=min, <=40 lines apart); bound saving = sum - max per run')
byf = collections.defaultdict(list)
for r in rows:
    if r['ok'] and r['ex'] >= a.min_s and not r['par']:
        byf[(r['prog'], r['file'])].append((int(r['line']), r['ex'], r['st']))
runs = []
for (p, f), v in byf.items():
    v.sort(); cur = [v[0]]
    for x in v[1:]:
        if x[0] - cur[-1][0] <= 40: cur.append(x)
        else:
            if len(cur) > 1: runs.append((p, f, cur))
            cur = [x]
    if len(cur) > 1: runs.append((p, f, cur))
print('stratum programs runs  summed_s  bound_saving_s  share_of_target')
for st in STR:
    rs = [x for x in runs if x[2][0][2] == st]
    s = sum(sum(e[1] for e in x[2]) for x in rs); sv = sum(sum(e[1] for e in x[2]) - max(e[1] for e in x[2]) for x in rs)
    t = sum(tgt.get(p, 0) for p in {r['prog'] for r in rows if r['st'] == st})
    print(f'{st} {len({x[0] for x in rs}):3d} {len(rs):4d} {s:8.2f} {sv:8.2f} {sv / t * 100 if t else 0:5.1f}%')
print('\nTop 12 serial nests with sibling inner loops (program file:line incl_s)')
for r in sorted([r for r in rows if r['ok'] and (r['sib'] or r['mn']) and not r['par']], key=lambda r: -r['inc'])[:12]:
    print(r['st'], r['prog'], f"{r['file']}:{r['line']}", round(r['inc'], 2), 'ex', round(r['ex'], 2), 'x87' if r['excess'] else '')
print('\nTop 12 hot serial innermost loops, no vectorization (excl_s)')
for r in sorted([r for r in rows if r['ok'] and not r['par'] and not r['vec'] and not (r['sib'] or r['mn'])], key=lambda r: -r['ex'])[:12]:
    print(r['st'], r['prog'], f"{r['file']}:{r['line']}", round(r['ex'], 2), 'ctl' if r['ctl'] else '', 'x87' if r['excess'] else '')

# (a) nest-seconds proxy: exclusive seconds of loop lines inside [parent, next parent or +150 lines) of the same file.
print('\n(a) nest seconds proxy (parent line to next sibling-nest parent or +150 lines, same file), serial parents')
allby = collections.defaultdict(list)
for r in rows:
    allby[(r['prog'], r['file'])].append(r)
agg = collections.defaultdict(lambda: [0, set(), 0.0]); tops = []
for key, v in allby.items():
    par_lines = sorted(int(r['line']) for r in v if (r['sib'] or r['mn']) and not r['par'])
    for i, pl in enumerate(par_lines):
        hi = min(par_lines[i + 1] if i + 1 < len(par_lines) else 10**9, pl + 150)
        s = sum(r['ex'] for r in v if r['ok'] and pl <= int(r['line']) < hi)
        if s >= a.min_s:
            st = v[0]['st']; agg[st][0] += 1; agg[st][1].add(key[0]); agg[st][2] += s
            tops.append((s, st, key[0], key[1].split('/')[-1], pl))
for st in STR:
    n, ps, s = agg[st]
    t = sum(tgt.get(p, 0) for p in {r['prog'] for r in rows if r['st'] == st})
    print(f'{st} programs {len(ps):2d} nests {n:3d} seconds {s:7.2f} share {s / t * 100 if t else 0:5.1f}% {",".join(sorted(ps))}')
for x in sorted(tops, reverse=True)[:10]: print(round(x[0], 2), *x[1:])
