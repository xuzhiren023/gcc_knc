#!/usr/bin/env python3
"""S15-75: no-change check and card A/B for the density-independent memory-bridge cost (lead runs the card).

The compiler is the slot-4 build (KNC_GCC_SLOT, default 4): wrappers in .work/_shared/S15-75/cc/bin run the
installed gcc-knc-16.2.0-5 driver with cc1/cc1plus/f951 from that build and the installed runtimes, as
tools/s12_21_phase2.py does. Build recipes, inputs and the `ab` driver come from S15-28 (tools/s15_28/stage.py,
through S15-09's staging).

  python3 tools/s15_75/stage.py build --tag before|after --arms phinix[,tpc1] [--units U,...]
  python3 tools/s15_75/stage.py compare     -mphinix code (objdump) of every S15-28 unit, before against after
  python3 tools/s15_75/stage.py layout      card jobs: A = -mphinix, B = A --param=knc-threads-per-core=1 (after)

Output: .work/_shared/S15-75/{cc,build/<tag>,card}. No card job is started.
"""
import argparse
import importlib.util
import json
import os
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

TOOLS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TOOLS))
spec = importlib.util.spec_from_file_location('s15_28_stage', TOOLS / 's15_28/stage.py')
T = importlib.util.module_from_spec(spec)
spec.loader.exec_module(T)
S, F, corpus = T.S, T.F, T.corpus
import storage  # noqa: E402

OUT = F.SHARED / 'S15-75'
CC = OUT / 'cc'
CARD = OUT / 'card'
PREFIX = F.SHARED / 'gcc-knc-16.2.0-5'
GCC = Path(storage.gcc_build_dir(T.root(), os.environ.get('KNC_GCC_SLOT', '4')))
# The ticket's seven units of S15-28's tpc1 list. Predicted B/A (docs/research/s15-44-density-param.md,
# "Mechanism check: result"), written before any run.
UNITS = ['PB-ludcmp', 'PB-atax', 'PB-gemm', 'PB-cholesky', 'STREAM', 'NPB-MG', 'NPB-CG']
PRED = {'PB-ludcmp': '0.88-0.94', 'PB-atax': '0.96', 'PB-gemm': '0.975', 'PB-cholesky': '1.00 (noise)',
        'STREAM': '1.01-1.03', 'NPB-MG': '1.00-1.02', 'NPB-CG': '0.98-1.01'}
# S15-28 tpc1 B/A (ECC on), for the acceptance rule "the three gains within 1% of S15-28's".
S15_28 = {'PB-ludcmp': 0.876, 'PB-atax': 0.962, 'PB-gemm': 0.975, 'PB-cholesky': 1.044, 'STREAM': 1.082,
          'NPB-MG': 1.086, 'NPB-CG': 1.027}


def wrappers():
    driver = PREFIX / 'bin/k1om-mpss-linux-gcc'
    libgcc = Path(subprocess.check_output([str(driver), '-print-libgcc-file-name'], text=True,
                                          env=F.env()).strip()).parent
    fortran = Path(subprocess.check_output([str(PREFIX / 'bin/k1om-mpss-linux-gfortran'),
                                            '-print-file-name=libgfortran.so'], text=True, env=F.env()).strip()).parent
    (CC / 'bin').mkdir(parents=True, exist_ok=True)
    for language in ('gcc', 'g++', 'gfortran'):
        command = [str(PREFIX / 'bin' / ('k1om-mpss-linux-' + language)), '-B' + str(libgcc) + '/',
                   '-B' + str(GCC / 'gcc') + '/', '-L' + str(libgcc)]
        if language == 'gfortran':
            command += ['-L' + str(fortran),
                        '-fintrinsic-modules-path=' + str(GCC / 'k1om-mpss-linux/libgfortran')]
        path = CC / 'bin' / ('k1om-mpss-linux-' + language)
        path.write_text('#!/bin/sh\nexec ' + shlex.join(command) + ' "$@"\n', newline='\n')
        path.chmod(0o755)
    corpus.compiler_prefix = lambda compiler: CC


def use(tag):
    stamp = json.loads((GCC / '.gcc-build-stamp.json').read_text())
    if not stamp.get('clean'):
        raise SystemExit('slot build is not clean: %s' % stamp)
    wrappers()
    T.BUILD = OUT / 'build' / tag
    T.CARD = S.CARD = CARD
    return stamp['commit']


def cmd_build(tag, arms, units):
    commit = use(tag)
    (OUT / 'build' / tag).mkdir(parents=True, exist_ok=True)
    (OUT / 'build' / tag / 'commit.txt').write_text(commit + '\n')
    for unit in units:
        for arm in arms:
            T.build(unit, arm)
            print('built', tag, unit, arm, flush=True)


def cmd_compare():
    same, differ = [], []
    for unit in T.UNITS:
        a, b = (json.loads((OUT / 'build' / tag / F.slug(unit) / 'phinix/result.json').read_text())[0]
                for tag in ('before', 'after'))
        (same if T.code(a) == T.code(b) else differ).append(unit)
    print('identical -mphinix code: %d of %d units' % (len(same), len(T.UNITS)))
    print('different: ' + (', '.join(differ) or 'none'))
    return 1 if differ else 0


def cmd_layout():
    use('after')
    ab = S.build_ab()
    lines = []
    for unit in UNITS:
        (a_bin, run_args, a_files), (b_bin, _, b_files) = T.build(unit, 'phinix'), T.build(unit, 'tpc1')
        job = CARD / F.slug(unit)
        shutil.rmtree(job, ignore_errors=True)
        job.mkdir(parents=True)
        for f in a_files[1:] + b_files[1:]:
            if not (job / Path(f).name).exists():
                shutil.copyfile(f, job / Path(f).name)
        shutil.copyfile(a_bin, job / (Path(a_bin).name + '.A'))
        shutil.copyfile(b_bin, job / (Path(b_bin).name + '.B'))
        shutil.copyfile(ab, job / 'ab')
        S.inputs(unit, job)
        S.write_files(job)
        reps = T.REPS.get(unit, 5)
        lines.append(dict(unit=unit, dir=job.relative_to(T.root()).as_posix(), reps=reps,
                          args=[str(reps), './' + Path(a_bin).name + '.A', './' + Path(b_bin).name + '.B', *run_args],
                          card_seconds=2 * reps * T.SECONDS[unit], predicted=PRED[unit], s15_28=S15_28[unit]))
    (CARD / 'jobs.json').write_text(json.dumps(lines, indent=1))
    rel = CARD.relative_to(T.root()).as_posix()
    sh = ['#!/bin/bash', '# S15-75 card A/B (generated by tools/s15_75/stage.py layout). Lead only.',
          'set -u', 'cd "$(dirname "$0")/../../../.." || exit 2', 'mkdir -p %s/out' % rel,
          'run() {', '  local name=$1; shift', '  local capture=%s/out/$name.txt' % rel,
          '  python tools/card_run "$@" > "$capture" 2>&1', '  local status=$?',
          '  echo "JOB $name card_run=$status $(grep "^SUMMARY" "$capture" | tail -1)"', '}']
    sh += ['run %s %s' % (F.slug(l['unit']), T.card_line(l)) for l in lines]
    (CARD / 'lead.sh').write_text('\n'.join(sh) + '\n', newline='\n')
    (CARD / 'lead.sh').chmod(0o755)
    for l in lines:
        print('python tools/card_run ' + T.card_line(l))
    print('about %d card minutes' % (sum(l['card_seconds'] + 60 for l in lines) // 60))


def cmd_cg():
    """NPB-CG rerun with a control. Both earlier CG jobs ran 2-3 times slower than S15-77's same-evening launches,
    whose conj_grad_ is instruction-identical to A's. The job runs S15-44's `show` (wall time and NPB's
    "Time in seconds" per launch): R (S15-77's -mphinix CG, 28.8-31.0 s that evening) against A first and last,
    with three A/B pairs between them. R slow too: the card; R fast and A slow: A's code (outside conj_grad_)."""
    job = CARD / 'NPB-CG-diag'
    shutil.rmtree(job, ignore_errors=True)
    job.mkdir(parents=True)
    src = CARD / 'NPB-CG'
    for name in ('workload.A', 'workload.B'):
        shutil.copyfile(src / name, job / name)
    shutil.copyfile(F.SHARED / 'S15-77/build/knc-phinix/NPB-CG/workload', job / 'workload.R')
    shutil.copyfile(F.SHARED / 'S15-44/card/show', job / 'show')
    (job / 'run.sh').write_text('#!/bin/sh\n# S15-75 NPB-CG rerun with control R (tools/s15_75/stage.py cg)\n'
                                'cd "$(dirname "$0")" || exit 2\n'
                                'echo "PHASE R-A-1"; ./show 1 ./workload.R ./workload.A || exit 1\n'
                                'echo "PHASE A-B"; ./show 3 ./workload.A ./workload.B || exit 1\n'
                                'echo "PHASE R-A-2"; ./show 1 ./workload.R ./workload.A || exit 1\n', newline='\n')
    files = [job / n for n in ('workload.A', 'workload.B', 'workload.R', 'show')] + \
        [CARD / 'runtime' / n for n in ('libgcc_s.so.1', 'libgfortran.so.5')]
    (job / 'files.txt').write_text(''.join(f.relative_to(T.root()).as_posix() + '\n' for f in files), newline='\n')
    rel = job.relative_to(T.root()).as_posix()
    # Ten launches; up to 110 s each as in the slow runs.
    print('python tools/card_run --benchmark --threads 1 --timeout 1800 --file-list %s/files.txt %s/run.sh'
          % (rel, rel))


def main():
    p = argparse.ArgumentParser()
    p.add_argument('command', choices=['build', 'compare', 'layout', 'cg'])
    p.add_argument('--tag', choices=['before', 'after'])
    p.add_argument('--arms', default='phinix')
    p.add_argument('--units')
    args = p.parse_args()
    if args.command == 'build':
        return cmd_build(args.tag, args.arms.split(','), args.units.split(',') if args.units else T.UNITS)
    if args.command == 'cg':
        return cmd_cg()
    return cmd_compare() if args.command == 'compare' else cmd_layout()


if __name__ == '__main__':
    sys.exit(main())
