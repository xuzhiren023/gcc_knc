"""S14-54: short-row tails of unknown alignment, n = 6..13 lanes at float offsets 0, 3, 9, 13.

Two question families, same y = x + 1 rows as C6 (s8_tails.py), input at the buffer start and
output 512 bytes above, so the harness's output gate applies:

  tail.<mode>.n<N>.o<O>   mode gather: one vgatherdps retry loop, vaddps, one vscatterdps retry
                          loop (what the compiler emits today for an unknown-alignment tail).
                          mode pair: masked vloadunpackld, vloadunpackhd only when the active
                          elements reach the next 64-byte line, vaddps, masked vpackstoreld and
                          vpackstorehd under the same rule (the run-time guard is computed from the
                          address and N in general registers, as an expansion would).
                          mode pair0: the pair without the guards, which is NOT safe at a page end;
                          it is a floor for the guard cost only.
  rot.<mode>.n<N>        the same two modes (gather, pair) over 32 consecutive rows whose float
                          offsets rotate (5 i mod 16): the line-crossing guard and the gather retry
                          branch then change direction from row to row, as WRF rows of odd pitch do.
  fill.<mode>.n<N>.o<O>   store-only rows of ones (vector zero would not pass the output gate):
                          modes gather (scatter retry loop), pair (guarded packstore pair).
  zero.memset.n<N>.o<O>   memset(buf + 512 + 4*O, 0, 4*N) through a call, wrapped in a save and
                          restore of the harness registers; zero.wrapper is the same wrapper with
                          no call, to subtract.  The output gate is off for these (memset writes
                          zeros over zeros).
"""

LANES = (6, 8, 10, 13)
OFFSETS = (0, 3, 9, 13)


def guard(reg, nbytes, skip):
    # Next-line test: the elements of this access reach the next 64-byte line when the line offset
    # of the address plus the bytes read or written exceeds 64.
    return [f'movl {reg}d, %r12d', 'andl $63, %r12d', f'addl ${nbytes}, %r12d',
            'cmpl $64, %r12d', f'jbe {skip}']


def tail_body(mode, n, o):
    mask = (1 << n) - 1
    src, dst = 4 * o, 512 + 4 * o
    nb = 4 * n
    b = [f'movl ${mask}, %eax', 'kmov %eax, %k1']
    if mode == 'gather':
        b += ['vpxord %zmm0, %zmm0, %zmm0',
              f'leaq {src}(%rsi), %r11', '2:',
              'vgatherdps (%r11,%zmm30,4), %zmm0{%k1}', 'jknzd 2b, %k1',
              f'movl ${mask}, %eax', 'kmov %eax, %k1',
              'vaddps %zmm31, %zmm0, %zmm0',
              f'leaq {dst}(%rsi), %r11', '2:',
              'vscatterdps %zmm0, (%r11,%zmm30,4){%k1}', 'jknzd 2b, %k1']
    else:
        b += ['vpxord %zmm0, %zmm0, %zmm0', f'leaq {src}(%rsi), %r11',
              'vloadunpacklps (%r11), %zmm0{%k1}']
        if mode == 'pair':
            b += guard('%r11', nb, '3f')
        b += ['vloadunpackhps 64(%r11), %zmm0{%k1}']
        if mode == 'pair':
            b += ['3:']
        b += ['vaddps %zmm31, %zmm0, %zmm0', f'leaq {dst}(%rsi), %r11',
              'vpackstorelps %zmm0, (%r11){%k1}']
        if mode == 'pair':
            b += guard('%r11', nb, '4f')
        b += ['vpackstorehps %zmm0, 64(%r11){%k1}']
        if mode == 'pair':
            b += ['4:']
    return b


def register(add):
    for n in (8, 10):
        for mode in ('gather', 'pair'):
            body = []
            for i in range(32):
                body += tail_body(mode, n, (5 * i) % 16)
            add(f'rot.{mode}.n{n}', chr(10).join(body),
                f'32 rows of y = x + 1 over {n} floats at rotating float offsets; {mode} lowering',
                repeat=1, unit=0, verify_start=0, verify_length=15 + n)
    for n in LANES:
        for o in OFFSETS:
            mask = (1 << n) - 1
            src, dst = 4 * o, 512 + 4 * o
            nb = 4 * n
            common = [f'movl ${mask}, %eax', 'kmov %eax, %k1']
            for mode in ('gather', 'pair', 'pair0'):
                add(f'tail.{mode}.n{n}.o{o}', chr(10).join(tail_body(mode, n, o)),
                    f'y = x + 1 over {n} floats at float offset {o}; {mode} lowering',
                    setup='', finish='', repeat=32, unit=0, verify_start=o, verify_length=n)
            for mode in ('gather', 'pair'):
                b = list(common) + ['vmovaps %zmm31, %zmm0', f'leaq {dst}(%rsi), %r11']
                if mode == 'gather':
                    b += ['2:', 'vscatterdps %zmm0, (%r11,%zmm30,4){%k1}', 'jknzd 2b, %k1']
                else:
                    b += ['vpackstorelps %zmm0, (%r11){%k1}'] + guard('%r11', nb, '4f') + [
                        'vpackstorehps %zmm0, 64(%r11){%k1}', '4:']
                add(f'fill.{mode}.n{n}.o{o}', '\n'.join(b),
                    f'store of ones to {n} floats at float offset {o}; {mode} lowering',
                    repeat=32, unit=0, verify_start=o, verify_length=n)
            wrap = ['movq %rdi, 1000(%rsp)', 'movq %rsi, 1008(%rsp)', 'movq %rdx, 1016(%rsp)',
                    'movq %rcx, 992(%rsp)']
            unwrap = ['movq 1000(%rsp), %rdi', 'movq 1008(%rsp), %rsi', 'movq 1016(%rsp), %rdx',
                      'movq 992(%rsp), %rcx', 'vmovaps ones(%rip), %zmm31',
                      'vmovdqa32 indices(%rip), %zmm30', 'movl $65535, %eax', 'kmov %eax, %k1',
                      'movq $1, %r8', 'movq $1, %r9', 'movq $1, %r10']
            call = ['movq %rsi, %rdi', f'addq ${dst}, %rdi', 'xorl %esi, %esi',
                    f'movl ${nb}, %edx', 'call memset']
            add(f'zero.memset.n{n}.o{o}', '\n'.join(wrap + call + unwrap),
                f'memset of {nb} bytes at float offset {o} through a call, with register '
                f'save and restore (subtract zero.wrapper)', repeat=32, unit=0)
    add('zero.wrapper', '\n'.join(['movq %rdi, 1000(%rsp)', 'movq %rsi, 1008(%rsp)',
                                  'movq %rdx, 1016(%rsp)', 'movq %rcx, 992(%rsp)',
                                  'movq %rsi, %rdi', 'addq $512, %rdi', 'xorl %esi, %esi',
                                  'movl $32, %edx',
                                  'movq 1000(%rsp), %rdi', 'movq 1008(%rsp), %rsi',
                                  'movq 1016(%rsp), %rdx', 'movq 992(%rsp), %rcx',
                                  'vmovaps ones(%rip), %zmm31', 'vmovdqa32 indices(%rip), %zmm30',
                                  'movl $65535, %eax', 'kmov %eax, %k1', 'movq $1, %r8',
                                  'movq $1, %r9', 'movq $1, %r10']),
        'the memset wrapper without the call', repeat=32, unit=0)
