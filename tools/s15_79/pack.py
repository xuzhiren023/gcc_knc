"""S15-79: do serial A/B jobs disturb each other when packed K per card on disjoint cores?

  python tools/s15_79/pack.py stage        copy seven staged A/B jobs into .work/_shared/S15-79/card (lead runs it)
  python tools/s15_79/pack.py report OUT   per job and K: B/A packed against alone, absolute time, verdict

Rule (lead, on ticket S15-79): a job passes at K when |packed B/A / alone B/A - 1| is at most
max(2 x spread, 0.2%), capped at 0.5%. Alone B/A is the mean over the alone stages (K=1, run first and last);
spread is their alone-vs-alone B/A range, relative. Packed B/A is the median over the job's round-0 slots at K. A class passes at K when every job does.
A failed or inexact slot makes the job invalid at that K (never a pass)."""
import re
import shutil
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MAIN = ROOT.parents[1] if ROOT.parent.name == '.work' else ROOT  # card_run's paths start at the main checkout
SHARED = Path('.work/_shared')
CARD = SHARED / 'S15-79/card'
CAP, FLOOR = 0.005, 0.002
STAGES = (1, 4, 8, 16, 30, 1)
# name, class, ab arguments, {staged name: source}; sources are the jobs staged today (S15-70/73/75/77).
JOBS = [
    ('fannkuch', 'compute', '31 ./workload.A ./workload.B 10', 'S15-73/card/fk-O2', ['workload.A', 'workload.B']),
    ('clox-fib', 'compute', '-d 3 ./clox.A ./clox.B fib.lox', 'S15-70/card/gcc5vals-vs-O2/clox',
     ['clox.A', 'clox.B', 'fib.lox']),
    ('nbody', 'compute', '5 ./bin.gcc5-O2 ./bin.knc-O3 1000000', 'S15-77/card/nbody', ['bin.gcc5-O2', 'bin.knc-O3']),
    ('STREAM', 'memory', '7 ./workload.A ./workload.B', 'S15-75/card/STREAM', ['workload.A', 'workload.B']),
    ('NPB-MG', 'memory', '3 ./workload.A ./workload.B', 'S15-75/card/NPB-MG',
     ['workload.A', 'workload.B', '../runtime/libgfortran.so.5', '../runtime/libgcc_s.so.1']),
    ('PB-ludcmp', 'memory', '3 ./workload.A ./workload.B', 'S15-75/card/PB-ludcmp', ['workload.A', 'workload.B']),
    ('SQLite', 'memory', '29 ./workload.A ./workload.B', 'S15-73/card/dev/SQLite',
     ['workload.A', 'workload.B', 'input.sql']),
]
CLASSES = {name: cls for name, cls, *_ in JOBS}


def stage():
    """Copy each job's files under unique names (card_run stages one flat directory) and write the job list."""
    out = MAIN / CARD
    shutil.rmtree(out, ignore_errors=True)
    (out / 'out').mkdir(parents=True)
    staged, lines = [], []
    for name, cls, args, src, files in JOBS:
        links = []
        for f in files:
            base = Path(f).name
            dest = out / (name + '.' + base)
            shutil.copyfile(MAIN / SHARED / src / f, dest)
            dest.chmod(0o755 if dest.read_bytes()[:4] == b'\x7fELF' else 0o644)
            staged.append(dest)
            links.append(dest.name + ':' + base)
        lines.append('|'.join((name, cls, args, ' '.join(links))))
    shutil.copyfile(MAIN / SHARED / 'S15-70/card/ab', out / 'ab')  # tools/s15_09/ab.c with -d (S15-70)
    (out / 'jobs').write_bytes(('\n'.join(lines) + '\n').encode())
    (out / 'pack.sh').write_bytes(Path(__file__).with_name('pack.sh').read_bytes().replace(b'\r\n', b'\n'))
    for f in ('ab', 'pack.sh'):
        (out / f).chmod(0o755)
    (out / 'jobs').chmod(0o644)
    listed = [CARD / 'ab', CARD / 'jobs'] + [CARD / p.name for p in staged]
    (out / 'files.txt').write_bytes(''.join(p.as_posix() + '\n' for p in listed).encode())
    print(command())


def command():
    return ('python tools/card_run --benchmark --timeout 6000 --file-list %s/files.txt %s/pack.sh %s > %s/out/pack.txt 2>&1'
            % (CARD.as_posix(), CARD.as_posix(), ' '.join(map(str, STAGES)), CARD.as_posix()))


def parse(text):
    """P79R records: stage, k, job, round, runs {'A': {rep: t}, 'B': {...}}, status, exact."""
    recs, cur = [], None
    for line in text.splitlines():
        if line.startswith('P79R ') and 'round=' in line:
            f = dict(kv.split('=', 1) for kv in line.split()[1:])
            cur = dict(stage=int(f['stage']), k=int(f['k']), job=f['job'], round=int(f['round']),
                       runs={'A': {}, 'B': {}}, status=None, exact=False)
            recs.append(cur)
        elif cur is None:
            continue
        elif m := re.match(r'RUN ([AB]) (\d+) ([0-9.]+)$', line):
            cur['runs'][m[1]][int(m[2])] = float(m[3])
        elif line.startswith('SUMMARY '):
            cur['exact'] = line.rstrip().endswith('exact yes')
        elif m := re.match(r'status (\d+)$', line):
            cur['status'] = int(m[1])
    return recs


def ratio(rec):
    return statistics.median(rec['runs']['B'].values()) / statistics.median(rec['runs']['A'].values())


def judge(delta, spread):
    limit = min(max(2 * spread, FLOOR), CAP)
    return {'delta': delta, 'spread': spread, 'limit': limit, 'pass': delta <= limit}


def report(recs, classes):
    """One row per job and packed K."""
    good = [r for r in recs if r['round'] == 0]
    rows = []
    for job in sorted({r['job'] for r in good}):
        alone = [r for r in good if r['job'] == job and r['k'] == 1]
        if not alone or any(r['status'] != 0 or not r['exact'] for r in alone):
            continue
        ratios = [ratio(r) for r in alone]
        ref = statistics.mean(ratios)
        spread = (max(ratios) - min(ratios)) / ref
        alone_a = statistics.median(t for r in alone for t in r['runs']['A'].values())
        for k in sorted({r['k'] for r in good if r['job'] == job and r['k'] > 1}):
            packed = [r for r in good if r['job'] == job and r['k'] == k]
            ok = [r for r in packed if r['status'] == 0 and r['exact'] and r['runs']['A'] and r['runs']['B']]
            delta = abs(statistics.median(ratio(r) for r in ok) / ref - 1) if ok else float('inf')
            row = judge(delta, spread)
            invalid = len(packed) - len(ok)
            row.update(job=job, cls=classes.get(job, '?'), k=k, alone=ref, slots=len(packed), invalid=invalid,
                       packed=statistics.median(ratio(r) for r in ok) if ok else None,
                       worst=max((abs(ratio(r) / ref - 1) for r in ok), default=float('inf')),
                       time=(statistics.median(t for r in ok for t in r['runs']['A'].values()) / alone_a
                             if ok else None))
            row['pass'] = row['pass'] and not invalid
            rows.append(row)
    return rows


def classes(rows):
    out = {}
    for r in rows:
        out[r['cls'], r['k']] = out.get((r['cls'], r['k']), True) and r['pass']
    return out


def main(argv):
    if argv[:1] == ['stage']:
        stage()
    elif argv[:1] == ['report'] and len(argv) == 2:
        rows = report(parse(Path(argv[1]).read_text(errors='replace')), CLASSES)
        print('| Job | Class | K | slots | alone B/A | packed B/A | delta | worst slot | spread | limit | time packed/alone | verdict |')
        print('| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |')
        for r in rows:
            verdict = 'invalid %d' % r['invalid'] if r['invalid'] else 'pass' if r['pass'] else 'fail'
            print('| %s | %s | %d | %d | %.4f | %s | %.2f%% | %.2f%% | %.2f%% | %.2f%% | %s | %s |' % (
                r['job'], r['cls'], r['k'], r['slots'], r['alone'],
                '%.4f' % r['packed'] if r['packed'] else '-', 100 * r['delta'], 100 * r['worst'], 100 * r['spread'], 100 * r['limit'],
                '%.3f' % r['time'] if r['time'] else '-', verdict))
        for (cls, k), ok in sorted(classes(rows).items()):
            print('CLASS %s K=%d %s' % (cls, k, 'pass' if ok else 'fail'))
    else:
        print(__doc__)
        return 2
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
