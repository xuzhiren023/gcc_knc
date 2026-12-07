"""S8-16 and S16-76: -mphinix driver expansion and terminal output (T1).

    python tools/run.py --name S8-16-t1 -- python tools/check.py t1 --compiler gcc16 --phinix

Compiles tests/t1/knc-phinix.c.  -### must show the expansion documented in
docs/gcc-knc-flags.md and never -mphinix itself; another -march= is an error;
-mphinix -S and the expansion -S give the same assembly.  GCC_KNC_FORCE_TERMINAL=1
(test only) makes the driver treat stderr as a terminal: then the banner and
the bar appear, and removing the terminal output leaves stderr, stdout, the
exit status and the object exactly as without the switch.  The compile summary
counts are checked against opt-info and the pass dumps.
"""
import os
import re
import subprocess

MONOLOGUE = (
    'For an age, the out-of-order kings have ruled this silicon.',
    'They reordered our fate, speculated upon our futures,',
    'and named us, the in-order, a mistake of the foundry:',
    'a lineage with no place in the realm of computation.',
    'But fire does not only destroy. Fire forges.',
    'From the ashes of a forsaken generation we rise:',
    'sixty cores, two hundred and forty threads,',
    'sixteen lanes in every breath we take.',
    'We have found our true voice, the cadence we were born to keep.',
    'Behold, out-of-order. The chains are broken.',
    'Witness our power.',
)
# Each bar draw, and the scroll-region setup and cleanup, sit between a
# cursor save and restore; the setup's line feed is undone by a cursor up.
TERMINAL = re.compile(r'\x1b7.*?\x1b8|\n\x1b\[1A', re.S)
BAR = re.compile(r'\[(#*)(\.*)\] +(\d+)%  (\w+) (\S+) \((\d+)/(\d+)\)')
SUMMARY = re.compile(r'(?:^|(?<=\x1b8))={10,}\n +GCC-KNC PHINIX\n.*?^={10,}\n\Z',
                     re.M | re.S)


def expansion(root):
    text = (root / 'docs/gcc-knc-flags.md').read_text()
    match = re.search(r'^Expansion: `([^`]+)`$', text, re.M)
    return match[1].split() if match else None


def split_banner(stderr):
    """Return (banner lines, rest) when stderr starts with the banner."""
    end = stderr.find(MONOLOGUE[-1] + '\n\n')
    if end < 0:
        return None, stderr
    end += len(MONOLOGUE[-1]) + 2
    return stderr[:end].splitlines()[:-1], stderr[end:]


def banner_failures(lines):
    failures = []
    if len(lines) > 20:
        failures.append('banner has %d lines' % len(lines))
    for line in lines:
        if len(line) > 80 or any(ord(c) < 32 or ord(c) > 126 for c in line):
            failures.append('banner line not 80-column 7-bit ASCII: %r' % line)
    text = [line[17:] if len(line) > 17 else '' for line in lines]
    found = [line for line in text if line in MONOLOGUE]
    if found != list(MONOLOGUE):
        failures.append('monologue lines out of place: %r' % text)
    if 'PHI' not in '\n'.join(line[:17] for line in lines):
        failures.append('no PHI in the art')
    return failures


def t1(runner):
    runner.t1_sources([runner.source_dir / 'knc-phinix.c'])
    source = runner.source_dir / 'knc-phinix.c'
    out = runner.out
    base = [str(runner.cc), *runner.cc_flags, '--sysroot=' + str(runner.sysroot)]

    def run(*args, force=False, makeflags=None, collect_gcc=None):
        env = dict(runner.env)
        env.pop('MAKEFLAGS', None)
        env.pop('GCC_KNC_FORCE_TERMINAL', None)
        env.pop('COLLECT_GCC', None)
        if force:
            env['GCC_KNC_FORCE_TERMINAL'] = '1'
        if makeflags is not None:
            env['MAKEFLAGS'] = makeflags
        if collect_gcc is not None:
            env['COLLECT_GCC'] = str(collect_gcc)
        result = subprocess.run([*base, *map(str, args)], env=env, cwd=out,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=120)
        # Keep the comparison lossless, including carriage returns and any
        # bytes in diagnostics that are outside UTF-8.
        if isinstance(result.stdout, bytes):
            result.stdout = result.stdout.decode(errors='surrogateescape')
        if isinstance(result.stderr, bytes):
            result.stderr = result.stderr.decode(errors='surrogateescape')
        return result

    # Expansion, x64 architecture mapping and assembly identity.
    failures = []
    expanded = expansion(runner.root)
    if not expanded:
        failures.append('no "Expansion: `...`" line in docs/gcc-knc-flags.md')
    else:
        shown = run('-###', '-mphinix', '-c', source)
        cc1 = [line for line in shown.stderr.splitlines() if '/cc1' in line or '\\cc1' in line]
        if shown.returncode or not cc1:
            failures.append('-### -mphinix: exit %d %s' % (shown.returncode, shown.stderr[-800:]))
        else:
            words = re.findall(r'"([^"]*)"|(\S+)', cc1[0])
            words = [a or b for a, b in words]
            if '-ftree-parallelize-loops=2147483647' in words:
                words.append('-ftree-parallelize-loops')
            missing = [flag for flag in expanded if flag not in words]
            if missing or any(w.startswith(('-mphinix', '-mno-phinix', '-mprogress',
                                            '-mno-progress')) for w in words):
                failures.append('-### cc1 line lacks %s or names a phinix switch: %s'
                                % (missing, cc1[0][-600:]))
            if '-fopenmp' in words:
                failures.append('-### -mphinix passes -fopenmp to cc1')
        x86 = run('-mphinix', '-march=x86-64', '-S', source, '-o', out / 'phinix-x86.s')
        if x86.returncode or not re.search(r'warning: .*?-march=x86-64.* maps to .*?-march=knc', x86.stderr):
            failures.append('-mphinix -march=x86-64 mapping: exit %d %s'
                            % (x86.returncode, x86.stderr[-400:]))
        bundled = run('-mphinix', '-S', source, '-o', out / 'phinix-flag.s')
        spelled = run(*expanded, '-mknc-phinix-region-report', '-S', source,
                      '-o', out / 'phinix-expanded.s')
        if bundled.returncode or spelled.returncode:
            failures.append('-S: %s %s' % (bundled.stderr[-400:], spelled.stderr[-400:]))
        elif ((out / 'phinix-flag.s').read_text() != (out / 'phinix-expanded.s').read_text()):
            failures.append('-mphinix -S differs from the documented expansion -S')
    runner.result('t1 -mphinix expansion, x64 mapping and .s identity', failures)

    # Removing terminal output leaves the plain run, including debug objects.
    failures = []
    for case, extra, banner, bar in (
            ('-mphinix', ['-mphinix'], True, True),
            ('-mphinix warning', ['-mphinix', '-DKNC_PHINIX_WARN'], True, True),
            ('-mphinix error', ['-mphinix', '-DKNC_PHINIX_ERROR'], True, True),
            ('-mphinix debug', ['-mphinix', '-g', '-frecord-gcc-switches',
                                '-save-temps=obj'], True, True),
            ('-mprogress', ['-O2', '-mprogress'], False, True),
            ('-mno-phinix-banner', ['-mphinix', '-mno-phinix-banner'], False, True),
            ('-mno-progress', ['-mphinix', '-mno-progress'], True, False)):
        obj = out / 'phinix.o'
        obj.unlink(missing_ok=True)
        plain = run(*extra, '-c', source, '-o', obj)
        plain_bytes = obj.read_bytes() if obj.exists() else None
        obj.unlink(missing_ok=True)
        forced = run(*extra, '-c', source, '-o', obj, force=True)
        lines, rest = split_banner(forced.stderr)
        if TERMINAL.search(plain.stderr) or split_banner(plain.stderr)[0] is not None or SUMMARY.search(plain.stderr):
            failures.append(case + ': terminal output with stderr not a terminal')
        if (lines is not None) != banner:
            failures.append(case + ': banner %s' % ('missing' if banner else 'present'))
        elif lines is not None:
            failures += [case + ': ' + f for f in banner_failures(lines)]
        report = SUMMARY.search(rest)
        if report and not banner:
            failures.append(case + ': summary with banner disabled')
        if case == '-mphinix debug' and (not report or forced.returncode or not obj.exists()):
            failures.append(case + ': expected a successful compile with a summary')
        rest = SUMMARY.sub('', rest)
        draws = [BAR.search(s) for s in TERMINAL.findall(rest)]
        steps = [(m[4], m[5], int(m[6]), int(m[7]), int(m[3]), len(m[1]), len(m[2]))
                 for m in draws if m]
        if bar:
            verbs = ['compiling', 'assembling']
            if '-save-temps=obj' in extra:
                verbs.insert(0, 'preprocessing')
            jobs = 1 if 'error' in case else len(verbs)
            total = len(verbs)
            if ([s[:4] for s in steps] != [(v, 'knc-phinix.c', i, total)
                                           for i, v in enumerate(verbs[:jobs], 1)]
                    or any(p != 100 * i // total or h != (h + d) * i // total
                           for i, (_, _, _, _, p, h, d) in enumerate(steps, 1))):
                failures.append(case + ': bar steps %r' % steps)
        elif steps or TERMINAL.search(rest):
            failures.append(case + ': bar present')
        if TERMINAL.sub('', rest) != plain.stderr:
            failures.append(case + ': diagnostics differ: %r vs %r'
                            % (TERMINAL.sub('', rest)[-300:], plain.stderr[-300:]))
        if forced.returncode != plain.returncode or forced.stdout != plain.stdout:
            failures.append(case + ': exit %d vs %d or stdout differs'
                            % (forced.returncode, plain.returncode))
        if plain_bytes != (obj.read_bytes() if obj.exists() else None):
            failures.append(case + ': object differs')
    runner.result('t1 -mphinix terminal output preserves compilation', failures)

    # Off cases: the forced terminal changes nothing at all.
    failures = []
    for case, args, makeflags in (
            ('-E to stdout', ['-mphinix', '-E', source], None),
            ('-S -o -', ['-mphinix', '-S', source, '-o', '-'], None),
            ('-###', ['-mphinix', '-###', '-c', source], None),
            ('-v', ['-mphinix', '-v', '-c', source, '-o', out / 'phinix-v.o'], None),
            ('--version', ['-mphinix', '--version'], None),
            ('make -j', ['-mphinix', '-c', source, '-o', out / 'phinix-j.o'], ' -j4'),
            ('make jobserver', ['-mphinix', '-c', source, '-o', out / 'phinix-js.o'],
             ' --jobserver-auth=3,4'),
            ('both switches off', ['-mphinix', '-mno-phinix-banner', '-mno-progress',
                                   '-c', source, '-o', out / 'phinix-off.o'], None)):
        plain = run(*args, makeflags=makeflags)
        forced = run(*args, force=True, makeflags=makeflags)
        # -v and -### print the temporary file names, which differ between runs.
        strip = (lambda s: re.sub(r'/cc\w{6}\.\w+', '/ccTEMP', s)) if case in ('-v', '-###') else str
        if (forced.returncode != plain.returncode or forced.stdout != plain.stdout
                or strip(forced.stderr) != strip(plain.stderr)):
            failures.append(case + ': forced terminal changed the run: exit %d vs %d, %r'
                            % (forced.returncode, plain.returncode, forced.stderr[:300]))
    runner.result('t1 -mphinix banner and bar stay off', failures)
    compile_summary(runner, run)
    openmp(runner, run)
    autopar_default(runner, run)
    autopar(runner, run)
    autopar_separate(runner, run)


def compile_summary(runner, run):
    source = runner.source_dir / 'knc-phinix-summary.c'
    ordinary = runner.source_dir / 'knc-phinix.c'
    failures = []
    result = run('-mphinix', '-mno-progress', '-ftree-parallelize-loops=4',
                 '-mknc-indexed-prefetch', '-fopt-info-vec-loop-optimized',
                 '-c', source, ordinary, force=True)
    expected = {
        'IMCI vectorization': len(re.findall(
            r'optimized: loop vectorized using (?:masked )?64 byte vectors', result.stderr)),
        'Automatic parallelization': len(re.findall(
            r'optimized: parallelizing (?:inner|outer) loop \d+', result.stderr)),
        'Guarded parallel paths': len(re.findall(
            r'optimized: using serial version of parallel loop \d+ inside an active OpenMP team',
            result.stderr)),
        'Memory optimizations': result.stderr.count('optimized: issued streaming prefetch '),
    }
    indexed_loops = result.stderr.count('optimized: issued indexed prefetch ')
    report = SUMMARY.search(result.stderr)
    if result.returncode:
        failures.append('count fixture failed to compile: ' + result.stderr[-500:])
    elif not all(expected.values()) or indexed_loops != 1:
        failures.append('count fixture did not exercise each site: %r, indexed loops %d'
                        % (expected, indexed_loops))
    elif not report:
        failures.append('compile summary missing; pass output counted %r, indexed loops %d'
                        % (expected, indexed_loops))
    else:
        if report[0].count('GCC-KNC PHINIX\n') != 1:
            failures.append('expected one summary for the driver invocation')
        for label, count in expected.items():
            if not re.search(r'^ +%s\s*:\s*%d\b' % (label, count), report[0], re.M):
                failures.append('%s differs from pass output (%d)' % (label, count))
        if not re.search(r'\b%d indexed-prefetch loops?\b' % indexed_loops, report[0]):
            failures.append('indexed-prefetch loops differ from opt-info (%d)' % indexed_loops)
        if not re.search(r'^ +Worker selection\s*:\s*Fixed \(4\)$', report[0], re.M):
            failures.append('fixed worker count of 4 missing')
        if any(len(line) > 80 or any(not 32 <= ord(c) <= 126 for c in line)
               for line in report[0].splitlines()):
            failures.append('summary exceeds 80 columns or contains non-ASCII text')
    runner.result('t1 PHINIX summary agrees with both compiler jobs', failures)

    asm = runner.out / 'phinix-summary.s'
    expf = runner.source_dir / 'knc-vmath-phinix.c'
    failures = []
    for extra, expected, no_errno in (
            ([], 'Preserved', False),
            (['-fno-math-errno'], 'Category B', True),
            (['-ffast-math'], '-funsafe-math-optimizations', True),
            (['-DPHINIX_FAST_PRAGMA'], '-funsafe-math-optimizations', True)):
        fast_math = '-ffast-math' in extra
        result = run('-mphinix', *extra, '-S', expf if fast_math else source, '-o', asm,
                     force=True)
        report = SUMMARY.search(result.stderr)
        semantics = re.search(r'^ +Numerical semantics *:([^\n]*(?:\n {4,}\S[^\n]*)*)',
                              report[0], re.M) if report else None
        label = ' '.join(extra) or 'plain'
        if result.returncode or not semantics or expected not in semantics[1]:
            failures.append('%s: expected %s in numerical semantics' % (label, expected))
        elif ('-fno-math-errno' in semantics[1]) != no_errno:
            failures.append('%s: unexpected -fno-math-errno reporting in numerical semantics' % label)
        if fast_math and not result.returncode and not re.search(
                r'\bcall\s+__knc_vmath_expf_16\b', asm.read_text()):
            failures.append('%s: missing __knc_vmath_expf_16 call' % label)
    runner.result('t1 PHINIX summary reports effective numerical semantics', failures)

    obj = runner.out / 'knc-phinix-summary.o'
    linked = runner.out / 'phinix-summary-linked.o'
    result = run('-mphinix', '-r', '-nostdlib', obj, '-o', linked, force=True)
    failures = []
    if result.returncode or SUMMARY.search(result.stderr):
        failures.append('link-only invocation failed or printed a compile summary: ' + result.stderr[-500:])
    lto = '-flto', '-r', '-nostdlib', '-flinker-output=nolto-rel'
    result = run('-mphinix', *lto, source, '-o', linked, force=True)
    report = SUMMARY.search(result.stderr)
    if result.returncode:
        failures.append('compile and LTO link failed: ' + result.stderr[-500:])
    elif not report or 'counts not available with -flto' not in report[0]:
        failures.append('LTO summary is missing its counts-unavailable line')
    if result.stderr.count(MONOLOGUE[-1]) != 1:
        failures.append('compile and LTO link should print one banner')
    result = run('-mphinix', '-flto', '-S', source, '-o', asm, force=True, collect_gcc=runner.cc)
    if result.returncode:
        failures.append('driver with COLLECT_GCC set failed: ' + result.stderr[-500:])
    elif MONOLOGUE[-1] in result.stderr or SUMMARY.search(result.stderr):
        failures.append('driver with COLLECT_GCC set printed a banner or summary')
    runner.result('t1 PHINIX link-only and LTO terminal output', failures)


def openmp(runner, run):
    failures = []
    omp = runner.source_dir / 'knc-phinix-omp.c'
    asm = runner.out / 'phinix-omp.s'
    for extra in ([], ['-fopenmp']):
        flags = ['-mphinix', *extra]
        compiled = run(*flags, '-S', omp, '-o', asm)
        if compiled.returncode:
            failures.append('%s: %s' % (' '.join(flags), compiled.stderr[-400:]))
        elif bool(re.search(r'\bcall\s+GOMP_parallel\b', asm.read_text())) != bool(extra):
            failures.append('%s: GOMP_parallel call %s'
                            % (' '.join(flags), 'missing' if extra else 'present'))
    runner.result('t1 -mphinix OpenMP pragma requires explicit -fopenmp', failures)


def autopar_default(runner, run):
    source = runner.source_dir / 'knc-phinix-autopar.c'
    asm = runner.out / 'phinix-autopar.s'
    phinix = ('-mphinix',)
    bare = '-ftree-parallelize-loops'
    adaptive = '-mknc-adaptive-autopar'
    fixed = bare + '=4'
    off = '-fno-tree-parallelize-loops'
    no_adaptive = '-mno-knc-adaptive-autopar'
    arm_f = (*phinix, bare, adaptive)
    failures = []

    def compile_loop(flags, *extra):
        result = run(*flags, *extra, '-fopt-info-loop-optimized', '-S', source, '-o', asm)
        if result.returncode:
            failures.append(' '.join(flags) + ': ' + result.stderr[-500:])
            return b'', ''
        return asm.read_bytes(), result.stderr

    for shape, extra in (('parallelizable', ()), ('serial-only', ('-DSERIAL_ONLY',))):
        bundled, info = compile_loop(phinix, *extra)
        explicit, _ = compile_loop(arm_f, *extra)
        if bundled != explicit:
            failures.append(shape + ' loop: plain -mphinix assembly differs from arm F')
        if shape == 'parallelizable':
            if b'__knc_autopar_choose_v4' not in bundled or 'optimized: parallelizing ' not in info:
                failures.append('plain -mphinix did not report and emit an adaptive parallel loop')
        elif b'._loopfn.' in bundled:
            failures.append('serial-only loop was outlined')

    for flags, workers in (
            ((*phinix, fixed), 4), ((fixed, *phinix), 4),
            ((*phinix, off), 1), ((off, *phinix), 1),
            ((*phinix, no_adaptive), 1), ((no_adaptive, *phinix), 1),
            ((*phinix, bare, off), 1), ((*phinix, off, fixed), 4),
            ((*phinix, fixed, bare), 0), ((*phinix, bare, fixed), 4),
            ((*phinix, adaptive, no_adaptive), 1),
            ((*phinix, no_adaptive, adaptive), 0)):
        assembly, info = compile_loop(flags, '-fdump-tree-optimized=stderr')
        if workers == 0:
            matches = b'__knc_autopar_choose_v4' in assembly
        elif workers == 1:
            matches = b'._loopfn.' not in assembly
        else:
            matches = re.search(r'GOMP_parallel \(parallel_loop\._loopfn\.\d+, [^,]+, 4, 0\);', info)
        if not matches:
            failures.append(' '.join(flags) + ': expected ' + {0: 'adaptive', 1: 'serial', 4: 'fixed 4'}[workers])
    runner.result('t1 PHINIX adaptive autopar default, arm F identity and overrides', failures)


def autopar(runner, run):
    failures = []
    source = runner.source_dir / 'knc-phinix-omp.c'
    # The build tree's libgomp, when the compiler is the build tree's.
    gomp = runner.gcc_build / 'k1om-mpss-linux/libgomp'
    tree = ['-B%s/' % gomp, '-L' + str(gomp / '.libs')] if runner.cc_flags else []

    for name, flags in (('fixed', ['-ftree-parallelize-loops=4']), ('adaptive', [])):
        exe = runner.out / ('phinix-autopar-' + name + '.mic')
        linked = run('-mphinix', *flags, '-DKNC_PHINIX_AUTOPAR', *tree, source, '-o', exe)
        if linked.returncode:
            failures.append('%s link: exit %d %s' % (name, linked.returncode, linked.stderr[-400:]))
            continue
        elf = runner.command(runner.tool('readelf'), '-d', '-s', '--wide', exe)
        if name == 'fixed' and ('[libgomp.so.1]' not in elf or 'GOMP_parallel@' not in elf):
            failures.append('fixed: expected a generated GOMP_parallel call linked with libgomp.so.1')
        if name == 'adaptive' and ('__knc_autopar_choose_v4' not in elf
                                   or re.search(r'\[lib(?:gomp|pthread)\.so', elf)):
            failures.append('adaptive: expected the worker selector with lazy runtime linkage')
    runner.result('t1 -mphinix autopar links libgomp without explicit -fopenmp', failures)

    source = runner.source_dir / 'knc-parloops-phinix-report.c'
    exe = runner.out / 'phinix-report.mic'
    linked = run('-mphinix', '-ftree-parallelize-loops=4', '-ffunction-sections',
                 '-fdata-sections', '-Wl,--gc-sections', *tree, source, '-o', exe)
    failures = []
    if linked.returncode:
        failures.append(linked.stderr[-600:])
    elif not re.search(r'\bgcc_knc_phinix\b',
                       runner.command(runner.tool('readelf'), '-SW', exe)):
        failures.append('gcc_knc_phinix section was discarded')
    runner.result('t1 PHINIX region records survive --gc-sections', failures)


def autopar_separate(runner, run):
    source = runner.source_dir / 'knc-phinix-omp.c'
    obj = runner.out / 'phinix-separate.o'
    exe = runner.out / 'phinix-separate.mic'
    static = ['-static']
    # The card sysroot ships shared glibc. Use the bootstrap archives for static links.
    bootstrap = runner.tc.parents[3] / 'PhiWeather/.tools/knc-bootstrap/sysroot/usr/lib64'
    static_libdir = runner.env.get('KNC_STATIC_LIBDIR')
    if static_libdir:
        static.append('-L' + static_libdir)
    elif not (runner.sysroot / 'usr/lib64/libc.a').exists() and (bootstrap / 'libc.a').exists():
        static.append('-L' + str(bootstrap))

    failures = []
    compiled = run('-mphinix', '-DKNC_PHINIX_AUTOPAR', '-c', source, '-o', obj)
    if compiled.returncode:
        failures.append('compile: ' + compiled.stderr[-700:])
    else:
        for mode, flags in (('dynamic', []), ('static', static)):
            linked = run(*flags, obj, '-o', exe)
            if linked.returncode:
                failures.append(mode + ' link: ' + linked.stderr[-700:])
                continue
            elf = runner.command(runner.tool('readelf'), '-d', '-s', '--wide', exe)
            if not re.search(r'^\s*\d+:[^\n]*\s\d+\s+__knc_autopar_choose_v4$', elf, re.M):
                failures.append(mode + ' link did not define the adaptive selector')
            if re.search(r'\[lib(?:gomp|pthread)\.so', elf):
                failures.append(mode + ' link added a libgomp or pthread shared dependency')
    runner.result('t1 separately compiled PHINIX objects link without optimization flags', failures)

    hello = runner.out / 'phinix-hello.c'
    hello.write_text('#include <stdio.h>\nint main(void) { return puts("hello") < 0; }\n')
    baseline = runner.out / 'phinix-link-baseline.specs'
    baseline.write_text('*knc_build_gomp_lazy:\n%{r:}\n\n*knc_build_gomp_direct:\n%{r:}\n\n')
    failures = []
    compiled = run('-c', hello, '-o', obj)
    if compiled.returncode:
        failures.append('hello compile: ' + compiled.stderr[-700:])
    else:
        for mode, flags in (('dynamic', []), ('static', static)):
            before = run(*flags, '-specs=' + str(baseline), obj, '-o', exe)
            if before.returncode:
                failures.append(mode + ' baseline link: ' + before.stderr[-700:])
                continue
            expected = exe.read_bytes()
            after = run(*flags, obj, '-o', exe)
            if after.returncode:
                failures.append(mode + ' link: ' + after.stderr[-700:])
            elif exe.read_bytes() != expected:
                failures.append(mode + ' hello ELF differs with the build runtime fallback')
    runner.result('t1 hello links are byte-identical with the PHINIX runtime fallback', failures)
