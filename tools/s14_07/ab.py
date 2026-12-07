#!/usr/bin/env python3
"""S14-07: LTO A/B on the development corpus. No card job is run by `stage`.

stage   (shared Cygwin Python, through tools/run.py): build every development unit
        serial at -O2 -march=knc (A), with -flto through the linker plugin (B), and
        with -flto through collect2 without the plugin, fat objects (C, build only).
        Records IPA devirtualization / indirect-call messages and binary metrics.
lead    (Windows Python, lead only): paired A/B card runs through tools/card_run
        --benchmark, alternating order, then `report`.
report  correctness (corpus checkers, and A against B outputs) and B/A time ratios.

Held-out programs (bzip2, Q3, Q5, PB-adi, PB-durbin) are never built or run.
"""
import argparse
import json
import os
from pathlib import Path
import re
import shutil
import statistics
import subprocess
import sys
import tarfile
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import corpus  # noqa: E402

OUT = corpus.SHARED / 'S14-07' / 'ab'
SOURCE = corpus.SHARED / 'S14-07' / 'sources'
M5_REFERENCES = corpus.SHARED / 'S14-56' / 'references'
DEV = ('PB-gemm', 'PB-atax', 'PB-cholesky', 'PB-ludcmp', 'PB-jacobi-2d', 'PB-heat-3d',
       'STREAM', 'NPB-CG', 'NPB-EP', 'NPB-MG', 'NPB-IS', 'HPCG', 'zlib', 'SQLite',
       'Q1/Q2', 'Q4', 'Q6', 'MilkyWay-Nbody')
assert not set(DEV) & corpus.HELD_OUT
BASE = ['-O2', '-march=knc']
# -flto=4: at most four LTRANS jobs on the shared host.
VARIANTS = {'A': BASE, 'B': BASE + ['-flto=4'],
            'C': BASE + ['-flto=4', '-fno-use-linker-plugin', '-ffat-lto-objects']}
DIAGNOSTIC = ['-fopt-info-ipa-optimized']
PACKAGES = ('NPB3.4.2.tar.gz', 'hpcg-3.1.tar.gz', 'polybench-c-4.2.1-beta.tar.gz',
            'sqlite-amalgamation-3460100.zip', 'zlib-1.3.1.tar.gz', 'stream.c')
MESSAGES = {
    'devirtualized': r'(?<!speculatively )devirtualiz',
    'speculative_devirt': r'speculatively devirtualiz|speculative.*devirt',
    'indirect_to_direct': r'converting indirect call|indirect call .* to direct|discovered direct call',
    'icp_profile': r'[Ii]ndirect call -> direct call|indirect call promotion',
    'inlined': r'Inlined ',
}


def slug(program):
    return program.replace('/', '-')


def extract():
    """Unpack only the development packages, into this ticket's own folder."""
    SOURCE.mkdir(parents=True, exist_ok=True)
    for name in PACKAGES:
        archive = corpus.SHARED / 'corpus' / name
        if name == 'stream.c':
            if not (SOURCE / name).exists():
                shutil.copyfile(archive, SOURCE / name)
        elif name.endswith('.zip'):
            with zipfile.ZipFile(archive) as package:
                if not (SOURCE / package.namelist()[0].split('/')[0]).exists():
                    package.extractall(SOURCE)
        else:
            with tarfile.open(archive) as package:
                members = package.getmembers()
                if any(m.issym() or m.islnk() or m.name.startswith(('/', '..')) for m in members):
                    raise ValueError('unsafe archive member in ' + name)
                if not (SOURCE / members[0].name.split('/')[0]).exists():
                    package.extractall(SOURCE)


def binary_metrics(files):
    objdump = corpus.SHARED / 'toolchain/cross/bin/k1om-mpss-linux-objdump'
    size = corpus.SHARED / 'toolchain/cross/bin/k1om-mpss-linux-size'
    result = {}
    for file in files:
        path = Path(file)
        if path.suffix or path.name.endswith('.so') or '.so.' in path.name:
            continue
        head = path.read_bytes()[:4]
        if head != b'\x7fELF':
            continue
        text = subprocess.check_output([str(objdump), '-d', '--no-show-raw-insn', str(path)],
                                       text=True, errors='replace')
        ops = re.findall(r'^\s+[0-9a-f]+:\s+(\S+)\s*(\S*)', text, re.M)
        sizes = subprocess.check_output([str(size), str(path)], text=True).splitlines()[1].split()
        result[path.name] = dict(
            text_bytes=int(sizes[0]),
            calls_direct=sum(op.startswith('call') and not arg.startswith('*') for op, arg in ops),
            calls_indirect=sum(op.startswith('call') and arg.startswith('*') for op, arg in ops),
            fma=sum(op.startswith(('vfmadd', 'vfmsub', 'vfnmadd', 'vfnmsub')) for op, _ in ops))
    return result


def message_counts(log_text):
    lines = [l for l in log_text.splitlines() if 'optimized:' in l or 'missed:' in l]
    return {key: sum(bool(re.search(rx, l)) for l in lines) for key, rx in MESSAGES.items()}


def stage(args):
    if os.name == 'nt':
        raise RuntimeError('stage with the shared Cygwin Python')
    extract()
    OUT.mkdir(parents=True, exist_ok=True)
    support = OUT / 'support.log'
    with support.open('w') as log:
        if not (OUT / 'setparams').exists():
            corpus.execute(['gcc', SOURCE / 'NPB3.4.2/NPB3.4-OMP/sys/setparams.c', '-o',
                            OUT / 'setparams'], OUT, log)
        corpus.execute([corpus.compiler_path(corpus.DONOR), '-O2', corpus.SUPPORT / 'launch.c',
                        *corpus.link_paths(), '-lrt', '-pthread', '-o', OUT / 'launch'], OUT, log)
        corpus.execute([sys.executable, corpus.ROOT / 'tools/knc_lint', OUT / 'launch'], OUT, log)
    # Inputs exactly as corpus.stage writes them.
    state, data = 11, bytearray()
    text = b'GCC KNC corpus fixed input\n'
    for i in range(8 * 1024 * 1024):
        state = (1664525 * state + 1013904223) & 0xffffffff
        data.append((state >> 24) if i % 4096 < 1024 else text[i % len(text)])
    (OUT / 'input.bin').write_bytes(data)
    shutil.copyfile(corpus.SUPPORT / 'input.sql', OUT / 'input.sql')
    (OUT / 'hpcg.dat').write_text('HPCG fixed work\nS11-28: one benchmark CG set\n104 104 104\n0\n')
    references = OUT / 'references'
    references.mkdir(exist_ok=True)
    for program in DEV:
        if program in corpus.M5_STYLES:
            shutil.copyfile(M5_REFERENCES / (slug(program) + '.txt'), references / (slug(program) + '.txt'))
    builds_path = OUT / 'builds.json'
    records = json.loads(builds_path.read_text()) if args.only and builds_path.exists() else []
    programs = args.only or DEV
    records = [r for r in records if r['program'] not in programs]
    for program in programs:
        if program in corpus.HELD_OUT or program not in DEV:
            raise ValueError('not a development unit: ' + program)
        for variant, flags in VARIANTS.items():
            out = OUT / 'build' / slug(program) / variant
            if out.exists():
                shutil.rmtree(out)
            out.mkdir(parents=True)
            record = dict(program=program, variant=variant, flags=flags, log=str(out / 'build.log'))
            with (out / 'build.log').open('w') as log:
                try:
                    files = corpus.build_program(program, corpus.KNC, flags + DIAGNOSTIC, SOURCE, out,
                                                 log, OUT / 'setparams', 'serial')
                    record.update(check='pass', files=[str(f) for f in files])
                except (OSError, RuntimeError, subprocess.SubprocessError) as exc:
                    log.write(str(exc) + '\n')
                    record.update(check='error', cause=str(exc), files=[])
            log_text = (out / 'build.log').read_text(errors='replace')
            if record['check'] != 'pass':
                errors = [l.strip() for l in log_text.splitlines()
                          if re.search(r'error|undefined reference|sorry', l, re.I)]
                record['errors'] = errors[-4:]
            record['messages'] = message_counts(log_text)
            record['metrics'] = binary_metrics(record['files'])
            records.append(record)
            print('%s %s: %s %s' % (program, variant, record['check'],
                                    json.dumps(record['messages'])), flush=True)
            builds_path.write_text(json.dumps(records, indent=1) + '\n')
    write_commands(records)


def job_files(record):
    files = [corpus.windows_path(f) for f in record['files'] if not f.endswith('.json')]
    program = record['program']
    if program == 'zlib':
        files.append(corpus.windows_path(OUT / 'input.bin'))
        files.append(corpus.windows_path(OUT / 'build' / 'zlib' / ('peer-of-' + record['variant'] + '.tar')))
    elif program == 'SQLite':
        files.append(corpus.windows_path(OUT / 'input.sql'))
    elif program == 'HPCG':
        files.append(corpus.windows_path(OUT / 'hpcg.dat'))
    return list(dict.fromkeys(files))


# Per-launch limits: MilkyWay serial is estimated at 25-50 min on the card (unmeasured).
TIMEOUT = {'MilkyWay-Nbody': 7200, 'HPCG': 3600}


def timeout_for(program, override=None):
    return override or TIMEOUT.get(program, 1800)


def write_peers(records):
    """zlib decodes each variant's output with the other variant's build (A<->B)."""
    builds = {r['variant']: r for r in records if r['program'] == 'zlib' and r['check'] == 'pass'}
    for mine, other in (('A', 'B'), ('B', 'A')):
        if mine in builds and other in builds:
            def mode(member):
                member.mode = 0o755 if member.name == 'workload' else 0o644
                return member
            with tarfile.open(OUT / 'build/zlib' / ('peer-of-' + mine + '.tar'), 'w',
                              format=tarfile.USTAR_FORMAT) as archive:
                for file in builds[other]['files']:
                    if not file.endswith('.json'):
                        archive.add(file, arcname=Path(file).name, filter=mode)


def card_command(record, timeout):
    command = ['python', 'tools/card_run', '--benchmark', '--threads', '240', '--timeout', str(timeout),
               '--transfer', 'ssh']
    for file in job_files(record):
        command += ['--file', file]
    return command + [corpus.windows_path(OUT / 'launch'), 'serial', record['program']]


def write_commands(records):
    write_peers(records)
    lines = ['# S14-07 A/B card jobs (lead only). One pair = A then B, or B then A on odd pairs.',
             '# Run from the main checkout with Windows Python; ab.py lead does this and checks outputs.']
    for record in records:
        if record['variant'] in ('A', 'B', 'D') and record['check'] == 'pass':
            lines.append(' '.join(card_command(record, timeout_for(record['program']))))
    (OUT / 'card-commands.txt').write_text('\n'.join(lines) + '\n')


def lead(args):
    if os.name != 'nt':
        raise RuntimeError('lead requires Windows Python for card_run')
    records = json.loads((OUT / 'builds.json').read_text())
    by = {(r['program'], r['variant']): r for r in records if r['check'] == 'pass'}
    other = args.b_variant
    programs = [p for p in (args.only or DEV) if (p, 'A') in by and (p, other) in by]
    capture = OUT / 'capture'
    capture.mkdir(exist_ok=True)
    with (OUT / 'results.jsonl').open('a') as results:
        for pair in range(args.pairs):
            for program in programs:
                for variant in (('A', other) if pair % 2 == 0 else (other, 'A')):
                    record = by[(program, variant)]
                    stem = capture / ('%s-%s-%d' % (slug(program), variant, pair))
                    out, err = stem.with_suffix('.stdout'), stem.with_suffix('.stderr')
                    rc = corpus.card_call(OUT, job_files(record), program, 'serial', out, err,
                                          timeout=timeout_for(program, args.timeout))
                    job = dict(program=program, variant=variant, pair=pair, threads=1,
                               flags=record['flags'])
                    if program in corpus.M5_STYLES:
                        job['reference'] = (OUT / 'references' / (slug(program) + '.txt')).read_text()
                    row = corpus.output_result(job, out.read_text(errors='replace'),
                                               err.read_text(errors='replace'), rc)
                    row.pop('reference', None)
                    row.update(stdout=str(out), stderr=str(err))
                    results.write(json.dumps(row, allow_nan=False) + '\n')
                    results.flush()
                    print(program, variant, pair, row['check'], row['time_seconds'], flush=True)
    report(args)


def report(args):
    rows = [json.loads(l) for l in (OUT / 'results.jsonl').read_text().splitlines() if l.strip()]
    summary = []
    for program in DEV:
        mine = [r for r in rows if r['program'] == program and r['variant'] in ('A', args.b_variant)]
        if not mine:
            continue
        a = [r['time_seconds'] for r in mine if r['variant'] == 'A' and r['check'] == 'pass']
        b = [r['time_seconds'] for r in mine if r['variant'] == args.b_variant and r['check'] == 'pass']
        same = True
        if program.startswith('PB-') or program == 'STREAM':
            arrays = {r['variant']: r.get('arrays') for r in mine if r['check'] == 'pass'}
            same = ('A' in arrays and args.b_variant in arrays
                    and corpus.arrays_match(arrays['A'], arrays[args.b_variant]))
        ratio = statistics.median(b) / statistics.median(a) if a and b else None
        summary.append(dict(program=program, pass_A=len(a), pass_B=len(b),
                            fail=sum(r['check'] != 'pass' for r in mine), outputs_agree=same,
                            median_A=statistics.median(a) if a else None,
                            median_B=statistics.median(b) if b else None, ratio_B_over_A=ratio,
                            pairs_B_faster=sum(rb < ra for ra, rb in zip(a, b))))
    (OUT / 'summary.json').write_text(json.dumps(summary, indent=1) + '\n')
    for row in summary:
        print(json.dumps(row))


# PGO + LTO: indirect-call promotion needs a card training run (lead), then a host use step.
PGO_UNITS = ('zlib', 'SQLite', 'Q1/Q2', 'MilkyWay-Nbody')
PGO_GEN = BASE + ['-flto=4', '-fprofile-generate', '-fprofile-update=single']
PGO_USE = BASE + ['-flto=4', '-fprofile-use', '-Wno-missing-profile']
TRAIN = """#!/bin/sh
# S14-07 PGO training: the evaluation input itself (evidence for promotion, not a timing claim).
cd "$(dirname "$0")"
mkdir -p gcda
GCOV_PREFIX="$PWD/gcda" GCOV_PREFIX_STRIP=0 ./workload > train-workload.out 2>&1
echo "TRAIN_EXIT $?"
find gcda -name '*.gcda' | while read -r f; do
    echo "GCDA ${f#gcda}"
    od -b -v "$f"
    echo END
done
"""


def pgo_build(program, variant, flags):
    out = OUT / 'build' / slug(program) / 'P'
    record = dict(program=program, variant=variant, flags=flags, log=str(out / (variant + '-build.log')))
    with (out / (variant + '-build.log')).open('w') as log:
        try:
            files = corpus.build_program(program, corpus.KNC, flags + DIAGNOSTIC, SOURCE, out, log,
                                         OUT / 'setparams', 'serial')
            # The P folder keeps the build paths (profile names); binaries are copied out.
            dest = OUT / 'build' / slug(program) / (variant + '-bin' if variant == 'P' else variant)
            if dest.exists():
                shutil.rmtree(dest)
            dest.mkdir(parents=True)
            record.update(check='pass', files=[str(shutil.copy2(f, dest / Path(f).name)) for f in files])
        except (OSError, RuntimeError, subprocess.SubprocessError) as exc:
            log.write(str(exc) + '\n')
            record.update(check='error', cause=str(exc), files=[])
    record['messages'] = message_counts(Path(record['log']).read_text(errors='replace'))
    record['metrics'] = binary_metrics(record['files'])
    return record


def stage_pgo(args):
    """Instrumented builds (variant P) and one training job per unit for the lead."""
    builds_path = OUT / 'builds.json'
    records = json.loads(builds_path.read_text())
    lines = ['# S14-07 PGO training (lead only; not timed). Then: ab.py use-pgo on the host.']
    for program in args.only or PGO_UNITS:
        out = OUT / 'build' / slug(program) / 'P'
        if out.exists():
            shutil.rmtree(out)
        out.mkdir(parents=True)
        record = pgo_build(program, 'P', PGO_GEN)
        records = [r for r in records if (r['program'], r['variant']) != (program, 'P')] + [record]
        print(program, 'P', record['check'], flush=True)
        if record['check'] != 'pass':
            continue
        train = OUT / 'build' / slug(program) / 'P-train'
        if train.exists():
            shutil.rmtree(train)
        train.mkdir()
        (train / 'train.sh').write_text(TRAIN)
        files = [f for f in job_files(dict(record, variant='A')) if 'peer-of' not in f]
        listing = train / 'files.txt'
        listing.write_text(''.join(f + '\n' for f in files + [corpus.windows_path(train / 'train.sh')]))
        lines.append('python tools/card_run --threads 1 --timeout %d --transfer ssh --file-list %s %s > %s'
                     % (2 * timeout_for(program), corpus.windows_path(listing), corpus.windows_path(train / 'train.sh'),
                        corpus.windows_path(train / 'train.stdout')))
    builds_path.write_text(json.dumps(records, indent=1) + '\n')
    (OUT / 'pgo-train-commands.txt').write_text('\n'.join(lines) + '\n')


def use_pgo(args):
    """Place the card profiles at their build paths and rebuild with -fprofile-use (variant D)."""
    from s9_18_pgo import parse_gcda
    builds_path = OUT / 'builds.json'
    records = json.loads(builds_path.read_text())
    for program in args.only or PGO_UNITS:
        stdout = OUT / 'build' / slug(program) / 'P-train' / 'train.stdout'
        profiles = parse_gcda(stdout.read_text(errors='replace'))
        if not profiles or 'TRAIN_EXIT 0' not in stdout.read_text(errors='replace'):
            raise RuntimeError('no complete card profile for ' + program)
        for name, data in profiles.items():
            if data[:4] not in (b'adcg', b'gcda'):
                raise RuntimeError('not a .gcda: ' + name)
            Path(name).write_bytes(data)
        record = pgo_build(program, 'D', PGO_USE)
        records = [r for r in records if (r['program'], r['variant']) != (program, 'D')] + [record]
        print(program, 'D', record['check'], json.dumps(record['messages']), flush=True)
    builds_path.write_text(json.dumps(records, indent=1) + '\n')
    write_commands(records)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['stage', 'lead', 'report', 'commands', 'stage-pgo', 'use-pgo'])
    parser.add_argument('--only', nargs='+', choices=DEV)
    parser.add_argument('--pairs', type=int, default=5)
    parser.add_argument('--b-variant', choices=['B', 'D'], default='B',
                        help='B: -flto; D: -flto with the card PGO profile')
    parser.add_argument('--timeout', type=int, help='per-launch seconds (default: per program)')
    args = parser.parse_args()
    if args.action == 'commands':
        write_commands(json.loads((OUT / 'builds.json').read_text()))
        return
    {'stage': stage, 'lead': lead, 'report': report, 'stage-pgo': stage_pgo,
     'use-pgo': use_pgo}[args.action](args)


if __name__ == '__main__':
    main()
