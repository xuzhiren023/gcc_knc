"""S16-81: check ADR-0023 authorization and optimization records at T1."""
import re

from check import autopar_nesting_guard
from gcc_build import read_stamp
from storage import gcc_slot


# Match individual assertions, so another failure in the same case still fails T1.
EXPECTED_GAPS = {}

FORK = r'\b(?:call|jmp)\s+GOMP_parallel(?:@PLT)?\b'
PREFETCH = r'\bvprefetch\w*\s'
MASKED = r'\bv(?:mul|add|fmadd\w*)ps\s+[^\n]*\{%k[1-7]\}'
FMA = r'\bvfmadd\w*ps\b'
MASK_RECORD = r'optimized: epilogue loop vectorized using masked'
PAR_RECORD = r'optimized: parallelizing (?:inner|outer) loop'
PREFETCH_FORMS = {'stream': 'streaming', 'indirect': 'bounded indirect', 'indexed': 'indexed'}
FAST_PREREQUISITES = ('-funsafe-math-optimizations', '-ffinite-math-only', '-fno-trapping-math')
ASSOCIATIVE = ('-fassociative-math', '-fno-signed-zeros', '-fno-trapping-math')
MATH_SYMBOLS = {'exponential': 'expf_16', 'error_function': 'erf_8',
                'error_complement': 'erfc_8'}


def cc1_options(runner, *flags):
    trace = runner.command(runner.cc, *runner.cc_flags, *flags, '-###', '-S',
                           runner.source_dir / 'knc-option-compat.c')
    for line in trace.splitlines():
        if re.search(r'[/\\]cc1(?:\.exe)?(?:["\s]|$)', line):
            return set(re.findall(r'(?<!\S)"?(-[^"\s]+)"?', line))
    raise RuntimeError('cannot read cc1 options from the compiler driver trace')


def check_build(runner):
    build = runner.cc.parent.parent
    slot = gcc_slot() if build == runner.gcc_build else 'external'
    stamp = read_stamp(build / '.gcc-build-stamp.json')
    clean = stamp.get('clean')
    dirty = 'unknown' if clean is None else ('no' if clean else 'yes')
    runner.say(f'KNC build slot {slot}: revision {stamp.get("commit", "unknown")}, dirty={dirty}')
    if '-fopenmp' in cc1_options(runner, '-mphinix', '-mknc-card=generic'):
        raise RuntimeError('this GCC build enables OpenMP implicitly under -mphinix. '
                           'Use a KNC build with S16-82 (knc at or after 3ce3091e643).')


class Audit:
    def __init__(self, runner):
        self.runner = runner
        self.asm = runner.out / 'option-compat.s'
        self.dump = runner.out / 'option-compat.dump'
        self.seen = set()

    def compile(self, case, fixture, flags, *, group='', dump=None, fortran=False,
                upstream=False, phinix=False):
        r = self.runner
        source = r.source_dir / ('knc-option-compat.F90' if fortran else 'knc-option-compat.c')
        args = [r.cc, *r.cc_flags, '--sysroot=' + str(r.sysroot)]
        arch = ['-march=knc']
        if upstream:
            build = r.tc.parent / 'portability/x86-a/build/gcc'
            args = [build / 'xgcc', '-B' + str(build) + '/']
            arch = ['-march=skylake-avx512']
        elif phinix:
            arch = ['-mknc-card=generic']
        self.dump.unlink(missing_ok=True)
        dump_flags = [f'-fdump-tree-{dump}={self.dump}'] if dump else []
        self.diagnostics = r.command(*args, *arch, '-DAUDIT_' + fixture, *flags,
                                     '-fdiagnostics-color=never', '-fopt-info' + group,
                                     *dump_flags, '-S', source, '-o', self.asm)
        self.assembly = self.asm.read_text()
        self.tree = self.dump.read_text() if self.dump.is_file() else ''
        self.case = case
        if not fortran and fixture in ('PREFETCH', 'AUTOPAR', 'MATH'):
            self.source_lines = source.read_text().splitlines()

    def body(self, name):
        body = self.runner.function_body(self.assembly, name)
        if body is None:
            # The portability compiler targets Cygwin and emits SEH instead of .size.
            match = re.search(r'^' + re.escape(name) + r':\n(.*?)^\s*\.seh_endproc',
                              self.assembly, re.S | re.M)
            if match:
                return match[1]
            self.runner.result(self.case, ['missing assembly function ' + name])
            return ''
        return body

    def tree_body(self, name):
        match = re.search(r'^;; Function ' + re.escape(name) + r' .*?\n(.*?)(?=^;; Function |\Z)',
                          self.tree, re.S | re.M)
        return match[1] if match else ''

    def c_function_records(self, name):
        signature = re.compile(r'^' + re.escape(name) + r' \(')
        first = next(i for i, line in enumerate(self.source_lines, 1) if signature.match(line))
        last = self.source_lines.index('}', first) + 1
        records = []
        for line in self.diagnostics.splitlines():
            location = re.search(r'knc-option-compat\.c:(\d+):\d+:', line)
            if location and first <= int(location[1]) <= last:
                records.append(line)
        return '\n'.join(records)

    def expect(self, assertion, actual, expected=True):
        key = self.case + '/' + assertion
        self.seen.add(key)
        ticket = EXPECTED_GAPS.get(key)
        observation = f'{key} (observed {actual}, expected {expected})'
        if actual != expected:
            if ticket:
                self.runner.say(f'XFAIL {ticket} {observation}')
            else:
                self.runner.result(key, [f'observed {actual}, expected {expected}'])
        elif ticket:
            self.runner.say(f'XPASS {ticket} {key}: remove the expected gap')
            self.runner.failed = True
        else:
            self.runner.result(key, [])

    def scan(self, assertion, pattern, text, expected=True):
        self.expect(assertion, bool(re.search(pattern, text)), expected)

    def end(self):
        for key in sorted(EXPECTED_GAPS.keys() - self.seen):
            self.runner.result(key, ['expected gap no longer names an assertion'])


def vectorization(a):
    for label, flags, masked, fused in (
            ('O2', ('-O2',), True, True),
            ('very-cheap', ('-O2', '-fvect-cost-model=very-cheap'), False, None),
            ('O3', ('-O3',), True, True),
            ('O1', ('-O1',), False, False),
            ('O1-explicit', ('-O1', '-ftree-vectorize', '-fvect-cost-model=unlimited',
                             '-ffp-contract=fast'), True, False),
            ('disabled', ('-O3', '-fno-tree-vectorize'), False, False),
            ('loop-disabled', ('-O3', '-fno-tree-loop-vectorize'), False, False),
            ('contract-off', ('-O2', '-ffp-contract=off'), True, False),
            ('contract-on', ('-O2', '-ffp-contract=on'), True, None),
            ('contract-fast', ('-O2', '-ffp-contract=fast'), True, True)):
        a.compile('vector/' + label, 'VECTOR', flags, group='-vec' if label != 'O2' else '')
        a.scan('masked-tail', MASKED, a.body('axpy'), masked)
        if fused is not None:
            a.scan('contraction', FMA, a.body('axpy'), fused)
        if label == 'contract-on':
            a.scan('statement-boundary', FMA, a.body('axpy_split'), False)
            a.scan('packed-separate-ops', r'(?s)\bvmulps\b.*\bvaddps\b', a.body('axpy_split'))
        record = MASK_RECORD if masked else r'optimized: epilogue loop vectorized'
        a.scan('tail-record', record, a.diagnostics, masked)
    a.scan('explicit-fma', r'\bfmaf\b|\bvfmadd\w*ss\b', a.body('explicit_fma'))
    for mode in ('off', 'on', 'fast'):
        a.compile('x86-fma/' + mode, 'VECTOR', ('-O3', '-ffp-contract=' + mode), upstream=True)
        a.scan('contraction', FMA, a.body('axpy'), mode != 'off')
        if mode == 'on':
            a.scan('statement-boundary', FMA, a.body('axpy_split'), False)
            a.scan('packed-separate-ops', r'(?s)\bvmulps\b.*\bvaddps\b', a.body('axpy_split'))
    a.compile('vector/slp', 'VECTOR', ('-O3', '-fno-tree-loop-vectorize'), group='-vec')
    a.scan('assembly', r'\bvmulps\b', a.body('slp'))
    a.scan('record', r'optimized: basic block part vectorized', a.diagnostics)


def function_options(a):
    for label, define in (('attribute', 'FUNCTION_ATTRIBUTE'),
                          ('pragma', 'FUNCTION_PRAGMA')):
        a.compile('function-options/' + label, 'FUNCTION_OPTIONS', ('-O2', '-D' + define))
        a.scan('cost-model', r'\bloop versioned for vectorization because of possible aliasing',
               a.diagnostics)
        a.scan('stride-versioning', r'\bversioned this loop for when certain strides are 1',
               a.diagnostics)
        a.scan('inline-limit', r'optimized:.*Inlin(?:ed|ing) copy_volatile/\d+ into inline_caller/\d+',
               a.diagnostics)
    a.compile('function-options/explicit-very-cheap', 'FUNCTION_OPTIONS',
              ('-O2', '-DFUNCTION_VERY_CHEAP'))
    a.scan('cost-model', r'\bv(?:fmadd\w*|mul|add)ps\b', a.body('alias_axpy'), False)


def prefetch(a):
    for label, flags, stream, indirect, indexed in (
            ('default', ('-O2',), True, True, False),
            ('O1', ('-O1',), False, False, False),
            ('O1-explicit', ('-O1', '-fprefetch-loop-arrays'), True, False, False),
            ('size', ('-Os',), False, False, False),
            ('disabled', ('-O3', '-fno-prefetch-loop-arrays', '-mknc-indexed-prefetch'),
             False, False, False),
            ('indirect-disabled', ('-O2', '-mno-knc-indirect-prefetch'), True, False, False),
            ('indexed-experimental', ('-O2', '-mknc-indexed-prefetch'), True, True, True),
            ('card-5100', ('-O2', '-mknc-card=5100', '--param=prefetch-latency=1'),
             True, True, False),
            ('distance-override', ('-O2', '--param=knc-prefetch-l1-distance=8',
                                   '--param=knc-prefetch-l2-distance=64'),
             True, True, False),
            ('loop-group', ('-O2', '-mknc-indexed-prefetch'), True, True, True)):
        a.compile('prefetch/' + label, 'PREFETCH', (*flags, '-ffp-contract=off'), dump='aprefetch-details',
                  group='-loop-all' if label == 'loop-group' else '')
        # The row-strided stream can prefetch even with scalar code at -O1.
        name = 'stream_rows' if label in ('O1', 'O1-explicit') else 'stream'
        a.scan(name, PREFETCH, a.body(name), stream)
        bounded = a.tree_body('indirect')
        a.scan('bounded-indirect', r'Bounded indirect prefetch', bounded, indirect)
        if indirect:
            a.scan('indirect-insn', PREFETCH, a.body('indirect'))
        # Indexed lookahead has a scalar fallback clone, unlike ordinary stream hints.
        a.scan('indexed', r'(?m)^indexed\.indexed_scalar\.\d+:', a.assembly, indexed)
        if indexed:
            a.scan('indexed-insn', r'\bvprefetch\w*\s+\(%\w+', a.body('indexed'))
        distances = {'default': (1024, 2048), 'card-5100': (1024, 1856),
                     'distance-override': (512, 4096)}
        if label in distances:
            for level, distance in enumerate(distances[label]):
                a.scan('L' + str(level + 1) + '-distance',
                       rf'\bvprefetch{level}\s+{distance}\(', a.body('stream'))
        if label in ('default', 'loop-group'):
            for name in ('stream', 'indirect', 'indexed') if indexed else ('stream', 'indirect'):
                a.scan(name + '-record', rf'optimized:[^\n]*\b{PREFETCH_FORMS[name]} prefetch\b',
                       a.c_function_records(name))


def loop_distribution(a):
    a.compile('ldist/default', 'LDIST', ('-O2',), group='-loop-all')
    body = a.body('copy_vectors')
    a.scan('vector-copy', r'\bv(?:mov\w*|packstore\w*)\s+%zmm\d+,\s*(?:-?\d+)?\(', body)
    a.scan('no-memcpy', r'\bmemcpy\b', body, False)
    a.scan('keep-record', r'(?:optimized|missed):[^\n]*\b[Kk]eep\w*\b[^\n]*\bmemcpy\b'
                          r'[^\n]*\bvectoriz\w*\b', a.diagnostics)
    a.compile('ldist/disabled', 'LDIST', ('-O2', '--param=ldist-keep-vector-loops=0'))
    a.scan('memcpy', r'\b(?:call|jmp)\s+memcpy\b', a.body('copy_vectors'))


def autopar(a):
    fixed = ('-O3', '-ftree-parallelize-loops=4')
    for label, flags, workers, sums in (
            ('default-off', ('-O3',), None, False),
            ('O1', ('-O1', '-ftree-parallelize-loops=4'), 4, False),
            ('O0', ('-O0', '-ftree-parallelize-loops=4'), None, False),
            ('disabled', (*fixed, '-fno-tree-parallelize-loops'), None, False),
            ('fixed', fixed, 4, False),
            ('bare', ('-O3', '-ftree-parallelize-loops'), 0, False),
            ('associative-alone', (*fixed, '-fassociative-math'), 4, False),
            ('associative', (*fixed, *ASSOCIATIVE), 4, True),
            ('unsafe', (*fixed, '-funsafe-math-optimizations'), 4, True),
            ('fast', (*fixed, '-ffast-math'), 4, True),
            ('fast-no-associative', (*fixed, '-ffast-math', '-fno-associative-math'), 4, False),
            ('finite', (*fixed, '-ffinite-math-only'), 4, False),
            ('no-trap', (*fixed, '-fno-trapping-math'), 4, False),
            ('reciprocal', (*fixed, '-freciprocal-math'), 4, False)):
        a.compile('autopar/' + label, 'AUTOPAR', flags, group='-loop-all', dump='parloops2-details')
        a.scan('fork', FORK, a.body('fill'), workers is not None)
        a.scan('float-sum', FORK, a.body('sum'), sums)
        a.scan('loop-record', PAR_RECORD, a.diagnostics, workers is not None)
        if label in ('bare', 'fixed'):
            # The third GOMP_parallel argument is num_threads. Zero delegates to
            # libgomp's ICV (OMP_NUM_THREADS); four is an explicit clause.
            worker_register = r'(?:xorl\s+%edx,\s*%edx|movl\s+\$0,\s*%edx)' if workers == 0 \
                else r'movl\s+\$4,\s*%edx'
            a.scan('workers', worker_register + r'(?:(?!\bcall\b)[^\n]*\n){1,6}\s*call\s+GOMP_parallel',
                   a.body('fill'))
            a.expect('nesting-guard', autopar_nesting_guard(a.body('fill')))
        if label == 'fixed':
            a.scan('alias-guard', r'parallelizing outer loop[^\n]*does not overlap', a.diagnostics)
            a.scan('alias-fork', FORK, a.body('alias_guard'))
            a.scan('iteration-guard', r'\b_\d+ (?:>= 399|> 398);', a.tree_body('fill'))
            fill_records = a.c_function_records('fill')
            a.scan('iteration-record', r'optimized:[^\n]*\biteration guard\b',
                   fill_records)
            a.scan('nesting-record', r'optimized:[^\n]*\bactive OpenMP team\b',
                   fill_records)
    a.compile('autopar/float-extrema', 'AUTOPAR', fixed, fortran=True, group='-loop-all')
    for name in ('minimum_', 'maximum_'):
        a.scan(name, FORK, a.body(name))
    a.compile('autopar/plain-info', 'AUTOPAR', fixed)
    a.scan('plain-record', PAR_RECORD, a.diagnostics)
    a.compile('autopar/vec-info', 'AUTOPAR', fixed, group='-vec')
    a.scan('no-loop-record', PAR_RECORD, a.diagnostics, False)


def vector_math(a):
    for label, flags, exp, error in (
            ('errno-default', ('-O2',), False, False),
            ('no-errno', ('-O2', '-fno-math-errno'), True, False),
            ('unsafe-no-errno', ('-O2', '-funsafe-math-optimizations', '-fno-math-errno'), True, True),
            ('fast', ('-O2', '-ffast-math'), True, True),
            ('fast-errno', ('-O2', '-ffast-math', '-fmath-errno'), False, False),
            ('no-vectorizer', ('-O2', '-fno-math-errno', '-fno-tree-vectorize'), False, False),
            ('other-abi', ('-O2', '-fno-math-errno', '-mveclibabi=svml'), False, False),
            ('O1', ('-O1', '-fno-math-errno'), False, False)):
        a.compile('vmath/' + label, 'MATH', flags, group='-vec' if label == 'no-errno' else '')
        for name, symbol in MATH_SYMBOLS.items():
            expected = exp if name == 'exponential' else error
            # erf itself is const even in an errno-enabled C translation.
            if name == 'error_function' and label == 'fast-errno':
                expected = True
            a.scan(name, r'\bcall\s+__knc_vmath_' + symbol + r'\b', a.body(name),
                   expected)
            record = rf'optimized:[^\n]*\b__knc_vmath_{symbol}\b'
            if label == 'fast':
                a.expect(symbol + '-record', len(re.findall(record, a.c_function_records(name))), 1)
            elif expected and label == 'no-errno':
                a.scan(symbol + '-record', record, a.diagnostics)
        if label == 'fast':
            call_line = a.source_lines.index('    sincos (x[i], s + i, c + i);') + 1
            for symbol in ('sin_8', 'cos_8'):
                a.scan(symbol + '-location', rf'knc-option-compat\.c:{call_line}:\d+:'
                       rf' optimized:[^\n]*\b__knc_vmath_{symbol}\b', a.diagnostics)
    a.compile('vmath/Fortran-O2', 'MATH', ('-O2',), fortran=True, group='-vec')
    a.scan('default-no-errno', r'\bcall\s+__knc_vmath_expf_16\b', a.body('fortran_exponential_'))


def reciprocal(a):
    for label, options, divide, root in (
            ('strict', (), False, False),
            ('reciprocal-only', ('-freciprocal-math',), False, False),
            ('unsafe-only', ('-funsafe-math-optimizations',), False, False),
            ('finite-only', ('-ffinite-math-only',), False, False),
            ('no-trap-only', ('-fno-trapping-math',), False, False),
            ('no-unsafe', ('-ffast-math', '-fno-unsafe-math-optimizations'), False, False),
            ('no-finite', ('-ffast-math', '-fno-finite-math-only'), False, False),
            ('trapping', ('-ffast-math', '-ftrapping-math'), False, False),
            ('conjunction', FAST_PREREQUISITES, True, True),
            ('fast', ('-ffast-math',), True, True),
            ('recip-alone', ('-mrecip',), False, False),
            ('recip', ('-ffast-math', '-mrecip'), True, True),
            ('no-recip', ('-ffast-math', '-mno-recip'), False, False),
            ('divide-mask', ('-ffast-math', '-mrecip=vec-div,!vec-sqrt'), True, False),
            ('root-mask', ('-ffast-math', '-mrecip=vec-sqrt,!vec-div'), False, True)):
        for upstream in (False, True):
            a.compile(('x86-recip/' if upstream else 'recip/') + label, 'RECIP',
                      ('-O3', '-fno-math-errno', *options), upstream=upstream,
                      dump='optimized' if label in ('strict', 'reciprocal-only') else None)
            if upstream:
                a.scan('divide-estimate', r'\bvrcp\w*ps\b', a.body('divide'), divide)
                a.scan('root-estimate', r'\bvrsqrt\w*ps\b', a.body('root'), root)
                a.scan('no-double-estimates', r'\bv(?:rcp|rsqrt)\w*pd\b', a.assembly, False)
            else:
                # The correctly rounded expansion also uses estimate instructions.
                # A fast form is an estimate sequence without exponent extraction.
                for name, opcode, authorized in (('divide', 'rcp', divide), ('root', 'rsqrt', root)):
                    body = a.body(name)
                    estimate = bool(re.search(r'\bv' + opcode + r'\w*ps\b', body))
                    corrected = 'vgetexpps' in body
                    # Positive authorization leaves the strict implementation legal
                    # until S15-53 delivers the faster expansion.
                    a.expect(name + '-authorized', estimate and (corrected or authorized))
                for name in ('divide_double', 'root_double'):
                    a.scan(name + '-corrected', r'\bvgetexppd\b', a.body(name))
                a.scan('explicit-rsqrt-corrected', r'\bvgetexpps\b', a.body('reciprocal_root'))
            if label in ('strict', 'reciprocal-only'):
                a.scan('middle-end-fold', r'= 1\.0e\+0 / ', a.tree_body('shared_divisor'),
                       label == 'reciprocal-only')


def phinix_math(a):
    r = a.runner
    r.t1_sources([r.source_dir / 'knc-vmath-phinix.c'])
    a.case = 'phinix/math-driver'
    options = cc1_options(r, '-mphinix', '-mknc-card=generic')
    a.expect('math-errno-default', '-fno-math-errno' in options, False)
    a.compile('phinix/math-opt-in', 'MATH', ('-mphinix', '-fno-math-errno'), phinix=True)
    a.scan('vector-expf', r'\bcall\s+__knc_vmath_expf_16\b', a.body('exponential'))
    a.compile('phinix/math-fortran', 'MATH', ('-mphinix',), fortran=True, phinix=True)
    a.scan('vector-expf', r'\bcall\s+__knc_vmath_expf_16\b', a.body('fortran_exponential_'))


def phinix(a):
    a.compile('phinix/default', 'OMP', ('-mphinix',), phinix=True)
    a.scan('pragma-inert', FORK, a.body('user_parallel'), False)
    phinix_math(a)
    for label, fixture, options, name, pattern, expected in (
            ('O1', 'VECTOR', ('-O1',), 'axpy', MASKED, False),
            ('O1-prefetch', 'PREFETCH', ('-O1',), 'stream_rows', PREFETCH, True),
            ('O2', 'VECTOR', ('-O2',), 'axpy', MASKED, True),
            ('no-vectorizer', 'VECTOR', ('-fno-tree-vectorize',), 'axpy', MASKED, False),
            ('no-prefetch', 'PREFETCH', ('-fno-prefetch-loop-arrays',), 'stream', PREFETCH, False),
            ('no-openmp', 'OMP', ('-fno-openmp',), 'user_parallel', FORK, False),
            ('openmp', 'OMP', ('-fopenmp',), 'user_parallel', FORK, True),
            ('autopar-off', 'AUTOPAR', ('-ftree-parallelize-loops=1',), 'fill', FORK, False),
            ('autopar-fixed', 'AUTOPAR', ('-ftree-parallelize-loops=4',), 'fill', FORK, True),
            ('strict-errno', 'MATH', ('-fmath-errno',), 'exponential', r'__knc_vmath_expf_16', False),
            ('contract-off', 'VECTOR', ('-ffp-contract=off',), 'axpy', FMA, False),
            ('associative', 'AUTOPAR', ('-ftree-parallelize-loops=4', *ASSOCIATIVE), 'sum', FORK, True),
            ('fast', 'AUTOPAR', ('-ftree-parallelize-loops=4', '-ffast-math'), 'sum', FORK, True),
            ('no-associative', 'AUTOPAR', ('-ftree-parallelize-loops=4', '-ffast-math',
                                          '-fno-associative-math'), 'sum', FORK, False)):
        for position, flags in (('before', (*options, '-mphinix')),
                                ('after', ('-mphinix', *options))):
            a.compile('phinix/' + label + '/' + position, fixture, flags, phinix=True)
            a.scan(name, pattern, a.body(name), expected)
    r = a.runner
    for level in ('-O1', '-O2'):
        overrides = (level, '-mtune=generic', '-malign-data=abi', '-fno-unroll-loops',
                     '-fno-prefetch-loop-arrays', '-fno-tree-vectorize', '-fmath-errno',
                     '-fno-openmp', '-ftree-parallelize-loops=4', '-ffp-contract=off',
                     '-fno-unsafe-math-optimizations', '-fno-associative-math',
                     '-fno-reciprocal-math', '-fno-finite-math-only', '-ftrapping-math',
                     '-mno-recip', '-mknc-card=5100', '--param=knc-prefetch-l2-distance=25')
        for position, opts in (('before', (*overrides, '-mphinix')),
                               ('after', ('-mphinix', *overrides))):
            args = cc1_options(r, *opts)
            a.case = f'phinix/driver/{level}/{position}'
            effective = set(overrides) - {'-mknc-card=5100'}
            a.expect('explicit-settings', sorted(effective - args), [])
            injected = {'-O3', '-mtune=knc', '-malign-data=cacheline', '-munroll-only-small-loops',
                        '-fprefetch-loop-arrays', '-ftree-vectorize', '-fno-math-errno',
                        '-fopenmp', '-ffast-math', '--param=knc-prefetch-l2-distance=29'}
            a.expect('conflicting-defaults', sorted(injected & args), [])


def t1(runner):
    runner.env['LC_ALL'] = 'C'
    # A host OMP_NUM_THREADS value must not turn a bare compile into a fixed one.
    runner.env['OMP_NUM_THREADS'] = '7'
    check_build(runner)
    audit = Audit(runner)
    for check_cases in (vectorization, function_options, prefetch, loop_distribution, autopar, vector_math,
                        reciprocal, phinix):
        check_cases(audit)
    audit.end()
