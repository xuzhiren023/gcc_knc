"""Prepare packed screens and run the attribution batch from the main project root (lead)."""
import argparse
import csv
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import subprocess
import sys
import time


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('stage', type=Path)
    p.add_argument('action', choices=['prepare', 'canary', 'screen', 'P', 'confirm', 'report'])
    args = p.parse_args()
    root = args.stage.resolve()
    project = root.parents[2]
    plan, logs = root / 'jobs', root / 'results'
    plan.mkdir(exist_ok=True)
    logs.mkdir(exist_ok=True)
    order = sorted((root/'files/order.txt').read_text().splitlines(),
                   key=lambda j: ('CGBHNS'.index(j[0]), int(j.split('-')[0][1:]), j))
    runner = root/'card/profile-batch.sh'
    phases = {'canary': [], 'screen': [], 'P': [], 'confirm': []}
    def relative(path):
        return path.relative_to(project).as_posix()

    def job(phase, name, files, program, options, argv):
        listing = plan / (name + '.files')
        if args.action == 'prepare' or phase == args.action == 'screen':
            payload = [project/f for f in sorted(common | files)]
            if len({f.name for f in payload}) != len(payload):
                raise ValueError(f'{name}: duplicate upload basename')
            size = sum(f.stat().st_size for f in [program, *payload] if f != root/'team-count.txt')
            if size >= 64*1024**2:
                raise ValueError(f'{name}: exceeds card upload limit')
            listing.write_text(''.join(relative(f)+'\n' for f in payload), newline='\n')
        command = ['tools/card_run', '--benchmark', '--transfer', 'ssh', '--timeout', '600', *options,
                   '--file-list', relative(listing), relative(program), *argv]
        phases[phase].append((name, command))

    def inputs(path):
        return set(path.read_text().splitlines())
    common = {relative(root/'card'/f) for f in ('profile-run.sh', 'profile-time.mic', 'compare.sh')}
    job('canary', 'canary', inputs(root/'final-canary/files.txt') | {relative(root/'card/timing.sh')},
        runner, ['--threads', '240'], ['devcorpus', 'N12', 'canary', '60'])
    def successful(j):
        path = logs/(j+'.screen')
        return path.is_file() and path.read_text(encoding='utf8').rstrip().endswith(f'END ATTR {j} screen')

    payloads = {j: inputs(root/'files'/(j+'.txt')) for j in order}
    def size(group):
        return sum((project/f).stat().st_size for f in set.union(*(payloads[j] for j in group)))

    def combine(groups, limit):
        while groups:
            group = groups.pop(0)
            for other in groups.copy():
                if len(group+other) <= limit and size(group+other) <= 54*1024**2:
                    group.extend(other)
                    groups.remove(other)
            yield group

    for strata in ('C', 'G', 'BH', 'N', 'S'):
        pending = [j for j in order if j[0] in strata and (args.action != 'screen' or not successful(j))]
        pending.sort(key=lambda j: size([j]), reverse=True)
        pairs = list(combine([[j] for j in pending], 2))
        pairs.sort(key=lambda pair: (len(pair), min(map(order.index, pair))))
        for group in combine(pairs, 4):
            group.sort(key=order.index)
            files = set.union(*(payloads[j] for j in group))
            name = 'screen-' + '-'.join(group)
            manifest = plan/(name+'.pack')
            if args.action in ('prepare', 'screen'):
                manifest.write_text(''.join(f'{j}|memory|/bin/sh profile-batch.sh devcorpus {j} screen|profile-batch.sh\n'
                                            for j in group), newline='\n')
            job('screen', name, files | {relative(runner), relative(root/'card/profile-sigprof.so')},
                manifest, ['--pack', str(len(group))], [])
    for j in order:
        job('P', 'P-'+j, inputs(root/'P'/(j+'.txt')) | {relative(root/'team-count.txt')},
            runner, ['--threads', '240'], ['devcorpus', j, 'P'])
        job('confirm', 'confirm-'+j, inputs(root/'files'/(j+'.txt')) | {relative(root/'card/profile-sigprof.so')},
            runner, [], ['devcorpus', j, 'confirm'])
    if args.action == 'prepare':
        # cmd redirection preserves the capture bytes even when launched from PowerShell 5.
        lines = ['cmd /d /c "' + subprocess.list2cmdline(['python', *cmd]) + ' > ' + relative(logs/(name+'.log')) + ' 2>&1"'
                 for jobs in phases.values() for name, cmd in jobs]
        (plan/'card-commands.txt').write_text('\n'.join(lines)+'\n')
        return

    ledger = root/'card-time.tsv'
    if not ledger.exists():
        ledger.write_text('phase\tjob\tstart_utc\thost_elapsed_s\tcard_minutes\tcard_job_id\texit\n')
    with ledger.open() as f:
        latest = {r['job']: int(r['exit']) for r in csv.DictReader(f, delimiter='\t')}
    def report():
        paths = [logs/(n+'.log') for n, code in latest.items() if code == 0 and not n.startswith('screen-')]
        subprocess.run([sys.executable, Path(__file__).resolve().parents[1]/'s15_83.py',
                        '--ledger', root.parent/'S16-148/wave0/ledger.tsv', '--output-root', root,
                        'collect', *paths, *logs.glob('*.screen')], check=True)
        if args.action in ('confirm', 'report'):
            hot = set((root/'confirm.txt').read_text().splitlines())
            required = ['canary', *('P-'+j for j in order), *('confirm-'+j for j in hot)]
            missing = [n for n in required if latest.get(n) != 0 or not (logs/(n+'.log')).is_file()]
            missing.extend(j for j in order if not successful(j))
            if missing:
                sys.exit('Batch incomplete: ' + ', '.join(missing))
    if args.action == 'report':
        report()
        return
    if args.action == 'P' and not (root/'team-count.txt').is_file():
        p.error('Run the N12 canary to establish the P worker count first')
    hot = set((root/'confirm.txt').read_text().splitlines()) if args.action == 'confirm' else None
    failures = []
    for name, cmd in phases[args.action]:
        log = logs/(name+'.log')
        if hot is not None and name.removeprefix('confirm-') not in hot:
            continue
        if args.action == 'screen' or latest.get(name) != 0 or not log.is_file():
            start = datetime.now(timezone.utc).isoformat()
            before = time.monotonic()
            with log.open('wb') as output:
                code = subprocess.call([sys.executable, *cmd], cwd=project, stdout=output, stderr=subprocess.STDOUT)
            with log.open(encoding='utf8', errors='replace') as stream:
                raw = next((line for line in stream if line.startswith('{') and '"card_minutes"' in line), '')
            record = json.loads(raw) if raw else {}
            with ledger.open('a') as f:
                csv.writer(f, delimiter='\t', lineterminator='\n').writerow(
                    [args.action, name, start, round(time.monotonic()-before, 3),
                     record.get('card_minutes'), record.get('job_id'), code])
            latest[name] = code
            child_results = record.get('result_class') == 'program' or record.get('detail', '').startswith('; pack:')
            if args.action == 'screen' and child_results and record.get('packed'):
                for child in record['packed']:
                    j, status = child['name'], child['exit_code']
                    if status or not child['output']:
                        reason = f"{child['result_class']} exit={status}" if status else 'infrastructure: missing child output'
                        capture = f'FAILED ATTR {j} {reason}\n'
                        print(capture.strip(), flush=True)
                    else:
                        capture = (project/child['output']).read_text(encoding='utf8')
                    tmp = logs/(j+'.tmp')
                    tmp.write_text(capture, encoding='utf8')
                    tmp.replace(logs/(j+'.screen'))
                continue
            if code:
                failures.append(name)
                continue
        if name == 'canary':
            text = log.read_text(encoding='utf8')
            teams = [int(t) for t, n in re.findall(r'(?m)^TEAM (\d+) (\d+)$', text) if int(n) and int(t)>1]
            if not teams or 'END ATTR N12 canary' not in text:
                raise ValueError(f'No effective parallel team in {log}')
            (root/'team-count.txt').write_text(f'{max(teams)}\n')
    if failures:
        sys.exit('Card failures (see results and card-time.tsv): ' + ', '.join(failures))
    if args.action in ('screen', 'confirm'):
        report()


if __name__ == '__main__':
    main()
