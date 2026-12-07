#!/usr/bin/env python3
"""S15-50: build and lint the card A/B binaries for 2 MiB pages (A = without, B = linked -mknc-huge-alloc).

Host only, installed compiler gcc-knc-16.2.0-5 (the first install with -mknc-huge-alloc). Reuses S15-28's
staging (which reuses S15-09's): build recipes, inputs, runtime layout and the `ab` driver. Jobs:

  huge-O2      A = -O2 -march=knc   B = A -mknc-huge-alloc     gemm, atax, jacobi-2d, heat-3d, HPCG, zlib
  huge-phinix  A = -mphinix         B = A -mknc-huge-alloc     cholesky, ludcmp

Also stages `verify`: one launch of gemm's B binary with KNC_HUGE_ALLOC_REPORT=1, to show the blocks were
mapped on 2 MiB pages (a refused mapping falls back to glibc silently, which would make the pair a null test).
Output: .work/_shared/S15-50/card/{README.md,lead.sh,jobs.json,<job>/<unit>/}. No card job is started.

  python3 tools/s15_50/stage.py build     (about the same cost as S15-28's builds for these units)
  python3 tools/s15_50/stage.py layout
"""
import importlib.util
import json
import shlex
import shutil
import sys
from pathlib import Path

TOOLS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TOOLS))
spec = importlib.util.spec_from_file_location('s15_28_stage', TOOLS / 's15_28/stage.py')
T = importlib.util.module_from_spec(spec)
spec.loader.exec_module(T)
S, F, corpus = T.S, T.F, T.corpus

PREFIX5 = F.SHARED / 'gcc-knc-16.2.0-5'
corpus.compiler_prefix = lambda compiler: PREFIX5
S.PREFIX4 = PREFIX5
OUT = F.SHARED / 'S15-50'
CARD, BUILD = OUT / 'card', OUT / 'build'
S.CARD = CARD
HUGE = '-mknc-huge-alloc'
ARMS = {'O2': ['-O2', '-march=knc'], 'O2h': ['-O2', '-march=knc', HUGE],
        'phinix': ['-mphinix'], 'phinixh': ['-mphinix', HUGE]}
S.flags_for = lambda arm: ARMS[arm]
# job -> (A arm, B arm, units)
JOBS = {
    'huge-O2': ('O2', 'O2h', ['PB-gemm', 'PB-atax', 'PB-jacobi-2d', 'PB-heat-3d', 'HPCG', 'zlib']),
    'huge-phinix': ('phinix', 'phinixh', ['PB-cholesky', 'PB-ludcmp']),
}
REPS = {'HPCG': 1}
LAST = ['HPCG']
# Predicted B/A, written before any run. S15-14 (4 KiB vs 2 MiB, -O2, six pairs): cholesky 0.933, ludcmp 0.912.
# Gemm/atax/jacobi/heat-3d at N=default keep their arrays under a few MiB to tens of MiB; the gain is TLB
# misses, which show only where a loop streams or strides over more pages than the 64-entry L1 DTLB holds.
PRED = {
    'PB-cholesky': '0.90-0.97 (S15-14: 0.933 on -O2; the -mphinix build changes code, not allocation)',
    'PB-ludcmp': '0.88-0.96 (S15-14: 0.912 on -O2)',
    'PB-gemm': '0.97-1.00 (blocked reuse; arrays are re-read, DTLB misses are few)',
    'PB-atax': '0.95-1.00 (matrix streamed once per sweep)',
    'PB-jacobi-2d': '0.97-1.01', 'PB-heat-3d': '0.95-1.01 (plane stride crosses pages)',
    'HPCG': '0.95-1.00 (sparse gather over a large vector; one pair)',
    'zlib': '0.99-1.01 (small blocks stay on glibc: the 8 MiB input buffer is the only large block)',
}


def root():
    return T.root()


def build(unit, arm):
    return S.build(unit, arm, BUILD / F.slug(unit) / arm)


def card_line(line):
    return '--benchmark --threads 1 --timeout %d --file-list %s/files.txt %s/ab %s' % (
        int(line['card_seconds'] * 1.5 + 120), line['dir'], line['dir'], ' '.join(shlex.quote(a) for a in line['args']))


def cmd_build():
    for a, b, units in JOBS.values():
        for unit in units:
            for arm in (a, b):
                build(unit, arm)
                print('built', unit, arm, flush=True)


VERIFY_SH = """#!/bin/sh
# S15-50: run.sh PROGRAM [ARGS]: the runtime's one-line report at exit, then PROGRAM.
KNC_HUGE_ALLOC_REPORT=1
export KNC_HUGE_ALLOC_REPORT
exec "$@"
"""


def cmd_layout():
    ab = S.build_ab()
    lines = []
    for job_name, (a_arm, b_arm, units) in JOBS.items():
        for unit in units:
            (a_bin, run_args, a_files), (b_bin, _, b_files) = build(unit, a_arm), build(unit, b_arm)
            job = CARD / job_name / F.slug(unit)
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
            reps = REPS.get(unit, 5)
            lines.append(dict(job=job_name, unit=unit, dir=job.relative_to(root()).as_posix(), reps=reps,
                              args=[str(reps), './' + Path(a_bin).name + '.A', './' + Path(b_bin).name + '.B', *run_args],
                              a=' '.join(ARMS[a_arm]), b=' '.join(ARMS[b_arm]),
                              card_seconds=2 * reps * T.SECONDS[unit], predicted=PRED[unit]))
    lines.sort(key=lambda l: l['unit'] in LAST)
    # verify: gemm's B binary alone, with the report switched on
    gemm = next(l for l in lines if l['unit'] == 'PB-gemm')
    vdir = CARD / 'verify'
    shutil.rmtree(vdir, ignore_errors=True)
    vdir.mkdir(parents=True)
    b_name = gemm['args'][2][2:]
    shutil.copyfile(CARD / 'huge-O2/pb-gemm' / b_name, vdir / b_name)
    (vdir / 'run.sh').write_text(VERIFY_SH, newline='\n')
    rel = vdir.relative_to(root()).as_posix()
    (vdir / 'files.txt').write_text('%s/%s\n%s/run.sh\n' % (rel, b_name, rel), newline='\n')
    verify = '--threads 1 --timeout 120 --file-list %s/files.txt %s/run.sh ./%s' % (rel, rel, b_name)
    (CARD / 'jobs.json').write_text(json.dumps(dict(jobs=lines, verify=verify), indent=1))
    write_lists(lines, verify)
    print('staged %d jobs plus verify, about %d card minutes' % (len(lines), sum(l['card_seconds'] + 60 for l in lines) // 60 + 1))


def write_lists(lines, verify):
    rel = CARD.relative_to(root()).as_posix()
    out = ['# S15-50 card A/B list: 2 MiB pages (-mknc-huge-alloc)', '',
           'Lead only; nothing here has run on the card. Host-built with gcc-knc-16.2.0-5, linted, serial builds.',
           'A = the arm without the option, B = A linked `-mknc-huge-alloc`. `ab` (tools/s15_09/ab.c) runs ABBA pairs',
           'on the one core card_run grants and prints `SUMMARY ... B/A <ratio> ... exact yes|no`.',
           'Compare only inside one job (card state: ECC off, Turbo on, /mnt/huge mounted, nr_overcommit_hugepages 7757).',
           'All jobs: `bash %s/lead.sh` (resumable; captures in `%s/out/<job>__<unit>.txt`).' % (rel, rel),
           'Expected card time: about %d min.' % (sum(l['card_seconds'] + 60 for l in lines) // 60 + 1),
           'Run `verify` first: it must print `KNC_HUGE_ALLOC blocks=N ... verified_2048kB=N fallbacks=0` with N > 0,',
           'else the pairs below measure nothing.', '',
           'Decision rule: exact no -> report it. B/A < 0.99 -> faster; 0.99-1.01 -> no change; > 1.01 -> slower,',
           'so the owner rule (2 MiB pages automatic unless shown slower) leaves it off for that unit.', '',
           '| Job | Unit | A | B | Pairs | Predicted B/A | Card time |', '| --- | --- | --- | --- | ---: | --- | ---: |']
    out += ['| %s | %s | `%s` | `%s` | %d | %s | %d s |' % (l['job'], l['unit'], l['a'], l['b'], l['reps'],
                                                            l['predicted'], l['card_seconds']) for l in lines]
    out += ['', '## Exact card_run lines', '', '`python tools/card_run %s`  (verify)\n' % verify]
    out += ['`python tools/card_run %s`\n' % card_line(l) for l in lines]
    (CARD / 'README.md').write_text('\n'.join(out) + '\n')
    sh = ['#!/bin/bash', '# S15-50 card A/B jobs (generated by tools/s15_50/stage.py). Lead only. Plain card_run calls.',
          'set -u', 'cd "$(dirname "$0")/../../../.." || exit 2', 'mkdir -p %s/out' % rel,
          'run() {', '  local name=$1; shift', '  local capture=%s/out/$name.txt' % rel,
          '  if [ -f "$capture" ] && grep -q "^\\(SUMMARY\\|KNC_HUGE_ALLOC\\)" "$capture"; then',
          '    echo "JOB $name skipped (done)"', '    return', '  fi',
          '  python tools/card_run "$@" > "$capture" 2>&1', '  local status=$?',
          '  echo "JOB $name card_run=$status $(grep -E "^(SUMMARY|KNC_HUGE_ALLOC)" "$capture" | tail -1)"', '}',
          'run verify__pb-gemm ' + verify]
    sh += ['run %s__%s %s' % (l['job'], F.slug(l['unit']), card_line(l)) for l in lines]
    (CARD / 'lead.sh').write_text('\n'.join(sh) + '\n', newline='\n')
    (CARD / 'lead.sh').chmod(0o755)


if __name__ == '__main__':
    {'build': cmd_build, 'layout': cmd_layout}[sys.argv[1]]()
