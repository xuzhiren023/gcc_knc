#!/usr/bin/env python3
"""S15-27 staging: the card probe and the knc-twin model of the helper-thread question.

  python3 tools/s15_27_stage.py card   build .work/_shared/S15-27/s15-27-dae.mic (-O2 -march=knc,
                                       installed gcc-knc-16.2.0, read-only) and lint it
  python3 tools/s15_27_stage.py twin   compile the probe's kernels to an object, build one knc-twin
                                       kernel per shape and variant, simulate them on the 7120
                                       profile and print one table row per run

Use the shared Cygwin python3 (the K1OM tools are Cygwin programs). Outputs stay in
.work/_shared/S15-27/ (overwritten on every run); nothing is installed anywhere.
"""
import argparse
import json
import os
from pathlib import Path
import random
import shutil
import struct
import subprocess
import sys

import corpus

ROOT = Path(__file__).resolve().parents[1]
SHARED = corpus.SHARED
OUT = SHARED / 'S15-27'
TC = SHARED / 'toolchain'
SRC = ROOT / 'tools/s15_27_dae.c'
TWIN = Path(os.environ.get('KNC_TWIN_ROOT', corpus.PROJECT_PARENT / 'knc-twin'))
FLAGS = ['-O2', '-march=knc']


def run(*argv, cwd=None, **kw):
    print('+', ' '.join(map(str, argv)), flush=True)
    return subprocess.run(list(map(str, argv)), cwd=cwd or OUT, check=True, **kw)


def card():
    cc = corpus.compiler_path(corpus.KNC, 'gcc')
    run(cc, '--version')
    exe = OUT / 's15-27-dae.mic'
    run(cc, *FLAGS, '-std=gnu11', '-Wall', '-Werror', '-pthread', SRC, '-o', exe, *corpus.link_paths(), '-lrt')
    os.chmod(exe, 0o755)
    run(cc, *FLAGS, '-S', SRC, '-o', OUT / 's15-27-dae.s')
    run(sys.executable, ROOT / 'tools/knc_lint', exe)
    print('STAGED:', exe)


# ---------------- twin ----------------
# Memory map of the simulated data (all 64-byte aligned, far apart).
ROWPTR, COL, A, X, Y = 0x10000000, 0x11000000, 0x12000000, 0x20000000, 0x30000000
KEY, OUTA, PTR = 0x40000000, 0x48000000, 0x50000000
POOL = 0x60000000
STACK = 0x7f0000100000


def obj_and_dis():
    cc = corpus.compiler_path(corpus.KNC, 'gcc')
    obj = OUT / 'twin-kernels.o'
    run(cc, *FLAGS, '-DS15_27_TWIN_ONLY', '-c', SRC, '-o', obj)
    dis = OUT / 'twin-kernels.dis'
    with open(dis, 'w') as f:
        run(TC / 'cross/bin/k1om-mpss-linux-objdump', '-dr', obj, stdout=f)
    return obj, dis


def function_stream(obj, dis, name, workdir):
    out = workdir / ('fn-%s.json' % name)
    if not out.is_file():
        run(sys.executable, TWIN / 'scripts/from_binary.py', obj, '--function', name, '--disassembly', dis,
            '--out', out)
    return json.loads(out.read_text())


def regs(args, stack_args, ctx):
    names = ['rdi', 'rsi', 'rdx', 'rcx', 'r8', 'r9']
    rsp = STACK + ctx * 0x10000
    r = {n: hex(v) for n, v in zip(names, args)}
    r['rsp'] = hex(rsp)
    mem = []
    if stack_args:
        mem.append({'addr': hex(rsp + 8), 'i64': list(stack_args)})
    return r, mem


def make_kernel(name, base, streams, memory, scenario, unit):
    k = {key: base[key] for key in ('schema', 'calls', 'numerical_policy') if key in base}
    seen, mem = set(), []
    for blk in memory:   # constants appear once per stream; keep one copy
        key = json.dumps(blk, sort_keys=True)
        if key not in seen:
            seen.add(key)
            mem.append(blk)
    init = {'memory': mem}
    if (base.get('init') or {}).get('symbols'):
        init['symbols'] = base['init']['symbols']
    k.update({'name': name, 'entry': 'function', 'memory_default': 0, 'max_steps': 40000000,
              'unit_of_work': unit, 'init': init, 'streams': streams,
              'scenario': scenario,
              'provenance': {'adapter': 'from_binary.py', 'source': 'tools/s15_27_dae.c',
                             'note': 'S15-27 helper-thread model; no validated shape for these kernels'}})
    k.setdefault('schema', 'knc-twin.kernel/1')
    return k


def stream_from(fn, ctx, args, stack_args):
    r, mem = regs(args, stack_args, ctx)
    s = {'context': ctx, 'init': {'registers': r}, 'instructions': fn['streams'][0]['instructions']}
    return s, mem + list((fn.get('init') or {}).get('memory') or [])   # the function's constants


def bin_block(addr, fmt, values, path):
    path.write_bytes(struct.pack('<%d%s' % (len(values), fmt), *values))
    return {'addr': hex(addr), 'file': path.name}


def scenario(warm=()):
    return {'branch': {'type': 'exit_mispredicted'},
            'memory': {'type': 'line_tracking', 'cold_level': 'memory',
                       'warm': [{'start': hex(s), 'end': hex(e), 'level': lv} for s, e, lv in warm]}}


def twin_cases(obj, dis, work):
    rnd = random.Random(1527)
    fns = {n: function_stream(obj, dis, n, work) for n in
           ('csr_plain', 'csr_pf', 'scat_plain', 'scat_pf', 'chase_plain', 'chase_pf')}
    cases = []

    # indirect: CG-A-like rows (132 per row) against x of 14000 doubles (L2-warm) or 2M doubles (cold).
    for label, xlen, rows in (('cg-a-l2', 14000, 24), ('x-16mib', 2097152, 8)):
        n = 132
        nnz = rows * n
        rowptr = [i * n for i in range(rows + 1)]
        cols = [rnd.randrange(xlen) for _ in range(nnz)]
        cols_l1 = [c % 4096 for c in cols]   # same pattern folded into 32 KiB: the perfect-helper bound
        far = xlen * 8 > 512 * 1024
        dn, df = 8, (64 if far else 0)
        warm = [(X, X + xlen * 8, 'l2')] if not far else []
        for variant, fn, colv, nctx in (('1W', 'csr_plain', cols, 1), ('1W+pf', 'csr_pf', cols, 1),
                                        ('2W', 'csr_plain', cols, 2), ('2W+pf', 'csr_pf', cols, 2),
                                        ('1W, x always in L1 (perfect helper)', 'csr_plain', cols_l1, 1)):
            colfile = work / ('%s-%s-col.bin' % (label, 'l1' if colv is cols_l1 else 'x'))
            memory = [{'addr': hex(ROWPTR), 'i32': rowptr}, bin_block(COL, 'i', colv, colfile)]
            w = warm + ([(X, X + 4096 * 8, 'l1')] if colv is cols_l1 else [])
            streams = []
            for ctx in range(nctx):
                r0, r1 = (0, rows) if nctx == 1 else ((0, rows // 2) if ctx == 0 else (rows // 2, rows))
                args = [ROWPTR, COL, A, X, Y + ctx * 0x100000, r0]   # private y lines per context
                stack = [r1] if fn == 'csr_plain' else [r1, nnz, dn, df]
                s, mem = stream_from(fns[fn], ctx, args, stack)
                streams.append(s)
                memory += mem
            cases.append(('indirect', label, variant, nnz,
                          make_kernel('s15-27-%s-%s' % (label, variant), fns[fn], streams, memory, scenario(w),
                                      {'description': '%d nonzeros' % nnz, 'count': nnz})))

    # scatter: NPB-IS keys (mean of four uniforms over 2^19) into 1024 buckets, a 6144-key window.
    keys, rng_, buckets = 6144, 1 << 19, 1024
    shift = 19 - 10
    key = [sum(rnd.randrange(rng_) for _ in range(4)) // 4 for _ in range(keys)]
    # bucket starts as if this window sat inside a 2^23-key run: spread the buckets over 32 MB
    starts = [b * ((1 << 23) // buckets) for b in range(buckets)]
    half = keys // 2
    starts1 = list(starts)
    for k in key[:half]:
        starts1[k >> shift] += 1
    for variant, fn, nctx in (('1W', 'scat_plain', 1), ('1W+pf', 'scat_pf', 1), ('2W', 'scat_plain', 2),
                              ('2W+pf', 'scat_pf', 2)):
        memory = [bin_block(KEY, 'i', key, work / 'is-key.bin'),
                  {'addr': hex(PTR), 'i64': starts}, {'addr': hex(PTR + 0x10000), 'i64': starts1}]
        streams = []
        for ctx in range(nctx):
            i0, i1 = (0, keys) if nctx == 1 else ((0, half) if ctx == 0 else (half, keys))
            ptr = PTR if ctx == 0 else PTR + 0x10000
            args = [KEY, OUTA + ctx * 0x4000000, ptr, shift, i0, i1]   # private output lines per context
            stack = [] if fn == 'scat_plain' else [16]
            s, mem = stream_from(fns[fn], ctx, args, stack)
            streams.append(s)
            memory += mem
        # Steady state of the full 2^23-key pass: the pointer tables are L1-resident (8 KiB each) and
        # each bucket's current output line was written about 1024 keys ago, so it is in the L2.
        w = [(PTR, PTR + 0x20000, 'l1')]
        for c in range(nctx):
            base_out = OUTA + c * 0x4000000
            for st0 in (starts if c == 0 else starts1):
                line = (base_out + 4 * st0) & ~63
                w.append((line, line + 64, 'l2'))
        cases.append(('scatter', 'is-a', variant, keys,
                      make_kernel('s15-27-is-%s' % variant, fns[fn], streams, memory, scenario(w),
                                  {'description': '%d keys' % keys, 'count': keys})))

    # chase: 1200 nodes in random order inside a 16 MiB pool, W = 0 and 48.
    nodes, slots = 1200, (16 << 20) // 64
    order = rnd.sample(range(slots), nodes)
    pool_blocks = []
    for i, slot in enumerate(order):
        nxt = POOL + order[i + 1] * 64 if i + 1 < nodes else 0
        v = [rnd.randrange(-1000, 1001) / 64.0 for _ in range(3)]
        pool_blocks.append({'addr': hex(POOL + slot * 64), 'hex': struct.pack('<Q3d', nxt, *v).hex()})
    head, mid = POOL + order[0] * 64, POOL + order[nodes // 2] * 64
    for w in (0, 48):
        for variant, fn, nctx in (('1W', 'chase_plain', 1), ('1W+pf', 'chase_pf', 1),
                                  ('2W', 'chase_plain', 2), ('2W+pf', 'chase_pf', 2)):
            streams, memory = [], list(pool_blocks)
            for ctx in range(nctx):
                p, n = (head, nodes) if nctx == 1 else ((head, nodes // 2) if ctx == 0 else (mid, nodes - nodes // 2))
                s, mem = stream_from(fns[fn], ctx, [p, n, w], [])
                streams.append(s)
                memory += mem
            cases.append(('chase', 'w%d-16mib' % w, variant, nodes,
                          make_kernel('s15-27-chase-w%d-%s' % (w, variant), fns[fn], streams, memory, scenario(),
                                      {'description': '%d nodes' % nodes, 'count': nodes})))
    return cases


def twin(only):
    obj, dis = obj_and_dis()
    work = OUT / 'twin'
    work.mkdir(exist_ok=True)
    for f in work.glob('fn-*.json'):
        f.unlink()
    rows = []
    for shape, label, variant, units, kernel in twin_cases(obj, dis, work):
        if only and only not in (shape, label):
            continue
        tag = '%s-%s-%s' % (shape, label, variant.split(',')[0].replace('+', 'p'))
        if 'perfect' in variant:
            tag += '-ideal'
        kfile = work / (tag + '.json')
        kfile.write_text(json.dumps(kernel))
        rdir = work / ('r-' + tag)
        shutil.rmtree(rdir, ignore_errors=True)   # never read a stale result
        proc = subprocess.run([sys.executable, str(TWIN / 'scripts/knc_twin.py'), 'simulate', str(kfile),
                               '--profile', 'card-7120-measured', '--out', str(rdir), '--max-seconds', '0'],
                              capture_output=True, text=True)
        res = json.loads((rdir / 'result.json').read_text()) if (rdir / 'result.json').is_file() else {}
        status = res.get('status', 'no result (exit %d): %s' % (proc.returncode, proc.stderr.strip()[-300:]))
        pred = res.get('prediction') or {}
        cycles = pred.get('predicted_cycles')
        row = {'shape': shape, 'case': label, 'variant': variant, 'units': units, 'status': status,
               'cycles': cycles, 'cycles_per_unit': round(cycles / units, 2) if cycles else None,
               'result_class': (pred.get('result_class') or {}).get('class'),
               'limiting': res.get('limiting_constraints'),
               'memory': (pred.get('memory') or {}).get('stats')}
        rows.append(row)
        print('TWIN', json.dumps(row), flush=True)
    (OUT / 'twin-summary.json').write_text(json.dumps(rows, indent=1))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('what', choices=['card', 'twin'])
    ap.add_argument('--only', help='twin: one shape or case label')
    a = ap.parse_args()
    if sys.platform != 'cygwin':
        raise SystemExit('use the shared Cygwin python3')
    OUT.mkdir(exist_ok=True)
    os.environ['PATH'] = ':'.join([str(TC / 'cross/bin'), str(TC / 'cygwin/bin'), os.environ['PATH']])
    card() if a.what == 'card' else twin(a.only)


if __name__ == '__main__':
    main()
