#!/usr/bin/env python3
"""S15-09: build and lint the card A/B binaries (A = -O2 -march=knc, B = A plus one candidate change).

Host only, installed compiler gcc-knc-16.2.0-4 for both arms, serial builds as the M5 primary panel
(tools/corpus.py build_program). Each job directory under .work/_shared/S15-09/card/<flag>/<unit>/
holds A and B binaries under distinct names, the inputs and runtimes the unit reads, and the `ab`
driver (tools/s15_09/ab.c). card/jobs.txt lists one card_run line per job. No card job is started.

  python3 tools/s15_09/stage.py [--only FLAG[,FLAG]]
"""
import argparse
import json
import os
import re
from pathlib import Path
import shutil
import subprocess
import sys

TOOLS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TOOLS))
import corpus  # noqa: E402
import corpus_milkyway  # noqa: E402
import genset  # noqa: E402
import s15_09_flags as F  # noqa: E402

PREFIX4 = F.SHARED / 'gcc-knc-16.2.0-4'
corpus.compiler_prefix = lambda compiler: PREFIX4  # both arms: the newest installed prefix
# One compile at a time: the census uses seven host jobs and the machine is shared (at most eight).
_pool = corpus_milkyway.ThreadPoolExecutor
corpus_milkyway.ThreadPoolExecutor = lambda max_workers=None: _pool(max_workers=int(os.environ.get('S15_09_JOBS', '1')))
CARD = F.OUT / 'card'
BUILD = F.OUT / 'build'
BASE = ['-O2', '-march=knc']
# flag -> units, from the census and the model (docs/research/s15-09-o3-flags.md).
JOBS = {
    'inline-params': ['MilkyWay-Nbody', 'zlib', 'SQLite', 'Q1'],
    'peel-loops': ['PB-heat-3d', 'NPB-MG', 'NPB-IS', 'MilkyWay-Nbody', 'zlib'],
    'vect-cost-model': ['zlib', 'SQLite', 'MilkyWay-Nbody'],
    'unswitch-loops': ['NPB-MG', 'Q4', 'MilkyWay-Nbody'],
    'split-loops': ['NPB-IS', 'PB-ludcmp'],
    'tree-partial-pre': ['NPB-EP', 'zlib'],
    'predictive-commoning': ['NPB-MG'],
    'ipa-cp-clone': ['NPB-IS'],
    # HPCG jobs dropped (lead 2026-11-19): about 10 min a launch, and all three modeled under 1%.
    # Off even at -O3 (lead scope addition 2026-11-18 21:55 EST).
    'inline-stringops': ['STREAM', 'zlib', 'NPB-IS'],
    'ira-loop-pressure': ['NPB-EP', 'NPB-MG'],
    'tracer': ['MilkyWay-Nbody', 'zlib', 'NPB-EP'],
}
# Serial seconds per launch (M4/M5 reports, rounded up) for the expected-card-time line; None unknown.
# HPCG: about 10 min a launch (S11-28 pilot, 30 launches in 325 min). MilkyWay: the 400-body case below,
# 15.2 s on the host (core-small, 4000 bodies: 149-155 s host; card serial ran past 690 s in this ticket's
# first window and the S13-02 OpenMP pilot past 1200 s), card/host assumed 5-15x -> about 3 min (E).
# Q1, Q4: frozen S12-02 inputs are tiny (32x24 image; 17x31x9 dgemm), seconds (E).
SECONDS = {'zlib': 2, 'SQLite': 2, 'PB-heat-3d': 1, 'PB-ludcmp': 18, 'NPB-IS': 13, 'NPB-EP': 100, 'NPB-MG': 15,
           'HPCG': 600, 'Q1': 10, 'Q4': 10, 'MilkyWay-Nbody': 180, 'STREAM': 8}
LAST = ['MilkyWay-Nbody', 'Q1', 'Q4', 'HPCG']  # lead.sh runs these after everything else, in this order
MW_BODIES = (400, 36)  # MilkyWay A/B case: core-small's params with 400 bodies (36 light) instead of 4000 (364)
# Modeled B/A (prediction before measurement; docs/research/s15-09-o3-flags.md, Model M1 and M3).
PRED = {
    ('inline-params', 'MilkyWay-Nbody'): '0.90-1.02 (this case is mixed-dwarf setup, where dist_fun, fun and '
                                         'get_density are inlined; the force map is under 1% of it)',
    ('inline-params', 'zlib'): '0.95-1.03', ('inline-params', 'SQLite'): '0.95-1.03',
    ('inline-params', 'Q1'): '0.95-1.03', ('inline-params', 'HPCG'): '0.95-1.03',
    ('peel-loops', 'PB-heat-3d'): '0.98-1.02', ('peel-loops', 'NPB-MG'): '0.95-1.01',
    ('peel-loops', 'NPB-IS'): '0.99-1.00 (control: only verify loops change)', ('peel-loops', 'MilkyWay-Nbody'): '0.98-1.02',
    ('peel-loops', 'zlib'): '0.98-1.01',
    ('vect-cost-model', 'zlib'): '0.99-1.02', ('vect-cost-model', 'SQLite'): '0.98-1.02',
    ('vect-cost-model', 'MilkyWay-Nbody'): '0.99-1.01', ('vect-cost-model', 'HPCG'): '0.98-1.02',
    ('unswitch-loops', 'NPB-MG'): '0.97-1.00', ('unswitch-loops', 'Q4'): '0.99-1.01',
    ('unswitch-loops', 'MilkyWay-Nbody'): '0.97-1.02',
    ('split-loops', 'NPB-IS'): '0.97-1.02', ('split-loops', 'PB-ludcmp'): '0.97-1.03',
    ('tree-partial-pre', 'NPB-EP'): '1.00-1.08 (slower)', ('tree-partial-pre', 'zlib'): '0.94-1.00',
    ('predictive-commoning', 'NPB-MG'): '0.95-1.00', ('ipa-cp-clone', 'NPB-IS'): '0.94-1.00',
    ('inline-stringops', 'STREAM'): '0.80-1.05 (Copy kernel: glibc memcpy, 36% of STREAM, becomes an inline '
                                    'scalar 8-byte loop)',
    ('inline-stringops', 'zlib'): '0.98-1.01', ('inline-stringops', 'NPB-IS'): '0.98-1.02',
    ('inline-stringops', 'HPCG'): '0.99-1.01',
    ('ira-loop-pressure', 'NPB-EP'): '0.96-1.00', ('ira-loop-pressure', 'NPB-MG'): '0.98-1.01',
    ('tracer', 'MilkyWay-Nbody'): '0.95-1.03', ('tracer', 'zlib'): '0.97-1.02', ('tracer', 'NPB-EP'): '0.97-1.03',
}
REPS = 5
UNIT_REPS = {'NPB-EP': 3, 'MilkyWay-Nbody': 3, 'HPCG': 2}  # long launches: fewer ABBA pairs


def flags_for(variant):
    return BASE + F.VARIANTS[variant][1:]


def build(unit, variant, out):
    """Return (run command words relative to the job dir, files to stage)."""
    out.mkdir(parents=True, exist_ok=True)
    flags = flags_for(variant)
    cache = out / 'result.json'
    if cache.exists():  # a finished build of this unit and arm (rebuild: delete card/../build)
        a, b, c = json.loads(cache.read_text())
        return Path(a), b, [Path(x) for x in c]
    answer = build_uncached(unit, flags, out)
    cache.write_text(json.dumps([str(answer[0]), list(answer[1]), [str(x) for x in answer[2]]]))
    return answer


def build_uncached(unit, flags, out):
    with open(out / 'build.log', 'w') as log:
        if unit == 'MilkyWay-Nbody':
            corpus_milkyway.prepare(log)
            binary = corpus_milkyway.build(out, corpus.compiler_path('gcc-knc'), corpus.compiler_path('gcc-knc', 'g++'),
                                           flags, log)
            corpus.execute([sys.executable, corpus.ROOT / 'tools/knc_lint', binary], out, log)
            files = [binary, *corpus_milkyway.inputs(out), *genset.runtimes(binary, 'gcc-knc', out, log)[1:]]
            return binary, corpus_milkyway.ARGS, files
        if unit in ('Q1', 'Q4'):
            binary = genset.build(unit, out / unit, *(corpus.compiler_path('gcc-knc', lang)
                                                     for lang in ('gcc', 'g++', 'gfortran')), flags, log)
            corpus.execute([sys.executable, corpus.ROOT / 'tools/knc_lint', binary], out, log)
            return binary, [], [binary, *genset.runtimes(binary, 'gcc-knc', out, log)[1:]]
        setparams = F.SRC / 'setparams.exe'
        files = corpus.build_program(unit, 'gcc-knc', flags, F.SRC, out, log, setparams, variant='serial',
                                     runtime_stager=lambda b, c, d, l: genset.runtimes(b, c, d, l)[1:])
        return files[0], [], files


def inputs(unit, job):
    if unit == 'zlib':
        state, data = 11, bytearray()
        text = b'GCC KNC corpus fixed input\n'
        for i in range(8 * 1024 * 1024):  # tools/corpus.py stage(): the frozen zlib/bzip2 input
            state = (1664525 * state + 1013904223) & 0xffffffff
            data.append((state >> 24) if i % 4096 < 1024 else text[i % len(text)])
        (job / 'input.bin').write_bytes(data)
    elif unit == 'SQLite':
        shutil.copyfile(corpus.SUPPORT / 'input.sql', job / 'input.sql')
    elif unit == 'MilkyWay-Nbody':
        text = (job / 'params.lua').read_text()
        for name, value in zip(('totalBodies', 'totalLightBodies'), MW_BODIES):
            text, n = re.subn(r'(?m)^(%s\s*=\s*)\d+' % name, r'\g<1>%d' % value, text)
            if n != 1:
                raise ValueError('params.lua has no single %s line' % name)
        (job / 'params.lua').write_text(text)
    elif unit == 'HPCG':
        (job / 'hpcg.dat').write_text('HPCG fixed work\nS11-28: one benchmark CG set\n104 104 104\n0\n')


def write_files(job):
    """Runtimes go once to card/runtime/; files.txt lists repo-relative paths for card_run --file-list."""
    runtime = CARD / 'runtime'
    runtime.mkdir(parents=True, exist_ok=True)
    for lib in [x for x in job.iterdir() if x.name.startswith('lib') and '.so' in x.name]:
        shared = runtime / lib.name
        if shared.exists() and shared.read_bytes() != lib.read_bytes():
            raise ValueError('two different runtimes named ' + lib.name)
        if not shared.exists():
            shutil.copyfile(lib, shared)
        lib.unlink()
    readelf = str(F.SHARED / 'toolchain/cross/bin/k1om-mpss-linux-readelf')
    needed, pending = set(), list(job.glob('workload.*'))
    while pending:
        text = subprocess.check_output([readelf, '-d', str(pending.pop())], text=True)
        for name in re.findall(r'\(NEEDED\).*\[(.*?)\]', text):
            if (runtime / name).exists() and name not in needed:
                needed.add(name)
                pending.append(runtime / name)
    paths = sorted(x for x in job.iterdir() if x.name not in ('ab', 'files.txt')) + \
        [runtime / n for n in sorted(needed)]
    (job / 'files.txt').write_text(''.join(x.relative_to(corpus.ROOT.parent.parent if corpus.ROOT.parent.name == '.work'
                                                          else corpus.ROOT).as_posix() + '\n' for x in paths))


def relayout():
    ab = build_ab()
    for job in sorted(CARD.glob('*/*/')):
        if (job / 'ab').exists():
            shutil.copyfile(ab, job / 'ab')
            write_files(job)
    write_readme(json.loads((CARD / 'jobs.json').read_text()))


def build_ab():
    ab = CARD / 'ab'
    CARD.mkdir(parents=True, exist_ok=True)
    subprocess.run([str(PREFIX4 / 'bin/k1om-mpss-linux-gcc'), '-O2', '-std=gnu99', str(TOOLS / 's15_09/ab.c'),
                    *corpus.link_paths(), '-o', str(ab)], check=True, env=F.env())
    subprocess.run([sys.executable, str(corpus.ROOT / 'tools/knc_lint'), str(ab)], check=True)
    return ab


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--only')
    p.add_argument('--relayout', action='store_true', help='rebuild ab, move runtimes and rewrite files.txt only')
    args = p.parse_args()
    if args.relayout:
        return relayout()
    jobs = {k: v for k, v in JOBS.items() if not args.only or k in args.only.split(',')}
    ab = build_ab()
    built = {}
    lines = []
    for variant, units in jobs.items():
        for unit in units:
            for arm in ('O2', variant):
                key = (unit, arm)
                if key not in built:
                    built[key] = build(unit, arm, BUILD / F.slug(unit) / arm)
            job = CARD / variant / F.slug(unit)
            shutil.rmtree(job, ignore_errors=True)
            job.mkdir(parents=True)
            (a_bin, run_args, a_files), (b_bin, _, b_files) = built[(unit, 'O2')], built[(unit, variant)]
            for f in a_files[1:] + b_files[1:]:
                if not (job / Path(f).name).exists():
                    shutil.copyfile(f, job / Path(f).name)
            shutil.copyfile(a_bin, job / (Path(a_bin).name + '.A'))
            shutil.copyfile(b_bin, job / (Path(b_bin).name + '.B'))
            shutil.copyfile(ab, job / 'ab')
            inputs(unit, job)
            write_files(job)
            unlink = ['-u', 'nbody_checkpoint'] if unit == 'MilkyWay-Nbody' else []
            reps = UNIT_REPS.get(unit, REPS)
            cmd = ['./ab', *unlink, str(reps), './' + Path(a_bin).name + '.A', './' + Path(b_bin).name + '.B',
                   *run_args]
            secs = SECONDS.get(unit)
            lines.append(dict(flag=variant, unit=unit, dir=str(job), command=cmd,
                              card_seconds=None if secs is None else 2 * reps * secs))
    if args.only and (CARD / 'jobs.json').exists():  # keep the other flags' jobs
        kept = [j for j in json.loads((CARD / 'jobs.json').read_text()) if j['flag'] not in jobs]
        lines = kept + lines
    (CARD / 'jobs.json').write_text(json.dumps(lines, indent=1))
    write_readme(lines)
    print('staged', len(lines), 'A/B jobs under', CARD)


def write_readme(lines):
    root = corpus.ROOT.parent.parent if corpus.ROOT.parent.name == '.work' else corpus.ROOT
    out = ['# S15-09 card A/B list', '',
           'Lead only; nothing here has run on the card. Host-built with gcc-knc-16.2.0-4 (both arms), linted;',
           'serial M5 primary-panel builds (tools/corpus.py build_program, tools/corpus_milkyway.py, tools/genset.py).',
           'A = `-O2 -march=knc`; B = A plus the flag named by the folder. `ab` (tools/s15_09/ab.c) runs',
           '5 A/B pairs (3 for NPB-EP and MilkyWay) in ABBA order, one process at a time on the one core card_run grants, and prints',
           'RUN lines and `SUMMARY ... B/A <ratio> ... exact yes|no` (stdout and stderr of every launch equal',
           'to the first A launch after dropping timing lines). Run each line from the main checkout root;',
           'jobs are independent, in any order. Rebuild: `python3 tools/s15_09/stage.py` (Cygwin Python).', '',
           'Decision rule (every job): exact no -> the flag is out for that unit (report it). B/A <= 0.95 ->',
           'counts toward the ticket bar (5% on two programs). 0.95 < B/A < 1.02 -> no gain. B/A >= 1.02 ->',
           'a slowdown (one -O3 also carries, for -O3 flags). Compare B/A with the prediction; outside its range, the model',
           'is wrong for that unit (record it on S15-09).', '',
           'All jobs in one go: `bash .work/_shared/S15-09/card/lead.sh` (known launch times first; captures in',
           '`card/out/`, one `JOB <flag>__<unit> card_run=<status> SUMMARY ...` line per job).', '']
    for line in lines:
        job = Path(line['dir'])
        rel = job.relative_to(root).as_posix()
        secs = line['card_seconds']
        timeout = int(secs * 1.5 + 120) if secs else 3600
        out += ['### %s / %s' % (line['flag'], line['unit']), '',
                '`python tools/card_run --benchmark --threads 1 --timeout %d --file-list %s/files.txt %s/ab %s`'
                % (timeout, rel, rel, ' '.join(line['command'][1:])), '',
                'Prediction (B/A): %s.' % PRED.get((line['flag'], line['unit']), 'see the research note'),
                'Expected card time: %s.' % ('about %d s' % secs if secs else 'unknown (serial launch time not '
                                             'recorded); ceiling %d s' % timeout), '']
    (CARD / 'README.md').write_text('\n'.join(out) + '\n')
    write_lead_sh(lines, root)


def write_lead_sh(lines, root):
    """card/lead.sh: every job as a plain card_run call, known launch times first, then the jobs with
    no recorded serial time (HPCG, Q1, Q4). One capture file per job, one summary line per job."""
    import shlex
    ordered = [l for l in lines if l['unit'] not in LAST] +         [l for u in LAST for l in lines if l['unit'] == u]
    out = ['#!/bin/bash',
           '# S15-09 card A/B jobs (generated by tools/s15_09/stage.py). Lead only; run from anywhere:',
           '# it changes to the main checkout root. Plain card_run calls; the caller wraps the card turn.',
           '# Captures: .work/_shared/S15-09/card/out/<flag>__<unit>.txt (card_run stdout and stderr).',
           'set -u',
           'cd "$(dirname "$0")/../../../.." || exit 2',
           'mkdir -p .work/_shared/S15-09/card/out',
           '# Resumable: a job whose capture already has a SUMMARY line is skipped.',
           'run() {',
           '  local name=$1; shift',
           '  local capture=.work/_shared/S15-09/card/out/$name.txt',
           '  if [ -f "$capture" ] && grep -q "^SUMMARY" "$capture"; then',
           '    echo "JOB $name skipped (done) $(grep "^SUMMARY" "$capture" | tail -1)"',
           '    return',
           '  fi',
           '  python tools/card_run "$@" > "$capture" 2>&1',
           '  local status=$?',
           '  local summary',
           '  summary=$(grep "^SUMMARY" "$capture" | tail -1)',
           '  echo "JOB $name card_run=$status ${summary:-no SUMMARY line; see $capture}"',
           '}']
    for line in ordered:
        rel = Path(line['dir']).relative_to(root).as_posix()
        secs = line['card_seconds']
        timeout = int(secs * 1.5 + 120) if secs else 3600
        name = '%s__%s' % (line['flag'], F.slug(line['unit']))
        out.append('run %s --benchmark --threads 1 --timeout %d --file-list %s/files.txt %s/ab %s' % (
            name, timeout, rel, rel, ' '.join(shlex.quote(a) for a in line['command'][1:])))
    (CARD / 'lead.sh').write_text('\n'.join(out) + '\n')
    (CARD / 'lead.sh').chmod(0o755)


if __name__ == '__main__':
    main()
