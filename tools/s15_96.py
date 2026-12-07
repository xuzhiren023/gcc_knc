#!/usr/bin/env python3
"""S15-96: card check of the combined parloops compiler (S15-96's read-only indirect rows and x87 carry merged with
S15-93's run-time overlap guard): serial against -ftree-parallelize-loops=60, both from the slot-4 compiler.
  build      (Cygwin python3.12) knc-ser and knc-par60 for NPB-CG, HPCG and S15-93's rows PB-cholesky,
             PB-jacobi-2d and PB-ludcmp with the installed slot-4 prefix
  stage      card jobs and lead.sh; the driver also prints HPCG's result file and log, which it writes instead of
             printing its results
  collect CAPTURE...
             BUG when a parallel arm's results (printed lines, HPCG's files, PolyBench arrays) differ from serial;
             NPB-CG speedup against the serial median; PolyBench rows against their S15-93 times (5%)
Recipes, driver and capture format are S15-77's; staging is .work/_shared/S15-96 (not in git).
"""
import argparse, re, shutil, statistics, subprocess, sys  # noqa: E401
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS))
import s15_77 as S  # noqa: E402
import s15_83 as E  # noqa: E402
W = S.W

OUT = W.SHARED / 'S15-96'
PREFIX = W.SHARED / 'gcc-knc-16.2.0-6'  # owner 2026-11-23: -4 stays knc-boinc's
UNITS = ['NPB-CG', 'HPCG', 'PB-cholesky', 'PB-jacobi-2d', 'PB-ludcmp']
SERIAL, PARALLEL = 'knc-ser', 'knc-par60'
ARMS = {SERIAL: ('knc', E.BASE), PARALLEL: ('knc', E.BASE + ['-ftree-parallelize-loops=60', '-fopt-info-loop-optimized-missed'])}
VERDICT = re.compile(r'optimized: parallelizing|missed: not parallelized')
# S15-93's card medians at 60 threads (docs/research/s15-93-parloops-alias-guard.md, card results), seconds.
S15_93 = {'PB-cholesky': 0.758, 'PB-jacobi-2d': 0.227, 'PB-ludcmp': 5.906}
# HPCG writes its results to HPCG-Benchmark_<version>_<date>.txt and its log to hpcg<date>T<time>.txt; the driver
# appends both to the shown output. Lines that depend on speed (bandwidth, ratings, the number of timed CG sets
# and what it counts) are not results; each set's residual equals set 0's, so set 0 stands for them.
HPCG_FILES = '''    for f in HPCG-Benchmark_*.txt; do [ -f "$f" ] || continue; [ "$show" = 1 ] && { echo "S96F result file"; cat "$f"; } >> out.txt; rm -f "$f"; done
    for f in hpcg[0-9]*T*.txt; do [ -f "$f" ] || continue; [ "$show" = 1 ] && { echo "S96F log file"; cat "$f"; } >> out.txt; rm -f "$f"; done
'''
HPCG_MASK = (r'GB/s Summary|rating|Number of CG sets|Total number of optimized iterations|'
             r'Floating Point Operations Summary|^Call \[[1-9]\d*\] Scaled Residual')


def build():
    T = S.recipes()
    T.corpus.compiler_prefix = lambda name: PREFIX
    for old in ('build', 'results'):
        shutil.rmtree(OUT / old, ignore_errors=True)
    for arm in ARMS:
        for unit in UNITS:
            out = OUT / 'build' / arm / S.W_slug(unit)
            out.mkdir(parents=True)
            try:
                binary, args, files = T.S.build_uncached(unit, ARMS[arm][1], out)
                result = dict(status='built', binary=str(binary), args=list(args), files=[str(f) for f in files[1:]])
            except Exception as error:  # recorded: stage then lists the arm as not built
                result = dict(status='failed', cause=str(error)[:300], log=str(out / 'build.log'))
            S.save_build(unit, arm, result)
            log = (out / 'build.log').read_text(errors='replace') if (out / 'build.log').is_file() else ''
            said = sorted({l.split('/')[-1] for l in log.splitlines() if VERDICT.search(l)})
            print('%-12s %-10s %s %s\n  %s' % (unit, arm, result['status'], result.get('cause', ''), '\n  '.join(said)),
                  flush=True)


def stage():
    S.stage()
    card, gcc = OUT / 'card', W.posix(PREFIX / 'bin/k1om-mpss-linux-gcc')
    driver = (card / 'driver.sh').read_text()
    run = '    LD_LIBRARY_PATH=$here/rt.${arm%%-*} ./s15tool run "$tmo" - out.txt err.txt "./$bin" $args\n'
    assert driver.count(run) == 1
    W.write_lf(card / 'driver.sh', driver.replace(run, run + HPCG_FILES))
    gomp = subprocess.check_output([gcc, '-print-file-name=libgomp.so.1'], text=True, env=W.env()).strip()
    for unit in UNITS:  # the recipes list the runtimes a binary names; ship libgomp.so.1 whatever they found
        job = card / S.W_slug(unit)
        if job.is_dir() and not (job / 'knc@libgomp.so.1').exists():
            shutil.copyfile(gomp, job / 'knc@libgomp.so.1')
            with open(job / 'files.txt', 'a', newline='\n') as f:
                f.write((job / 'knc@libgomp.so.1').resolve().relative_to(W.SHARED.parent.parent).as_posix() + '\n')
    lead = (card / 'lead.sh').read_text().replace('--threads 1 ', '--threads 240 ').replace('s15_77.py', 's15_96.py')
    W.write_lf(card / 'lead.sh', lead.replace('S15-77 card jobs', 'S15-96 card jobs'))
    print(lead)


def collect(paths):
    slugs = {S.W_slug(u): u for u in UNITS}
    pick = lambda r: '\n'.join(r['stdout'] + r['stderr'])
    for path in paths:
        unit, cap = slugs[Path(path).stem], S.parse_capture(Path(path).read_bytes().decode('latin-1'))
        ref, runs = cap['runs'].get((unit, SERIAL), []), cap['runs'].get((unit, PARALLEL), [])
        if not ref or not runs or any(r['exit'] != 0 or r['timeout'] for r in ref + runs):
            print('UNVERIFIED %s: no launch, or a launch failed or timed out' % unit)
            continue
        mask = HPCG_MASK if unit == 'HPCG' else None
        shown = [l for l in pick(ref[0]).splitlines() if not (mask and re.search(mask, l))]
        results = [l for l in shown if re.search(r'\d\.\d{4}', l) and not S.NOT_RESULT.search(l)]
        verdict = E.exact(pick(ref[0]), pick(runs[0]), unit, mask)
        arrays = cap['arrays'].get((unit, PARALLEL)) if unit.startswith('PB-') else None
        if not verdict['ok'] or (arrays is not None and not arrays['ok']):
            word = 'BUG (%s)' % (verdict['why'] or arrays['why'])
        elif unit.startswith('PB-') and arrays is None:
            word = 'UNVERIFIED (no array comparison)'
        elif not results and not arrays:
            word = 'UNVERIFIED (the shown output has no result line)'
        else:
            word = 'exact (%d result lines%s)' % (len(results), ', arrays equal' if arrays else '')
        ser, par = (statistics.median(r['ns'] for r in x) / 1e9 for x in (ref, runs))
        then = ('; S15-93 %.3f s, %+.1f%%' % (S15_93[unit], 100 * (par / S15_93[unit] - 1))) if unit in S15_93 else ''
        print('%s %s: serial %s s (median %.2f), par60 %s s (median %.2f), %.2fx the serial median%s' % (
            word, unit, ' '.join('%.2f' % (r['ns'] / 1e9) for r in ref), ser,
            ' '.join('%.3f' % (r['ns'] / 1e9) for r in runs), par, ser / par, then))


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('command', choices=['build', 'stage', 'collect'])
    p.add_argument('rest', nargs='*')
    a = p.parse_args(argv)
    OUT.mkdir(parents=True, exist_ok=True)
    S.OUT, S.CARD, S.ARMS, S.REFERENCE, S.BASELINE, S.ABSTOL, S.RELTOL = OUT, OUT / 'card', ARMS, SERIAL, None, 0, 0
    S.programs, S.M5_REPS = (lambda: UNITS), {'HPCG': 1}
    {'build': build, 'stage': stage, 'collect': lambda: collect(a.rest)}[a.command]()


if __name__ == '__main__':
    main()
