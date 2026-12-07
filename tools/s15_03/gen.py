"""S15-03 generators: G07 branch family and E02 pair bodies (K1OM assembly), plus the table the driver uses.

Host only. Nothing here starts a card job.  E02 candidate encodings (eligible vs one forbidden) follow
the limits recorded in docs/research/s12-14-model-audit.md row B03 (R02 p.56: reported, Doc only):
eligible = short form (disp8 / no immediate with displacement); forbidden = disp32 (+imm32 for a scalar store).
"""

PAIRS = 32          # pairs per loop iteration (64 instructions) so the loop overhead is about 3 percent
ORDERS = ('AB', 'BA', 'AA', 'BB')


def branch_source():
    """Same generated family as S12-12 (64 conditional branch sites, one jump each; gap = target spacing)."""
    lines = ['.text']
    for gap in (0, 64, 1024):
        for offset in (0, 16):
            name = 'branches_%d_%d' % (gap, offset)
            lines += ['.p2align 6', '.rept %d' % offset, 'nop', '.endr',
                      '.globl ' + name, '.type ' + name + ',@function', name + ':', 'xorl %eax,%eax']
            for i in range(64):
                label = '.L%s_%d' % (name, i)
                lines += ['testb $1,%d(%%rdi)' % i, 'jz ' + label,
                          'incl %eax', label + ':', 'jmp ' + label + '_next']
                if gap:
                    lines += ['.balign %d' % gap]
                lines += [label + '_next:']
            lines += ['ret', '.size %s,.-%s' % (name, name)]
    lines += ['.section .note.GNU-stack,"",@progbits']
    return '\n'.join(lines) + '\n'


# Buffer layout (rsi, 64-byte aligned, 32 KiB): eligible offsets stay below 4096 (disp8 or disp8*64),
# forbidden ones add BIG so they need a 32-bit displacement.  All lines stay in L1.
BIG = 8192
ALU_SRC = '%ecx'
GA = ['%eax', '%edx']          # alu destinations, which = 0
GB = ['%ebx', '%ebp']          # alu destinations, which = 1


def off(region, n, step, big):
    return region + ((n % 16) * step) + (BIG if big else 0)


def op(kind, j, which, big, uid):
    """One instruction of KIND for pair J; WHICH 0/1 picks the register set so the two slots never depend."""
    n = 2 * j + which
    if kind == 'alu':
        return 'addl %s,%s' % (ALU_SRC, (GA if which == 0 else GB)[j % 2])
    if kind == 'alud':     # reads the destination of the pair's first alu, so a dependent pair
        return 'addl %s,%%r%dd' % (GA[j % 2], 8 + (2 * (j % 2) + which))
    if kind == 'vadd':
        return 'vaddps %%zmm30,%%zmm31,%%zmm%d' % (which * 8 + j % 8)
    if kind == 'vst':
        return 'vmovaps %%zmm%d,%d(%%rsi)' % (16 + (j % 4) + 4 * which, off(0, n, 64, big))
    if kind == 'vld':
        return 'vmovaps %d(%%rsi),%%zmm%d' % (off(2048, n, 64, big), which * 8 + j % 8)
    if kind == 'vpf':
        return 'vprefetch0 %d(%%rsi)' % off(4096, n, 64, False)
    if kind == 'sst':
        if big:
            return 'movl $0x12345678,%d(%%rsi)' % off(0, n, 8, True)    # disp32 + imm32
        return 'movl %%ecx,%d(%%rsi)' % off(0, n, 8, False)
    if kind == 'fadd':
        return 'fadd %%st(0),%%st(%d)' % (1 + which * 3 + j % 3)
    if kind == 'jmp':
        return 'jmp .Lj%s_%d_%d\n.Lj%s_%d_%d:' % (uid, j, which, uid, j, which)
    raise ValueError(kind)


# case -> (A kind, B kind, kinds whose encoding is forbidden in the variant, uses x87)
CASES = {
    'ctl_alu':   ('alu', 'alu', (), False),
    'ctl_vec':   ('vadd', 'vadd', (), False),
    'ctl_dep':   ('alu', 'alud', (), False),
    'c1_vst_v':  ('vadd', 'vst', ('vst',), False),
    'c2_ld_vst': ('vld', 'vst', ('vld', 'vst'), False),
    'c3_jmp_v':  ('vadd', 'jmp', (), False),
    'c4_x87_sc': ('fadd', 'alu', (), True),
    'c5_vpf':    ('vadd', 'vpf', (), False),
    'c6_sst_alu': ('alu', 'sst', ('sst',), False),
}
FORBIDDEN_CASES = ('c1_vst_v', 'c2_ld_vst', 'c6_sst_alu')


def body(case, order, enc):
    a, b, forb, x87 = CASES[case]
    big = enc == 'forbid'
    uid = '%s_%s_%s' % (case, order, enc)
    name = 'e02_%s_%s_%s' % (case, order, enc)
    kinds = {'A': (a, 0), 'B': (b, 1)}
    slots = {'AB': (('A', 0), ('B', 1)), 'BA': (('B', 1), ('A', 0)),
             'AA': (('A', 0), ('A', 1)), 'BB': (('B', 0), ('B', 1))}[order]
    k0, k1 = (kinds[s][0] for s, _ in slots)
    out = ['.p2align 6', '.globl ' + name, '.type %s,@function' % name, name + ':',
           'pushq %rbx', 'pushq %rbp', 'vpxord %zmm30,%zmm30,%zmm30', 'vpxord %zmm31,%zmm31,%zmm31']
    if x87:
        out += ['fld1'] * 7
    out += ['.p2align 6', name + '_loop:']
    for j in range(PAIRS):
        for (slot, which), kind in zip(slots, (k0, k1)):
            out.append(op(kind, j, which, big and kind in forb, uid + '_' + slot))
    out += ['subq $1,%rdi', 'jnz ' + name + '_loop']
    if x87:
        out += ['fstp %st(0)'] * 7
    out += ['popq %rbp', 'popq %rbx', 'ret', '.size %s,.-%s' % (name, name)]
    return name, out


def e02_variants():
    v = []
    for case in CASES:
        for order in ORDERS:
            v.append((case, order, 'ok'))
        if case in FORBIDDEN_CASES:
            v += [(case, 'AB', 'forbid'), (case, 'BA', 'forbid')]
    return v


def e02_source():
    lines = ['.text']
    for case, order, enc in e02_variants():
        lines += body(case, order, enc)[1]
    lines += ['.section .note.GNU-stack,"",@progbits']
    return '\n'.join(lines) + '\n'


def e02_table():
    v = e02_variants()
    t = ['/* generated by tools/s15_03/gen.py */', 'typedef void (*e02_fn)(unsigned long, char *);']
    for case, order, enc in v:
        t.append('extern void e02_%s_%s_%s(unsigned long, char *);' % (case, order, enc))
    t.append('struct e02_entry { const char *c, *o, *e; e02_fn f; };')
    t.append('static const struct e02_entry e02_table[] = {')
    for case, order, enc in v:
        t.append('  {"%s","%s","%s",e02_%s_%s_%s},' % (case, order, enc, case, order, enc))
    t.append('};')
    t.append('static const char *const e02_cases[] = {%s};' % ','.join('"%s"' % c for c in CASES))
    return '\n'.join(t) + '\n'
