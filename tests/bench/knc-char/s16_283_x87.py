"""S16-283: x87 pipe on KNC (latency, throughput, pairing, memory forms, gaps).

Family `x87` of the knc-char catalog (kernels.py registers it; driver.c `--check x87`).
Every body is 32 units; the driver reports TSC ticks per unit per thread. Rules only from
R02 (pp.32-34, p.56) and the ISA manual 327364-001 appendix B.1 (FCOMI/FUCOMI/FCMOV are not
supported on KNC, so compares use GCC's fcom/fnstsw/testb/jcc form); numbers come from the card.

Memory layout in the worker's L1-hot buffer (%rsi), written by every row's setup:
  D   0..1023  doubles 1.0        F 1024..1535 floats 1.0f      I 1536..2047 int32 1
  T   2048..2175 80-bit 1.0 (16-byte slots)                      CW 4096 saved, 4100 truncating
Stored values are always 1.0 / 1, so the layout survives every row.

PRED holds the model prediction written before any card run: TSC ticks per unit per thread at
1, 2 and 4 threads per core (Turbo on, TSC tracks the core clock: knc-machine.yaml
vpmadd231d rows). `python s16_283_x87.py twin OUTDIR` runs knc-twin on every row.
"""
import re

D, F, I, T, CW = 0, 1024, 1536, 2048, 4096
ONES8 = '\n'.join(['fld1'] * 8)
ZEROS8 = '\n'.join(['fldz'] * 8)
POP = lambda n: '\n'.join(['fstp %st(0)'] * n)
MEMINIT = '\n'.join(
    ['movabsq $0x3ff0000000000000, %rax'] + ['movq %%rax, %d(%%rsi)' % (D + 8 * k) for k in range(128)] +
    ['movl $0x3f800000, %eax'] + ['movl %%eax, %d(%%rsi)' % (F + 4 * k) for k in range(128)] +
    ['movl $1, %eax'] + ['movl %%eax, %d(%%rsi)' % (I + 4 * k) for k in range(128)] +
    sum([['fld1', 'fstpt %d(%%rsi)' % (T + 16 * k)] for k in range(8)], []) +
    ['fnstcw %d(%%rsi)' % CW, 'movzwl %d(%%rsi), %%eax' % CW, 'orl $0xc00, %eax',
     'movw %%ax, %d(%%rsi)' % (CW + 4), 'movq $1, %r11'])

ROWS = []   # (name, unit(i) -> text, setup, finish, description, instructions per unit)
PRED = {}   # name -> (t1, t2, t4) ticks per unit per thread; None = no model value (twin only)


def row(name, unit, setup, finish, desc, n, pred):
    ROWS.append(('x87.' + name, unit, MEMINIT + '\n' + setup, finish, desc, n))
    PRED['x87.' + name] = pred


line = lambda base, i: base + 64 * (i % 8)
# Anchors: the S6-03 forms; predictions are the S6-03 table (knc-characterization.md).
row('fadd.lat', lambda i: 'fadd %st, %st(1)', ONES8, POP(8), 'anchor: fadd chain (S6-03 form)', 1, (3.02, 3.08, 4.13))
row('fadd.rt', lambda i: 'fadd %%st, %%st(%d)' % (1 + i % 7), ONES8, POP(8), 'anchor: seven fadd chains', 1, (2.08, 2.07, 4.13))
row('fmul.lat', lambda i: 'fmul %st, %st(1)', ONES8, POP(8), 'anchor: fmul chain', 1, (3.02, 4.08, 8.02))
row('fadd_zero.lat', lambda i: 'fadd %st(1), %st', ZEROS8, POP(8), 'control: fadd chain on zeros (no zero fast path)', 1, (3.02, 3.08, 4.13))
row('fdiv.lat', lambda i: 'fdiv %st(1), %st', ONES8, POP(8), 'control: fdiv chain x/1', 1, (39.25, 76.3, 151.8))
# Latency of other register ops: chained with a fadd (control: fadd.lat).
row('fsqrt_fadd.lat', lambda i: 'fsqrt\nfadd %st(1), %st', 'fld1\nfld1', POP(2),
    'x = sqrt(x) + 1 chain (irrational fixed point); minus fadd.lat = fsqrt latency', 2, (73, 140, 280))
row('fchs_fadd.lat', lambda i: 'fchs\nfadd %st(1), %st', 'fld1\nfld1', POP(2), 'x = -x + 1 chain', 2, (5, 5.5, 8))
row('fabs_fadd.lat', lambda i: 'fabs\nfadd %st(1), %st', 'fld1\nfchs\nfld1', POP(2), 'x = |x| - 1 chain', 2, (5, 5.5, 8))
row('fld_fstp.lat', lambda i: 'fld %st(0)\nfstp %st(1)', 'fld1\nfld1', POP(2), 'register move chain: fld st0, fstp st1', 2, (4, 4.2, 8.3))
row('fld_fstp.indep', lambda i: 'fld %st(1)\nfstp %st(1)', 'fld1\nfld1', POP(2), 'mutant: same moves, no chain', 2, (4, 4.2, 8.3))
row('fld_fmulp.lat', lambda i: 'fld %st(0)\nfmulp %st, %st(1)', 'fld1\nfld1', POP(2), 'chain through fld st0 and fmulp', 2, (5, 5.5, 8.3))
row('fld_fmulp.indep', lambda i: 'fld %st(1)\nfmulp %st, %st(1)', 'fld1\nfld1', POP(2), 'mutant: fld off the chain (fmul chain only)', 2, (4, 4.2, 8.3))
# Arithmetic with a memory operand (control: fadd.lat / fmul.lat).
row('faddl.lat', lambda i: 'faddl %d(%%rsi)' % line(D, i), 'fld1', POP(1), 'faddl m64 chain', 1, (4, 4.1, 4.3))
row('fadds.lat', lambda i: 'fadds %d(%%rsi)' % line(F, i), 'fld1', POP(1), 'fadds m32 chain', 1, (4, 4.1, 4.3))
row('fmull.lat', lambda i: 'fmull %d(%%rsi)' % line(D, i), 'fld1', POP(1), 'fmull m64 chain', 1, (4, 4.1, 8.0))
# Load-to-use: two accumulators, four instructions per unit.
ADJ = 'f{op} {a}(%rsi)\nfaddp %st, %st(1)\nf{op} {b}(%rsi)\nfaddp %st, %st(2)'
HOIST = 'f{op} {a}(%rsi)\nf{op} {b}(%rsi)\nfaddp %st, %st(2)\nfaddp %st, %st(2)'
for op, base, step in (('ldl', D, 8), ('lds', F, 4), ('ldt', T, 16), ('ildl', I, 4)):
    a = (lambda base, step: lambda i: base + (64 * (i % 4) if step < 16 else 16 * (i % 4)))(base, step)
    b = (lambda base, step: lambda i: base + (64 * (i % 4) + 256 if step < 16 else 16 * (i % 4) + 64))(base, step)
    row('ld_use.adjacent_' + op[2:] if op != 'ildl' else 'ld_use.adjacent_int',
        (lambda op, a, b: lambda i: ADJ.format(op=op, a=a(i), b=b(i)))(op, a, b), 'fld1\nfld1', POP(2),
        'f%s then its faddp next; two accumulators' % op, 4,
        (10, 10.2, 16.5) if op in ('ldl', 'lds') else (None, None, None))
row('ld_use.hoisted_l', lambda i: HOIST.format(op='ldl', a=D + 64 * (i % 4), b=D + 64 * (i % 4) + 256),
    'fld1\nfld1', POP(2), 'mutant: both fldl first, then both faddp', 4, (9, 9.2, 16.5))
# Stores.
row('fstl.rt', lambda i: 'fstl %d(%%rsi)' % line(D, i), 'fld1', POP(1), 'fstl m64, no pop', 1, (2.08, 2.1, 4.2))
row('fld_fstpl.rt', lambda i: 'fld %%st(0)\nfstpl %d(%%rsi)' % line(D, i), 'fld1', POP(1), 'push copy, fstpl m64', 2, (4.1, 4.2, 8.3))
row('fld_fstps.rt', lambda i: 'fld %%st(0)\nfstps %d(%%rsi)' % line(F, i), 'fld1', POP(1), 'push copy, fstps m32', 2, (4.1, 4.2, 8.3))
row('fld_fstpt.rt', lambda i: 'fld %%st(0)\nfstpt %d(%%rsi)' % (T + 16 * (i % 8)), 'fld1', POP(1), 'push copy, fstpt m80', 2, (None, None, None))
row('fld_fistpl.rt', lambda i: 'fld %%st(0)\nfistpl %d(%%rsi)' % line(I, i), 'fld1', POP(1), 'push copy, fistpl m32int', 2, (None, None, None))
# Spill round trips through memory (store, then reload the same slot).
row('spill64.lat', lambda i: 'fstpl {0}(%rsi)\nfldl {0}(%rsi)'.format(line(D, i)), 'fld1', POP(1), 'fstpl then fldl same slot (chain)', 2, (None, None, None))
row('spill64.indep', lambda i: 'fstpl {0}(%rsi)\nfldl {1}(%rsi)'.format(line(D, i), line(D, i) + 512), 'fld1', POP(1),
    'mutant: reload another line (no forwarding)', 2, (4.1, 4.2, 8.3))
row('spill80.lat', lambda i: 'fstpt {0}(%rsi)\nfldt {0}(%rsi)'.format(T + 16 * (i % 8)), 'fld1', POP(1), 'fstpt then fldt same slot', 2, (None, None, None))
row('spill32.lat', lambda i: 'fstps {0}(%rsi)\nflds {0}(%rsi)'.format(line(F, i)), 'fld1', POP(1), 'fstps then flds same slot', 2, (None, None, None))
row('int_roundtrip.lat', lambda i: 'fistpl {0}(%rsi)\nmovl {0}(%rsi), %r8d\nmovl %r8d, {1}(%rsi)\nfildl {1}(%rsi)'.format(line(I, i), line(I, i) + 4),
    'fld1', POP(1), 'x87 -> int -> x87 through memory (chain)', 4, (None, None, None))
row('int_roundtrip.indep', lambda i: 'fistpl {0}(%rsi)\nmovl {1}(%rsi), %r8d\nmovl %r8d, {2}(%rsi)\nfildl {3}(%rsi)'.format(
    line(I, i), line(I, i) + 8, line(I, i) + 4, line(I, i + 4) + 8), 'fld1', POP(1), 'mutant: loads from other slots', 4, (None, None, None))
row('trunc_seq.rt', lambda i: 'fldcw {0}(%rsi)\nfld %st(0)\nfistpl {1}(%rsi)\nfldcw {2}(%rsi)'.format(CW + 4, line(I, i), CW),
    'fld1', 'fldcw %d(%%rsi)\n' % CW + POP(1), "GCC's (int) cast: fldcw trunc, fistpl, fldcw back (control fld_fistpl.rt)", 4, (None, None, None))
# Compares in GCC's form; the branch target is the next instruction, data make it not taken.
CMP = 'fcom %st(1)\nfnstsw %ax\ntestb $69, %ah\njne 4{i}f\n4{i}:'
row('fcom_branch.rt', lambda i: CMP.format(i=i), 'fldz\nfld1', POP(2), 'fcom st1 (constant), fnstsw, testb, jne', 4, (8, 8.5, 16.5))
row('fcom_branch.lat', lambda i: 'fadd %st(2), %st\n' + CMP.format(i=i), 'fld1\nfldz\nfld1', POP(3),
    'mutant: compare depends on a fadd', 5, (12, 12.5, 20.5))
# Pairing (x87 issues alone in the twin profile: S12-31).
row('pair.fadd_int', lambda i: 'fadd %%st, %%st(%d)\naddq $1, %%r%d' % (1 + i % 7, 8 + i % 3), ONES8, POP(8), 'fadd then independent addq', 2, (4.1, 4.1, 8.3))
row('pair.int_fadd', lambda i: 'addq $1, %%r%d\nfadd %%st, %%st(%d)' % (8 + i % 3, 1 + i % 7), ONES8, POP(8), 'addq then independent fadd', 2, (4.1, 4.1, 8.3))
row('pair.fadd_vec', lambda i: 'fadd %%st, %%st(%d)\nvaddps %%zmm31, %%zmm%d, %%zmm%d' % (1 + i % 7, i % 8, i % 8), ONES8, POP(8),
    'fadd then independent vaddps', 2, (4.1, 4.1, 8.3))
row('pair.fxch.rt', lambda i: 'fxch %%st(%d)' % (1 + i % 7), ONES8, POP(8), 'fxch alone', 1, (2.08, 2.07, 4.13))
row('pair.fadd_fxch', lambda i: 'fadd %st(7), %st\nfxch %st(1)', ZEROS8, POP(8), 'two chains alternated by fxch (P5 idiom)', 2, (4.1, 4.1, 8.3))
row('pair.fadd_fxch.dep', lambda i: 'fadd %st(1), %st\nfxch %st(1)', ZEROS8, POP(8), 'mutant: one chain through fxch', 2, (4.1, 4.1, 8.3))
row('pair.imul.rt', lambda i: 'imulq %%r11, %%r%d' % (8 + i % 3), ONES8, POP(8), 'imul (x87 unit, R02 p.56) three chains', 1, (3.4, 6.7, 13.4))
row('pair.fadd_imul', lambda i: 'fadd %%st, %%st(%d)\nimulq %%r11, %%r%d' % (1 + i % 7, 8 + i % 3), ONES8, POP(8),
    'fadd then imul', 2, (4.1, 6.7, 13.4))
# Gaps: integer or x87 work inside an x87 latency (consultant round 3 item 4).
row('gap.fadd_int1', lambda i: 'fadd %st(1), %st\naddq $1, %r8', ONES8, POP(8), 'fadd chain + one addq', 2, (4.1, 4.1, 6.2))
row('gap.fadd_int2', lambda i: 'fadd %st(1), %st\naddq $1, %r8\naddq $1, %r9', ONES8, POP(8), 'fadd chain + addq pair', 3, (4.1, 4.1, 6.2))
row('gap.faddl_int2', lambda i: 'faddl %d(%%rsi)\naddq $1, %%r8\naddq $1, %%r9' % line(D, i), 'fld1', POP(1),
    'mutant: memory-operand fadd chain + addq pair', 3, (6.1, 6.2, 8.3))
row('gap.fdiv_int16', lambda i: 'fdiv %st(1), %st\n' + '\n'.join(['addq $1, %r8\naddq $1, %r9'] * 8), ONES8, POP(8),
    'fdiv chain + eight addq pairs', 17, (55.3, 78, 152))
row('gap.fdiv_fadd4', lambda i: 'fdiv %st, %st(1)\n' + '\n'.join('fadd %%st, %%st(%d)' % k for k in (2, 3, 4, 5)), ONES8, POP(8),
    'fdiv chain on st1 + four independent fadd', 5, (47.3, 94.6, 189))


def register(add):
    for name, unit, setup, finish, desc, n in ROWS:
        add(name, '\n'.join(unit(i) for i in range(32)), desc, setup=setup, finish=finish, unit=n)


def twin(out):
    """knc-twin core-scale prediction per row (1, 2, 4 contexts); writes OUT/twin.tsv."""
    import json, os, subprocess, sys
    from pathlib import Path
    tw = Path(__file__).resolve().parents[6] / 'knc-twin' / 'scripts'
    out = Path(out); out.mkdir(parents=True, exist_ok=True)
    rows = []
    for name, unit, setup, finish, desc, n in ROWS:
        body = '\n'.join(re.sub(r'\b4(\d+)([fb])\b', lambda m: '.Lb%s' % m.group(1), re.sub(r'^4(\d+):', r'.Lb\1:', unit(i), flags=re.M))
                         for i in range(32))
        res = []
        for ctx in (1, 2, 4):
            cyc = []
            for trips in (2, 4):
                d = out / ('%s.c%d.t%d' % (name, ctx, trips))
                d.mkdir(exist_ok=True)
                (d / 'k.s').write_text('.text\n.globl r\n.type r, @function\nr:\n%s\n.L1:\n%s\nsubq $1, %%rdi\njnz .L1\n%s\nret\n.size r, .-r\n'
                                       % (setup, body, finish))
                init = {'init': {'registers': dict({'rdi': trips, 'rsi': '0x10000000'},
                                               **{'zmm%d' % z: {'f32_broadcast': 1.0} for z in (*range(8), 31)})}, 'memory_default': 0}
                (d / 'init.json').write_text(json.dumps(init))
                conv = subprocess.run([sys.executable, str(tw / 'from_gcc_s.py'), str(d / 'k.s'), '--function', 'r', '--init', str(d / 'init.json'),
                                       '--out', str(d / 'k.json')], capture_output=True, text=True)
                if ctx > 1 and (d / 'k.json').exists():   # one stream per context, private buffers
                    k = json.loads((d / 'k.json').read_text())
                    s0 = k['streams'][0]
                    k['streams'] = [dict(s0, context=c, init={'registers': {'rdi': trips, 'rsi': hex(0x10000000 + 0x10000 * c)}})
                                    for c in range(ctx)]
                    (d / 'k.json').write_text(json.dumps(k))
                sim = subprocess.run([sys.executable, str(tw / 'knc_twin.py'), 'simulate', str(d / 'k.json'), '--profile', 'card-7120-measured',
                                      '--out', str(d / 'sim'), '--force'], capture_output=True, text=True)
                try:
                    r = json.loads((d / 'sim' / 'result.json').read_text())
                    cyc.append((r.get('status'), (r.get('prediction') or {}).get('predicted_cycles'), r.get('unsupported') or r.get('message')))
                except (OSError, ValueError):
                    cyc.append(('error', None, (conv.stderr + sim.stderr)[-300:]))
            ok = all(c[0] == 'ok' and isinstance(c[1], (int, float)) for c in cyc)
            res.append('%.2f' % ((cyc[1][1] - cyc[0][1]) / 64.0) if ok else '%s:%s' % (cyc[0][0], cyc[0][2]))
        rows.append('\t'.join([name, *res]))
        print(rows[-1], flush=True)
    (out / 'twin.tsv').write_text('row\tt1\tt2\tt4 (cycles per unit per context)\n' + '\n'.join(rows) + '\n')


if __name__ == '__main__':
    import sys
    twin(sys.argv[2] if len(sys.argv) > 2 and sys.argv[1] == 'twin' else sys.argv[1])
