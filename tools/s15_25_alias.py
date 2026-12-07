#!/usr/bin/env python3
"""S15-25: does alias precision change the hot loops of the development units? (host only, installed compiler)

Three arms, compiled per translation unit to assembly with the S15-09 unit flags:
  default    -O2
  relaxed    -O2 -fno-strict-aliasing -fno-tree-pta
  tightened  -O2 -fipa-pta
and, for whole programs with LTO (S14-07 recipe, serial corpus build):
  lto        -O2 -flto=4               (reference for the next one)
  lto-pta    -O2 -flto=4 -fipa-pta     (tightened under LTO)
Per hot function (profile shares in HOT) it records whether the code differs from the reference arm,
which innermost loops differ, and the loops `-fopt-info-optimized` reports as vectorized or versioned
for aliasing. Held-out units (bzip2, Q3, Q5, PolyBench adi, durbin) are never compiled.

  python3 tools/s15_25_alias.py tu  [--jobs 8] [--units A,B]     (Cygwin python3)
  python3 tools/s15_25_alias.py lto [--units A,B]                (Cygwin python3; 2 builds of -flto=4 at once)
  python3 tools/s15_25_alias.py table [--md]                     (prints the census rows / the note's table)
"""
import argparse
import collections
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import s15_09_flags as F  # noqa: E402

OUT = F.SHARED / 'S15-25'
ARMS = {'default': ['-O2'], 'relaxed': ['-O2', '-fno-strict-aliasing', '-fno-tree-pta'],
        'tightened': ['-O2', '-fipa-pta']}
LTO_ARMS = {'lto': ['-O2', '-march=knc', '-flto=4'], 'lto-pta': ['-O2', '-march=knc', '-flto=4', '-fipa-pta']}
UNITS = ('PB-gemm', 'PB-atax', 'PB-cholesky', 'PB-ludcmp', 'PB-jacobi-2d', 'PB-heat-3d',
         'NPB-CG', 'NPB-MG', 'HPCG', 'zlib', 'SQLite', 'MilkyWay-Nbody')
# Hot functions and their profile share of the serial launch (percent; None = in the profiled hot set,
# share not measured). Sources: S11-15 SIGPROF shares (docs/research/m4-baseline.md) [R]; NPB-MG from
# the OpenMP profile there (serial split unknown) [E]; HPCG from the S11-28 serial timers
# (docs/research/s12-31-hpcg.md: MG 209 s, SpMV 33 s of 244 s) [R]; MilkyWay: setup is the whole
# serial corpus case (S15-09 M1), the two mixed-dwarf TUs, split unknown [E].
HOT = {
    'PB-gemm': {'main': 85.8}, 'PB-atax': {'main': 98.9}, 'PB-cholesky': {'main': 99.5},
    'PB-ludcmp': {'main': 99.9}, 'PB-jacobi-2d': {'main': 82.4}, 'PB-heat-3d': {'main': 73.5},
    'NPB-CG': {'conj_grad_': 89.0, 'sparse_': 10.6},
    'NPB-MG': {'resid_': 23.1, 'rprj3_': 11.5, 'psinv_': 9.0, 'interp_': None},
    'HPCG': {'ComputeSYMGS_ref': 85.6, 'ComputeSPMV_ref': 13.5},
    'zlib': {'deflate_slow': 33.9, 'slide_hash': 17.4, 'inflate_fast': 11.6, 'longest_match': None,
             'fill_window': None, 'compress_block': None},
    'SQLite': {'sqlite3VdbeExec': 29.5, 'vdbeSorterCompareInt': 6.4, 'sqlite3BtreeIndexMoveto': None,
               'sqlite3VdbeRecordCompareWithSkip': None, 'vdbeRecordCompareInt': None,
               'sqlite3BtreeTableMoveto': None},
    'MilkyWay-Nbody': {'nbody_mixeddwarf.c:*': None, 'nbody_dwarf_potential.c:*': None},
}
VEC = re.compile(r'loop vectorized')
ALIAS = re.compile(r'possible alias|versioned for vectorization because of possible aliasing')


def hot_match(unit, func, source):
    for name in HOT[unit]:
        if name.endswith(':*'):
            if Path(source).name == name[:-2]:
                return name
        elif func == name or (func.startswith(name) and func[len(name):len(name) + 1] in ('', '.')) or \
                re.match(r'_Z(?:N\w*?)?%d%s' % (len(name), re.escape(name)), func):
            return name
    return None


def raw_functions(asm):
    """Function name -> raw body lines (with .loc), from GCC assembly. GCC emits a cold partition
    (`.type X.cold`) after X's hot body but before `.size X`; X keeps its hot body and X.cold gets
    the cold code. (S15-09's parser recorded only X.cold for such functions.)"""
    out, stack = {}, []
    for line in asm.splitlines():
        m = F.FUNC.match(line)
        if m:
            stack.append((m.group(1), []))
            continue
        if not stack:
            continue
        s = line.strip()
        if s.startswith('.size'):
            name = s.split()[1].rstrip(',')
            hit = [i for i, (n, _) in enumerate(stack) if n == name]
            if hit:
                n, body = stack.pop(hit[-1])
                out[n] = body
                continue
        stack[-1][1].append(s)
    return out


def norm(lines):
    return [re.sub(r'\.L\w+', '.L', s) for s in lines
            if s and not s.startswith(('.loc', '.cfi', '.file', '#', '.LV', '.LBB', '.LBE', '.LFB', '.LFE',
                                       '.LVL', '.Ltext', '.Letext'))]


def inner_loops(lines):
    """Innermost loops (backward branch to a label in the function): (first source line, instructions)."""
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
    for a, b in sorted(set(inner)):
        src = None
        for l in lines[a:b + 1]:
            m = re.match(r'^\.loc\s+\d+\s+(\d+)', l)
            if m:
                src = int(m.group(1))
                break
        insns = [re.sub(r'\.L\w+', '.L', l) for l in lines[a:b + 1]
                 if l and not l.startswith(('.', '#')) and not l.endswith(':')]
        out.append((src, insns))
    return out


def own_lines(lines):
    """Source lines of the TU's main file (.loc file 1) that the function's code carries, inlined code
    included. A loop report belongs to the function when its line is one of these."""
    return {int(m.group(2)) for l in lines for m in [re.match(r'^\.loc\s+(\d+)\s+(\d+)', l)] if m and m.group(1) == '1'}


def compile_tu(arm, unit, jobs):
    work = OUT / 'work' / ('%s-%d' % (arm, os.getpid())) / F.slug(unit)
    shutil.rmtree(work, ignore_errors=True)
    work.mkdir(parents=True, exist_ok=True)
    rec = dict(arm=arm, unit=unit, funcs={}, opt={}, errors=[])
    for i, job in enumerate(jobs):
        stem = '%03d_%s' % (i, F.slug(Path(job['source']).name))
        asm, opt = work / (stem + '.s'), work / (stem + '.opt')
        cmd = [str(F.PREFIX) + job['driver'], *job['args'], *ARMS[arm], '-g1', '-S', job['source'],
               '-o', str(asm), '-fopt-info-optimized=' + str(opt)]
        if job['driver'] == 'gfortran':
            cmd += ['-J', str(work)]
        r = subprocess.run(cmd, cwd=work, capture_output=True, text=True, env=F.env())
        if r.returncode:
            rec['errors'].append(stem + ': ' + r.stderr[-400:])
            continue
        lines = F.opt_lines(opt)
        for name, body in raw_functions(asm.read_text(errors='replace')).items():
            h = hot_match(unit, name, job['source'])
            if not h:
                continue
            span = own_lines(body)
            base = Path(job['source']).name
            mine = [l for l in lines if l.startswith(base + ':') and int(l.split(':')[1]) in span]
            rec['funcs'][stem + ':' + name] = dict(hot=h, body=body, opt=mine)
    shutil.rmtree(work, ignore_errors=True)
    path = OUT / 'tu' / arm / (F.slug(unit) + '.json')
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(rec))
    return '%s %s: %d hot functions, %d errors' % (arm, unit, len(rec['funcs']), len(rec['errors']))


def tu(args):
    all_units = F.units()
    chosen = args.units.split(',') if args.units else list(UNITS)
    pairs = [(a, u) for u in sorted(chosen, key=lambda n: -len(all_units[n])) for a in ARMS]
    with ThreadPoolExecutor(args.jobs) as pool:
        for line in pool.map(lambda p: compile_tu(p[0], p[1], all_units[p[1]]), pairs):
            print(line, flush=True)


# ---- LTO arms: whole serial program through the corpus build, then objdump per hot function ----

def lto_build(arm, unit, asm=False):
    import corpus  # noqa: E402
    knc = F.SHARED / 'gcc-knc-16.2.0-4'
    corpus.compiler_prefix = lambda c, _o=corpus.compiler_prefix: knc if c == corpus.KNC else _o(c)
    out = OUT / 'lto' / F.slug(unit) / arm
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True)
    source = F.SHARED / 'S14-07' / 'sources'
    setparams = F.SHARED / 'S14-07' / 'ab' / 'setparams'
    with (out / 'build.log').open('w') as log:
        try:
            files = corpus.build_program(unit, corpus.KNC, LTO_ARMS[arm] + (['-save-temps'] if asm else []), source, out,
                                         log, setparams, 'serial')
        except (OSError, RuntimeError, subprocess.SubprocessError) as exc:
            return '%s %s: build error %s' % (arm, unit, str(exc)[-200:])
    binary = files[0] if unit != 'MilkyWay-Nbody' else next(f for f in files if 'milkyway' in Path(f).name)
    dis = subprocess.run([str(F.CROSS) + 'objdump', '-d', '--no-show-raw-insn', str(binary)],
                         capture_output=True, text=True, env=F.env()).stdout
    funcs = {}
    cur = None
    for line in dis.splitlines():
        m = re.match(r'^[0-9a-f]+ <(.+)>:$', line)
        if m:
            cur = re.sub(r'\.lto_priv\.\d+', '', m.group(1))
            funcs[cur] = []
            continue
        m = re.match(r'^\s*([0-9a-f]+):\s+(.*)$', line)
        if m and cur:
            funcs[cur].append(m.group(1) + ' ' + ' '.join(m.group(2).split()))
    keep = {n: b for n, b in funcs.items() if hot_match(unit, n, '') or unit == 'MilkyWay-Nbody'}
    (out / 'funcs.json').write_text(json.dumps(keep))
    for f in out.iterdir():  # keep only the build log, the function bodies and (--asm) the LTRANS assembly
        if f.name not in ('build.log', 'funcs.json') and not (asm and re.search(r'ltrans\d*\.ltrans\.s$', f.name)):
            shutil.rmtree(f) if f.is_dir() else f.unlink()
    return '%s %s: %d functions kept' % (arm, unit, len(keep))


def lto(args):
    chosen = args.units.split(',') if args.units else list(UNITS)
    pairs = [(a, u) for u in chosen for a in LTO_ARMS]
    with ThreadPoolExecutor(args.parallel) as pool:  # each build runs up to 4 LTRANS jobs
        for line in pool.map(lambda p: lto_build(*p, asm=args.asm), pairs):
            print(line, flush=True)


def dnorm(lines):
    """objdump lines 'ADDR insn' -> instructions with addresses and immediates normalized."""
    out = []
    for l in lines:
        text = re.sub(r'\b0x[0-9a-f]+\b|\b[0-9a-f]{6,}\b', 'N', l.split(' ', 1)[1] if ' ' in l else l)
        out.append(' '.join(re.sub(r'<[^>]*>', '<>', text).split()))
    return out


def dloops(lines):
    """Innermost loops of an objdump function: (index of loop head, normalized canonical instructions)."""
    if not all(re.match(r'^[0-9a-f]+ ', l) for l in lines):
        raise ValueError('funcs.json without addresses: rerun `lto`')
    addr = [int(l.split(' ', 1)[0], 16) for l in lines]
    pos = {a: i for i, a in enumerate(addr)}
    spans = []
    for i, l in enumerate(lines):
        m = re.match(r'^[0-9a-f]+ j\w+\s+([0-9a-f]+)\b', l)
        if m and int(m.group(1), 16) in pos and pos[int(m.group(1), 16)] <= i:
            spans.append((pos[int(m.group(1), 16)], i))
    inner = sorted(set(s for s in spans if not any(o != s and s[0] <= o[0] and o[1] <= s[1] for o in spans)))
    # A backward branch around a call or return is control flow through cold paths, not a loop body.
    inner = [(a, b) for a, b in inner if not any(re.match(r'^[0-9a-f]+ (callq?|retq?)\b', l) for l in lines[a:b + 1])]
    return [(a, tuple(canon(dnorm(lines[a:b + 1])))) for a, b in inner]


def dloops_changed(a, b):
    """Innermost loops (canonical instruction sequences) only in a, only in b, and a's loop count."""
    la, lb = dloops(a), dloops(b)
    ca, cb = collections.Counter(x[1] for x in la), collections.Counter(x[1] for x in lb)
    return sum((ca - cb).values()), sum((cb - ca).values()), len(la)


# ---- census table ----

REG = re.compile(r'%[a-z][a-z0-9]*|%st\(\d\)')


def canon(insns):
    """Registers renamed by first appearance, so a loop that differs only in register allocation
    compares equal; instruction order, opcodes, addressing and stack offsets still count."""
    names = {}
    out = []
    for i in insns:
        i = REG.sub(lambda m: names.setdefault(m.group(0), 'R%d' % len(names)), i)
        # Displacements and immediates do not change issue order or count: compare operand shapes only.
        i = re.sub(r'(?<![\w$])-?(?:0x[0-9a-f]+|\d+|N)?\(', 'D(', i)
        out.append(re.sub(r'\$-?(?:0x[0-9a-f]+|\d+|N)\b', '$I', i))
    return out


def loops_changed(a, b):
    """Source lines whose innermost loops differ beyond register names (loops keyed by first source line;
    a line whose loop multiset differs in count or content is reported)."""
    def by_line(body):
        out = collections.defaultdict(collections.Counter)
        for src, insns in inner_loops(body):
            out[src][tuple(canon(insns))] += 1
        return out
    la, lb = by_line(a), by_line(b)
    return ['L%s' % k for k in sorted(set(la) | set(lb), key=lambda x: (x is None, x or 0)) if la.get(k) != lb.get(k)]


def census():
    rows = []
    for unit in UNITS:
        data = {}
        for arm in ARMS:
            p = OUT / 'tu' / arm / (F.slug(unit) + '.json')
            data[arm] = json.loads(p.read_text())['funcs'] if p.exists() else {}
        lto_data = {}
        for arm in LTO_ARMS:
            p = OUT / 'lto' / F.slug(unit) / arm / 'funcs.json'
            lto_data[arm] = json.loads(p.read_text()) if p.exists() else None
        for hot in HOT[unit]:
            names = sorted(k for k, v in data['default'].items() if v['hot'] == hot)
            row = dict(unit=unit, hot=hot, share=HOT[unit][hot], functions=len(names))
            for arm in ARMS:
                vec = alias = 0
                changed, loops = [], []
                for k in names:
                    f = data[arm].get(k)
                    if f is None:
                        changed.append(k.split(':', 1)[1] + ' missing')
                        continue
                    vec += sum(bool(VEC.search(l)) for l in f['opt'])
                    alias += sum(bool(ALIAS.search(l)) for l in f['opt'])
                    if arm != 'default' and norm(f['body']) != norm(data['default'][k]['body']):
                        changed.append(k.split(':', 1)[1])
                        loops += loops_changed(data['default'][k]['body'], f['body'])
                inner = sum(len(inner_loops(data[arm][k]['body'])) for k in names if k in data[arm])
                row[arm] = dict(vectorized=vec, alias_checks=alias, inner_loops=inner, changed=changed,
                                loops_changed=loops)
            if lto_data['lto'] is not None and lto_data['lto-pta'] is not None:
                tu_names = {k.split(':', 1)[1] for k in names}
                ln = sorted(n for n in lto_data['lto'] if hot_match(unit, n, '') == hot or
                            (hot.endswith(':*') and re.sub(r'\.(isra|constprop|part)\.\d+', '', n) in tu_names))
                diff, loops = [], []
                for n in ln:
                    a, b = lto_data['lto'][n], lto_data['lto-pta'].get(n)
                    if b is None or canon(dnorm(a)) != canon(dnorm(b)):
                        diff.append(n)
                        if b is not None:
                            gone, new, total = dloops_changed(a, b)
                            if gone or new:
                                loops.append('%s: %d of %d loops differ' % (n, gone, total))
                row['lto_pta'] = dict(functions=len(ln), changed=diff, loops_changed=loops)
            rows.append(row)
    return rows


def table(args):
    rows = census()
    (OUT / 'census.json').write_text(json.dumps(rows, indent=1))
    for r in rows:
        cells = []
        for arm in ARMS:
            a = r[arm]
            cells.append('%s v%d c%d n%d %s' % (arm[0], a['vectorized'], a['alias_checks'], a['inner_loops'],
                                              ('CHANGED ' + ','.join(a['changed'][:4]) + ' loops ' +
                                               ','.join(a['loops_changed'][:8])) if a['changed'] else 'same'))
        lt = r.get('lto_pta')
        cells.append('lto-pta ' + ('n/a' if lt is None else '%d fn %s' % (
            lt['functions'], ('CHANGED ' + ','.join(lt['changed'][:4]) + ' loops ' +
                              '; '.join(lt['loops_changed'][:6])) if lt['changed'] else 'same')))
        if not args.md:
            print('%-14s %-28s %5s fn%-3d | %s' % (r['unit'], r['hot'], r['share'], r['functions'], ' | '.join(cells)))
    if args.md:
        print(markdown(rows))


def markdown(rows):
    """The census table of the research note: one row per hot function, three arms plus LTO."""
    def cell(a, arm):
        text = 'v%d c%d' % (a['vectorized'], a['alias_checks'])
        if arm == 'default':
            return text + ', %d inner loops' % a['inner_loops']
        if not a['changed']:
            return text + ', same code'
        if not a['loops_changed']:
            return text + ', loops same shape (registers or code outside loops)'
        return text + ', loops changed at ' + ' '.join(a['loops_changed'])
    out = ['| Unit | Hot function | Share % | Default | Relaxed | Tightened | LTO+ipa-pta vs LTO |',
           '| --- | --- | ---: | --- | --- | --- | --- |']
    for r in rows:
        lt = r.get('lto_pta')
        lcell = 'not built' if lt is None else ('no symbol (inlined)' if not lt['functions'] else
                                                 'same code' if not lt['changed'] else
                                                 'loops same shape' if not lt['loops_changed'] else
                                                 '; '.join(lt['loops_changed']))
        out.append('| %s | `%s` | %s | %s | %s | %s | %s |' % (
            r['unit'], r['hot'], 'n/m' if r['share'] is None else r['share'], cell(r['default'], 'default'),
            cell(r['relaxed'], 'relaxed'), cell(r['tightened'], 'tightened'), lcell))
    return '\n'.join(out)


def main():
    p = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    sub = p.add_subparsers(dest='cmd', required=True)
    t = sub.add_parser('tu')
    t.add_argument('--jobs', type=int, default=8)
    t.add_argument('--units')
    l = sub.add_parser('lto')
    l.add_argument('--units')
    l.add_argument("--parallel", type=int, default=1, choices=(1, 2))
    l.add_argument("--asm", action="store_true", help="also keep the LTRANS assembly (-save-temps)")
    tb = sub.add_parser('table')
    tb.add_argument('--md', action='store_true', help='print the research note census table')
    a = p.parse_args()
    if getattr(a, 'jobs', 0) > 8:
        raise SystemExit('at most 8 host jobs')
    for u in (getattr(a, 'units', None) or '').split(','):
        if u and u not in UNITS:
            raise SystemExit('not a ticket unit: ' + u)
    dict(tu=tu, lto=lto, table=table)[a.cmd](a)


if __name__ == '__main__':
    main()
