"""S16-292: file lookup, line shifts, loop keys and per-function PROD dump evidence for degree.py."""
import difflib
import gzip
import json
import re
from collections import defaultdict
from functools import lru_cache
from pathlib import Path

import extent
import reach

SH = Path(__file__).resolve().parents[3] / '_shared'
PARALLEL = re.compile(r'optimized: (?:parallelizing (?:inner|outer) loop|loop parallelized)')
VECTOR = re.compile(r'optimized: (?:(?:outer|epilogue) )?loop vectorized')
SUFFIX = re.compile(r'(?:\.(?:constprop|isra|part|cold|lto_priv|_loopfn|knc_parallel|clone|localalias)(?:\.\d+)?)+$')
CLONE = re.compile(r'\.knc_parallel(?:\.\d+)?')


def canon(label):
    label = label.replace('\\', '/')
    m = re.match(r'.*/gcc-knc-16\.2\.0[^/]*/(.*)', label)
    return '<compiler>/' + m[1] if m else label


def flags(evidence):
    dg = evidence.get('diagnostics', [])
    return any(PARALLEL.match(d) for d in dg), any(VECTOR.match(d) for d in dg)


def fate_of(par, vec):
    return 'both' if par and vec else 'par' if par else 'vec' if vec else 'neither'


def readable(path):
    try:
        return path.is_file()
    except OSError:  # Cygwin symlink the Windows side cannot follow
        return False


class Tree:
    """Real files of one program: S16-148 S-arm tree (old, matches the seconds) and today's PROD tree."""
    def __init__(self, program, name, shard):
        self.dirs = {'old': SH / 'S16-148/wave0/S' / program / 'build', 'new': shard / 'PROD' / program / 'build'}
        self.src = SH / 'S16-126/src' / name

    def path(self, which, label):
        bases = [SH / c for c in ('gcc-knc-16.2.0-6', 'gcc-knc-16.2.0-s17b-pre-entry')] if label.startswith('<compiler>/') else \
            [self.dirs[which], self.src]
        rest = label[len('<compiler>/'):] if label.startswith('<compiler>/') else label
        return next((str(b / rest) for b in bases if readable(b / rest)), None)


@lru_cache(maxsize=None)
def line_map(old, new):
    if old is None or new is None or old == new:
        return None
    a, b = (Path(p).read_text(encoding='utf-8', errors='replace').splitlines() for p in (old, new))
    if a == b:
        return None
    mapping = {}
    for tag, i1, i2, j1, _ in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if tag == 'equal':
            mapping.update((i1 + k + 1, j1 + k + 1) for k in range(i2 - i1))
    return mapping


def loop_key(path, line):
    """(key line, at_loop): the innermost loop's header, and whether `line` is where the compiler reports that loop.
    C and C++ report a loop at its header (three lines for a wrapped header) or end line. Fortran loops are reported at
    the first or last body statements (S2 col.F90 loop 87 reports at 90 and 237), so the first 4 and last 11 lines count.
    A vectorized array statement elsewhere in the loop is a different loop and is not credited to this one."""
    box = extent.span(path, line) if path else None
    if not box:
        return line, True
    a, b = box
    if path.lower().endswith(('.f90', '.f', '.f95', '.f03', '.for')):
        return a, a <= line <= a + 3 or b - 10 <= line <= b
    return a, a <= line <= a + 2 or line == b


def sk(name):
    """Symbol key: Fortran trailing underscore dropped, C1/C2 and D1/D2 (constructor, destructor) variants merged."""
    if name.startswith('_Z'):
        name = re.sub(r'([CD])[12]([EI])', r'\1x\2', name)
    return name.rstrip('_')


def norm(name):
    """Function name without compiler suffixes; a `.knc_parallel.N` clone keeps its own identity."""
    clone = CLONE.search(name)
    return sk(SUFFIX.sub('', name)) + (clone[0] if clone else '')


def source_function(path, line):
    """Fortran subroutine or function defined at `line` (used when a TU has no loops.vect.gz to name its functions)."""
    try:
        path = re.sub(r'^/cygdrive/(\w)/', lambda m: m[1].upper() + ':/', path)
        text = open(path, encoding='utf-8', errors='replace').read().split(chr(10))
        m = re.search(r'(?i)\b(?:subroutine|function)\s+(\w+)', text[line - 1])
    except (OSError, IndexError, TypeError):
        return None
    return sk(m[1].lower()) if m else None


def dump_evidence(program, dirs, labels):
    """({(label, line): {function: [par, vec]}}, functions seen, {(label, line): {function: [parallel copies, serial copies]}}).
    Parallel decisions come from loops.parloops2 and loops.opt (the latter holds loops parallelized after vectorization);
    a clone's decisions count for its parent only when the parent is a `knc forwarding entry` to it."""
    ev, seen, forwarded, copies = defaultdict(dict), set(), set(), defaultdict(dict)
    info = {'serial': set(), 'loops': defaultdict(set)}  # explicit 'loop stays serial' lines; analyzed loop locations per function
    memo = {}

    def where(text, roots, cwd):
        m = reach.LOCATION.match(text)
        f = reach.local_file(m[1], cwd, roots).replace(chr(92), '/')
        for root, lab in roots.items():
            if f.startswith(root + '/'):
                f = lab + f[len(root) + 1:]
                break
        if f not in memo:  # the build tree copy ('source/src/x.c') and the original tree ('pkg/pkg/src/x.c') name one file
            c = canon(f)
            hits = [] if labels is None or c in labels else [x for x in labels if c.startswith('source/') and x.endswith('/' + c[7:])]
            memo[f] = c if labels is None or c in labels else hits[0] if len(hits) == 1 else None
        return (memo[f], int(m[2])) if memo[f] else None

    def note(text, kind, func, roots, cwd):
        at = where(text, roots, cwd)
        if at:
            ev[at].setdefault(func, [False, False])[kind] = True

    for directory in dirs:
        meta = json.loads((directory / 'tu.json').read_text(encoding='utf-8'))
        roots = json.loads((directory.parent / 'settings.json').read_text(encoding='utf-8'))['roots']
        vect, order, pretty, func = directory / 'loops.vect.gz', [], defaultdict(set), None
        if vect.exists():
            with gzip.open(vect, 'rt', encoding='utf-8', errors='replace') as stream:
                for line in stream:
                    if line.startswith(';; Function '):
                        head = line.partition(', funcdef_no=')[0]
                        func = norm(head.rsplit(' (', 1)[-1])
                        pretty[norm(head[12:].rsplit(' (', 1)[0])].add(func)  # parloops2 names functions by source name
                        seen.add(func)
                    elif line.startswith('Analyzing loop at '):
                        at = where(line[18:].strip().rpartition(':')[0] + ':' + line.strip().rpartition(':')[2] + ':0: note: x', roots, meta['cwd'])
                        if at and func:
                            info['loops'][func].add(at)
                    elif ': note: vectorized ' in line and 'loops in function' in line:
                        m = reach.LOCATION.match(line)
                        order.append((func, m[2], m[3]))
                    elif ': optimized: ' in line and 'loop vectorized' in line and VECTOR.search(line):
                        note(line, 1, func, roots, meta['cwd'])
        opt = directory / 'loops.opt'
        if opt.exists():  # each par group ends at its function's definition ('adaptive worker selection')
            pending, pos, serial = [], 0, []
            for raw in opt.read_text(encoding='utf-8', errors='replace').splitlines():
                if ': note: vectorized ' in raw and 'loops in function' in raw:
                    pos += 1
                elif ': optimized: ' in raw and PARALLEL.search(raw):
                    pending.append(raw)
                elif ': missed: loop stays serial' in raw:
                    serial.append((pos, raw))
                    info['serial'].add(where(raw, roots, meta['cwd']))
                elif 'optimized: adaptive worker selection' in raw:
                    m = reach.LOCATION.match(raw)
                    hit = [order[k][0] for k in (pos - 1, pos) if 0 <= k < len(order) and order[k][1:] == (m[2], m[3])]
                    if not order:
                        name = source_function(reach.local_file(m[1], meta['cwd'], roots), int(m[2]))
                        hit = [name] if name else []
                        seen.update(hit)
                    for text in pending if hit else ():
                        note(text, 0, hit[0], roots, meta['cwd'])
                        at = where(text, roots, meta['cwd'])
                        if at and 'loop parallelized' in text:
                            copies[at].setdefault(hit[0], [0, 0])[0] += 1
                    pending = []
            for at_pos, raw in serial:  # a serial copy belongs to the neighbouring function that parallelized the same line
                at = where(raw, roots, meta['cwd'])
                for k in (at_pos - 1, at_pos):
                    if at and 0 <= k < len(order) and order[k][0] in copies.get(at, {}):
                        copies[at][order[k][0]][1] += 1
                        break
        par = directory / 'loops.parloops2'
        if par.exists():
            pending = []
            with par.open(encoding='utf-8', errors='replace') as stream:
                for raw in stream:
                    if 'knc forwarding entry ({' in raw:
                        forwarded.add(norm(raw.partition('entry ({')[2].partition(',')[0]))
                    elif ' __GIMPLE (' in raw:
                        name = norm(next(stream, '').partition(' (')[0].strip())
                        for func in pretty.get(name, {name}):
                            seen.add(func)
                            for text in pending:
                                note(text, 0, func, roots, meta['cwd'])
                        pending = []
                    elif ': optimized: ' in raw and ('parallelizing' in raw or 'loop parallelized' in raw) and PARALLEL.search(raw):
                        pending.append(raw)
    for funcs in ev.values():
        for func in [f for f in funcs if f in forwarded]:
            parent = funcs.setdefault(func.partition('.knc_parallel')[0], [False, False])
            parent[:] = [a or b for a, b in zip(parent, funcs[func])]
    return ev, seen, copies, info


def symbol_fate(symbol, ev, seen, info):
    """Fate of a function profiled without a source line: its loops' common fate, else None (mixed, no loops, or absent)."""
    if symbol not in seen:
        return None
    flagged = {k: f[symbol] for k, f in ev.items() if symbol in f}
    lines = set(flagged) | info['loops'].get(symbol, set())
    fates = {fate_of(*flagged.get(k, (False, False))) for k in lines}
    return fates.pop() if len(fates) == 1 else None
