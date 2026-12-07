"""Join process-local SIGPROF histograms to ELF symbols and source-loop keys."""
from bisect import bisect_right
from collections import Counter, defaultdict
from functools import lru_cache
import re
import struct
import subprocess

import s15_63 as W


@lru_cache(maxsize=16)
def layout(image):
    with image.open('rb') as f:
        hdr = struct.unpack('<16sHHIQQQIHHHHHH', f.read(64))
        if hdr[0][:6] != b'\x7fELF\x02\x01':
            raise ValueError(f'Expected little-endian ELF64: {image}')
        f.seek(hdr[5])
        loads = [struct.unpack_from('<II6Q', f.read(hdr[9])) for _ in range(hdr[10])]
    return [(p[2], p[2] + p[5], p[3] - p[2]) for p in loads if p[0] == 1 and p[1] & 1]


@lru_cache(maxsize=16)
def graph(image):
    """Keep physical functions (including clones), direct call/tail sites and block edges."""
    starts, names, calls, blocks = [], [], defaultdict(list), defaultdict(list)
    libc = image.name.startswith(('libc.', 'libc-'))
    direct = []
    tables = defaultdict(list)
    taken = set()
    pending = None
    command = [W.DONOR_BIN / 'k1om-mpss-linux-objdump', '-d', '--no-show-raw-insn', W.posix(image)]
    with subprocess.Popen(command, stdout=subprocess.PIPE, text=True, errors='replace', env=W.env()) as proc:
        for line in proc.stdout:
            if match := re.match(r'^([\da-f]+) <(.+)>:', line):
                fn = match[2]
                pending = None
                starts.append(int(match[1], 16))
                names.append(fn)
            elif starts and (m := re.match(r'^\s*([\da-f]+):\s+(\S+)\s*(.*)', line)):
                op, arg = m[2], m[3]
                if pending is not None:
                    if (op.startswith('nop') or (op == 'xchg' and arg == '%ax,%ax')
                        or (op in ('data16', 'cs') and re.search(r'\bnop\w*\b', arg))):
                        continue
                    pending[3] = int(m[1], 16)
                    pending = None
                if op.startswith(('lea', 'mov', 'push')):
                    taken.update(int(a, 16) for a in re.findall(r'(?:\$0x|#\s+)([\da-f]+)', arg))
                if not op.startswith(('call', 'j', 'ret', 'loop')):
                    continue
                pc = int(m[1], 16)
                target = re.search(r'(?:^|,\s*)([\da-f]+) <(.+)>$', arg.partition('#')[0].strip())
                jump = op in ('jmp', 'jmpq')
                if libc and target and (op.startswith('call') or jump):
                    direct.append((pc, int(target[1], 16)))
                if target and (op.startswith('call') or jump) and '+' not in target[2]:
                    calls[target[2]].append((fn, pc))
                if not op.startswith('call'):
                    pending = [pc, (int(target[1], 16),) if target else (),
                               not jump and not op.startswith('ret'), None]
                    blocks[fn].append(pending)
                    if jump and (table := re.fullmatch(r'\*0x([\da-f]+)\(,%\w+,8\)', arg.strip())):
                        tables[int(table[1], 16)].append((starts[-1], pending))
        if proc.wait():
            raise ValueError(f'Cannot disassemble {image}')
    info = subprocess.check_output([W.CYGWIN_BIN/'readelf', '-WSsr', W.posix(image)], text=True, env=W.env())
    lengths = {(int(a, 16), sym): int(size, 0) for a, size, sym in re.findall(
        r'(?m)^\s*\d+:\s+(\w+)\s+(\w+)\s+(?:FUNC|IFUNC)\s+\S+\s+\S+\s+\S+\s+([^@\s]+)', info)}
    sizes = {a: lengths.get((a, fn.partition('@')[0]), 0) for a, fn in zip(starts, names)}
    entries = set(starts)
    with image.open('rb') as f:
        for section, addr, offset, size, flags in re.findall(
                r'\]\s+(\S+)\s+(?:PROGBITS|\w+_ARRAY)\s+(\w+)\s+(\w+)\s+(\w+)\s+\w+\s+(\w+)', info):
            if 'A' not in flags or 'X' in flags:
                continue
            f.seek(int(offset, 16))
            data = f.read(int(size, 16))
            if section == '.rodata' or section.startswith('.rodata.'):
                base = int(addr, 16)
                limit = base + len(data)
                # Adjacent tables can both contain valid PCs in the same function.
                bases = sorted(a for a in tables if base <= a < limit)
                for address, stop in zip(bases, bases[1:] + [limit]):
                    for start, branch in tables[address]:
                        targets = set()
                        for pos in range(address - base, stop - base - 7, 8):
                            dest, = struct.unpack_from('<Q', data, pos)
                            if not start <= dest < start + sizes[start]:
                                break
                            targets.add(dest)
                        branch[1] = tuple(sorted(targets))
            for shift in range(min(8, len(data))):
                taken.update(v for v, in struct.iter_unpack('<Q', memoryview(data)[shift:shift+(len(data)-shift)//8*8]) if v in entries)
    taken.update(int(v, 16) for v in re.findall(r'RELATIVE\s+([\da-f]+)\s*$', info, re.M))
    escaped = {f for a, f in zip(starts, names) if a in taken}
    escaped.update(re.findall(r'R_\w+_(?:GLOB_DAT|64|32S?)\s+\w+\s+([^@\s]+)', info))
    if libc:
        hidden = libc_internals(image, starts, names, sizes, direct)
        symbols = dict(zip(starts, names))
        for address, (end, family) in hidden.items():
            symbols[address] = f'{family} internal at {address:#x}'
            sizes[address] = end-address
        starts = sorted(symbols)
        names = [symbols[a] for a in starts]
    return starts, names, calls, blocks, sizes, escaped


def libc_internals(image, starts, names, sizes, direct):
    # An unwind entry supplies the extent that a stripped dynamic symbol table lacks.
    # Direct calls and tail jumps supply the family. Do not extend a preceding symbol.
    frames = subprocess.check_output([W.CYGWIN_BIN/'readelf', '-wF', '--debug-dump=no-follow-links',
                                      W.posix(image)], text=True, env=W.env())
    ends = {int(a, 16): int(b, 16) for a, b in re.findall(r'\bFDE .* pc=(\w+)\.\.(\w+)', frames)}
    entries = sorted(ends)
    exported = {a: category(image.name, n, False) for a, n in zip(starts, names) if sizes[a]}
    parents = defaultdict(set)
    for site, target in direct:
        if target not in ends or target in exported:
            continue
        i = bisect_right(entries, site)-1
        if i >= 0 and site < ends[entries[i]] and entries[i] != target:
            parents[target].add(entries[i])
    # Use the nearest exported callers. Equally near callers must agree on a family.
    families = dict(exported)
    pending = set(parents) - families.keys()
    while pending:
        reached = {}
        for entry in pending:
            sources = {families[p] for p in parents[entry] if p in families}
            if sources:
                reached[entry] = sources.pop() if len(sources) == 1 else None
        if not reached:
            break
        families.update(reached)
        pending.difference_update(reached)
    groups = {'L0 malloc', 'L0 str/mem', 'L0 I/O'}
    hidden = {}
    for entry in parents:
        if families.get(entry) not in groups or entry in sizes:
            continue
        i = bisect_right(starts, entry)
        if i and entry < starts[i-1] + sizes[starts[i-1]]:
            continue
        if i < len(starts) and ends[entry] > starts[i]:
            continue
        hidden[entry] = ends[entry], families[entry]
    return hidden


def natural_loops(start, end, branches):
    if start >= end:
        return
    # A byte inside a branch or padding after it is not an independent entry.
    leaders = {start, end}
    for pc, targets, _, following in branches:
        if following is not None and start < following < end:
            leaders.add(following)
        leaders.update(dest for dest in targets if start <= dest < end)
    bounds = sorted(leaders)
    preds, succ = defaultdict(set), defaultdict(list)
    exits = {bounds[bisect_right(bounds, p)-1]: (p, t, fall) for p, t, fall, _ in branches if start <= p < end}
    for lo, hi in zip(bounds, bounds[1:]):
        _, targets, fall = exits.get(lo, (None, (), True))
        for dest in (*targets, hi) if fall else targets:
            if start <= dest < end:
                succ[lo].append(dest)
                preds[dest].add(lo)

    seen, post = {start}, []
    stack = [(start, iter(succ[start]))]
    while stack:
        node, children = stack[-1]
        child = next(children, None)
        if child is None:
            post.append(node)
            stack.pop()
        elif child not in seen:
            seen.add(child)
            stack.append((child, iter(succ[child])))
    rank = {n: i for i, n in enumerate(reversed(post))}
    idom = {start: start}
    changed = True
    while changed:
        changed = False
        for node in reversed(post):
            if node == start:
                continue
            incoming = (p for p in preds[node] if p in idom)
            parent = next(incoming)
            for p in incoming:
                while parent != p:
                    if rank[parent] > rank[p]:
                        parent = idom[parent]
                    else:
                        p = idom[p]
            if idom.get(node) != parent:
                idom[node] = parent
                changed = True

    # Only real edges can close a loop. Dominance supplies its single entry;
    # a multi-entry component may be wholly inside that loop's predecessor closure.
    for tail, hi in zip(bounds, bounds[1:]):
        if tail not in seen:
            continue
        for head in succ[tail]:
            node = tail
            while rank[node] > rank[head]:
                node = idom[node]
            if node != head:
                continue
            body, todo = {head}, [tail]
            while todo:
                node = todo.pop()
                if node not in body:
                    body.add(node)
                    todo.extend(preds[node] & seen)
            # For a fallthrough latch, hi-1 lies in the last instruction.
            yield head, exits[tail][0] if tail in exits else hi-1, body, bounds


def category(dso, symbol, application):
    if application:
        return 'application'
    if dso.startswith(('libm-', 'libm.')):
        return 'L0 libm'
    if dso.startswith('libstdc++'):
        if symbol.startswith(('_Znwm', '_Znam', '_ZdlPv', '_ZdaPv')):
            return 'L0 malloc'
        if re.search(r'^_ZNK?S[io]|getline|num_(get|put)|sentry|(?:i|o)stream|'
                     r'streambuf|filebuf|stringbuf|basic_ios|ios_base|codecvt|numpunct|\dlocale', symbol):
            return 'L0 I/O'
    if dso.startswith('libgfortran') and re.search(
            r'(?:^|_)(transfer|unit|read|write|fbuf|formatted|unformatted|namelist)(?:_|$)', symbol):
        return 'L0 I/O'
    if dso.startswith(('libc.', 'libc-')):
        if ' internal at ' in symbol:
            return symbol.partition(' internal at ')[0]
        if symbol == '??':
            return 'L0 libc unexported'
        name = symbol.lstrip('_').removeprefix('GI_').lstrip('_').removeprefix('libc_')
        if re.search('malloc|mallopt|mallinfo|calloc|realloc|memalign|^free$|^cfree|^int_free|^valloc|^pvalloc', name):
            return 'L0 malloc'
        if name.startswith(('str', 'mem')) or name in ('bcopy', 'bzero', 'bcmp'):
            return 'L0 str/mem'
        if re.match(r'(IO_|read|write|open|close|lseek|pread|pwrite|fsync|fdatasync|ioctl|'
                    r'f(read|write|open|reopen|dopen|close|flush|seek|tell|gets|puts|getc|putc)|'
                    r'(get(c|char|line|delim)|put(c|char|s)|ungetc)(_unlocked)?$|v?f?(printf|scanf)|recv|send)', name):
            return 'L0 I/O'
    return 'unresolved' if dso == '[unmapped]' else 'L0 library'


def attribute_devcorpus(program, capture, objects, membership, seconds):
    """Scale each process by its own plain CPU time. Inclusive credits may overlap."""
    from s15_83 import frames_at
    maps, pcs = [], defaultdict(Counter)
    for lo, hi, offset, path in re.findall(r'(?m)^([\da-f]+)-([\da-f]+) \S*x\S* ([\da-f]+) \S+ \d+[ \t]*(.*)$', capture):
        maps.append((int(lo, 16), int(hi, 16), int(offset, 16), path.strip().split('/')[-1] or '[unmapped]'))
    for n, address in re.findall(r'(?m)^S83P (\d+) ([\da-f]+)$', capture):
        pc = int(address, 16)
        for lo, hi, offset, name in maps:
            if lo <= pc < hi:
                filepos = pc - lo + offset
                image = objects.get(name)
                pc = next((filepos + bias for a, b, bias in layout(image) if a <= filepos < b), -1) if image else -1
                break
        else:
            name, pc = '[unmapped]', -1
        pcs[name][pc] += int(n)
    total = sum(c.total() for c in pcs.values())
    account = re.search(r' samples=(\d+) overflow=(\d+)', capture)
    if not account or int(account[1]) != total or int(account[2]):
        raise ValueError(f'{program}: incomplete SIGPROF histogram')
    counts, inclusive = Counter(), Counter()
    loaded = {m[3] for m in maps}
    graphs = {n: graph(objects[n]) for n in loaded & objects.keys()}
    apps = {n for n in graphs if n == 'bin.one' or objects[n].parent.name == 'symbols'}
    def function(module, pc):
        starts, names, _, _, sizes, _ = graphs[module]
        i = bisect_right(starts, pc)-1
        return names[i] if i >= 0 and pc < starts[i]+sizes[starts[i]] else '??'

    def regions(module, addresses):
        starts, names, _, branches, sizes, _ = graphs[module]
        physical, loops, anchors = {}, {}, set(addresses)
        multiplicity = Counter(names)
        for pc in addresses:
            i = bisect_right(starts, pc) - 1
            if function(module, pc) == '??':
                continue
            fn = physical[pc] = names[i]
            if fn not in loops:
                end = starts[i]+sizes[starts[i]]
                loops[fn] = list(natural_loops(starts[i], end, branches[fn])) if multiplicity[fn] == 1 else []
                anchors.update(a for h, p, _, _ in loops[fn] for a in (h, p))
        stacks = dict(frames_at(objects[module], anchors, lambda f, n: (f, int(n))))
        def lookup(pc):
            for fn, (f, line) in stacks.get(pc, []):
                if hasattr(membership, 'lookup'):
                    key = membership.lookup(fn, f, line)
                else:
                    key = membership.get((fn, f.replace('\\', '/').rsplit('/', 1)[-1], line))
                if key:
                    return key
        result = {}
        for pc, fn in physical.items():
            key = lookup(pc)
            if not key:
                candidates = []
                for head, latch, body, bounds in loops[fn]:
                    if bounds[bisect_right(bounds, pc)-1] in body:
                        keys = [k for anchor in (head, latch) if (k := lookup(anchor))]
                        if keys:
                            candidates.append((len(body), keys))
                if candidates:
                    size = min(c[0] for c in candidates)
                    keys = [k for n, ks in candidates if n == size for k in ks]
                    unique = {k for k in keys if k[-1] != ''}
                    if len(unique) == 1:
                        key = unique.pop()
                    elif not unique:
                        key = keys[0]
            result[pc] = (module, fn, key)
        return result

    sampled = {function(n, pc) for n in graphs for pc in pcs[n]} - {'??'}
    escaped = {sym.removesuffix('@plt') for *_, refs in graphs.values() for sym in refs}
    callers, sites, owners = defaultdict(set), defaultdict(set), defaultdict(set)
    for module, (_, names, edges, _, _, _) in graphs.items():
        for fn in sampled.intersection(names):
            owners[fn].add(module)
        for dest, references in edges.items():
            sym = dest.removesuffix('@plt')
            if sym in sampled and sym not in escaped:
                key = (None if dest.endswith('@plt') else module, sym)
                callers[key].update((module, fn, pc) for fn, pc in references if not fn.endswith('@plt'))
    for edges in callers.values():
        if len({(m, f) for m, f, _ in edges}) == 1:
            for m, _, pc in edges:
                sites[m].add(pc)
    resolved = {n: regions(n, set(pcs[n]) | sites[n]) for n in apps}
    for module, hist in pcs.items():
        for pc, n in hist.items():
            symbol = function(module, pc) if module in graphs else '??'
            row = resolved.get(module, {}).get(pc, (module, symbol, None))
            counts[row] += n
            inclusive[row] += n
            edges = callers[module, row[1]]
            if owners[row[1]] == {module}:
                edges = edges | callers[None, row[1]]
            if len({(m, f) for m, f, _ in edges}) == 1:
                m, f, _ = next(iter(edges))
                parents = {resolved.get(m, {}).get(site, (m, f, None)) for _, _, site in edges}
                parent = parents.pop() if len(parents) == 1 else (m, f, None)
                if m in apps and parent != row and (not row[2] or row[2] != parent[2]):
                    inclusive[parent] += n
    if not total:
        return [dict(dso='[unmapped]', symbol='no samples', loop=None, **{'class': 'unresolved'},
                     exclusive_s=seconds, inclusive_s=seconds)]
    return [dict(dso=m, symbol=f, loop=k, **{'class': category(m, f, m in apps)},
                 exclusive_s=counts[m, f, k]*seconds/total, inclusive_s=n*seconds/total)
            for (m, f, k), n in inclusive.items()]
