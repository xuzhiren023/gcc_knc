#!/usr/bin/env python3
"""S15-25: knc-twin on the hot loops whose code differs between alias arms (host only, no card).

Each case takes one innermost loop, exactly as GCC emitted it in one arm (from the census JSON that
tools/s15_25_alias.py tu writes), wraps it in a standalone .s and simulates it on the
card-7120-measured profile at 1 and 4 contexts. Arrays get small exact values; the loop's pointer
registers and Fortran array descriptors point into them. No expected outputs are given (timing only),
so the functional check is the twin's own execution of the emitted code.

  python3 tools/s15_25_twin.py [CASE ...]     (Cygwin python3; prints one line per case and context)
"""
import json
import os
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
SHARED = ROOT.parent / '_shared' if ROOT.parent.name == '.work' else ROOT / '.work/_shared'
OUT = SHARED / 'S15-25'
TWIN = Path(os.environ.get('KNC_TWIN_SCRIPTS', ROOT.parent.parent.parent / 'knc-twin/scripts')
            if ROOT.parent.name == '.work' else ROOT.parent / 'knc-twin/scripts')
POL = {"rounding": "rn", "ftz": False, "daz": False, "nan_compare": "any_nan", "x87_control_word": "0x027f"}
# CG vectors are 14,000 doubles (112 KB each): L2-resident between sweeps, not L1.
SCEN = {"memory": {"type": "line_tracking", "cold_level": "l2"}, "branch": {"type": "all_predicted"}}
SPAN = 0x100000          # bytes between arrays, and between the four contexts' slices
N = 2048                 # elements per simulated sweep (per context)


def region(body, label):
    """The loop: from `label:` to its last backward branch, without debug directives."""
    start = body.index(label + ':')
    end = max(i for i, l in enumerate(body) if re.match(r'^j\w+\s+%s$' % re.escape(label), l))
    keep = [l for l in body[start:end + 1]
            if not l.startswith(('.loc', '.cfi', '.LBB', '.LBE', '.LVL', '.p2align', '#'))
            and not re.match(r'^\.LB[BE]\d+:$', l)]
    return [l if l.endswith(':') else '\t' + l for l in keep]


def body_of(arm, unit, func):
    if arm.startswith('lto'):  # LTRANS assembly kept by `s15_25_alias.py lto --asm`
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import s15_25_alias as A
        return A.raw_functions((OUT / 'lto' / unit / arm / 'workload.ltrans0.ltrans.s').read_text())[func]
    funcs = json.loads((OUT / 'tu' / arm / (unit + '.json')).read_text())['funcs']
    return next(v['body'] for k, v in funcs.items() if k.split(':', 1)[1] == func)


def run_case(name, case, contexts):
    """Contexts split one index range, as the OpenMP threads of one core would: context c works on
    elements [c*N, (c+1)*N) of the same arrays and descriptors."""
    d = OUT / 'twin' / name
    d.mkdir(parents=True, exist_ok=True)
    asm = ['	.text'] + region(body_of(case['arm'], case['unit'], case['func']), case['label'])
    base = lambda k: 0x1000000 + k * (SPAN + 11 * 64) + 512  # 11 lines apart: arrays do not share cache sets
    used = [v[0] for v in case.get('regs_arrays', {}).values()] + list(case.get('descriptors', {}).values()) +         case.get('extra_arrays', [])
    scale = case.get('ctx_scale', 1)   # elements of address space one unit of work advances
    ints = set(case.get('ints', []))
    esize = lambda k: 4 if k in ints else 8
    if case.get('descriptors') or case.get('data'):
        asm.append('	.data')
        for sym, v in case.get('data', {}).items():
            asm += ['	.align 64', '%s:' % sym, '	.long %d' % v]
        for sym, k in case.get('descriptors', {}).items():
            # gfortran descriptor: base address, then offset (element i is at base + 8*(offset + i)).
            asm += ['	.align 64', '%s:' % sym, '	.quad %d' % base(k), '	.quad 0', '	.zero 48']
    (d / 'k.s').write_text(chr(10).join(asm) + chr(10))
    # Integer arrays (indices) hold values in [1, int_mod], spread so an indexed update touches many lines.
    imod = case.get('int_mod', 14000)
    memory = [{"addr": hex(base(k) - 512), "u32": [(i * 7919) % imod + 1 for i in range(4 * scale * N + 256)]}
              if k in ints else
              {"addr": hex(base(k) - 512), "f64": [float((i % 7) + 1) for i in range(4 * scale * N + 512)]}
              for k in sorted(set(used))]
    frame = lambda c: 0x9000000 + c * 0x10000 + 4096
    streams = []
    for c in range(contexts):
        regs = {}
        for r, (k, off) in case.get('regs_arrays', {}).items():
            regs[r] = hex(base(k) + off + c * (N * scale * esize(k) + 7 * 64))  # +7 lines: no set aliasing
        for r, off in case.get('regs_index', {}).items():
            regs[r] = c * (N + 56) + off  # 56 elements = 7 lines of doubles: no set aliasing
        if case.get('frame_slots'):
            regs['rbp'] = hex(frame(c))
            for off, v in case['frame_slots'].items():
                memory.append({"addr": hex(frame(c) + int(off)), "u32": [c * (N + 56) + v if off in case.get('frame_index', []) else v]})
        if 'rbp' in case:
            regs['rbp'] = hex(0x9000000 + c * 0x10000 + 8192 + int(case['rbp']))  # rbp mod 64 as in the function
        if case.get('rsp'):
            regs['rsp'] = hex(0x8000000 + c * 0x10000 + int(case['rsp']))  # rsp mod 64 as in the function
        streams.append({"registers": regs})
    spec = {"name": name, "unit_of_work": {"description": case['unit_desc'], "count": N * contexts},
            "numerical_policy": POL, "scenario": SCEN, "memory_default": 0,
            "loop": {"label": case['label'], "trip_count": N // case['per_trip']},
            "init": {"memory": memory, "registers": dict(case.get("regs", {}), x87=case.get("x87", []))}, "stream_init": streams}
    sp = d / ('spec%d.json' % contexts)
    sp.write_text(json.dumps(spec))
    kj = d / ('k%d.json' % contexts)
    py = sys.executable
    r = subprocess.run([py, str(TWIN / 'from_gcc_s.py'), str(d / 'k.s'), '--loop', case['label'], '--spec', str(sp),
                        '--contexts', str(contexts), '--out', str(kj), '--report', str(d / ('conv%d.json' % contexts))],
                       capture_output=True, text=True)
    if r.returncode:
        return ('convert failed', (r.stdout + r.stderr)[-600:], None, None)
    out = d / ('sim%d' % contexts)
    subprocess.run([py, str(TWIN / 'knc_twin.py'), 'simulate', str(kj), '--profile', 'card-7120-measured',
                    '--out', str(out), '--force'], capture_output=True, text=True)
    res = json.loads((out / 'result.json').read_text())
    pr = res.get('prediction') or {}
    return (res.get('status'), (pr.get('result_class') or {}).get('class'), pr.get('predicted_cycles_per_unit'),
            res.get('limiting_constraints') or pr.get('limiting_constraints'))


CASES = json.loads((Path(__file__).with_name('s15_25_twin_cases.json')).read_text()) \
    if Path(__file__).with_name('s15_25_twin_cases.json').exists() else {}


def main():
    names = sys.argv[1:] or list(CASES)
    for name in names:
        for c in (1, 4):
            r = run_case(name, CASES[name], c)
            print('%-28s ctx%d %s' % (name, c, ' | '.join(str(x)[:300] for x in r)), flush=True)


if __name__ == '__main__':
    main()
