"""S15-22 concept checks: reduced kernels before/after each top idea on knc-twin 0.4 (card-7120-measured).

Usage: python docs/research/s15-22-twin-checks.py <scratch dir>   (KNC_TWIN_SCRIPTS overrides ../knc-twin/scripts)
Hand-written GAS, not compiler output; every result is an unvalidated_scenario_estimate. Expected outputs are
computed here on the host (exact integer LCG, exact double y+a*x), so the twin also checks function.
"""
import json, os, subprocess, sys

OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), 's15-22-twin')
TWIN = os.environ.get('KNC_TWIN_SCRIPTS', os.path.join(os.path.dirname(os.path.abspath(__file__)), '../../../knc-twin/scripts'))
PY = sys.executable
POL = {"rounding": "rn", "ftz": False, "daz": False, "nan_compare": "bits"}
L1 = {"memory": {"type": "fixed_level", "level": "l1"}, "branch": {"type": "all_predicted"}}

M46 = (1 << 46) - 1
A = 1220703125          # 5^13, the NPB multiplier
SEED = 271828183


def lcg(x, n):
    out = []
    for _ in range(n):
        x = (x * A) & M46
        out.append(x)
    return out


def run(d, spec, c):
    kj = os.path.join(d, 'k%d.json' % c)
    sp = os.path.join(d, 'spec%d.json' % c)
    json.dump(spec, open(sp, 'w'), indent=1)
    r = subprocess.run([PY, os.path.join(TWIN, 'from_gcc_s.py'), os.path.join(d, 'k.s'), '--loop', spec['loop']['label'],
                        '--spec', sp, '--contexts', str(c), '--out', kj, '--report', os.path.join(d, 'conv%d.json' % c)],
                       capture_output=True, text=True)
    if r.returncode:
        return ('convert failed', r.stdout[-400:])
    if spec.get('calls'):  # --spec does not carry costed stubs
        k = json.load(open(kj)); k['calls'] = spec['calls']; json.dump(k, open(kj, 'w'), indent=1)
    out = os.path.join(d, 'sim%d' % c)
    subprocess.run([PY, os.path.join(TWIN, 'knc_twin.py'), 'simulate', kj, '--profile', 'card-7120-measured',
                    '--out', out, '--force'], capture_output=True, text=True)
    res = json.load(open(os.path.join(out, 'result.json')))
    pr = res.get('prediction') or {}
    return (res.get('status'), (pr.get('result_class') or {}).get('class'), pr.get('predicted_cycles_per_unit'),
            pr.get('functional_exactness'),
            [(x.get('constraint'), x.get('context_cycles')) for x in (res.get('limiting_constraints') or [])][:3],
            res.get('message') if res.get('status') != 'ok' else '')


def four(spec, regs):
    """Four contexts, each on its own copy of the buffers (the functional model refuses shared stores)."""
    s = json.loads(json.dumps(spec))
    off = 0x1000000
    s['stream_init'] = [{"registers": {r: hex(int(spec['init']['registers'][r], 16) + c * off) for r in regs}}
                        for c in range(4)]
    for r in regs:
        s['init']['registers'].pop(r)
    shift = lambda blocks: [dict(b, addr=hex(int(b['addr'], 16) + c * off)) for c in range(4) for b in blocks]
    s['expected']['memory'] = shift(spec['expected']['memory'])
    if spec['init'].get('memory'):
        s['init']['memory'] = shift(spec['init']['memory'])
    s['unit_of_work'] = dict(spec['unit_of_work'], count=spec['unit_of_work']['count'] * 4)
    return s


def write(name, asm, spec, regs=None):
    d = os.path.join(OUT, name)
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, 'k.s'), 'w') as f:
        f.write(asm)
    print(name, '1 ctx', run(d, spec, 1))
    if regs:
        print(name, '4 ctx', run(d, four(spec, regs), 4))


N = 256  # elements per context
# ---- D2: LCG mod 2^46, scalar (the randi8 shape) ----
xs = lcg(SEED, N)
asm = """\t.text
.Llcg:
\timulq %rbx, %rax
\tandq %rdx, %rax
\tmovq %rax, (%rdi,%rcx,8)
\taddq $1, %rcx
\tcmpq %rsi, %rcx
\tjne .Llcg
"""
spec = {"name": "lcg46_scalar", "unit_of_work": {"description": "one 46-bit LCG state", "count": N},
        "numerical_policy": POL, "scenario": L1, "loop": {"label": ".Llcg", "trip_count": N},
        "init": {"registers": {"rax": SEED, "rbx": A, "rdx": M46, "rcx": 0, "rsi": N, "rdi": "0x100000"}},
        "expected": {"memory": [{"addr": "0x100000", "u64": xs}]}, "memory_default": 0}
write('d2_lcg46_scalar', asm, spec, ['rdi'])

# ---- D2: LCG mod 2^46, 16 lanes, jump-ahead by a^16, state in two 32-bit limbs (lo, hi < 2^14) ----
A16 = pow(A, 16, 1 << 46)
inv = pow(A, -1, 1 << 46)
start = [(SEED * pow(inv, 15 - j, 1 << 46)) & M46 for j in range(16)]   # x_{j-15}
assert all(lcg(start[j], 15 - j)[-1] == SEED for j in range(15))
lo0 = [s & 0xffffffff for s in start]
hi0 = [s >> 32 for s in start]
asm = """\t.text
.Lv:
\tvpmulhud %zmm2, %zmm0, %zmm5
\tvpmulld %zmm3, %zmm0, %zmm6
\tvpmulld %zmm2, %zmm1, %zmm7
\tvpmulld %zmm2, %zmm0, %zmm0
\tvpaddd %zmm6, %zmm5, %zmm5
\tvpaddd %zmm7, %zmm5, %zmm5
\tvpandd %zmm4, %zmm5, %zmm1
\tvmovdqa32 %zmm0, (%rdi,%rcx,4)
\tvmovdqa32 %zmm1, (%rsi,%rcx,4)
\taddq $16, %rcx
\tcmpq %rdx, %rcx
\tjne .Lv
"""
spec = {"name": "lcg46_vec16", "unit_of_work": {"description": "one 46-bit LCG state", "count": N},
        "numerical_policy": POL, "scenario": L1, "loop": {"label": ".Lv", "trip_count": N // 16},
        "init": {"registers": {"zmm0": {"u32": lo0}, "zmm1": {"u32": hi0},
                               "zmm2": {"u32_broadcast": A16 & 0xffffffff}, "zmm3": {"u32_broadcast": A16 >> 32},
                               "zmm4": {"u32_broadcast": 0x3fff}, "rcx": 0, "rdx": N,
                               "rdi": "0x100000", "rsi": "0x200000"}},
        "expected": {"memory": [{"addr": "0x100000", "u32": [x & 0xffffffff for x in xs]},
                                {"addr": "0x200000", "u32": [x >> 32 for x in xs]}]}, "memory_default": 0}
write('d2_lcg46_vec16', asm, spec, ['rdi', 'rsi'])

# ---- D3: y[i] += a*x[i], doubles, unrolled by 2; before = loads of the second half wait behind the first store
#      (x and y may alias), after = both loads hoisted above the stores (alias proven) ----
xv = [float(i % 7) for i in range(N)]
yv = [float(i % 5) for i in range(N)]
av = 2.0
exp_y = [yv[i] + av * xv[i] for i in range(N)]
common = {"unit_of_work": {"description": "one double of y += a*x", "count": N}, "numerical_policy": POL,
          "scenario": L1, "memory_default": 0,
          "init": {"registers": {"zmm2": {"f64_broadcast": av}, "rcx": 0, "rdx": N, "rax": "0x100000", "rbx": "0x200000"},
                   "memory": [{"addr": "0x100000", "f64": xv}, {"addr": "0x200000", "f64": yv}]},
          "expected": {"memory": [{"addr": "0x200000", "f64": exp_y}]}}
before = """\t.text
.La:
\tvmovapd (%rbx,%rcx,8), %zmm1
\tvfmadd231pd (%rax,%rcx,8), %zmm2, %zmm1
\tvmovapd %zmm1, (%rbx,%rcx,8)
\tvmovapd 64(%rbx,%rcx,8), %zmm4
\tvfmadd231pd 64(%rax,%rcx,8), %zmm2, %zmm4
\tvmovapd %zmm4, 64(%rbx,%rcx,8)
\taddq $16, %rcx
\tcmpq %rdx, %rcx
\tjne .La
"""
after = """\t.text
.La:
\tvmovapd (%rbx,%rcx,8), %zmm1
\tvmovapd 64(%rbx,%rcx,8), %zmm4
\tvfmadd231pd (%rax,%rcx,8), %zmm2, %zmm1
\tvfmadd231pd 64(%rax,%rcx,8), %zmm2, %zmm4
\tvmovapd %zmm1, (%rbx,%rcx,8)
\tvmovapd %zmm4, 64(%rbx,%rcx,8)
\taddq $16, %rcx
\tcmpq %rdx, %rcx
\tjne .La
"""
for nm, a in (('d3_axpy_mayalias', before), ('d3_axpy_noalias', after)):
    s = dict(common, name=nm, loop={"label": ".La", "trip_count": N // 16})
    write(nm, a, s, ['rax', 'rbx'])

# ---- D1: two OpenMP regions per step vs one merged region with a barrier, per thread at 240 threads.
#      Fork/join and barrier are costed stubs from S15-17 (146 us, 12 us at 1.238 GHz); the work is a vector add.
FORK = round(146e-6 * 1.238e9)
BAR = round(12e-6 * 1.238e9)
W = 1024  # doubles per thread per loop
work = """\tvmovapd (%rax,%rcx,8), %zmm0
\tvaddpd (%rbx,%rcx,8), %zmm0, %zmm0
\tvmovapd %zmm0, (%rdi,%rcx,8)
\taddq $8, %rcx
\tcmpq %rdx, %rcx
\tjne {lab}
\txorq %rcx, %rcx
"""
def regions(merged):
    s = "\t.text\n.Lstep:\n\tcall GOMP_parallel\n.Lw1:\n" + work.format(lab='.Lw1')
    s += ("\tcall GOMP_barrier\n" if merged else "\tcall GOMP_parallel\n") + ".Lw2:\n" + work.format(lab='.Lw2')
    s += "\tdecq %rsi\n\tjne .Lstep\n"
    return s
calls = {"GOMP_parallel": {"cycles": FORK, "model": "none", "status": "measured",
                           "source": "S15-17 card A/B 2026-11-19: empty region 146 us at 240 threads x 1.238 GHz"},
         "GOMP_barrier": {"cycles": BAR, "model": "none", "status": "measured",
                          "source": "S13-16/S15-17: barrier about 12 us at 240 threads x 1.238 GHz"}}
for nm, m in (('d1_two_regions', False), ('d1_merged', True)):
    s = {"name": nm, "unit_of_work": {"description": "one double of work per thread (two loops of %d per step)" % W, "count": 2 * W * 4},
         "numerical_policy": POL, "scenario": L1, "memory_default": 0, "calls": calls,
         "loop": {"label": ".Lstep", "trip_count": 4},
         "init": {"registers": {"rcx": 0, "rdx": W, "rsi": 4, "rax": "0x100000", "rbx": "0x200000", "rdi": "0x300000", "rsp": "0x7f0000"}}}
    write(nm, regions(m), s)
