"""S15-12: knc-twin init files for the three histogram forms (tools/s15_12/hist.c).
Keys: N uniform random ints in [0, BINS) (the NPB-IS key-population shape: 512 keys per bucket, L1 table) or
BINS=10 (the NPB-EP annulus tally shape). Expected tables come from a host count, not from the twin."""
import json
import random
import struct
import sys
from pathlib import Path

OUT = Path(sys.argv[1])
N = 2048
H, IDX, TAG = 0x100000, 0x200000, 0x300000


def write(name, bins, seed=1215):
    rnd = random.Random(seed)
    keys = [rnd.randrange(bins) for _ in range(N)]
    (OUT / ('keys-%d.bin' % bins)).write_bytes(struct.pack('<%di' % N, *keys))
    count = [keys.count(b) for b in range(bins)]
    priv = [0] * (bins * 16)
    for i, k in enumerate(keys):
        priv[k * 16 + i % 16] += 1
    keymem = {'addr': hex(IDX), 'file': 'keys-%d.bin' % bins}
    unit = {'name': 'key', 'count': N}
    for form, regs, mem, exp in (
            ('scalar', {'rdi': hex(H), 'rsi': hex(IDX), 'rdx': N}, [{'addr': hex(H), 'i32': [0] * bins}],
             [{'addr': hex(H), 'i32': count}]),
            ('priv', {'rdi': hex(H), 'rsi': hex(IDX), 'rdx': N}, [{'addr': hex(H), 'i32': [0] * (bins * 16)}],
             [{'addr': hex(H), 'i32': priv}]),
            ('sgc', {'rdi': hex(H), 'rsi': hex(TAG), 'rdx': hex(IDX), 'rcx': N},
             [{'addr': hex(H), 'i32': [0] * bins}, {'addr': hex(TAG), 'i32': [0] * bins}],
             [{'addr': hex(H), 'i32': count}])):
        regs = dict(regs, zmm3={'u32': [0] * 16}, zmm5={'u32': [0] * 16})  # merged-into gather destinations
        # the adapter places hist.c's iota and ones at these addresses; --init replaces its memory list
        consts = [{'addr': '0x10000000', 'i32': list(range(16))}, {'addr': '0x10000040', 'i32': [1] * 16}]
        init = {'init': {'registers': regs, 'memory': mem + [keymem] + consts}, 'expected': {'memory': exp},
                'unit_of_work': unit}
        (OUT / ('%s-%s-%d.json' % (name, form, bins))).write_text(json.dumps(init))


for bins in (512, 10):
    write('init', bins)
