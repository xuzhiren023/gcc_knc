"""Emit the hand IMCI loops and their C dispatch table into the build directory.

Operand semantics verified in R27 (early specification), ch. 6, pp. 124, 297-310,
367-369, 393-398, 423-425, 463-465, 480-481, 598-609, 624 and 641-656.
The loop, validation and sweep designs are local to this experiment.
"""
from pathlib import Path
import sys

out = Path(sys.argv[1])
code, table = [], []
reduce = {'READ', 'STRIDE', 'RANDOM', 'CLUSTER', 'DOUBLE_GATHER'}
indexed = {'RANDOM', 'CLUSTER', 'DOUBLE_GATHER', 'SCATTER', 'HIST'}
stores = {'WRITE', 'COPY', 'TRIAD', 'RMW', 'STENCIL3', 'STENCIL5', 'COLUMN'}


def body(op, arg, method, near, far, unroll, store):
    # SysV arguments x, b, y, indices, iterations remaining, reduction output.
    emit = code.append
    dp = op == 'DOUBLE_GATHER'
    lanes = 8 if dp else 16
    step = arg if op == 'STRIDE' else 64 if op == 'COLUMN' else 1
    xb = lanes * 4 * step if op not in indexed | {'WRITE'} else 0
    ib = lanes * 4 if op in indexed else 0
    yb = 64 if op in stores else 0
    bb = 64 if op == 'TRIAD' else 0
    if method == 'tile':
        # Keep 16 input rows hot while visiting 64 columns. The caller passes
        # rows in r8. Each destination column is rows*4 bytes from its sibling.
        emit('lea (,%r8,4), %rcx\nvmovaps lane64(%rip), %zmm5')
        emit('1: mov %rdx, %rsi\nxor %eax, %eax\n2: lea (%rdi,%rax,4), %r10')
        emit('kxnor %k1, %k1\n3: vgatherdps (%r10,%zmm5,4), %zmm4{%k1}\nkortest %k1, %k1\njnz 3b')
        emit(f'{store} %zmm4, (%rsi)\nadd %rcx, %rsi\ninc %eax\ncmp $64, %eax\njb 2b')
        emit('add $4096, %rdi\nadd $64, %rdx\nsub $16, %r8\njnz 1b')
        if store == 'vmovnrngoaps':
            emit('lock addl $0, (%rsp)')
        emit('ret')
        return

    def pair(addr, offset, reg, load):
        low, high = ('vloadunpacklps', 'vloadunpackhps') if load else ('vpackstorelps', 'vpackstorehps')
        for ins, disp in ((low, offset), (high, offset+64)):
            mem = f'{disp}({addr})'
            emit(f'{ins} {mem}, {reg}' if load else f'{ins} {reg}, {mem}')

    def complete(instruction, mask):
        emit(f'3: {instruction}\nkortest {mask}, {mask}\njnz 3b')

    def indirect(ins, base, reg, scatter=False):
        emit('kxnor %k1, %k1')
        addr = f'({base},%zmm5,{8 if dp else 4})'
        operands = f'{reg}, {addr}{{%k1}}' if scatter else f'{addr}, {reg}{{%k1}}'
        complete(f'{ins} {operands}', '%k1')

    for chain in range(unroll):
        emit(f'vpxord %zmm{chain}, %zmm{chain}, %zmm{chain}')
    if op in {'WRITE', 'SCATTER', 'HIST'}:
        const = 'one' if op == 'HIST' else 'value'
        emit(f'vpbroadcastd {const}(%rip), %zmm9')
    if op == 'HIST':
        emit('vmovaps lane1(%rip), %zmm7')
    if op in {'COLUMN', 'STRIDE'}:
        emit(f'vmovaps lane{step}(%rip), %zmm8')
    emit('1:')
    for level, dist in ((1, far), (0, near)):
        if not dist:
            continue
        hint = 'vprefetchnta' if method == 'nta' and not level else f'vprefetch{level}'
        emit(f'cmp ${(dist+unroll)*lanes}, %r8\njb 2f')
        for group in range(dist, dist+unroll):
            if ib:
                emit(f'{hint} {group*ib}(%rcx)')
                if method != 'idx':
                    if dp:
                        pair('%rcx', group*ib, '%zmm6', True)
                        emit('mov $255, %eax\nkmov %eax, %k2')
                    else:
                        emit(f'vmovaps {group*ib}(%rcx), %zmm6\nkxnor %k2, %k2')
                    write = op in {'SCATTER', 'HIST'}
                    pf = 'vscatterpf' if write else 'vgatherpf'
                    addr = f'({"%rdx" if write else "%rdi"},%zmm6,{8 if dp else 4})'
                    complete(f'{pf}{level}dps {addr}{{%k2}}', '%k2')
            else:
                for size, reg in ((xb, '%rdi'), (bb, '%rsi'), (yb if op in {'WRITE','RMW'} else 0, '%rdx')):
                    # A strided vector can skip entire lines between lanes.
                    pitch = max(64, step*4) if reg == '%rdi' else 64
                    for offset in range(0, size, pitch):
                        emit(f'{hint} {group*size+offset}({reg})')
        emit('2:')
    for j in range(unroll):
        off = j*64
        acc = f'%zmm{j}'
        if ib:
            if dp:
                pair('%rcx', j*ib, '%zmm5', True)
            else:
                emit(f'vmovaps {j*ib}(%rcx), %zmm5')
        if op in {'READ', 'COPY', 'TRIAD', 'RMW', 'STENCIL3', 'STENCIL5'}:
            if method == 'fold':
                emit(f'vpaddd {off}(%rdi), {acc}, {acc}')
            elif method == 'pack':
                pair('%rdi', off, '%zmm4', True)
            else:
                emit(f'vmovaps {off}(%rdi), %zmm4')
        if op == 'STRIDE' and method == 'line':
            for part in range(step):
                group = 16//step
                mask = ((1 << group)-1) << (group*part)
                emit(f'mov ${mask}, %eax\nkmov %eax, %k2')
                emit(f'vpermd {j*xb+64*part}(%rdi), %zmm8, %zmm4{{%k2}}')
        elif op in {'COLUMN', 'STRIDE'}:
            emit(f'lea {j*xb}(%rdi), %r10\nvmovaps %zmm8, %zmm5')
            indirect('vgatherdps', '%r10', '%zmm4')
        if op == 'CLUSTER' and method == 'line':
            for k in range(0, 16, min(arg, 16)):
                emit(f'mov {off+4*k}(%rcx), %eax\nand $-16, %eax')
                mask = ((1 << min(arg, 16))-1) << k
                emit(f'mov ${mask}, %r10d\nkmov %r10d, %k2')
                emit('vpermd (%rdi,%rax,4), %zmm5, %zmm4{%k2}')
        elif op in {'CLUSTER', 'RANDOM', 'DOUBLE_GATHER', 'HIST'}:
            indirect('vgatherdpd' if dp else 'vgatherdps', '%rdx' if op == 'HIST' else '%rdi', '%zmm4')
        if op in reduce and method != 'fold':
            emit(f'vpaddd %zmm4, {acc}, {acc}')
        if op == 'TRIAD':
            emit(f'vmovaps {off}(%rsi), %zmm6\nvaddps %zmm6, %zmm6, %zmm6\nvaddps %zmm6, %zmm4, %zmm4')
        if op == 'RMW':
            emit(f'vpaddd {off}(%rdx), %zmm4, %zmm4')
        if op in {'STENCIL3', 'STENCIL5'}:
            if method == 'align':
                emit(f'vmovaps {off-64}(%rdi), %zmm7\nvmovaps %zmm4, %zmm8\nvmovaps {off+64}(%rdi), %zmm9')
            for delta in ([-4, 4] if op == 'STENCIL3' else [-8, -4, 4, 8]):
                if method == 'align':
                    regs = '%zmm7, %zmm8' if delta < 0 else '%zmm8, %zmm9'
                    emit(f'valignd ${(delta//4)%16}, {regs}, %zmm6')
                else:
                    pair('%rdi', off+delta, '%zmm6', True)
                emit('vpaddd %zmm6, %zmm4, %zmm4')
        if op == 'SCATTER':
            indirect('vscatterdps', '%rdx', '%zmm9', True)
        if op == 'HIST':
            # One lane per key survives the tag scatter. Restore old+1 once
            # per key, then credit every other lane. Shards own their bins.
            indirect('vscatterdps', '%rdx', '%zmm7', True)
            indirect('vgatherdps', '%rdx', '%zmm6')
            emit('vpaddd %zmm9, %zmm4, %zmm4')
            indirect('vscatterdps', '%rdx', '%zmm4', True)
            emit('vpcmpneqd %zmm7, %zmm6, %k2\nkmov %k2, %eax\ntest %eax, %eax\njz 5f')
            emit(f'4: bsf %eax, %r10d\nbtr %r10d, %eax\nmov {off}(%rcx,%r10,4), %r11d')
            emit('incl (%rdx,%r11,4)\ntest %eax, %eax\njnz 4b\n5:')
        if yb:
            reg = '%zmm9' if op == 'WRITE' else '%zmm4'
            if method == 'pack':
                pair('%rdx', off, reg, False)
            else:
                emit(f'{store} {reg}, {off}(%rdx)')
        if method == 'evict':
            emit(f'clevict0 {off}(%rdi)')
    for size, reg in ((xb, '%rdi'), (bb, '%rsi'), (yb, '%rdx'), (ib, '%rcx')):
        if size:
            emit(f'add ${unroll*size}, {reg}')
    emit(f'sub ${unroll*lanes}, %r8\njnz 1b')
    if store == 'vmovnrngoaps':
        emit('lock addl $0, (%rsp)')
    if op in reduce:
        for j in range(1, unroll):
            emit(f'vpaddd %zmm{j}, %zmm0, %zmm0')
        emit('vmovaps %zmm0, (%r9)')
    emit('ret')


def generate(op, arg):
    seen = {}

    def add(method='base', near=0, far=0, u=1, st='vmovaps', parent=-1):
        spec = (method, near, far, u, st)
        if spec in seen:
            return seen[spec]
        i = seen[spec] = len(table)
        name = f'mr_{i}'
        code.extend(['.text', '.p2align 5', f'.globl {name}', f'.type {name},@function', name+':'])
        body(op, arg, *spec)
        code.append(f'.size {name},.-{name}')
        table.append((op, arg, '-'.join(map(str, spec)), parent, name))
        return i

    add()
    if op == 'READ':
        add('fold')
        add('fold', 16, 64, 4)
    if op == 'STRIDE' and arg <= 4:
        add('line')
    if op.startswith('STENCIL'):
        add('align')
        add('align', 8, 32, 4, 'vmovnrngoaps')
    if op == 'COLUMN':
        add('tile')
        add('tile', st='vmovnrngoaps')
        add('tile', st='vmovnraps')
    for method in (['base', 'idx'] if op in indexed else ['base', 'nta']):
        for near, far in ((4, 0), (0, 16), (8, 32)):
            p = add(method, near, far)
            for scale in (0.5, 2):
                add(method, int(near*scale), int(far*scale), parent=p)
    if op != 'COLUMN':
        add(u=4)
        add(near=8, far=32, u=4)
    if op in {'READ', 'WRITE', 'COPY', 'TRIAD', 'RMW'}:
        add('pack')
    if op in {'READ', 'COPY'}:
        add('evict')
    if op == 'CLUSTER':
        add('line')
        add('line', 8, 32)
    if op in stores:
        for st in ('vmovnraps', 'vmovnrngoaps'):
            p = add(st=st)
            add(near=8, far=32, st=st)
            if op != 'COLUMN':
                add(u=4, st=st, parent=p)
    for (method, near, far, u, st), p in list(seen.items()):
        if table[p][3] < 0 and method != 'tile':
            if op == 'COLUMN':
                add(method, near+2, far, u, st, p)
            else:
                add(method, near, far, 2, st, p)


for op in ('READ','WRITE','COPY','TRIAD','RMW','STRIDE','RANDOM','CLUSTER','DOUBLE_GATHER',
           'SCATTER','HIST','STENCIL3','STENCIL5','COLUMN'):
    for arg in {'STRIDE': (2,4,16,64), 'CLUSTER': (4,8,16,32)}.get(op, (1,)):
        generate(op, arg)
code.extend(['.section .rodata', 'value: .long 0x471abcde', 'one: .long 1'])
for step in (1,2,4,16,64):
    code.extend(['.p2align 6', f'lane{step}: .long '+','.join(str(i*step) for i in range(16))])
code.append('.section .note.GNU-stack,"",@progbits')
(out/'hand.s').write_text('\n'.join(code)+'\n')
(out/'recipes.h').write_text(''.join(f'extern body {r[-1]};\n' for r in table)
    + 'static const struct recipe recipes[] = {\n'
    + ''.join('{%s,%d,"%s",%d,%s},\n' % r for r in table) + '};\n')
