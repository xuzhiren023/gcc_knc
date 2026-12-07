"""S15-67 X1: integer issue rate and folded narrow memory operands (Intel 327364-001).

Register forms (lat and rt, as kernels.arithmetic): vpmulhud (p.512), vpsrld (p.550),
vpsrad (p.544), vpandd (p.441). Folded memory forms (rt only, eight destinations):
vpmadd231d (p.490), vpmulhud, vpandd, vpsrld, vpsrad with a full-vector operand and
with {uint8}, {sint8}, {1to16} up-conversion of the memory source (Si32 operand on each
of those pages). Every load is 64-byte aligned in the worker's L1-hot buffer, which
satisfies the narrow forms' alignment rule. x1.mix interleaves vfmadd231ps and
vpmadd231d on separate registers: compare its per-core ticks per instruction at 2 and
4 threads with the single-instruction rows to see whether they share one issue slot.
Run with --check x1 at --threads 1, 2 and 4 on one core; ticks per op per core are the
reported cycles divided by the thread count.
"""

REGISTER = (
    ('vpmulhud', 'vpmulhud %zmm31, %zmm{z}, %zmm{z}', 'Uint32 multiply, high half'),
    ('vpsrld', 'vpsrld $1, %zmm{z}, %zmm{z}', 'Int32 logical right shift by immediate'),
    ('vpsrad', 'vpsrad $1, %zmm{z}, %zmm{z}', 'Int32 arithmetic right shift by immediate'),
    ('vpandd', 'vpandd %zmm31, %zmm{z}, %zmm{z}', 'Int32 bitwise AND'),
)
MEMORY = (
    ('vpmadd231d', 'vpmadd231d {m}, %zmm31, %zmm{z}', 'Int32 multiply-add, eight accumulators'),
    ('vpmulhud', 'vpmulhud {m}, %zmm31, %zmm{z}', 'Uint32 multiply high'),
    ('vpandd', 'vpandd {m}, %zmm31, %zmm{z}', 'Int32 AND'),
    ('vpsrld', 'vpsrld $1, {m}, %zmm{z}', 'Int32 logical shift'),
    ('vpsrad', 'vpsrad $1, {m}, %zmm{z}', 'Int32 arithmetic shift'),
)
CONVERSIONS = ('full', 'uint8', 'sint8', '1to16')


def register(add):
    for name, insn, description in REGISTER:
        for mode in ('lat', 'rt'):
            body = '\n'.join(insn.format(z=i % 8 if mode == 'rt' else 0) for i in range(32))
            add('x1.%s.reg.%s' % (name, mode), body, description + (
                '; one dependent chain' if mode == 'lat' else '; eight independent destinations'))
    for name, insn, description in MEMORY:
        for conv in CONVERSIONS:
            body = '\n'.join(insn.format(
                m='%d(%%rsi)' % (64 * (i % 8)) + ('' if conv == 'full' else '{%s}' % conv),
                z=i % 8) for i in range(32))
            add('x1.%s.mem_%s.rt' % (name, conv), body,
                description + '; folded memory operand, ' +
                ('no conversion' if conv == 'full' else conv + ' up-conversion') +
                '; eight destinations, 64-byte aligned L1-hot loads')
    add('x1.mix.fma_imad.rt', '\n'.join(
        ('vfmadd231ps %%zmm31, %%zmm31, %%zmm%d' if i % 2 == 0 else
         'vpmadd231d %%zmm31, %%zmm31, %%zmm%d') % (i // 2 % 8 + (0 if i % 2 == 0 else 8))
        for i in range(32)),
        'Alternating vfmadd231ps and vpmadd231d, eight registers each; ticks per instruction')
