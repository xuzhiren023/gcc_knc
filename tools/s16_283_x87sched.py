"""S16-283 step 3: best x87 schedule per basic block under the measured one-thread KNC model.

  python tools/s16_283_x87sched.py check                 model against the measured x87 rows (t1x)
  python tools/s16_283_x87sched.py census W [W ...]      hot blocks of S16-273 workloads (S16-149 PC samples)

Model (docs/research/s16-283-x87-schedule.md, card rows of tests/bench/knc-char/s16_283_x87.py):
one context issues every GAP=2 cycles; x87 never pairs; a non-x87 V-eligible instruction may pair with
the one before it when independent; fadd/fmul (also memory forms) 3, fdiv 39 (divider 38), fsqrt 70 (69),
fchs/fabs read late and add 1, fxch/fld st(i)/fstp st(i) are issue slots only, x87 loads 2, store to a
load of the same slot 6 (fistp 8), fcom->fnstsw 3, fnstsw->reg 5, int ALU 1, int load 3, imulq 9 and
holds x87 issue 8.  The search keeps every arithmetic, load and store (same widths, same operands,
same rounding points) and re-derives only order, fxch, dup and pop: results are bit-identical.
"""
import collections, csv, os, random, re, sys

GAP = 2
SH = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '_shared')
ARITH = re.compile(r'^f(i?)(add|sub|subr|mul|div|divr)(p?)(s|l|t|ll|q)?$')
LOAD = re.compile(r'^f(i?)ld(s|l|t|ll|q)?$')
STORE = re.compile(r'^f(i?)st(t?p?)(s|l|t|ll|q)?$')
CMP = re.compile(r'^f(u?)com(p{0,2})(s|l)?$')
R64 = {}
for n in 'abcd':
    for f in ('%%r%sx', '%%e%sx', '%%%sx', '%%%sl', '%%%sh'):
        R64[f % n] = 'r%sx' % n
for n in ('si', 'di', 'bp', 'sp'):
    for f in ('%%r%s', '%%e%s', '%%%s', '%%%sl'):
        R64[f % n] = 'r' + n
for k in range(8, 16):
    for s in ('', 'd', 'w', 'b'):
        R64['%%r%d%s' % (k, s)] = 'r%d' % k
NOFLAGS = ('mov', 'lea', 'nop', 'cvt', 'vmov', 'kmov', 'push', 'pop', 'xchg', 'bswap', 'not', 'set', 'cmov')


def operands(text):
    out, depth, cur = [], 0, ''
    for ch in text.split('#')[0].split('<')[0].strip():
        depth += ch == '(' or ch == '{'
        depth -= ch == ')' or ch == '}'
        if ch == ',' and depth == 0:
            out.append(cur.strip()); cur = ''
        else:
            cur += ch
    return [o for o in out + [cur.strip()] if o]


def regs_of(op):
    return [R64.get(r, r[1:]) for r in re.findall(r'%[a-z0-9]+', op) if not r.startswith('%st')]


class Block:
    """Symbolic execution of one straight-line block: records (timed) and real ops (search nodes)."""

    def __init__(self):
        self.stack, self.nv, self.nin, self.recs, self.ops, self.ver = [], 0, 0, [], [], collections.Counter()

    def val(self):
        self.nv += 1
        return 'v%d' % self.nv

    def st(self, i):
        while len(self.stack) <= i:
            self.stack.append('in%d' % self.nin); self.nin += 1
        return self.stack[i]

    def addr(self, op):
        return 'M:' + re.sub(r'%[a-z0-9]+', lambda m: '%s@%d' % (R64.get(m.group(0), m.group(0)), self.ver[R64.get(m.group(0), m.group(0))]), op)

    def rec(self, x87, ins=(), outs=(), real=None, **kw):
        r = dict(x87=x87, ins=list(ins), outs=list(outs), **kw)
        self.recs.append(r)
        if real is not None:
            real.update(rec=r); self.ops.append(real)
        return r

    def x87(self, m, ops):
        sti = lambda o: int(re.search(r'\((\d)\)', o).group(1)) if '(' in o else 0
        mem = [o for o in ops if not o.startswith('%')]
        if m in ('fld1', 'fldz', 'fldpi', 'fldl2e', 'fldln2'):
            v = self.val(); self.stack.insert(0, v)
            return self.rec(True, outs=[(v, 2)], real=dict(k='load', out=v, ins=[], mem=None, text=m))
        if m == 'fxch':
            i = sti(ops[0]) if ops else 1
            a, b = self.st(0), self.st(i); self.stack[0], self.stack[i] = b, a
            return self.rec(True, mech=1)
        g = LOAD.match(m)
        if g and mem:
            v, a = self.val(), self.addr(mem[0]); self.stack.insert(0, v)
            return self.rec(True, ins=[(a, 1)], outs=[(v, 2)], real=dict(k='load', out=v, ins=[], mem=a, text='%s %s' % (m, mem[0])))
        if m == 'fld':
            self.stack.insert(0, self.st(sti(ops[0])))
            return self.rec(True, mech=1)
        g = STORE.match(m)
        if g:
            pop = 'p' in g.group(2)
            if mem:
                v, a = self.st(0), self.addr(mem[0])
                if pop: self.stack.pop(0)
                lat = 8 if g.group(1) else 7 if g.group(3) == 't' else 6
                return self.rec(True, ins=[(v, 1)], outs=[(a, lat)], busy=5 if g.group(1) else 3 if g.group(3) == 't' else 0, real=dict(k='store', ins=[v], mem=a, pop_only=(g.group(1) and g.group(3) in ('ll', 'q')) or g.group(3) == 't', text=m + ' ' + mem[0]))
            i = sti(ops[0]); self.st(i)
            self.stack[i] = self.st(0)
            if pop: self.stack.pop(0)
            return self.rec(True, mech=1)
        g = ARITH.match(m)
        if g:
            name = g.group(2)
            if mem:
                a, v = self.st(0), self.val(); self.stack[0] = v
                return self.rec(True, ins=[(a, 1), (self.addr(mem[0]), 1)], outs=[(v, 39 if 'div' in name else 3)], div=38 if 'div' in name else 0,
                                real=dict(k='mop', out=v, ins=[a], mem=self.addr(mem[0]), text=m + ' ' + mem[0]))
            if not ops: ops = ['%st', '%st(1)']
            src, dst = sti(ops[0]), sti(ops[1])
            a, b, v = self.st(src), self.st(dst), self.val()
            self.stack[dst] = v
            if g.group(3): self.stack.pop(0)
            return self.rec(True, ins=[(a, 1), (b, 1)], outs=[(v, 39 if 'div' in name else 3)], div=38 if 'div' in name else 0,
                            real=dict(k='bin', out=v, ins=[b, a], text=m))
        if m in ('fchs', 'fabs', 'fsqrt', 'frndint'):
            a, v = self.st(0), self.val(); self.stack[0] = v
            if m == 'fsqrt':
                return self.rec(True, ins=[(a, 1)], outs=[(v, 70)], div=69, real=dict(k='un', out=v, ins=[a], text=m))
            return self.rec(True, ins=[(a, 0)], outs=[(v, 1)], late=1, real=dict(k='un', out=v, ins=[a], text=m))
        g = CMP.match(m)
        if g or m == 'ftst':
            ins = [self.st(0)] + ([self.st(sti(ops[0]))] if ops and not mem else [self.st(1)] if m.endswith('pp') or (not ops and m != 'ftst') else [])
            mins = [(self.addr(mem[0]), 1)] if mem else []
            pops = len(g.group(2)) if g else 0
            for _ in range(pops): self.stack.pop(0)
            return self.rec(True, ins=[(x, 1) for x in ins] + mins, outs=[('fpsw', 3)], real=dict(k='cmp', ins=ins, mem=mins[0][0] if mins else None, pops=pops, text=m))
        if m == 'fnstsw':
            return self.rec(False, ins=[('fpsw', 1)], outs=[('rax', 5)], real=dict(k='int', ins=[], text=m))
        return None

    def other(self, m, ops):
        """Integer, vector, branch; None = barrier (block split)."""
        if m.startswith(('push', 'pop', 'call', 'ret', 'leave', 'cl', 'cq', 'cw', 'cd', 'rep', 'lock', 'xchg', 'div', 'idiv', 'mul', 'syscall', 'cpuid', 'rdtsc')) or m in ('jmp', 'jmpq'):
            return None
        if m.startswith('nop') or m.startswith('data'):
            return self.rec(False, nop=1)
        mem = [o for o in ops if '(' in o and not o.startswith('%')]
        branch = m.startswith('j')
        ins, outs = [], []
        rd = set(r for o in mem for r in regs_of(o.split('{')[0]))
        dst = ops[-1] if len(ops) >= 2 and not m.startswith(('cmp', 'test', 'bt', 'ucomis')) else ops[0] if len(ops) == 1 and m.startswith(('inc', 'dec', 'neg', 'not', 'set')) else None
        for o in ops:
            if o is dst or o.startswith('$') or branch: continue
            if '(' in o: ins.append((self.addr(o), 1))
            else: rd.update(regs_of(o))
        lat = 9 if m.startswith('imul') else 4 if m.startswith('v') else 3 if mem and dst not in mem else 1
        if dst is not None:
            zero = m.startswith('xor') and len(ops) == 2 and ops[0] == ops[1]
            if not m.startswith(('mov', 'lea', 'set', 'vmov', 'kmov', 'cvt')) and not zero:
                if '(' not in dst: rd.update(regs_of(dst))
            if '(' in dst:
                if not m.startswith(('mov', 'vmov', 'vpack')): ins.append((self.addr(dst), 1))
                outs.append((self.addr(dst), 6))
            else:
                for r in regs_of(dst.split('{')[0]):
                    self.ver[r] += 1; outs.append((r, lat))
        if branch or m.startswith(('adc', 'sbb', 'set', 'cmov')): rd.add('flags')
        if not branch and not m.startswith(NOFLAGS): outs.append(('flags', 1))
        ins += [(r, 1) for r in sorted(rd)]
        v_ok = not m.startswith(('v', 'k', 'imul', 'sh', 'sa', 'ro')) and len(ops) <= 2
        r = self.rec(False, ins=ins, outs=outs, v=v_ok, branch=branch, imul=m.startswith('imul'), real=dict(k='int', text=m + ' ' + ','.join(ops)))
        return r


class Sim:
    """In-order one-context issue under the measured model; issue(r) returns the issue cycle."""

    def __init__(self):
        self.ready, self.last, self.prev, self.paired, self.div, self.fpu, self.imu, self.fin = {}, -GAP, None, False, 0, 0, 0, 0

    def dep(self, r):
        d = max([self.ready.get(k, 0) for k, w in r['ins'] if w and not (r.get('branch') and k == 'flags')] + [0])
        if r['x87'] or r.get('imul'): d = max(d, self.fpu, self.div if r.get('div') else 0, self.imu if r.get('imul') else 0)
        if r.get('branch'): d = max(d, self.ready.get('flags', 0) - 1)
        return d

    def issue(self, r):
        if r.get('nop'): return self.last
        d, prev, last = self.dep(r), self.prev, self.last
        if (prev is not None and not self.paired and not r['x87'] and not prev['x87'] and r.get('v') and d <= last
                and not (set(k for k, _ in r['ins']) & set(k for k, _ in prev['outs']) - ({'flags'} if r.get('branch') else set()))):
            t, self.paired = last, True
        else:
            t, self.paired = max(last + GAP, d), False
        for k, lat in r['outs']:
            src = max([self.ready.get(x, 0) for x, _ in r['ins']] + [t]) if r.get('late') else t
            self.ready[k] = src + lat
            if not k.startswith('M:'): self.fin = max(self.fin, self.ready[k])
        if r.get('div'): self.div = t + r['div']
        if r.get('imul'): self.fpu, self.imu = t + 8, t + 9
        if r.get('busy'): self.fpu = max(self.fpu, t + r['busy'])
        self.last, self.prev = t, r
        return t

    def end(self):
        return max(self.last + GAP, self.fin)


def simulate(recs):
    sim = Sim()
    for r in recs: sim.issue(r)
    return sim.end()


def parse(lines):
    """lines: (mnemonic, operand text). Returns segments: lists of Blocks split at barriers."""
    segs, b = [], Block()
    for m, o in lines:
        ops = operands(o)
        r = b.x87(m, ops) if m.startswith('f') else b.other(m, ops)
        if r is None:
            if b.recs: segs.append(b)
            b = Block()
            b.rec(m.startswith('f'), busy={'fldcw': 7, 'fnstcw': 2}.get(m, 0), outs=[])
            segs.append(b); b = Block()
    if b.recs: segs.append(b)
    return segs


def deps(b):
    """Search DAG over real ops: value, register, memory and order edges with latencies."""
    ops, edges = b.ops, collections.defaultdict(list)
    lastw, reads, memops = {}, collections.defaultdict(list), []
    for j, o in enumerate(ops):
        r = o['rec']
        for k, w in r['ins']:
            if k in lastw: edges[j].append((lastw[k][0], lastw[k][1]))
            reads[k].append(j)
        for k, lat in r['outs']:
            for i in reads.get(k, []):
                if i != j: edges[j].append((i, 0))
            if k in lastw: edges[j].append((lastw[k][0], 0))
            lastw[k], reads[k] = (j, lat), []
        mk = next((x for x, _ in r['ins'] + r['outs'] if x.startswith('M:')), None)
        if mk:   # unknown aliasing between different base registers: keep memory order
            wr = any(x.startswith('M:') for x, _ in r['outs'])
            base = mk.split('(')[-1].split(',')[0]
            for i, ki, wi, bi in memops:
                if (wr or wi) and ki != mk and bi != base:
                    edges[j].append((i, 0))
            memops.append((j, mk, wr, base))
        if r.get('branch'):
            edges[j] += [(i, 0) for i in range(j)]
    return edges


MECH = dict(x87=True, ins=[], outs=[], mech=1)


class Stack:
    """x87 stack arrangement for an op order: which fxch/dup/pop each op needs (reg-stack rules)."""

    def __init__(self, b):
        self.b, self.stack, self.final = b, ['in%d' % i for i in range(b.nin)], list(b.stack)
        self.uses = collections.Counter(x for o in b.ops for x in o.get('ins', []))
        for v in self.final: self.uses[v] += 1

    def plan(self, o):
        """(mechanics before the op, stack after) without changing state."""
        st, k, m, ins = list(self.stack), o['k'], 0, o.get('ins', [])
        u = {v: self.uses[v] - ins.count(v) for v in set(st) | set(ins)}

        def top(v):
            nonlocal m
            i = st.index(v)
            if i: st[0], st[i] = st[i], st[0]; m += 1

        def dup(v):
            nonlocal m
            st.insert(0, v); m += 1
        if k == 'load':
            st.insert(0, o['out'])
        elif k in ('mop', 'un'):
            a = o['ins'][0]
            dup(a) if u[a] > 0 else top(a)
            st[0] = o['out']
        elif k == 'bin':
            a, c = o['ins']
            if a == c:
                dup(a) if u[a] > 0 else top(a)
                st[0] = o['out']
            elif u[a] > 0 and u[c] > 0:
                dup(a); st[0] = o['out']
            elif u[a] > 0 or u[c] > 0:
                dying = c if u[a] > 0 else a
                if st[0] not in (a, c): top(dying)
                st[st.index(dying)] = o['out']
            else:
                if st[0] not in (a, c): top(a)
                other = c if st[0] == a else a
                st[st.index(other)] = o['out']; st.pop(0)
        elif k == 'store':
            a = o['ins'][0]
            if u[a] > 0 and o.get('pop_only'): dup(a)
            else: top(a)
            if u[a] <= 0 or o.get('pop_only'): st.pop(0)
        elif k == 'cmp':
            top(o['ins'][0])
            for x in o['ins']:
                if u[x] <= 0 and x in st:
                    if st[0] != x: m += 1
                    st.remove(x)
        for v in [v for v in st if u.get(v, self.uses[v]) <= 0 and v not in self.final]:
            st.remove(v); m += 1
        return m, st, u

    def apply(self, o):
        m, self.stack, _ = self.plan(o)
        for x in o.get('ins', []): self.uses[x] -= 1
        return [MECH] * m + [o['rec']]

    def close(self):
        """fxch needed to restore the block's live-out layout (cycles of the permutation)."""
        if sorted(self.stack) != sorted(self.final): return None
        pos = {v: i for i, v in enumerate(self.final)}
        perm, seen, fx = [pos[v] for v in self.stack], set(), 0
        for i in range(len(perm)):
            c, j, has0 = 0, i, False
            while j not in seen:
                seen.add(j); has0 |= j == 0; j = perm[j]; c += 1
            if c > 1: fx += c - 1 if has0 else c + 1
        return [MECH] * fx


def search(b, tries=200, seed=283):
    """(GCC cycles, best cycles found, lower bound). Greedy timing-aware list schedules with random ties."""
    n, gcc = len(b.ops), simulate(b.recs)
    if n == 0: return gcc, gcc, gcc
    edges, succ = deps(b), collections.defaultdict(list)
    for j, es in edges.items():
        for i, l in es: succ[i].append((j, l))
    lat = [max([l for k, l in o['rec']['outs'] if not k.startswith('M:')] + [1]) for o in b.ops]
    cp = [0] * n
    for i in reversed(range(n)):
        cp[i] = max([lat[i]] + [l + cp[j] for j, l in succ[i]])
    x87n = sum(1 for o in b.ops if o['rec']['x87'])
    lb = max(max(cp), GAP * (x87n + (n - x87n + 1) // 2), sum(o['rec'].get('div', 0) for o in b.ops))
    preds = {j: set(i for i, _ in edges[j]) for j in range(n)}
    branch = [j for j in range(n) if b.ops[j]['rec'].get('branch')]
    rnd, best, g, gd = random.Random(seed), gcc, Stack(b), []
    for o in b.ops:   # GCC-order stack depth before each op: run-ahead may only use the spare slots
        gd.append(len(g.stack)); g.apply(o)
    gd.append(len(g.stack))
    for t in range(tries):
        stk, sim, done, avail, ok = Stack(b), Sim(), set(), [j for j in range(n) if not preds[j]], True
        w = 0 if t == 0 else rnd.random() * 3
        lim, first = 8 - t % 4, 0
        win = n if t % 5 == 0 else (4, 8, 16, 32)[t % 4]
        while avail:
            cand = []
            while first in done: first += 1
            for j in avail:
                if (j in branch and len(done) < n - 1) or j >= first + win: continue
                m, st, _ = stk.plan(b.ops[j])
                if len(st) > 8 or (j != first and len(st) - gd[first] + max(gd[first:first + win + 1]) > 8): continue
                r = b.ops[j]['rec']
                est = max(sim.last + GAP * (1 + m), sim.dep(r))
                cand.append((est - 0.01 * cp[j] + w * rnd.random(), j, len(st) - len(stk.stack)))
            if not cand: ok = False; break
            if len(stk.stack) >= lim and any(c[2] <= 0 for c in cand):
                cand = [c for c in cand if c[2] <= 0]
            j = min(cand)[1]
            for r in stk.apply(b.ops[j]): sim.issue(r)
            avail.remove(j); done.add(j)
            avail += sorted(set(k for k, _ in succ[j] if k not in done and k not in avail and preds[k] <= done))
        tail = stk.close() if ok and len(done) == n else None
        if tail is None: continue
        for r in tail: sim.issue(r)
        best = min(best, sim.end())
    return gcc, best, lb


def check():
    """Model against the card: knc-char x87 rows (32 units per round) against t1x (exclusive, 1 thread)."""
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'tests', 'bench', 'knc-char'))
    import s16_283_x87 as m
    meas = {l.split()[1]: float(re.search(r'cycles=([\d.]+)', l).group(1))
            for l in open(os.path.join(SH, 'S16-283', 'out', 't1x.txt')) if l.startswith('result ')}
    split = lambda l: (l.split()[0], l.split(None, 1)[1] if len(l.split()) > 1 else '')
    errs = []
    for name, unit, setup, finish, desc, n in m.ROWS:
        if name not in meas: continue
        init = [split(l) for l in setup.split(chr(10)) if l.strip().startswith(('fld', 'fchs', 'movq $1, %r11'))]
        body = [split(l) for i in range(32) for l in unit(i).split(chr(10)) if l.strip() and not l.strip().endswith(':')] + [('subq', '$1, %rdi'), ('jnz', '1b')]
        c = [simulate([r for b in parse(init + body * k) for r in b.recs]) for k in (2, 3)]
        cyc = (c[1] - c[0]) / 32.0
        e = 100 * (cyc - meas[name]) / meas[name]; errs.append(abs(e))
        print('%-28s model %7.2f  card %7.2f  %+6.1f%%' % (name, cyc, meas[name], e))
    errs.sort()
    print('median |error| %.1f%%, within 10%%: %d of %d' % (errs[len(errs) // 2], sum(e <= 10 for e in errs), len(errs)))


def census(workloads, top=12):
    cen = {r['workload'].split('#')[0]: (float(r['serial60_s']), r['stratum']) for r in csv.DictReader(open(os.path.join(SH, 'S16-273', 'census.tsv')), delimiter='\t')}
    rows = []
    for w in workloads:
        txt = open(os.path.join(SH, 'S16-149', 'results', w + '.screen')).read()
        tgt = re.search(r'PROFILE_TARGET (\S+)', txt).group(1)
        cnt = collections.Counter()
        for mm in re.finditer(r'^S83P (\d+) ([0-9a-f]+)', txt, re.M):
            cnt[int(mm.group(2), 16)] += int(mm.group(1))
        tot = sum(cnt.values())
        ins, targets = [], set()
        for l in open(os.path.join(SH, 'S16-273', 'pc', tgt + '.dis')):
            mm = re.match(r'^\s+([0-9a-f]+):\s+(\S+)\s*(.*)$', l)
            if mm:
                ins.append((int(mm.group(1), 16), mm.group(2), mm.group(3)))
                t = re.match(r'([0-9a-f]+) <', mm.group(3))
                if mm.group(2).startswith('j') and t: targets.add(int(t.group(1), 16))
        blocks, cur = [], []
        for a, mn, o in ins:
            if a in targets and cur: blocks.append(cur); cur = []
            cur.append((a, mn, o))
            if mn.startswith(('j', 'ret', 'call')): blocks.append(cur); cur = []
        hot = sorted(blocks, key=lambda bl: -sum(cnt[a] for a, _, _ in bl))
        saved = 0.0
        for bl in hot[:top]:
            s = sum(cnt[a] for a, _, _ in bl)
            if s < 0.002 * tot or sum(mn.startswith('f') for _, mn, _ in bl) < 2: continue
            g = bb = lbt = 0
            for seg in parse([(mn, re.sub(r'\s+<.*', '', o)) for _, mn, o in bl]):
                cg, cb, cl = search(seg)
                g, bb, lbt = g + cg, bb + cb, lbt + cl
            frac = s / tot * (1 - bb / g)
            saved += frac
            rows.append((w, hex(bl[0][0]), len(bl), s / tot, g, bb, lbt, frac))
            print('%-7s %s n=%3d share=%5.1f%% gcc=%5d best=%5d lb=%5d gain=%5.2f%%' % (w, hex(bl[0][0]), len(bl), 100 * s / tot, g, bb, lbt, 100 * frac), flush=True)
        secs, strat = cen[w]
        print('%-7s %s hot-block ceiling: %.2f%% of program time = %.2f s of %.1f s (%.3fx)' % (w, strat, 100 * saved, saved * secs, secs, 1 / (1 - saved)), flush=True)
    return rows


if __name__ == '__main__':
    if sys.argv[1] == 'check':
        check()
    else:
        census(sys.argv[2:])
