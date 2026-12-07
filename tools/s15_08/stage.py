#!/usr/bin/env python3
"""S15-08 phase 1: stage the card jobs that measure memcpy/memset on KNC (host only; no card job is started).

  profile/<unit>/  memcpy/memmove/memset/mempcpy/bzero share and size classes of each development unit,
                   through tools/s15_08/memstat.c preloaded by memstat_run.c (serial, -O2 -march=knc,
                   gcc-knc-16.2.0-4: the S15-09 A arm where it exists, built the same way otherwise).
  probe/memprobe   glibc against IMCI copy and fill loops, 64 B to 1 MiB, 1 and 4 threads on one core.

Held-out units (bzip2, Q3, Q5, PolyBench adi and durbin) are never built or staged. WRF (dm+sm, 120
threads; the shim is serial-only) and HPCG (about 10 min a launch) are left out.

  python3 tools/s15_08/stage.py          (Cygwin Python, from the repository root)
"""
import importlib.util
import json
from pathlib import Path
import shutil
import subprocess
import sys

TOOLS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TOOLS))
_spec = importlib.util.spec_from_file_location('s15_09_stage', TOOLS / 's15_09/stage.py')
S9 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(S9)  # sets the compiler prefix to gcc-knc-16.2.0-4, serial builds
corpus, genset, F = S9.corpus, S9.genset, S9.F

OUT = F.SHARED / 'S15-08'
CARD9 = F.SHARED / 'S15-09/card'
CC = F.SHARED / 'gcc-knc-16.2.0-4/bin/k1om-mpss-linux-gcc'
FLAGS = ['-O2', '-march=knc']
# unit -> S15-09 job folder holding its A-arm binary (workload.A) and inputs
FROM_S15_09 = {'zlib': 'inline-stringops/zlib', 'SQLite': 'inline-params/SQLite', 'Q1': 'inline-params/Q1',
               'Q4': 'unswitch-loops/Q4', 'STREAM': 'inline-stringops/STREAM', 'PB-heat-3d': 'peel-loops/PB-heat-3d',
               'PB-ludcmp': 'split-loops/PB-ludcmp', 'NPB-IS': 'peel-loops/NPB-IS', 'NPB-MG': 'peel-loops/NPB-MG',
               'NPB-EP': 'tracer/NPB-EP', 'MilkyWay-Nbody': 'inline-params/MilkyWay-Nbody'}
BUILT_HERE = ['NPB-CG', 'PB-atax', 'PB-cholesky', 'PB-gemm', 'PB-jacobi-2d', 'Q2', 'Q6']
# Serial card seconds per plain launch: S15-09 window medians (docs/research/s15-09-o3-flags.md), M4
# baseline wall times (docs/research/m4-baseline.md) for CG, atax, cholesky, jacobi-2d; E for the rest.
SECONDS = {'zlib': 1.3, 'SQLite': 1.8, 'Q1': 0.03, 'Q4': 0.05, 'STREAM': 9.4, 'PB-heat-3d': 0.5, 'PB-ludcmp': 18,
           'NPB-IS': 11.6, 'NPB-MG': 21.4, 'NPB-EP': 97.5, 'MilkyWay-Nbody': 159, 'NPB-CG': 29.8, 'PB-atax': 0.9,
           'PB-cholesky': 12.5, 'PB-gemm': 2, 'PB-jacobi-2d': 0.7, 'Q2': 1, 'Q6': 1}
ORDER = ['STREAM', 'zlib', 'SQLite', 'PB-heat-3d', 'PB-atax', 'PB-gemm', 'PB-jacobi-2d', 'PB-cholesky', 'PB-ludcmp',
         'NPB-IS', 'NPB-MG', 'NPB-CG', 'Q1', 'Q2', 'Q4', 'Q6', 'NPB-EP', 'MilkyWay-Nbody']


def root():
    return corpus.ROOT.parent.parent if corpus.ROOT.parent.name == '.work' else corpus.ROOT


def rel(path):
    return Path(path).resolve().relative_to(root().resolve()).as_posix()


def compile_tools():
    tools = OUT / 'tools'
    tools.mkdir(parents=True, exist_ok=True)
    src = TOOLS / 's15_08'
    link = corpus.link_paths()
    jobs = [([str(CC), *FLAGS, '-std=gnu99', '-Wall', '-fPIC', '-shared', '-fno-builtin',
              '-fno-tree-loop-distribute-patterns', str(src / 'memstat.c'), '-ldl', *link], tools / 'libmemstat.so'),
            ([str(CC), *FLAGS, '-std=gnu99', '-Wall', str(src / 'memstat_run.c'), *link], tools / 'memstat-run'),
            ([str(CC), *FLAGS, '-std=gnu99', '-Wall', '-pthread', str(src / 'memprobe.c'), *link],
             OUT / 'probe/memprobe')]
    for command, target in jobs:
        target.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(command + ['-o', str(target)], check=True, env=F.env())
        subprocess.run([sys.executable, str(corpus.ROOT / 'tools/knc_lint'), str(target)], check=True)
        target.chmod(0o755)
    return tools


def from_s15_09(unit, job):
    src = CARD9 / FROM_S15_09[unit]
    files, runtimes = [], []
    for line in (src / 'files.txt').read_text().split():
        path = root() / line
        if path.name in ('workload.B', 'ab'):
            continue
        if path.parent.name == 'runtime':
            runtimes.append(path)
            continue
        target = job / ('workload' if path.name == 'workload.A' else path.name)
        shutil.copyfile(path, target)
        files.append(target)
    command = next(j['command'] for j in json.loads((CARD9 / 'jobs.json').read_text())
                   if j['unit'] == unit and j['dir'].endswith(FROM_S15_09[unit]))
    args = command[command.index('./workload.B') + 1:]
    return files, runtimes, args


def build_here(unit, job):
    out = OUT / 'build' / F.slug(unit)
    out.mkdir(parents=True, exist_ok=True)
    with open(out / 'build.log', 'w') as log:
        if unit in ('Q2', 'Q6'):
            binary = genset.build(unit, out, *(corpus.compiler_path('gcc-knc', lang)
                                               for lang in ('gcc', 'g++', 'gfortran')), FLAGS, log)
            corpus.execute([sys.executable, corpus.ROOT / 'tools/knc_lint', binary], out, log)
            built, args = [binary, *genset.runtimes(binary, 'gcc-knc', out, log)[1:]], []
        else:
            binary, args, built = S9.build_uncached(unit, FLAGS, out)
    files, runtimes = [], []
    for f in built:
        f = Path(f)
        if f.name.startswith('lib') and '.so' in f.name:
            runtimes.append(f)
            continue
        target = job / ('workload' if f == Path(binary) else f.name)
        shutil.copyfile(f, target)
        files.append(target)
    S9.inputs(unit, job)
    files += [x for x in job.iterdir() if x not in files and x.name != 'files.txt']
    return files, runtimes, list(args)


def main():
    tools = compile_tools()
    runtime_dir = OUT / 'runtime'
    runtime_dir.mkdir(parents=True, exist_ok=True)
    jobs = []
    for unit in ORDER:
        job = OUT / 'profile' / F.slug(unit)
        shutil.rmtree(job, ignore_errors=True)
        job.mkdir(parents=True)
        files, runtimes, args = from_s15_09(unit, job) if unit in FROM_S15_09 else build_here(unit, job)
        listed = []
        for lib in runtimes:
            shared = runtime_dir / lib.name
            if shared.exists() and shared.read_bytes() != lib.read_bytes():
                raise ValueError('two different runtimes named ' + lib.name)
            if not shared.exists():
                shutil.copyfile(lib, shared)
            listed.append(shared)
        lines = sorted(rel(f) for f in files) + [rel(tools / 'libmemstat.so')] + sorted(rel(x) for x in listed)
        (job / 'files.txt').write_text(''.join(x + '\n' for x in dict.fromkeys(lines)))
        jobs.append(dict(unit=unit, dir=rel(job), args=args, seconds=SECONDS[unit]))
    (OUT / 'jobs.json').write_text(json.dumps(jobs, indent=1))
    write_lead_sh(jobs, tools)
    print('staged', len(jobs), 'profile jobs and the probe under', OUT)


def timeout(seconds):
    return int(max(120, seconds * 3 + 120))


def write_lead_sh(jobs, tools):
    import shlex
    run = rel(tools / 'memstat-run')
    out = ['#!/bin/bash',
           '# S15-08 phase 1 card jobs (generated by tools/s15_08/stage.py). Lead only; run from anywhere:',
           '# it changes to the main checkout root. Plain card_run calls; the caller wraps the card turn.',
           '# Captures: .work/_shared/S15-08/out/<job>.txt (card_run stdout and stderr). Resumable.',
           'set -u',
           'cd "$(dirname "$0")/../../.." || exit 2',
           'mkdir -p .work/_shared/S15-08/out',
           'run() {',
           '  local name=$1 marker=$2; shift 2',
           '  local capture=.work/_shared/S15-08/out/$name.txt',
           '  if [ -f "$capture" ] && grep -q "$marker" "$capture"; then echo "JOB $name skipped (done)"; return; fi',
           '  python tools/card_run "$@" > "$capture" 2>&1',
           '  echo "JOB $name card_run=$? $(grep -c "^MEMSTAT end\\|^PROBE_END" "$capture") end-lines"',
           '}',
           'run probe PROBE_END --benchmark --threads 4 --timeout 900 .work/_shared/S15-08/probe/memprobe',
           'run probe-small PROBE_END --benchmark --threads 4 --timeout 300 .work/_shared/S15-08/probe/memprobe --small']
    for j in jobs:
        out.append('run %s "MEMSTAT end" --benchmark --threads 1 --timeout %d --file-list %s/files.txt %s ./workload %s'
                   % (F.slug(j['unit']), timeout(j['seconds']), j['dir'], run,
                      ' '.join(shlex.quote(a) for a in j['args'])))
    (OUT / 'lead.sh').write_text('\n'.join(out) + '\n')
    (OUT / 'lead.sh').chmod(0o755)
    readme = ['# S15-08 phase 1 card jobs', '',
              'Lead only; nothing here has run on the card. Built with gcc-knc-16.2.0-4 at -O2 -march=knc, linted.',
              'Model, predictions and decision rule: docs/research/s15-08-memcpy.md. All jobs: `bash '
              '.work/_shared/S15-08/lead.sh` (resumable; captures in out/). Rebuild: `python3 tools/s15_08/stage.py`.', '',
              '## Probe (about 2 min, E)', '', '`python tools/card_run --benchmark --threads 4 --timeout 900 '
              '.work/_shared/S15-08/probe/memprobe`', '',
              'Prints one `PROBE ...` line per row and `PROBE_END ... failures=none`; exit 1 if any check failed.', '',
              'Lengths 0-63 B (added after the first window; about 1 min, E): `python tools/card_run --benchmark '
              '--threads 4 --timeout 300 .work/_shared/S15-08/probe/memprobe --small`', '',
              '## Profiles (serial, one launch each; plain launch time, the shim adds a little per call)', '']
    for line, j in zip(out[-len(jobs):], jobs):
        readme += ['- %s, about %s s: `python tools/card_run %s`' % (
            j['unit'], j['seconds'], line.split('end" ', 1)[1])]
    readme += ['', 'Each prints `MEMSTAT` lines on stderr after the program\'s own output, ending with `MEMSTAT end`.']
    (OUT / 'README.md').write_text('\n'.join(readme) + '\n')


if __name__ == '__main__':
    main()
