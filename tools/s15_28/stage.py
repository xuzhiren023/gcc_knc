#!/usr/bin/env python3
"""S15-28: build and lint the card A/B binaries for the oracle table (docs/research/s15-28-autotune.md).

Host only, installed compiler gcc-knc-16.2.0-4, serial M5 primary-panel builds. Reuses S15-09's staging
(tools/s15_09/stage.py: build recipes, inputs, runtime layout, the `ab` driver). Jobs:

  phinix      A = -O2 -march=knc      B = -mphinix                      every development unit
  tpc1        A = -mphinix            B = A --param=knc-threads-per-core=1   loop units
  noprefetch  A = -mphinix            B = A -fno-prefetch-loop-arrays        short-row units
  lto         A = -mphinix            B = A -flto=4                          Q1/Q2, MilkyWay, zlib, SQLite

A candidate job is dropped when the B program's code is identical to A's (objdump), so the card only
runs pairs that can differ. Output: .work/_shared/S15-28/card/{README.md,lead.sh,jobs.json,<job>/<unit>/}.
No card job is started.

  python3 tools/s15_28/stage.py build --units U[,U]   (parallel-safe per unit: only build/<unit>/)
  python3 tools/s15_28/stage.py layout                (after every build: job folders, README, lead.sh)
  python3 tools/s15_28/stage.py exact                 (after the batch: card/lead-exact.sh, see cmd_exact)
"""
import argparse
import importlib.util
import json
import re
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

TOOLS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TOOLS))
spec = importlib.util.spec_from_file_location('s15_09_stage', TOOLS / 's15_09/stage.py')
S = importlib.util.module_from_spec(spec)
spec.loader.exec_module(S)
F, corpus = S.F, S.corpus

OUT = F.SHARED / 'S15-28'
CARD = OUT / 'card'
BUILD = OUT / 'build'
S.CARD = CARD
ARMS = {
    'O2': ['-O2', '-march=knc'],
    'phinix': ['-mphinix'],
    'tpc1': ['-mphinix', '--param=knc-threads-per-core=1'],
    'noprefetch': ['-mphinix', '-fno-prefetch-loop-arrays'],
    'lto': ['-mphinix', '-flto=4'],
}
S.flags_for = lambda arm: ARMS[arm]
UNITS = ['PB-gemm', 'PB-atax', 'PB-cholesky', 'PB-ludcmp', 'PB-jacobi-2d', 'PB-heat-3d', 'STREAM', 'NPB-CG',
         'NPB-EP', 'NPB-MG', 'NPB-IS', 'HPCG', 'zlib', 'SQLite', 'Q1', 'Q2', 'Q4', 'Q6', 'MilkyWay-Nbody']
# The corpus unit Q1/Q2 is two programs behind a pair launcher that finds them by fixed name, so A and B
# cannot share a folder. Each is staged as its own job; tools/s15_28/oracle.py adds the two medians.
assert not set(UNITS) & set(corpus.HELD_OUT)
LOOPS = ['PB-gemm', 'PB-atax', 'PB-cholesky', 'PB-ludcmp', 'PB-jacobi-2d', 'PB-heat-3d', 'STREAM', 'NPB-CG',
         'NPB-MG', 'NPB-IS', 'Q4']
# job -> (A arm, B arm, units). HPCG (about 10 min a launch) and NPB-EP (x87 scalar loop) get only `phinix`.
JOBS = {
    'phinix': ('O2', 'phinix', UNITS),
    'tpc1': ('phinix', 'tpc1', [u for u in LOOPS if u != 'NPB-IS']),  # IS: integer random access
    # Prefetch off is modeled slower on long streams (S8-03), so only the short-row units are run.
    'noprefetch': ('phinix', 'noprefetch', ['PB-heat-3d', 'PB-jacobi-2d', 'NPB-MG', 'Q4']),
    'lto': ('phinix', 'lto', ['Q1', 'Q2', 'MilkyWay-Nbody', 'zlib', 'SQLite']),
}
# Serial seconds per launch at -O2 (m4-baseline.md 7120 column; S15-09 card medians for STREAM, MG, IS,
# MilkyWay 400 bodies, Q1, Q4; HPCG S11-28). Q6 is not recorded: seconds assumed (E).
SECONDS = {'PB-gemm': 1, 'PB-atax': 1, 'PB-cholesky': 12, 'PB-ludcmp': 18, 'PB-jacobi-2d': 1, 'PB-heat-3d': 1,
           'STREAM': 10, 'NPB-CG': 30, 'NPB-EP': 98, 'NPB-MG': 22, 'NPB-IS': 12, 'HPCG': 600, 'zlib': 2,
           'SQLite': 2, 'Q1': 2, 'Q2': 2, 'Q4': 2, 'Q6': 2, 'MilkyWay-Nbody': 160}
REPS = {'NPB-CG': 3, 'NPB-EP': 3, 'MilkyWay-Nbody': 3, 'HPCG': 1}
LAST = ['NPB-EP', 'MilkyWay-Nbody', 'HPCG']
# Predicted B/A, written before any run (model: docs/research/s15-28-autotune.md, section Model).
PRED = {
    'phinix': {'PB-heat-3d': '0.76-0.82 (S15-09: -fpeel-loops alone 0.777)',
               'SQLite': '1.02-1.06 (S15-09: dynamic cost model 1.032, inlining params 1.014)',
               'zlib': '1.00-1.05 (S15-09: inlining params 1.029)',
               'NPB-EP': '1.01-1.05 (S15-09: -ftree-partial-pre 1.029)',
               'MilkyWay-Nbody': '0.96-1.02 (S15-09: peel 0.986, others 1.000)',
               'default': '0.97-1.02 (S15-09: no single -O3 flag moved this unit by 2%)'},
    'tpc1': {'default': '0.95-1.05 (S8-20, S12-21: unroll and prefetch distance change; sign not modeled)'},
    'noprefetch': {'PB-heat-3d': '0.90-1.05 (short rows; S8-03: short loops 9-13% slower with prefetch)',
                   'Q4': '0.90-1.02 (17x31x9 dgemm: short loops)',
                   'default': '1.00-1.20 (S8-03: prefetch gains 2-21% on long streams, so B is slower)'},
    'lto': {'Q1': '0.95-1.00 (S14-07: one full devirtualization in trace)',
            'MilkyWay-Nbody': '0.90-1.05 (S14-07)', 'default': '0.98-1.02 (S14-07: hot functions unchanged)'},
}


_generic = S.build_uncached


def build_uncached(unit, flags, out):
    if unit != 'Q2':
        return _generic(unit, flags, out)
    with open(out / 'build.log', 'w') as log:  # as S15-09 builds Q1 and Q4
        binary = S.genset.build(unit, out / unit, *(corpus.compiler_path('gcc-knc', lang)
                                                    for lang in ('gcc', 'g++', 'gfortran')), flags, log)
        corpus.execute([sys.executable, corpus.ROOT / 'tools/knc_lint', binary], out, log)
        return binary, [], [binary, *S.genset.runtimes(binary, 'gcc-knc', out, log)[1:]]


S.build_uncached = build_uncached


def root():
    return corpus.ROOT.parent.parent if corpus.ROOT.parent.name == '.work' else corpus.ROOT


def build(unit, arm):
    return S.build(unit, arm, BUILD / F.slug(unit) / arm)


def code(binary):
    objdump = str(F.SHARED / 'toolchain/cross/bin/k1om-mpss-linux-objdump')
    text = subprocess.check_output([objdump, '-d', '--no-show-raw-insn', str(binary)], text=True, env=F.env())
    return re.sub(r'(?m)^.*file format.*$', '', text)


def arms_of(unit):
    return sorted({arm for a, b, units in JOBS.values() if unit in units for arm in (a, b)})


def cmd_build(units):
    for unit in units:
        for arm in arms_of(unit):
            build(unit, arm)
            print('built', unit, arm, flush=True)


def cmd_layout():
    ab = S.build_ab()
    lines, dropped = [], []
    for job_name, (a_arm, b_arm, units) in JOBS.items():
        for unit in units:
            (a_bin, run_args, a_files), (b_bin, _, b_files) = build(unit, a_arm), build(unit, b_arm)
            job = CARD / job_name / F.slug(unit)
            shutil.rmtree(job, ignore_errors=True)
            if job_name != 'phinix' and code(a_bin) == code(b_bin):
                dropped.append(dict(job=job_name, unit=unit))
                continue
            job.mkdir(parents=True)
            for f in a_files[1:] + b_files[1:]:
                if not (job / Path(f).name).exists():
                    shutil.copyfile(f, job / Path(f).name)
            shutil.copyfile(a_bin, job / (Path(a_bin).name + '.A'))
            shutil.copyfile(b_bin, job / (Path(b_bin).name + '.B'))
            shutil.copyfile(ab, job / 'ab')
            S.inputs(unit, job)
            S.write_files(job)
            unlink = ['-u', 'nbody_checkpoint'] if unit == 'MilkyWay-Nbody' else []
            reps = REPS.get(unit, 5)
            lines.append(dict(job=job_name, unit=unit, dir=job.relative_to(root()).as_posix(), reps=reps,
                              args=[*unlink, str(reps), './' + Path(a_bin).name + '.A',
                                    './' + Path(b_bin).name + '.B', *run_args],
                              a=' '.join(ARMS[a_arm]), b=' '.join(ARMS[b_arm]),
                              card_seconds=2 * reps * SECONDS[unit],
                              predicted=PRED[job_name].get(unit, PRED[job_name]['default'])))
    lines.sort(key=lambda l: (l['unit'] in LAST and LAST.index(l['unit']) + 1, list(JOBS).index(l['job'])))
    (CARD / 'jobs.json').write_text(json.dumps(dict(jobs=lines, dropped_identical_code=dropped), indent=1))
    write_lists(lines, dropped)
    print('staged %d jobs, dropped %d with identical code, about %d card minutes' % (
        len(lines), len(dropped), sum(l['card_seconds'] + 60 for l in lines) // 60))


EXACT = ['STREAM', 'NPB-CG', 'NPB-MG', 'NPB-EP']  # NPB-IS was shown exact by the first rerun


def cmd_exact():
    """Exactness reruns of the `phinix` pairs, one A and one B launch each; timings stay those of the batch.
    First rerun (FLAGS and microseconds lines dropped): NPB-IS exact; CG, EP, MG and STREAM still differed
    and `ab` did not say where. This one prints the differing lines (DIFF) and compares STREAM's arrays.bin
    by content (-k), with STREAM's four rate lines dropped."""
    ab = S.build_ab()
    lines = [l for l in json.loads((CARD / 'jobs.json').read_text())['jobs']]
    rel = CARD.relative_to(root()).as_posix()
    sh = ['#!/bin/bash', '# S15-28 exactness rerun 2 (generated by tools/s15_28/stage.py exact). Lead only.',
          'set -u', 'cd "$(dirname "$0")/../../../.." || exit 2',
          'run() {', '  local name=$1; shift', '  local capture=%s/out/$name.txt' % rel,
          '  python tools/card_run "$@" > "$capture" 2>&1', '  local status=$?',
          '  echo "JOB $name card_run=$status $(grep -E "^(SUMMARY|DIFF)" "$capture" | tail -13)"', '}']
    for line in lines:
        if line['job'] == 'phinix' and line['unit'] in EXACT:
            shutil.copyfile(ab, root() / line['dir'] / 'ab')
            keep = ['-k', 'arrays.bin'] if line['unit'] == 'STREAM' else []
            one = dict(line, card_seconds=2 * SECONDS[line['unit']] + (60 if keep else 0),
                       args=keep + ['1'] + line['args'][1:])
            sh.append('run exact__%s %s' % (F.slug(line['unit']), card_line(one)))
    (CARD / 'lead-exact.sh').write_text('\n'.join(sh) + '\n', newline='\n')
    print('\n'.join(sh[-4:]))


def card_line(line):
    return '--benchmark --threads 1 --timeout %d --file-list %s/files.txt %s/ab %s' % (
        int(line['card_seconds'] * 1.5 + 120), line['dir'], line['dir'], ' '.join(shlex.quote(a) for a in line['args']))


def write_lists(lines, dropped):
    rel = CARD.relative_to(root()).as_posix()
    out = ['# S15-28 card A/B list (oracle table)', '',
           'Lead only; nothing here has run on the card. Host-built with gcc-knc-16.2.0-4, linted, serial M5',
           'primary-panel builds. `ab` (tools/s15_09/ab.c, with the CORPUS_ENV fix) runs ABBA pairs on the one',
           'core card_run grants and prints `SUMMARY ... B/A <ratio> ... exact yes|no`.',
           'All jobs: `bash %s/lead.sh` from anywhere (resumable; captures in `%s/out/<job>__<unit>.txt`).' % (rel, rel),
           'Expected card time: about %d min for %d jobs (launch times plus about 1 min a job); the %d `phinix`'
           % (sum(l['card_seconds'] + 60 for l in lines) // 60, len(lines), sum(l['job'] == 'phinix' for l in lines)),
           'jobs, which the oracle table cannot do without, are about %d min of that and run first except for the'
           % (sum(l['card_seconds'] + 60 for l in lines if l['job'] == 'phinix') // 60),
           'long units (NPB-EP, MilkyWay, HPCG), which run last.',
           'After the run: `python tools/s15_28/oracle.py` reads the captures and writes the table.', '',
           'Dropped, because B has the same code as A: ' +
           (', '.join('%s/%s' % (d['job'], d['unit']) for d in dropped) or 'none') + '.', '',
           '| Job | Unit | A | B | Pairs | Predicted B/A | Card time |', '| --- | --- | --- | --- | ---: | --- | ---: |']
    out += ['| %s | %s | `%s` | `%s` | %d | %s | %d s |' % (l['job'], l['unit'], l['a'], l['b'], l['reps'],
                                                            l['predicted'], l['card_seconds']) for l in lines]
    out += ['', '## Exact card_run lines', '']
    out += ['`python tools/card_run %s`\n' % card_line(l) for l in lines]
    (CARD / 'README.md').write_text('\n'.join(out) + '\n')
    sh = ['#!/bin/bash',
          '# S15-28 card A/B jobs (generated by tools/s15_28/stage.py). Lead only. Plain card_run calls.',
          'set -u', 'cd "$(dirname "$0")/../../../.." || exit 2', 'mkdir -p %s/out' % rel,
          'run() {', '  local name=$1; shift', '  local capture=%s/out/$name.txt' % rel,
          '  if [ -f "$capture" ] && grep -q "^SUMMARY" "$capture"; then',
          '    echo "JOB $name skipped (done) $(grep "^SUMMARY" "$capture" | tail -1)"', '    return', '  fi',
          '  python tools/card_run "$@" > "$capture" 2>&1', '  local status=$?', '  local summary',
          '  summary=$(grep "^SUMMARY" "$capture" | tail -1)',
          '  echo "JOB $name card_run=$status ${summary:-no SUMMARY line; see $capture}"', '}']
    sh += ['run %s__%s %s' % (l['job'], F.slug(l['unit']), card_line(l)) for l in lines]
    (CARD / 'lead.sh').write_text('\n'.join(sh) + '\n', newline='\n')
    (CARD / 'lead.sh').chmod(0o755)


def main():
    p = argparse.ArgumentParser()
    p.add_argument('command', choices=['build', 'layout', 'exact'])
    p.add_argument('--units')
    args = p.parse_args()
    if args.command == 'build':
        cmd_build(args.units.split(',') if args.units else UNITS)
    elif args.command == 'exact':
        cmd_exact()
    else:
        cmd_layout()


if __name__ == '__main__':
    main()
