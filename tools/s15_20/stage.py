#!/usr/bin/env python3
"""S15-20: build and stage the parked-threads card A/B under .work/_shared/S15-20 (no card job).

  python3 tools/s15_20/stage.py base    libgomp-A.so.1: the slot's build tree libgomp, which must be a
                                        clean build of knc itself (before this ticket's change)
  python3 tools/s15_20/stage.py ab      libgomp-B.so.1: the slot's build tree libgomp, a clean build of
                                        the ticket branch; launcher, probes, file lists, region tables
                                        and ab.sh

Run with the shared Cygwin Python (PATH: .work/_shared/toolchain/cygwin/bin first).  The probes and
the launcher are built with the newest installed prefix, gcc-knc-16.2.0-4; every card job loads the
libgomp copied here from the slot's build tree (KNC_GCC_SLOT, default 4), never an installed one.
NPB-MG and NPB-CG are S13-02's staged class A builds (region timer linked), reused unchanged; their
region tables are what S13-02's analyze.py replay printed for its captures (2026-11-18).
"""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
SHARED = ROOT.parent / '_shared' if ROOT.parent.name == '.work' else ROOT / '.work/_shared'
MAIN = SHARED.parent.parent
STAGE = SHARED / 'S15-20'
HERE = Path(__file__).resolve().parent
S15_17 = HERE.parent / 's15_17'
GCC = SHARED / 'gcc-knc-16.2.0-4/bin/k1om-mpss-linux-gcc'
SYSROOT = SHARED / 'toolchain/sysroot'
LINK = ['-Wl,-rpath-link,%s' % (SYSROOT / 'lib64'), '-Wl,-rpath-link,%s' % (SYSROOT / 'usr/lib64')]
S13 = '.work/_shared/S13-02'
REL = '.work/_shared/S15-20'
# Mixed replay (S13-02 phase 1 step 4): the best single density and the team size of each region,
# in threads per core, by region key.
REPLAY = {
    'NPB-MG': ('s1', '-29632=4,-33344=1,-54656=2,-57408=4,-57856=1,-58304=1,-58752=1,-6144=1,-61696=4,'
                     '-63104=1,-8000=1'),
    'NPB-CG': ('s2', '-19968=1,-21184=2,-21632=2,-29952=3,-6144=2,-8384=1'),
}


def run(command):
    print('+', ' '.join(map(str, command)), flush=True)
    subprocess.run(list(map(str, command)), check=True)


def git(repo, *args):
    env = dict(os.environ, GIT_CONFIG_COUNT='1', GIT_CONFIG_KEY_0='safe.directory', GIT_CONFIG_VALUE_0='*')
    return subprocess.check_output(['git', '-C', str(repo), *args], text=True, env=env).strip()


def built_library(want_knc):
    """The slot's libgomp, if its build tree is a clean build of the tree's HEAD, and that HEAD is
    knc itself (WANT_KNC) or a branch ahead of it."""
    slot = os.environ.get('KNC_GCC_SLOT', '4')
    tree = SHARED / ('gcc-%s' % slot)
    build = SHARED / ('gcc-build-%s' % slot)
    stamp = json.loads((build / '.gcc-build-stamp.json').read_text())
    head, knc = git(tree, 'rev-parse', 'HEAD'), git(tree, 'rev-parse', 'knc')
    if not stamp.get('clean') or stamp.get('commit') != head:
        raise RuntimeError('slot %s is not a clean build of its HEAD %s' % (slot, head[:11]))
    if (head == knc) != want_knc:
        raise RuntimeError('slot %s HEAD %s is%s knc' % (slot, head[:11], ' not' if want_knc else ''))
    return build / 'k1om-mpss-linux/libgomp/.libs/libgomp.so.1.0.0', head[:11]


def base():
    library, head = built_library(True)
    STAGE.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(library, STAGE / 'libgomp-A.so.1')
    (STAGE / 'A.txt').write_text('libgomp-A.so.1: slot build of knc %s\n' % head, newline='\n')
    print('staged', STAGE / 'libgomp-A.so.1', head)


def card(name, files, limit, timeout, reps, configs, program):
    return ('python tools/card_run --benchmark --threads 240 --timeout %d --transfer ssh '
            '--receipt $OUT/%s.json --file-list $S/files-%s.txt $S/s15_launch %d %d %s %s '
            '> $OUT/%s.out 2> $OUT/%s.err' % (timeout, name, files, reps, limit, configs, program, name, name))


def ab():
    library, head = built_library(False)
    if not (STAGE / 'libgomp-A.so.1').is_file():
        raise RuntimeError('libgomp-A.so.1 is missing: stage base from a build of knc first')
    (STAGE / 'capture').mkdir(exist_ok=True)
    run([GCC, '-O2', '-Wall', S15_17 / 'launch.c', *LINK, '-o', STAGE / 's15_launch'])
    run([GCC, '-O2', '-Wall', '-fopenmp', HERE / 'park_probe.c', *LINK, '-o', STAGE / 'park_probe'])
    run([GCC, '-O2', '-Wall', '-fopenmp', S15_17 / 'omp_cost.c', *LINK, '-o', STAGE / 'omp_cost'])
    run([sys.executable, MAIN / 'tools/knc_lint', STAGE / 's15_launch', STAGE / 'park_probe',
         STAGE / 'omp_cost', library])
    shutil.copyfile(library, STAGE / 'libgomp-B.so.1')
    for name in ('s15_launch', 'park_probe', 'omp_cost'):
        os.chmod(STAGE / name, 0o755)
    libs = [REL + '/libgomp-A.so.1', REL + '/libgomp-B.so.1']
    lists = {'probe': [REL + '/park_probe', REL + '/omp_cost'] + libs}
    for program, (_, table) in REPLAY.items():
        (STAGE / program).mkdir(exist_ok=True)
        (STAGE / program / 'regions.txt').write_text(table + '\n', newline='\n')
        runtime = ['libgfortran.so.5', 'libgcc_s.so.1']
        lists[program] = ([S13 + '/%s/workload' % program] + [S13 + '/%s/%s' % (program, f) for f in runtime]
                          + [REL + '/%s/regions.txt' % program] + libs)
    for name, files in lists.items():
        (STAGE / ('files-%s.txt' % name)).write_text('\n'.join(files) + '\n', newline='\n')
    a_text = (STAGE / 'A.txt').read_text().strip()
    lines = [
        '#!/bin/bash',
        '# S15-20 card A/B. Lead only; run from the main checkout in Git Bash.',
        '# Generated by tools/s15_20/stage.py ab. A = %s; B = libgomp-B.so.1: slot build of' % a_text,
        '# the ticket branch %s. Every job runs each configuration with A and B in turn (ABBA over' % head,
        '# repeats). +p0 sets GOMP_KNC_PARK=0 (B then lets surplus threads exit, as A; A ignores it).',
        '# Expected card time: about 10 min (jobs of about 0.5, 3, 2, 2.5 and 1 min plus transfers).',
        '#',
        '# Decision rule (engineer, before the run; docs/research/s15-20-parked-threads.md):',
        '#  1. ab-check: every "check" line all_ok=1 and places equal in all builds: required. B without',
        '#     +p0 must show kernel_threads equal to largest_team; A shows more.',
        '#  2. ab-time, d0: shrink_grow_quarter grow_us B/A at most 0.05 (predicted 0.15-0.5 ms against',
        '#     about 80 ms); above 4 ms the mechanism is rejected. shrink_us B/A at most 1.5;',
        '#     small_work_after_shrink B/A at most 1.03; small_work_steady within spread.',
        '#  3. ab-omp (one team size throughout): no case more than 5% slower in B at 240 threads.',
        '#  4. Replays: NPB-MG s4+r (mixed) B under 1.5 s (predicted 0.72-0.90, A about 11.6) and NPB-CG',
        '#     s4+r B under 0.80 s (predicted 0.60-0.70, A about 1.55); d0, s4 and the best single density',
        '#     within 3% of A; every run verified.',
        'set -u', 'S=%s' % REL, 'OUT=$S/capture', 'mkdir -p $OUT', '',
        '# 1. Correctness, about 0.5 min: team size, places, affinity masks, threadprivate and thread',
        '#    count over 59 regions of changing size. d0 = default 240; t120; s4 = explicit places.',
        card('ab-check', 'probe', 120, 900, 2, 'd0,t120,s4,d0+p0', './park_probe check'), '',
        '# 2. Entry times, about 3 min: shrink and grow, grow after a 300 ms gap, work beside parked threads.',
        card('ab-time', 'probe', 120, 1500, 3, 'd0,t120,d0/p,d0+p0', './park_probe time'), '',
        '# 3. One team size throughout (S15-17 probe), about 2 min: nothing may get slower.',
        card('ab-omp', 'probe', 120, 1500, 3, 'd0,t60', './omp_cost all'), '',
        '# 4. NPB-MG and NPB-CG class A (S13-02 builds), 5 runs each per build: the default, the default',
        '#    written out, the best single density, and the mixed replay (s4 with the team size of each',
        '#    region from regions.txt). About 2.5 and 1 min.',
    ]
    for program, (reference, _) in REPLAY.items():
        lines.append(card('ab-' + program, program, 60, 1500, 5, 'd0,s4,%s,s4+r' % reference, './workload'))
    lines += ['', 'python $S/analyze.py $OUT/ab-*.out | tee $OUT/ab-table.txt']
    (STAGE / 'ab.sh').write_text('\n'.join(lines) + '\n', newline='\n')
    shutil.copyfile(HERE / 'analyze.py', STAGE / 'analyze.py')
    shutil.copyfile(S15_17 / 'analyze.py', STAGE / 'analyze_s15_17.py')
    print('staged', STAGE)


if __name__ == '__main__':
    if sys.argv[1:] == ['base']:
        base()
    elif sys.argv[1:] == ['ab']:
        ab()
    else:
        sys.exit(__doc__)
