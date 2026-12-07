#!/usr/bin/env python3
"""S15-13: knc-twin runs of the record forms in tools/s15_13/forms.c (no card).

  python3.12.exe tools/s15_13/twin_run.py OUTDIR      (Cygwin toolchain first on PATH; knc-twin beside gcc_knc)

Compiles forms.c with the installed gcc-knc-16.2.0-4 (-O2 -march=knc -ffp-contract=off), evaluates the constant
displacement expressions the inline asm leaves to the assembler (the twin's adapter reads numbers only), places
the absolute data symbols, and simulates each form on N records (L1-resident inputs: the S13-07 case reads
records another thread just wrote; first-touch scenarios are the twin's own) at one context, profile
card-7120-measured. Expected outputs are computed on the host in binary64, so every run is also a functional
check. Writes OUTDIR/k-<form>.json, OUTDIR/r-<form>/ and OUTDIR/table.txt (cycles per record)."""
import json
import random
import re
import struct
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
SHARED = ROOT.parent / '_shared' if ROOT.parent.name == '.work' else ROOT / '.work/_shared'
GCC = SHARED / 'gcc-knc-16.2.0-4/bin/k1om-mpss-linux-gcc'
TWIN = Path(__import__('os').environ.get('KNC_TWIN_ROOT', ROOT.parents[2] / 'knc-twin' if ROOT.parent.name == '.work'
                                          else ROOT.parent / 'knc-twin')) / 'scripts'
N = 256
O0, O1, O2, REC, CVEC, IDX = 0x100000, 0x108000, 0x110000, 0x200000, 0x300000, 0x300040
C = (0.55555555555, 0.88888888888, 0.55555555555)


def evaluate(asm):
    """'8*(7*3+1)(%rcx)' -> '176(%rcx)', '$7*64' -> '$448', '$cvec' -> address."""
    asm = asm.replace('$cvec', '$%d' % CVEC)
    asm = re.sub(r'\$idx\d+', '$%d' % IDX, asm)
    asm = re.sub(r'(?<=[\s,])(\d[\d*+()]*[*+][\d*+()]*)(?=\()', lambda m: str(eval(m[1])), asm)
    return re.sub(r'\$(\d+\*\d+)', lambda m: '$' + str(eval(m[1])), asm)


def run(cmd):
    r = subprocess.run([str(c) for c in cmd], capture_output=True, text=True)
    if r.returncode:
        raise SystemExit('failed: %s\n%s%s' % (' '.join(map(str, cmd)), r.stdout[-1500:], r.stderr[-1500:]))
    return r.stdout


def main():
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    s_file = out / 'forms.s'
    run([GCC, '-O2', '-march=knc', '-ffp-contract=off', '-S', HERE / 'forms.c', '-o', s_file])
    s_file.write_text(evaluate(s_file.read_text()))
    rows = []
    for S in (5, 7, 9):
        rnd = random.Random(1307 + S)
        rec = [rnd.uniform(-1e3, 1e3) if k else rnd.uniform(-0.01, 0.01) for _ in range(N) for k in range(S)]
        exp = [[(C[k] * rec[S * i + k + 1]) * rec[S * i] for i in range(N)] for k in range(3)]
        mem = [{'addr': hex(REC), 'u8': list(struct.pack('<%dd' % (N * S), *rec))},
               {'addr': hex(CVEC), 'u8': list(struct.pack('<3d', *C))},
               {'addr': hex(IDX), 'u8': list(struct.pack('<16i', *([S * j for j in range(8)] + [0] * 8)))}]
        for form in ('scalar', 'gather', 'elem', 'x87elem'):
            name = 'rec%d_%s' % (S, form)
            k_file = out / ('k-%s.json' % name)
            run([sys.executable, TWIN / 'from_gcc_s.py', s_file, '--function', name, '--out', k_file])
            k = json.loads(k_file.read_text())
            init = k['init']
            init['registers'].update(rdi=hex(O0), rsi=hex(O1), rdx=hex(O2), rcx=hex(REC), r8=N,
                                     fcw='0x027f')  # the card's x87 control word: precision control double
            if 'rsp' in init['registers']:
                init['registers']['rsp'] = hex(0x500000)
            for z in ('zmm0', 'zmm1', 'zmm2', 'zmm3'):  # merged-into gather/broadcast destinations
                init['registers'][z] = {'u32': [0] * 16}
            # the adapter (0.4.0) splits a data directive from its operands at a space, so GCC's tab-separated
            # `.long\tN` constants come out empty: place their bytes here
            for sym, addr in init.get('symbols', {}).items():
                words = re.search(r'^%s:\n((?:\t\.long\t-?\d+\n)+)' % re.escape(sym), s_file.read_text(), re.M)
                if words:
                    vals = [int(v) & 0xFFFFFFFF for v in re.findall(r'-?\d+', words[1])]
                    mem_sym = {'addr': addr, 'u8': list(struct.pack('<%dI' % len(vals), *vals))}
                    init['memory'] = [m for m in init.get('memory', []) if m['addr'] != addr] + [mem_sym]
            init['memory'] = init.get('memory', []) + mem
            k['expected'] = {'memory': [{'addr': hex(a), 'f64': e} for a, e in zip((O0, O1, O2), exp)]}
            k['unit_of_work'] = {'description': 'one record (three products)', 'count': N}
            k_file.write_text(json.dumps(k))
            r_dir = out / ('r-%s' % name)
            run([sys.executable, TWIN / 'knc_twin.py', 'simulate', k_file, '--profile', 'card-7120-measured',
                 '--out', r_dir, '--force'])
            res = json.loads((r_dir / 'result.json').read_text())
            rows.append((name, res.get('status'), res.get('functional', {}).get('status') if isinstance(
                res.get('functional'), dict) else res.get('functional'), res, r_dir))
    lines = []
    for name, status, _, res, _ in rows:
        p = res.get('prediction') or {}
        lim = ', '.join('%s %d' % (c['constraint'], c['context_cycles']) for c in res.get('limiting_constraints', [])[:3])
        lines.append('%s status=%s functional=%s cycles=%s per_record=%s instructions=%s limits=[%s] class=%s' % (
            name, status, (res.get('functional_check') or {}).get('status'), p.get('predicted_cycles'),
            p.get('predicted_cycles_per_unit'), p.get('dynamic_instructions'), lim,
            (p.get('result_class') or {}).get('class')))
    (out / 'table.txt').write_text('\n'.join(lines) + '\n')
    print('\n'.join(lines))


if __name__ == '__main__':
    main()
