"""S15-05: OpenMP declare simd clones under -march=knc (ADR-0014 amendment 2).

T1: the C tests under -fopenmp-simd (their own directives; S15-19 adds the
declined wide-result clones) and the first under -fopenmp, and the
Fortran test under both. T2: caller and callee in separate objects link into
the card program, left in .work/_shared/S15-05/ for the lead's card run.
"""
import re
import shutil
import sys

import check

C_CLONES = {'_ZGVkN16v_poly', '_ZGVkM16v_gate', '_ZGVkN16vul_ramp', '_ZGVkN8v_dpoly',
            '_ZGVkN16vv_imix', '_ZGVkM16vv_imix'}
F_PREFIX = '__s15_05_MOD_'
F_CLONES = {'_ZGVkN16v_' + F_PREFIX + 'fpoly', '_ZGVkM16v_' + F_PREFIX + 'fgate',
            '_ZGVkN16vul_' + F_PREFIX + 'framp', '_ZGVkN8v_' + F_PREFIX + 'fdpoly'}
F_CALLS = {'call_fpoly': '_ZGVkN16v_' + F_PREFIX + 'fpoly',
           'call_fgate': '_ZGVkM16v_' + F_PREFIX + 'fgate',
           'call_framp': '_ZGVkN16vul_' + F_PREFIX + 'framp',
           'call_fdpoly': '_ZGVkN8v_' + F_PREFIX + 'fdpoly'}


def family(assembly, expected):
    """The defined clones are exactly EXPECTED: one family, no x86 letter."""
    defined = set(re.findall(r'^(_ZGV\w+):', assembly, re.M))
    failures = []
    if defined != expected:
        failures.append('clones defined: %s, expected %s'
                        % (' '.join(sorted(defined)) or 'none', ' '.join(sorted(expected))))
    other = sorted(set(re.findall(r'\b_ZGV[^k]\w+', assembly)))
    if other:
        failures.append('other ISA letters: ' + ' '.join(other))
    return failures


def compile_asm(runner, compiler, source, stem, *options):
    asm = runner.out / (stem + '.s')
    obj = asm.with_suffix('.o')
    compiled = runner.command(compiler, *runner.cc_flags, '-O2', '-march=knc', *options,
                              '--sysroot=' + str(runner.sysroot), '-J', runner.out,
                              '-S', source, '-o', asm, check=False)
    if compiled.returncode:
        return None, ['compile: ' + compiled.stdout[-1200:]]
    runner.command(runner.tool('as'), '--march=k1om', asm, '-o', obj)
    runner.command(sys.executable, runner.root / 'tools/knc_lint', asm, obj)
    return asm.read_text(), []


def t1(runner, sources=True):
    c_source = runner.source_dir / 'knc-declare-simd.c'
    if sources:  # the default T1 run already scans every tests/t1/*.c
        runner.t1_sources([c_source, runner.source_dir / 'knc-declare-simd-wide.c'])
    assembly, failures = compile_asm(runner, runner.cc, c_source, 'declare-simd-openmp',
                                     '-fopenmp')
    runner.result('t1 knc-declare-simd.c -fopenmp clone family',
                  failures or family(assembly, C_CLONES))
    name = (runner.cc.name.replace('gcc', 'gfortran') if getattr(runner.args, 'cc', None)
            else 'gfortran')
    gfortran = runner.cc.with_name(name)
    for flag in ('-fopenmp-simd', '-fopenmp'):
        assembly, failures = compile_asm(runner, gfortran, runner.source_dir / 'knc-declare-simd.f90',
                                         'declare-simd-fortran' + flag, flag)
        if not failures:
            failures = family(assembly, F_CLONES)
            for caller, clone in F_CALLS.items():
                body = runner.function_body(assembly, F_PREFIX + caller)
                if body is None or not re.search(r'\bcall\s+' + clone + r'\b', body):
                    failures.append(caller + ' does not call ' + clone)
            body = runner.function_body(assembly, '_ZGVkN16v_' + F_PREFIX + 'fpoly') or ''
            if not re.search(r'\bv(?:mul|fmadd\w*)ps\b.*%zmm', body):
                failures.append('fpoly clone body is not packed')
        runner.result('t1 knc-declare-simd.f90 ' + flag, failures)


def t2(runner):
    """Declaration-only caller object against the object that defines the clones."""
    source = runner.source_dir / 'knc-declare-simd.c'
    failures, objects = [], []
    for role in ('CALLER', 'CALLEE'):
        obj = runner.out / ('declare-simd-' + role.lower() + '.o')
        compiled = runner.command(runner.cc, *runner.cc_flags, '-O2', '-march=knc',
                                  '-fopenmp-simd', '-DS15_MAIN', '-DS15_' + role + '_ONLY',
                                  '--sysroot=' + str(runner.sysroot), '-c', source, '-o', obj,
                                  check=False)
        if compiled.returncode or compiled.stdout.strip():
            failures.append(role.lower() + ' compile: ' + compiled.stdout[-1200:])
        objects.append(obj)
    elf = runner.out / 'declare-simd.mic'
    if not failures:
        undefined = set(re.findall(r'\bU\s+(_ZGV\w+)', runner.command(runner.tool('nm'), '-u', objects[0])))
        defined = set(re.findall(r'\bT\s+(_ZGV\w+)',
                                 runner.command(runner.tool('nm'), '--defined-only', objects[1])))
        if not undefined or undefined - defined:
            failures.append('caller needs %s; callee defines %s'
                            % (' '.join(sorted(undefined)) or 'no clone', ' '.join(sorted(defined))))
        if defined != C_CLONES:
            failures.append('callee clones: ' + ' '.join(sorted(defined)))
    if not failures:
        linked = runner.command(runner.cc, *runner.cc_flags, '--sysroot=' + str(runner.sysroot),
                                *objects, '-o', elf, check=False)
        lint = linked if linked.returncode else runner.command(
            sys.executable, runner.root / 'tools/knc_lint', elf, check=False)
        if lint.returncode:
            failures.append('link or lint: ' + lint.stdout[-1200:])
        else:
            staged = check.PROJECT / '.work/_shared/S15-05'
            staged.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(elf, staged / elf.name)
            runner.say('Card input: ' + str(staged / elf.name))
    runner.result('t2 declare simd caller / callee objects link', failures)
