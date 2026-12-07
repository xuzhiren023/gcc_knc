#!/usr/bin/env python3
"""S15-26: build NPB-CG and HPCG once per scheduler arm with the slot-2 compiler,
report which arms change the code, and write the lead's card job lines.

Host only: no card access.  Every arm is compiled to assembly by the slot-2
build tree (cc1, cc1plus, f951) and linked by the installed driver with the
installed runtimes, so the arms differ in generated code only.
Usage: python tools/s15_26_stage.py [build|harness|census|jobs|reduced]...
"""
import filecmp
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
PROJECT = ROOT.parent.parent if ROOT.parent.name == '.work' else ROOT
SHARED = PROJECT / '.work/_shared'
OUT = SHARED / 'S15-26'
SRC = PROJECT / '.work/_state/s13-02/src'
TREE = SHARED / 'gcc-build-2/gcc'
PREFIX = SHARED / 'gcc-knc-16.2.0-4'
TC = SHARED / 'toolchain'
SYSROOT = TC / 'sysroot'
NPB = SRC / 'NPB3.4.2/NPB3.4-OMP'
HPCG = SRC / 'hpcg-3.1/src'
CXX_HEADERS = PREFIX / 'k1om-mpss-linux/include/c++/16.2.0'
LINK = ['-Wl,-rpath-link,%s/lib64' % SYSROOT, '-Wl,-rpath-link,%s/usr/lib64' % SYSROOT]
BASE = ['-O2', '-march=knc']
# Controls come before the arm they explain: 'doloop' is the counted-loop end
# alone, 'tpc1' the one-thread-per-core latencies alone (S9-20: the parameter
# also changes unrolling), 'noiv' induction-variable selection off alone.
# SMS needs all of them to overlap iterations on i386: with ivopts every
# address shares one in-place induction register, whose anti-dependence makes
# the recurrence bound equal to the whole loop body.
SMS = ['-mknc-doloop', '-fmodulo-sched', '-fmodulo-sched-allow-regmoves']
TPC1 = ['--param=knc-threads-per-core=1']
ARMS = {
    'base': [],
    'doloop': ['-mknc-doloop'],
    'sms': SMS,
    'tpc1': TPC1,
    'sms1': SMS + TPC1,
    'noiv': ['-fno-ivopts'],
    'smsnoiv': SMS + ['-fno-ivopts'],
    'noiv1': ['-fno-ivopts'] + TPC1,
    'smsnoiv1': SMS + ['-fno-ivopts'] + TPC1,
    'sel': ['-fselective-scheduling2', '-fsel-sched-pipelining'],
    'sb': ['-fsched2-use-superblocks'],
    'pre': ['-fschedule-insns', '-fsched-pressure'],
    'pre1': ['-fschedule-insns', '-fsched-pressure'] + TPC1,
}
HOT = {'NPB-CG': ['cg.s'], 'HPCG': ['ComputeSPMV_ref.s', 'ComputeSYMGS_ref.s']}
os.environ['PATH'] = os.pathsep.join([str(TC / 'cygwin/bin'), str(TC / 'cross/bin'),
                                      os.environ['PATH']])


def run(*cmd, cwd=None, check=True):
    cmd = [str(c).replace(chr(92), '/') for c in cmd]
    if cmd[0] != sys.executable.replace(chr(92), '/'):
        # Cygwin programs: f951 cannot open a drive-letter pre-include path.
        cmd = cmd[:1] + [re.sub(r'(^|=|-[BIJL]|,)([A-Za-z]):/', lambda m: '%s/cygdrive/%s/' % (m[1], m[2].lower()), c)
               for c in cmd[1:]]
    done = subprocess.run(cmd, cwd=cwd, text=True,
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    if check and done.returncode:
        raise SystemExit('FAILED %s\n%s' % (' '.join(map(str, cmd)), done.stdout[-3000:]))
    return done


def tree(driver):
    return [TREE / driver, '-B' + TREE.as_posix() + '/', '--sysroot=' + SYSROOT.as_posix()]


def units(program, work):
    """(driver, extra flags, source) for every translation unit of PROGRAM."""
    if program == 'NPB-CG':
        common = ['-I' + str(NPB / 'common')]
        fortran = (['-I' + str(work), '-J' + str(work), '-fintrinsic-modules-path=' +
                    str(TREE.parent / 'k1om-mpss-linux/libgfortran')] + common)
        return ([('xgcc', common, NPB / 'common/wtime.c'),
                 ('xgcc', common, ROOT / 'tools/corpus/environment.c')]
                + [('gfortran', fortran, f) for f in (
                    NPB / 'CG/cg_data.f90', NPB / 'CG/cg.f90', NPB / 'common/print_results.f90',
                    NPB / 'common/randi8.f90', NPB / 'common/timers.f90')])
    cxx = ['-DHPCG_NO_MPI', '-DHPCG_NO_OPENMP', '-I' + str(HPCG), '-nostdinc++']
    for directory in (CXX_HEADERS, CXX_HEADERS / 'k1om-mpss-linux', CXX_HEADERS / 'backward'):
        cxx += ['-isystem', directory]
    return ([('xg++', cxx, f) for f in sorted(HPCG.glob('*.cpp'))]
            + [('xgcc', [], ROOT / 'tools/corpus/environment.c')])


def harness():
    """The card launcher and the HPCG input; quick, no compiler arm is rebuilt."""
    (OUT / 'HPCG').mkdir(parents=True, exist_ok=True)
    run(TC / 'cross/bin/k1om-mpss-linux-gcc', '-O2', ROOT / 'tools/s15_26_quad.c', *LINK,
        '-lrt', '-o', OUT / 'quad')
    run(sys.executable, ROOT / 'tools/knc_lint', OUT / 'quad')
    # S11-28 fixed work (run time 0: one benchmark CG set) on a 48^3 grid instead of
    # 104^3: about a tenth of the 13 minutes per launch, still far outside L2
    # (110,592 rows of 27 nonzeros), so thirteen arms fit in a card window.
    # Runtimes from the installed prefix, the same files for every arm.
    for program in HOT:
        (OUT / program).mkdir(parents=True, exist_ok=True)
        for name in (['libgfortran.so.5'] if program == 'NPB-CG'
                     else ['libstdc++.so.6']) + ['libgcc_s.so.1']:
            path = run(PREFIX / 'bin/k1om-mpss-linux-gcc', '-print-file-name=' + name).stdout.strip()
            # The driver answers with a Cygwin path, and the library is a Cygwin
            # symbolic link, so Cygwin's cp follows it; this Python cannot.
            target = OUT / program / name
            target.unlink(missing_ok=True)
            run('cp', '-L', path, target)
            if not target.is_file() or target.read_bytes()[:4] != b'ELF':
                raise SystemExit('runtime not staged: %s (%s)' % (name, path))
    (OUT / 'HPCG/hpcg.dat').write_text(
        'HPCG fixed work\nS15-26: one benchmark CG set, 48^3\n48 48 48\n0\n', newline='\n')


def build():
    host = OUT / 'host'
    host.mkdir(parents=True, exist_ok=True)
    run('gcc', '-O1', NPB / 'sys/setparams.c', '-o', host / 'setparams')
    harness()
    report = []
    for program in HOT:
        stage = OUT / program
        stage.mkdir(exist_ok=True)
        for arm, flags in ARMS.items():
            work = OUT / 'build' / arm / program
            shutil.rmtree(work, ignore_errors=True)
            work.mkdir(parents=True)
            if program == 'NPB-CG':
                (OUT / 'build' / arm / 'config').mkdir(exist_ok=True)
                (OUT / 'build' / arm / 'config/make.def').write_text(
                    'F77 = gfortran\nFLINK = gfortran\nCC = gcc\nCLINK = gcc\n'
                    'FFLAGS = -O2 -march=knc\nCFLAGS = -O2 -march=knc\nRAND = randi8\n')
                run(host / 'setparams', 'cg', 'A', cwd=work)
            sms = ['-fdump-rtl-sms'] if '-fmodulo-sched' in flags else []
            for driver, extra, source in units(program, work):
                run(*tree(driver), *BASE, *flags, *sms, *extra, '-dumpdir', str(work) + '/',
                    '-S', source, '-o', work / (source.stem + '.s'))
            linker = PREFIX / 'bin' / ('k1om-mpss-linux-' +
                                       ('gfortran' if program == 'NPB-CG' else 'g++'))
            binary = stage / ('workload-' + arm)
            run(linker, *BASE, *sorted(work.glob('*.s')), *LINK, '-lm', '-o', binary)
            run(sys.executable, ROOT / 'tools/knc_lint', binary)
            same = [s.name for s in sorted(work.glob('*.s'))
                    if not filecmp.cmp(s, OUT / 'build/base' / program / s.name, shallow=False)]
            size = run(TC / 'cross/bin/k1om-mpss-linux-size', binary).stdout.splitlines()[1].split()[0]
            report.append('%s %s text=%s differs_from_base=%s' % (
                program, arm, size, ','.join(same) or 'none'))
    (OUT / 'arms.txt').write_text('\n'.join(report) + '\n')
    print('\n'.join(report))


def distinct(program):
    """Arms whose assembly differs from base and from every arm already kept."""
    kept, seen = [], []
    for arm in ARMS:
        whole = [p.read_bytes() for p in sorted((OUT / 'build' / arm / program).glob('*.s'))]
        if whole not in seen:
            kept.append(arm)
            seen.append(whole)
    return kept


TIERS = {'t1': ['base', 'doloop', 'sms', 'noiv', 'smsnoiv', 'sel', 'sb', 'pre'],
         't2': ['base', 'tpc1', 'sms1', 'noiv1', 'smsnoiv1', 'pre1']}
# Rounds per job, by copies on the core.
ROUNDS = {('NPB-CG', 1): 5, ('NPB-CG', 4): 3, ('HPCG', 1): 3, ('HPCG', 4): 2}
# Seconds per launch of one copy: NPB-CG 28 to 32 s on the card (S12-30); HPCG 104^3
# about 780 s there, scaled by rows to 48^3 (0.098) and rounded up.
SECONDS = {'NPB-CG': 32, 'HPCG': 90}


def jobs():
    lines = ['#!/bin/bash', '# Lead only. Git Bash from the repo root, Windows python (card_run).',
             '# Tier t1 answers the ticket; t2 repeats the SMS and pressure arms with the',
             '# one-thread-per-core latencies (--param=knc-threads-per-core=1) and is optional.',
             'set -u', 'mkdir -p .work/_shared/S15-26/capture']
    table = []
    for program in HOT:
        kept = distinct(program)
        names = ([program + '/workload-' + a for a in ARMS]
                 + [program + '/' + p.name for p in sorted((OUT / program).iterdir())
                    if not p.name.startswith('workload-')])
        (OUT / ('files-' + program + '.txt')).write_text(
            ''.join('.work/_shared/S15-26/%s\n' % n for n in names), newline='\n')
        for tier, wanted in TIERS.items():
            arms = [a for a in wanted if a in kept]
            for copies in (1, 4):
                # Four copies share one core's issue slots: allow up to four times
                # the one-copy time, then half again as margin.
                expect = SECONDS[program] * len(arms) * ROUNDS[program, copies]
                limit = int(expect * (4 if copies == 4 else 1) * 1.5) + 120
                tag = '%s-%s-%dtpc' % (program, tier, copies)
                table.append('%s: %d arms x %d rounds, expected %d to %d min, timeout %d s' % (
                    tag, len(arms), ROUNDS[program, copies], expect // 60 + 1,
                    expect * (4 if copies == 4 else 1) // 60 + 1, limit))
                lines.append(
                    'python tools/card_run --benchmark --threads 4 --timeout %d --transfer ssh '
                    '--receipt .work/_shared/S15-26/capture/%s.json --file-list '
                    '.work/_shared/S15-26/files-%s.txt .work/_shared/S15-26/quad %d %d %s '
                    '> .work/_shared/S15-26/capture/%s.out 2> .work/_shared/S15-26/capture/%s.err'
                    % (limit, tag, program, copies, ROUNDS[program, copies], ' '.join(arms), tag, tag))
    (OUT / 'lead.sh').write_text('\n'.join(lines) + '\n', newline='\n')
    print('\n'.join(lines))
    print('\n'.join(table))
    # Register pressure and code size per arm: stack references in the hot units.
    for program in HOT:
        for arm in ARMS:
            text = ''.join((OUT / 'build' / arm / program / n).read_text() for n in HOT[program])
            size = run(TC / 'cross/bin/k1om-mpss-linux-size', OUT / program / ('workload-' + arm))
            print('PRESSURE %s %s text=%s hot_unit_instructions=%d hot_unit_stack_references=%d' % (
                program, arm, size.stdout.splitlines()[1].split()[0],
                len(re.findall(r'^\t[a-z]', text, re.M)), len(re.findall(r'\(%rsp\)', text))))


# Lead, 2026-11-19: run this reduced set first; the full set only if an arm pays here.
REDUCED = {'NPB-CG': ['base', 'sms', 'sel', 'sb', 'pre'],
           'HPCG': ['base', 'smsnoiv', 'sel', 'pre']}


def reduced():
    """lead2.sh: the lead's reduced first card set, with its own short file lists."""
    body, table, low, high = [], [], 0, 0
    for program, arms in REDUCED.items():
        names = ([program + '/workload-' + a for a in arms]
                 + [program + '/' + p.name for p in sorted((OUT / program).iterdir())
                    if not p.name.startswith('workload-')])
        (OUT / ('files-' + program + '-reduced.txt')).write_text(
            ''.join('.work/_shared/S15-26/%s\n' % n for n in names), newline='\n')
    # Lead, 2026-11-19: the one-copy jobs run first; four copies only if an arm pays there.
    for copies in (1, 4):
        for program, arms in REDUCED.items():
            expect = SECONDS[program] * len(arms) * ROUNDS[program, copies]
            most = expect * (4 if copies == 4 else 1)
            limit = int(most * 1.5) + 120
            low, high = low + expect, high + most
            tag = '%s-r-%dtpc' % (program, copies)
            table.append('#   %s: %d arms x %d rounds, %d%s min, timeout %d s' % (
                tag, len(arms), ROUNDS[program, copies], expect // 60 + 1,
                ' to %d' % (most // 60 + 1) if copies == 4 else '', limit))
            body.append(
                'python tools/card_run --benchmark --threads 4 --timeout %d --transfer ssh '
                '--receipt .work/_shared/S15-26/capture/%s.json --file-list '
                '.work/_shared/S15-26/files-%s-reduced.txt .work/_shared/S15-26/quad %d %d %s '
                '> .work/_shared/S15-26/capture/%s.out 2> .work/_shared/S15-26/capture/%s.err'
                % (limit, tag, program, copies, ROUNDS[program, copies], ' '.join(arms), tag, tag))
    lines = ['#!/bin/bash', '# Lead only. Git Bash from the repo root, Windows python (card_run).',
             '# S15-26 reduced first set (lead, 2026-11-19); lead.sh is the full set, run only if',
             '# an arm pays here (median ratio to base 0.95 or lower, every run verified).',
             '# Run the two 1tpc lines first (%d min); the 4tpc lines only if an arm pays there.' % (
                 sum(SECONDS[q] * len(a) * ROUNDS[q, 1] // 60 + 1 for q, a in REDUCED.items())),
             '# Expected exclusive card time: %d to %d minutes in total, plus staging.' % (
                 low // 60 + 1, high // 60 + 1),
             '# One copy per core is the lower figure; four copies on one core may take up to',
             '# four times as long. HPCG seconds are scaled from 104^3, not measured.',
             *table, '# Afterwards: python tools/s15_26_summary.py',
             'set -u', 'mkdir -p .work/_shared/S15-26/capture', *body]
    (OUT / 'lead2.sh').write_text('\n'.join(lines) + '\n', newline='\n')
    print('\n'.join(lines))


def census():
    """Count what SMS did in every unit of the sms arm, from its own dump."""
    for program in HOT:
        for arm in [a for a in ARMS if 'sms' in a]:
          for dump in sorted((OUT / 'build' / arm / program).glob('*.sms')):
            text = dump.read_text(errors='replace')
            counts = {key: len(re.findall(pattern, text, re.M)) for key, pattern in (
                ('loops', r'^SMS loop num'), ('doloop', r'^SMS doloop\s*$'),
                ('not_counted', r'^SMS doloop_register_get failed'),
                ('many_bbs', r'^SMS loop many BBs'), ('many_exits', r'^SMS loop many exits'),
                ('call', r'^SMS loop-with-call'), ('not_single_set', r'^SMS loop-with-not-single-set'),
                ('failed', r'^SMS failed'), ('succeeded', r'SMS succeeded [0-9]'))}
            if counts['loops']:
                iis = re.findall(r'^SMS iis (\d+) (\d+) (\d+)', text, re.M)
                done = re.findall(r'SMS succeeded (\d+) (\d+)', text, re.M)
                print(program, arm, dump.name.split('.')[0], counts, 'iis(rec,mii,max)=%s' % iis,
                      'succeeded(ii,sc)=%s' % done)


if __name__ == '__main__':
    for step in sys.argv[1:] or ['build', 'census', 'jobs']:
        {'build': build, 'harness': harness, 'census': census, 'jobs': jobs, 'reduced': reduced}[step]()
