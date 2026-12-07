#!/usr/bin/env python3
"""S15-52 phase 1 staging: the card probe and a knc-twin concept check of the scatter helper.

  python3 tools/s15_52_stage.py card   build .work/_shared/S15-52/s15-52-probe.mic (-O2 -march=knc,
                                       installed gcc-knc-16.2.0, read-only) and lint it
  python3 tools/s15_52_stage.py twin   compile the probe's kernels to an object, build knc-twin kernels
                                       for the NPB-IS scatter (worker floor, publish cost, in-thread slice
                                       cost) and simulate them on the 7120 profile

Use the shared Cygwin python3 (the K1OM tools are Cygwin programs). Outputs stay in .work/_shared/S15-52/
(overwritten on every run). The twin plumbing follows tools/s15_27_stage.py (S15-27).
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
OUT = SHARED / 'S15-52'
TC = SHARED / 'toolchain'
SRC = ROOT / 'tools/s15_52_probe.c'
TWIN = Path(os.environ.get('KNC_TWIN_ROOT', corpus.PROJECT_PARENT / 'knc-twin'))
FLAGS = ['-O2', '-march=knc']

KEY, OUTA, PTR, SYNC = 0x40000000, 0x48000000, 0x50000000, 0x58000000
STACK = 0x7f0000100000


def run(*argv, **kw):
    print('+', ' '.join(map(str, argv)), flush=True)
    return subprocess.run(list(map(str, argv)), cwd=OUT, check=True, **kw)


def card():
    cc = corpus.compiler_path(corpus.KNC, 'gcc')
    run(cc, '--version')
    exe = OUT / 's15-52-probe.mic'
    run(cc, *FLAGS, '-std=gnu11', '-Wall', '-Werror', '-pthread', SRC, '-o', exe, *corpus.link_paths(), '-lrt')
    os.chmod(exe, 0o755)
    run(cc, *FLAGS, '-S', SRC, '-o', OUT / 's15-52-probe.s')
    run(sys.executable, ROOT / 'tools/knc_lint', exe)
    print('STAGED:', exe)


def function_stream(obj, dis, name, work):
    out = work / ('fn-%s.json' % name)
    run(sys.executable, TWIN / 'scripts/from_binary.py', obj, '--function', name, '--disassembly', dis,
        '--out', out)
    return json.loads(out.read_text())


def stream(fn, ctx, args, stack_args):
    names = ['rdi', 'rsi', 'rdx', 'rcx', 'r8', 'r9']
    rsp = STACK + ctx * 0x10000
    regs = {n: hex(v) for n, v in zip(names, args)}
    regs['rsp'] = hex(rsp)
    mem = [{'addr': hex(rsp + 8), 'i64': list(stack_args)}] if stack_args else []
    s = {'context': ctx, 'init': {'registers': regs}, 'instructions': fn['streams'][0]['instructions']}
    return s, mem + list((fn.get('init') or {}).get('memory') or [])


def kernel(name, base, streams, memory, warm, keys):
    k = {key: base[key] for key in ('schema', 'calls', 'numerical_policy') if key in base}
    seen, mem = set(), []
    for blk in memory:
        key = json.dumps(blk, sort_keys=True)
        if key not in seen:
            seen.add(key)
            mem.append(blk)
    init = {'memory': mem}
    if (base.get('init') or {}).get('symbols'):
        init['symbols'] = base['init']['symbols']
    k.update({'name': name, 'entry': 'function', 'memory_default': 0, 'max_steps': 40000000,
              'unit_of_work': {'description': '%d keys' % keys, 'count': keys}, 'init': init,
              'streams': streams,
              'scenario': {'branch': {'type': 'exit_mispredicted'},
                           'memory': {'type': 'line_tracking', 'cold_level': 'memory',
                                      'warm': [{'start': hex(s), 'end': hex(e), 'level': lv}
                                               for s, e, lv in warm]}},
              'provenance': {'adapter': 'from_binary.py', 'source': 'tools/s15_52_probe.c',
                             'note': 'S15-52 concept check; no validated shape for these kernels'}})
    k.setdefault('schema', 'knc-twin.kernel/1')
    return k


def twin():
    cc = corpus.compiler_path(corpus.KNC, 'gcc')
    work = OUT / 'twin'
    shutil.rmtree(work, ignore_errors=True)
    work.mkdir()
    obj, dis = OUT / 'twin-kernels.o', OUT / 'twin-kernels.dis'
    run(cc, *FLAGS, '-DS15_52_TWIN_ONLY', '-c', SRC, '-o', obj)
    with open(dis, 'w') as f:
        run(TC / 'cross/bin/k1om-mpss-linux-objdump', '-dr', obj, stdout=f)
    fns = {n: function_stream(obj, dis, n, work)
           for n in ('scat_plain', 'scat_pf', 'scat_pf2', 'scat_pub')}
    # scat_helper is not simulated: from_binary.py refuses its `delay` instruction (no cost in the twin),
    # and the twin has no cross-context position line, so the helper side is counted by hand in the note.

    # NPB-IS class A keys (mean of four uniforms below 2^19) into 1024 buckets: a 4096-key window whose
    # bucket starts are spread over 32 MB as inside the full pass.
    rnd = random.Random(1552)
    keys, shift, buckets = 4096, 9, 1024
    key = [sum(rnd.randrange(1 << 19) for _ in range(4)) // 4 for _ in range(keys)]
    starts = [b * ((1 << 23) // buckets) for b in range(buckets)]
    (work / 'key.bin').write_bytes(struct.pack('<%di' % keys, *key))
    data = [{'addr': hex(KEY), 'file': 'key.bin'}, {'addr': hex(PTR), 'i32': starts},
            {'addr': hex(PTR + 0x10000), 'i32': starts}]
    lines = sorted({(OUTA + 4 * (starts[k >> shift] + j)) & ~63 for k in set(key) for j in (0, 16, 32, 48)})
    tables = [(KEY, KEY + 4 * keys + 64, 'l1'), (PTR, PTR + 0x1000, 'l1'), (PTR + 0x10000, PTR + 0x11000, 'l1'),
              (SYNC, SYNC + 0x1000, 'l1')]
    out_at = lambda level: [(a, a + 64, level) for a in lines]

    def one(tag, what, parts, warm):
        streams, memory = [], list(data)
        for ctx, (fn, args, stack) in enumerate(parts):
            s, mem = stream(fns[fn], ctx, args, stack)
            streams.append(s)
            memory += mem
        kfile = work / (tag + '.json')
        kfile.write_text(json.dumps(kernel('s15-52-' + tag, fns[parts[0][0]], streams, memory, warm, keys)))
        rdir = work / ('r-' + tag)
        proc = subprocess.run([sys.executable, str(TWIN / 'scripts/knc_twin.py'), 'simulate', str(kfile),
                               '--profile', 'card-7120-measured', '--out', str(rdir), '--max-seconds', '0'],
                              cwd=work, capture_output=True, text=True)
        res = json.loads((rdir / 'result.json').read_text()) if (rdir / 'result.json').is_file() else {}
        pred = res.get('prediction') or {}
        cycles = pred.get('predicted_cycles')
        row = {'case': tag, 'what': what,
               'status': res.get('status', 'no result (exit %d): %s' % (proc.returncode, proc.stderr.strip()[-300:])),
               'cycles_per_key': round(cycles / keys, 2) if cycles else None,
               'result_class': (pred.get('result_class') or {}).get('class'),
               'limiting': res.get('limiting_constraints'), 'unsupported': res.get('unsupported'),
               'assumptions': res.get('assumptions')}
        print('TWIN', json.dumps({k: row[k] for k in ('case', 'what', 'status', 'cycles_per_key', 'result_class')}),
              flush=True)
        return row

    w = [KEY, OUTA, PTR, shift, 0, keys]
    l1 = tables + out_at('l1')
    l2 = tables + out_at('l2')
    rows = [
        one('plain-l1', 'worker, today\'s loop, every line in L1 (floor for a worker with a perfect helper)',
            [('scat_plain', w, [])], l1),
        one('pub-l1', 'worker with the position publish every 16 keys, every line in L1',
            [('scat_pub', w, [SYNC])], l1),
        one('pf16-l1', 'worker with the in-thread hint 16 ahead, every line in L1 (issue cost of the slice)',
            [('scat_pf', w, [16])], l1),
        one('pf2-16-l1', 'worker with the two-stage in-thread hint, every line in L1',
            [('scat_pf2', w, [16])], l1),
        one('plain-l2', 'worker, today\'s loop, output lines in L2', [('scat_plain', w, [])], l2),
        one('pf16-l2', 'worker with the in-thread hint 16 ahead, output lines in L2', [('scat_pf', w, [16])], l2),
    ]
    (OUT / 'twin-summary.json').write_text(json.dumps(rows, indent=1))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('what', choices=['card', 'twin'])
    a = ap.parse_args()
    if sys.platform != 'cygwin':
        raise SystemExit('use the shared Cygwin python3')
    OUT.mkdir(exist_ok=True)
    os.environ['PATH'] = ':'.join([str(TC / 'cross/bin'), str(TC / 'cygwin/bin'), os.environ['PATH']])
    card() if a.what == 'card' else twin()


if __name__ == '__main__':
    main()
