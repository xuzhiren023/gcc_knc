#!/usr/bin/env python3
"""S14-07: which functions did LTO change? Compare two `objdump -d --no-show-raw-insn` texts.

usage: fndiff.py A.dis B.dis [hot-function-regex ...]
Per function name (LTO's .lto_priv.N suffix removed): unchanged (opcode mix within 2% of A's
instruction count, so register renaming and reordering do not count), changed, only in A (inlined
away or removed), only in B (clones such as .constprop/.isra/.part). Prints byte totals and the
named hot functions' status.
"""
import re
import sys
from collections import Counter

FUNC = re.compile(r'^([0-9a-f]+) <(.+)>:$')
INSN = re.compile(r'^\s*([0-9a-f]+):\s+(.*)$')


def load(path):
    funcs, cur, start, last = {}, None, 0, 0
    for line in open(path, errors='replace'):
        line = line.rstrip('\n')
        m = FUNC.match(line)
        if m:
            cur, start = re.sub(r'\.lto_priv\.\d+', '', m[2]), int(m[1], 16)
            funcs[cur] = dict(code=[], start=start, size=0)
            continue
        m = INSN.match(line)
        if m and cur:
            text = re.sub(r'\b0x[0-9a-f]+\b|\b[0-9a-f]{6,}\b', 'N', m[2])
            text = re.sub(r'<[^>]*>', '<>', text)
            funcs[cur]['code'].append(' '.join(text.split()))
            funcs[cur]['size'] = int(m[1], 16) - start + 1
    for f in funcs.values():
        while f['code'] and f['code'][-1].startswith(('xchg %ax,%ax', 'nop', 'data16')):
            f['code'].pop()
    return funcs


def material(fa, fb):
    """Opcode-histogram distance over A's instruction count: register renaming and
    reordering score 0; added or removed instructions count."""
    ha, hb = Counter(c.split()[0] for c in fa['code'] if c), Counter(c.split()[0] for c in fb['code'] if c)
    return sum(((ha - hb) + (hb - ha)).values()) / max(len(fa['code']), 1)


def main():
    a, b = load(sys.argv[1]), load(sys.argv[2])
    hot = [re.compile(p) for p in sys.argv[3:]]
    plt = lambda n: '@plt' in n or n.startswith(('_init', '_fini', '_start', '__libc_csu', 'deregister',
                                                     'register_tm', '__do_global', 'frame_dummy'))
    same = sum(f['size'] for n, f in a.items() if not plt(n) and n in b and material(f, b[n]) <= 0.02)
    changed = [(f['size'], n) for n, f in a.items() if not plt(n) and n in b and material(f, b[n]) > 0.02]
    gone = [(f['size'], n) for n, f in a.items() if not plt(n) and n not in b]
    new = [(f['size'], n) for n, f in b.items() if not plt(n) and n not in a]
    total = sum(f['size'] for n, f in a.items() if not plt(n))
    print('A bytes %d: unchanged (opcode mix within 2%%) %d (%.0f%%), changed %d, only in A %d; only in B %d bytes in %d functions'
          % (total, same, 100.0 * same / max(total, 1), sum(s for s, _ in changed),
             sum(s for s, _ in gone), sum(s for s, _ in new), len(new)))
    for rx in hot:
        for name in sorted(set(a) | set(b)):
            if rx.search(name):
                state = ('changed %.0f%%' % (100 * material(a[name], b[name])) if name in a and name in b
                         else 'only in A' if name in a else 'only in B')
                print('  hot %s: %s (A %s B %s insns)' % (name, state, len(a[name]['code']) if name in a else '-',
                                                       len(b[name]['code']) if name in b else '-'))
    for size, name in sorted(changed, reverse=True)[:8]:
        print('  changed %6d %s' % (size, name))
    for size, name in sorted(gone, reverse=True)[:6]:
        print('  only-A  %6d %s' % (size, name))
    for size, name in sorted(new, reverse=True)[:6]:
        print('  only-B  %6d %s' % (size, name))


if __name__ == '__main__':
    main()
