#!/usr/bin/env python3
"""S15-66: build and lint the card A/B binaries for keeping copy (and fill) loops as vector loops.

Host only. Every arm is built by one compiler, the slot-2 private prefix gcc-knc-16.2.0-2 (installed
from this ticket's GCC branch by `KNC_GCC_SLOT=2 tools/s7_09_checks.py install`), so the arms differ
in --param=ldist-keep-vector-loops only. Serial M5 primary-panel builds through S15-09's staging
(tools/s15_09/stage.py: build recipes, inputs, runtime layout, the `ab` driver). Jobs:

  copy  A = -O2 -march=knc --param=ldist-keep-vector-loops=0 (memcpy, as before)   B = -O2 -march=knc
  fill  A = -O2 -march=knc                                     B = A --param=ldist-keep-vector-loops=3

A job is dropped when B's code is identical to A's (objdump). Output: .work/_shared/S15-66/card/
{README.md,lead.sh,jobs.json,<job>/<unit>/}. No card job is started.

  python3 tools/s15_66/stage.py build [--units U[,U]]
  python3 tools/s15_66/stage.py layout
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

PREFIX = F.SHARED / 'gcc-knc-16.2.0-2'
corpus.compiler_prefix = lambda compiler: PREFIX
OUT = F.SHARED / 'S15-66'
CARD = OUT / 'card'
BUILD = OUT / 'build'
S.CARD = CARD
BASE = ['-O2', '-march=knc']
ARMS = {
    'memcpy': BASE + ['--param=ldist-keep-vector-loops=0'],
    'copy': BASE,
    'fill': BASE + ['--param=ldist-keep-vector-loops=3'],
}
S.flags_for = lambda arm: ARMS[arm]
UNITS = ['STREAM', 'zlib', 'SQLite', 'NPB-MG']
JOBS = {'copy': ('memcpy', 'copy', UNITS), 'fill': ('copy', 'fill', UNITS)}
# Serial seconds per launch at -O2 (S15-28 table: S15-09 card medians).
SECONDS = {'STREAM': 10, 'zlib': 2, 'SQLite': 2, 'NPB-MG': 22}
REPS = {'NPB-MG': 3}
# Predicted B/A, before any run (ticket S15-66 and docs/research/s15-08-memcpy.md).
PRED = {
    'copy': {'STREAM': '0.78-0.82 (Copy region 2.3-2.6x faster; memcpy was 33% of ticks)',
             'default': '0.98-1.02 (no-regression check: S15-08 put mem* under 2% here)'},
    'fill': {'STREAM': '0.99-1.00 (one 128 MiB init memset: about 0.08 s of glibc against 0.03 s)',
             'default': '0.98-1.02'},
}


def root():
    return corpus.ROOT.parent.parent if corpus.ROOT.parent.name == '.work' else corpus.ROOT


def build(unit, arm):
    return S.build(unit, arm, BUILD / F.slug(unit) / arm)


def code(binary):
    objdump = str(F.SHARED / 'toolchain/cross/bin/k1om-mpss-linux-objdump')
    text = subprocess.check_output([objdump, '-d', '--no-show-raw-insn', str(binary)], text=True, env=F.env())
    return re.sub(r'(?m)^.*file format.*$', '', text)


def cmd_build(units):
    for unit in units:
        for arm in ARMS:
            build(unit, arm)
            print('built', unit, arm, flush=True)


def card_line(line):
    return '--benchmark --threads 1 --timeout %d --file-list %s/files.txt %s/ab %s' % (
        int(line['card_seconds'] * 1.5 + 120), line['dir'], line['dir'], ' '.join(shlex.quote(a) for a in line['args']))


def cmd_layout():
    ab = S.build_ab()
    lines, dropped = [], []
    for job_name, (a_arm, b_arm, units) in JOBS.items():
        for unit in units:
            (a_bin, run_args, a_files), (b_bin, _, b_files) = build(unit, a_arm), build(unit, b_arm)
            job = CARD / job_name / F.slug(unit)
            shutil.rmtree(job, ignore_errors=True)
            if code(a_bin) == code(b_bin):
                dropped.append('%s/%s' % (job_name, unit))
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
            keep = ['-k', 'arrays.bin'] if unit == 'STREAM' else []
            reps = REPS.get(unit, 5)
            lines.append(dict(job=job_name, unit=unit, dir=job.relative_to(root()).as_posix(), reps=reps,
                              args=[*keep, str(reps), './' + Path(a_bin).name + '.A',
                                    './' + Path(b_bin).name + '.B', *run_args],
                              a=' '.join(ARMS[a_arm]), b=' '.join(ARMS[b_arm]),
                              card_seconds=2 * reps * SECONDS[unit],
                              predicted=PRED[job_name].get(unit, PRED[job_name]['default'])))
    (CARD / 'jobs.json').write_text(json.dumps(dict(jobs=lines, dropped_identical_code=dropped), indent=1))
    rel = CARD.relative_to(root()).as_posix()
    minutes = sum(l['card_seconds'] + 60 for l in lines) // 60
    out = ['# S15-66 card A/B list', '',
           'Lead only; nothing here has run on the card. Host-built with gcc-knc-16.2.0-2 (this ticket\'s',
           'branch), linted, serial M5 primary-panel builds. `ab` (tools/s15_09/ab.c) runs ABBA pairs on the',
           'one core card_run grants and prints `SUMMARY ... B/A <ratio> ... exact yes|no`; STREAM also',
           'compares arrays.bin by content (-k).',
           'All jobs: `bash %s/lead.sh` (resumable; captures in `%s/out/<job>__<unit>.txt`).' % (rel, rel),
           'Expected card time: about %d min for %d jobs.' % (minutes, len(lines)), '',
           'Dropped, because B has the same code as A: ' + (', '.join(dropped) or 'none') + '.', '',
           '| Job | Unit | A | B | Pairs | Predicted B/A | Card time |', '| --- | --- | --- | --- | ---: | --- | ---: |']
    out += ['| %s | %s | `%s` | `%s` | %d | %s | %d s |' % (l['job'], l['unit'], l['a'], l['b'], l['reps'],
                                                            l['predicted'], l['card_seconds']) for l in lines]
    out += ['', '## Exact card_run lines', '']
    out += ['`python tools/card_run %s`\n' % card_line(l) for l in lines]
    (CARD / 'README.md').write_text('\n'.join(out) + '\n')
    sh = ['#!/bin/bash',
          '# S15-66 card A/B jobs (generated by tools/s15_66/stage.py). Lead only. Plain card_run calls.',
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
    print('staged %d jobs (%s), dropped %s, about %d card minutes' % (
        len(lines), ', '.join('%s/%s' % (l['job'], l['unit']) for l in lines), dropped or 'none', minutes))


def main():
    p = argparse.ArgumentParser()
    p.add_argument('command', choices=['build', 'layout'])
    p.add_argument('--units')
    args = p.parse_args()
    if args.command == 'build':
        cmd_build(args.units.split(',') if args.units else UNITS)
    else:
        cmd_layout()


if __name__ == '__main__':
    main()
