"""S15-81 acceptance: three S15-79 compute jobs alone (card_run --pack 1), packed 30 at once, alone again.

  python tools/s15_81/accept.py stage    write manifests and the file list; print the card_run lines (lead runs them)
  python tools/s15_81/accept.py report   per job: packed B/A against alone, judged by S15-79's rule (pack.judge)
The staged binaries and ab are S15-79's, in .work/_shared/S15-79/card."""
import re
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MAIN = ROOT.parents[1] if ROOT.parent.name == '.work' else ROOT  # card_run's paths start at the main checkout
sys.path.insert(0, str(ROOT / 'tools' / 's15_79'))
import pack  # noqa: E402

SRC, CARD = '.work/_shared/S15-79/card', '.work/_shared/S15-81/card'
JOBS = [(name, args, files) for name, cls, args, _, files in pack.JOBS if cls == 'compute']
RUNS = (('alone1', 1, 1, 1200), ('packed', 30, 10, 1500), ('alone2', 1, 1, 1200))  # name, --pack N, copies, timeout


def stage():
    out = MAIN / CARD
    (out / 'out').mkdir(parents=True, exist_ok=True)
    staged = [SRC + '/ab'] + [SRC + '/%s.%s' % (n, Path(f).name) for n, _, files in JOBS for f in files]
    (out / 'files.txt').write_bytes(''.join(p + '\n' for p in staged).encode())
    for run, n, copies, timeout in RUNS:
        lines = ['%s|compute|ab %s|%s' % (job if copies == 1 else '%s.%d' % (job, c), args,
                                          ' '.join('%s.%s:%s' % (job, Path(f).name, Path(f).name) for f in files))
                 for c in range(copies) for job, args, files in JOBS]  # interleaved: neighbours differ
        (out / (run + '.jobs')).write_bytes(''.join(x + '\n' for x in lines).encode())
        print('python .work/S15-81/tools/card_run --benchmark --pack %d --timeout %d --file-list %s/files.txt --receipt %s/out/%s/result.json'
              ' %s/%s.jobs > %s/out/%s.txt 2>&1' % (n, timeout, CARD, CARD, run, CARD, run, CARD, run))


def ratio(path):
    """B/A of medians from one ab output, or None when ab did not report an exact run."""
    text = path.read_text(errors='replace') if path.is_file() else ''
    runs = {'A': [], 'B': []}
    for arm, t in re.findall(r'^RUN ([AB]) \d+ ([0-9.]+)$', text, re.M):
        runs[arm].append(float(t))
    if not re.search(r'^SUMMARY .*exact yes$', text, re.M) or not runs['A'] or not runs['B']:
        return None
    return statistics.median(runs['B']) / statistics.median(runs['A'])


def report():
    out, ok = MAIN / CARD / 'out', True
    print('| Job | alone B/A | spread | slots | packed B/A | delta | worst slot | limit | verdict |')
    print('| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |')
    for job, _, _ in JOBS:
        alone = [ratio(out / r / 'pack' / (job + '.txt')) for r in ('alone1', 'alone2')]
        packed = [ratio(p) for p in sorted((out / 'packed' / 'pack').glob(job + '.*.txt'))]
        if None in alone or None in packed or not packed:
            print('| %s | invalid: a run is missing or not exact |' % job)
            ok = False
            continue
        ref = statistics.mean(alone)
        spread = (max(alone) - min(alone)) / ref
        row = pack.judge(abs(statistics.median(packed) / ref - 1), spread)
        worst = max(abs(r / ref - 1) for r in packed)
        ok = ok and row['pass']
        print('| %s | %.4f | %.2f%% | %d | %.4f | %.2f%% | %.2f%% | %.2f%% | %s |' % (
            job, ref, 100 * spread, len(packed), statistics.median(packed), 100 * row['delta'], 100 * worst,
            100 * row['limit'], 'pass' if row['pass'] else 'fail'))
    print('ACCEPT %s' % ('pass' if ok else 'fail'))
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(stage() if sys.argv[1:] == ['stage'] else report() if sys.argv[1:] == ['report'] else print(__doc__) or 2)
