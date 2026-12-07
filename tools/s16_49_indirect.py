"""Check final hints and the bounded ordinary loads that supply their addresses."""
import argparse
from pathlib import Path
import re
import subprocess
import sys

from s12_30_precision import Gimple, SSA, asm_bodies, plus


SOURCE = Path(__file__).resolve().parents[1] / 'tests/bench/indirect-prefetch'
AUTOMATIC = ('ind_sum', 'ind_isum', 'ind_copy', 'ind_inc', 'hash_probe')


def address_expression(graph, expression, key):
    """Compare demand and hint address trees after substituting their key load."""
    def expand(match):
        name = match[0]
        if name == key:
            return 'KEY'
        rhs = graph.defs.get(name)
        if rhs is None or graph.address(name) or rhs.startswith('PHI'):
            return name
        return '(' + address_expression(graph, rhs, key) + ')'
    return re.sub(SSA, expand, expression)


def clamped_hint(graph, hint, load, window=None):
    col, start, end = window[:3] if window else (graph.param('col'), graph.param('start'), graph.param('n'))
    if not window and not graph.bounded(load, end, {start: 1} if start else {}):
        return False
    for index in graph.ancestry(graph.address(load)):
        minimum = re.fullmatch(r'MIN_EXPR <([^,]+), ([^>]+)>', graph.defs.get(index, ''))
        if not minimum:
            continue
        # Require the clamp in the ordinary load's subscript.
        rhs = graph.defs[index]
        graph.defs[index] = 'PHI'
        try:
            subscript = graph.offset(load, col, 4)
        finally:
            graph.defs[index] = rhs
        if not subscript or subscript.get(index) != 1:
            continue
        # A parameter-start IV must clamp the distance before adding it.
        base = plus(subscript, {index: 1}, -1)
        if start and not base and not window:
            continue
        left, right = (plus(base, graph.affine(term)) for term in minimum.groups())
        for last, ahead in ((left, right), (right, left)):
            if last.get(end) != 1 or len(last) != 2 or last.get('#') not in (-1, 2**64-1):
                continue
            target = address_expression(graph, hint, load)
            for demand in graph.defs:
                if window and graph.where[demand] != graph.where[load]:
                    continue
                offset = graph.offset(demand, col, 4)
                if window and offset != {window[3]: 1}:
                    continue
                if not offset or (base and base != offset):
                    continue
                distance = plus(ahead, offset, -1)
                if distance.keys() != {'#'} or distance['#'] <= 0:
                    continue
                if any(address_expression(graph, address, demand) == target
                       for address in map(graph.address, graph.defs) if address):
                    return True
    return False


def worker_span_edge(graph, condition, destinations, sample, start, end):
    """Join the span result with false when the worker skips sampling."""
    flag = re.fullmatch(rf'({SSA}) != 0', condition)
    if not flag:
        return None
    value = graph.defs.get(flag[1], '')
    inverted = value.startswith('~')
    merged = graph.defs.get(value[1:], '') if inverted else value
    arms = re.fullmatch(rf'PHI <({SSA})\((\d+)\), 0\(\d+\)>', merged)
    if not arms:
        return None
    span, block = arms[1], int(arms[2])
    if graph.where.get(span) != block or any(graph.where[key] != block for key in sample):
        return None
    if not re.fullmatch(rf'{SSA} (?:> 49151|>= 49152)', graph.defs[span]):
        return None
    positive = {f'{start} < {end}', f'{end} > {start}'}
    nonpositive = {f'{start} >= {end}', f'{end} <= {start}'}
    if any((test in (positive if truth else nonpositive))
           and graph.edge_dominates(edge, block)
           for edge, test, truth in graph.comparison_edges()):
        return destinations[int(inverted)]
    return None


def has_footprint_guard(graph, hints, local, window=None):
    """Find the sampled-span branch and, for an embedded loop, both local paths."""
    col, start, end = window[:3] if window else (graph.param('col'), graph.param('start'), graph.param('n'))
    last = plus({start: 1} if start else {}, {'#': 2})
    for bb, condition, destinations in graph.guards:
        inputs = graph.ancestry(condition)
        decision = ' '.join([condition, *(graph.defs.get(v, '') for v in inputs)])
        if not ('MAX_EXPR' in decision and 'MIN_EXPR' in decision):
            continue
        if not re.search(r'\b(?:49151|49152|6143|6144)\b', decision):
            continue
        sample = [v for v in inputs if graph.address(v)
                  and col in graph.ancestry(graph.address(v))]
        if len(sample) != 3 or not all(graph.bounded(v, end, last) for v in sample):
            continue
        if window:
            hot = worker_span_edge(graph, condition, destinations, sample, start, end)
            if hot is not None and all(graph.edge_dominates((bb, hot), block) for block, _ in hints):
                return True
            continue
        for hot, cold in (destinations, destinations[::-1]):
            if not all(graph.edge_dominates((bb, hot), block) for block, _ in hints):
                continue
            if not local or any(graph.address(v) and {col, graph.param('x')} <= graph.ancestry(v)
                                and graph.edge_dominates((bb, cold), graph.where[v]) for v in graph.defs):
                return True
    return False


def outlined_window(graph, hints, col):
    """Recover the worker's start and exclusive end from its IV and latch."""
    for block, condition, _ in graph.guards:
        if not any(block == header for header, _ in hints):
            continue
        latch = re.fullmatch(rf'({SSA}) ([<>]) ({SSA})', condition)
        if not latch:
            continue
        nxt, end = (latch[1], latch[3]) if latch[2] == '<' else (latch[3], latch[1])
        increment = re.fullmatch(rf'({SSA}) \+ 1', graph.defs.get(nxt, ''))
        if not increment:
            continue
        phi = graph.defs.get(increment[1], '')
        inputs = re.fullmatch(rf'PHI <({SSA})\(\d+\), ({SSA})\(\d+\)>', phi)
        if inputs and nxt in inputs.groups():
            start = inputs[2] if inputs[1] == nxt else inputs[1]
            return col, start, end, increment[1]
    return None


def inspect(asm, dump, names, enabled, outlined=False):
    chunks = re.split(r'^;; Function (\S+) .*$', dump.read_text() if dump.exists() else '', flags=re.M)
    functions = dict(zip(chunks[1::2], chunks[2::2]))
    bodies = asm_bodies(asm.read_text())
    errors = []
    for name in names:
        if name not in functions or name not in bodies:
            errors.append(name + ': function not emitted')
            continue
        graph = Gimple(functions[name])
        window = None
        if outlined:
            data = next((v for v, expr in graph.defs.items() if expr.endswith('.x')), None)
            col = next((v for v, expr in graph.defs.items() if expr.endswith('.col')), None)
            hints = graph.indirect(data, {col}) if data and col else []
            if hints:
                window = outlined_window(graph, hints, col)
                if not window:
                    errors.append(name + ': cannot identify the worker interval')
                    continue
                # Compare addresses using the captured pointers and worker
                # endpoints as SSA leaves, as for the serial parameters.
                graph.defs.update(dict.fromkeys((*window[:3], data), 'PHI'))
        else:
            hints = graph.indirect()
        # Baseline affine hints have nonzero fixed displacements.
        reg_hint = re.search(r'^\s*vprefetch\w*\s+\(%\w+(?:,%\w+(?:,[1248])?)?\)',
                             bodies[name], re.M)
        if not enabled:
            if hints:
                errors.append(name + ': indirect hint with switch off')
        elif not hints:
            errors.append(name + ': missing hint derived from a future index load')
        elif not reg_hint:
            errors.append(name + ': missing register-addressed hint in assembly')
        else:
            if name != 'explicit_isum' and not has_footprint_guard(
                    graph, hints, local=(name == 'embedded'), window=window):
                errors.append(name + ': missing bounded three-key sample, span dispatch or local bypass')
            for bb, load in hints:
                if not any(clamped_hint(graph, hint, load, window) for block, hint in graph.hints
                           if block == bb and load in graph.ancestry(hint)):
                    errors.append(name + ': unproved clamp or wrong target address')
    return errors


def clone_matches(assembly, expected):
    bodies = asm_bodies(assembly)
    if not expected:
        return 'kr' in bodies and 'kr.indexed_scalar.' not in assembly
    jump = re.search(r'^\s*(?:jmp|call)\s+(kr\.indexed_scalar\.\d+)\s*$', bodies.get('kr', ''), re.M)
    return jump and jump[1] in bodies


def check(cc, out):
    out.mkdir(parents=True, exist_ok=True)
    failures = []
    for label, source, flags, names, enabled in (
            ('control', 'lookahead', ['-O3'], ('explicit_isum',), True),
            ('off', 'loops', ['-O3', '-mno-knc-indexed-prefetch'], AUTOMATIC, False),
            ('versions', 'versions', ['-O2', '-mknc-indexed-prefetch', '--param=knc-indirect-prefetch-min-trips=1'], ('from_start', 'embedded'), True),
            ('O2', 'loops', ['-O2', '-mknc-indexed-prefetch'], AUTOMATIC, True),
            ('O3', 'loops', ['-O3', '-mknc-indexed-prefetch'], AUTOMATIC, True)):
        asm, dump = out/(label+'.s'), out/(label+'.aprefetch')
        subprocess.run([*cc, *flags, '-march=knc', '-fdump-tree-aprefetch-details='+str(dump),
                        '-S', SOURCE/(source+'.c'), '-o', asm], check=True)
        errors = inspect(asm, dump, names, enabled)
        failures.extend(label + ' ' + error for error in errors)
        if not errors:
            print('PASS', label, ', '.join(names))
    for flags in ([], ['-DPRIOR_PROTOTYPE'], ['-DLOCAL_ARG=double'], ['-DANSI_FLOAT']):
        asm = out/'kr.s'
        subprocess.run([*cc, '-std=gnu11', '-O2', '-march=knc', '-mknc-indexed-prefetch',
                        *flags, '-S', SOURCE/'kr.c', '-o', asm], check=True)
        if not clone_matches(asm.read_text(), '-DANSI_FLOAT' in flags):
            failures.append('kr ' + ' '.join(flags) + ': missing function or incorrect scalar clone dispatch')
    return failures


def check_outlined(runner):
    source = SOURCE/'outlined.c'
    assembly = {}
    failures = []
    for mode, flags in (('default', []), ('off', ['-mno-knc-indexed-prefetch']),
                        ('on', ['-mknc-indexed-prefetch'])):
        asm = runner.out/(mode+'-outlined.s')
        dump = runner.out/(mode+'-outlined.aprefetch')
        runner.command(runner.cc, *runner.cc_flags, '-O2', '-march=knc',
                       '-fopenmp', '-ftree-parallelize-loops=4', *flags,
                       '-fdump-tree-aprefetch-details='+str(dump), '-S', source, '-o', asm)
        assembly[mode] = asm.read_text()
        report = dump.read_text() if dump.exists() else ''
        if mode != 'on':
            if 'issued indexed prefetch' in report:
                failures.append(mode + ': indexed prefetch is active')
            continue

        bodies = asm_bodies(assembly[mode])
        outlined = []
        for prefix, outline in (('omp', 'omp_fn'), ('auto', 'loopfn')):
            for sign in ('signed', 'unsigned'):
                name = f'{prefix}_{sign}._{outline}.'
                workers = [f for f in bodies if f.startswith(name)]
                if not workers:
                    failures.append(name + ': no outlined worker')
                outlined.extend(workers)
        failures.extend(inspect(asm, dump, outlined, True, outlined=True))
    if assembly['default'] != assembly['off']:
        failures.append('default assembly differs from explicit switch-off')
    return failures


def t1(runner):
    runner.result('bounded indirect lookahead',
                  check([runner.cc, *runner.cc_flags], runner.out/'indirect-prefetch'))
    runner.result('indexed prefetch in outlined workers', check_outlined(runner))


def t2(runner):
    elf = runner.out/'indexed-kr.mic'
    runner.command(runner.cc, *runner.cc_flags, '--sysroot=' + str(runner.sysroot), '-std=gnu11',
                   '-O2', '-march=knc', '-mknc-indexed-prefetch', SOURCE/'kr.c', '-o', elf)
    runner.command(sys.executable, runner.root/'tools/knc_lint', elf)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cc', required=True)
    parser.add_argument('-B', dest='prefix')
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    compiler = [args.cc] + (['-B'+args.prefix] if args.prefix else [])
    errors = check(compiler, args.out)
    for error in errors:
        print('FAIL', error)
    raise SystemExit(bool(errors))
