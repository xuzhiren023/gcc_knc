#!/usr/bin/env python3
"""S15-77: what -ffast-math buys on our programs (S15-63 whole programs, M5 development units; never the
held-out units), and what it costs in accuracy. All arms of a program run in one card job. Each arm's output
is compared with the exact arm (printed numbers without timing lines, and PolyBench/STREAM arrays on the
card): a run passes if it exits 0, its own check passes (where it has one) and every value is within ABSTOL
or RELTOL of the exact arm; a failing arm gets no speedup. Staging: .work/_shared/S15-77 (not in git).
  build-wp | build-m5 --arm A (Cygwin python3) | stage | collect CAPTURE...
"""
import argparse, importlib.util, json, math, re, shutil, statistics, subprocess, sys  # noqa: E401
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS))
import s15_63 as W  # noqa: E402

OUT = W.SHARED / 'S15-77'
CARD = OUT / 'card'
PHINIX = ['-mphinix', '-march=knc', '-mknc-card=7120']
# The card libm (glibc 2.21, MPSS) lacks most __*_finite entry points (__powf_finite, __exp_finite...), so a
# -ffast-math C++ program calling powf fails to link with either compiler (bullet, tramp3d-v4). Every fast-math
# arm therefore turns off only glibc's header redirect; code generation is still -ffinite-math-only.
FFM = ['-ffast-math', '-U__FINITE_MATH_ONLY__', '-D__FINITE_MATH_ONLY__=0']
ARMS = {
    'gcc5-O2': ('donor', ['-O2']),
    'gcc5-O3-ffm': ('donor', ['-O3'] + FFM),
    'knc-O3': ('knc', ['-O3', '-march=knc']),
    'knc-O3-ffm': ('knc', ['-O3', '-march=knc'] + FFM),
    'knc-phinix': ('knc', PHINIX),
    'knc-phinix-ffm': ('knc', PHINIX + FFM),
}
EXACT_OF = {'gcc5-O3-ffm': 'gcc5-O2', 'knc-O3-ffm': 'knc-O3', 'knc-phinix-ffm': 'knc-phinix'}
REFERENCE, BASELINE = 'knc-O3', 'gcc5-O2'
ABSTOL, RELTOL = 1e-12, 1e-6
M5 = ['PB-gemm', 'PB-atax', 'PB-cholesky', 'PB-ludcmp', 'PB-jacobi-2d', 'PB-heat-3d', 'STREAM', 'NPB-CG',
      'NPB-EP', 'NPB-MG', 'NPB-IS', 'HPCG', 'zlib', 'SQLite', 'Q1', 'Q2', 'Q4', 'Q6', 'MilkyWay-Nbody']
# Serial seconds per launch at -O2 (S15-28 SECONDS, Turbo on); HPCG gets one launch per arm.
SECONDS = {'PB-gemm': 1, 'PB-atax': 1, 'PB-cholesky': 12, 'PB-ludcmp': 18, 'PB-jacobi-2d': 1, 'PB-heat-3d': 1,
           'STREAM': 10, 'NPB-CG': 30, 'NPB-EP': 98, 'NPB-MG': 22, 'NPB-IS': 12, 'HPCG': 600, 'zlib': 2,
           'SQLite': 2, 'Q1': 2, 'Q2': 2, 'Q4': 2, 'Q6': 2, 'MilkyWay-Nbody': 160}
REPS, M5_REPS = 3, {'HPCG': 1}
ARRAYS = ('PB-', 'STREAM')
# Lines that are timings, build records or per-process records, not results (tools/s15_09/ab.c timing_line).
NOT_RESULT = re.compile(r'time|Time|TIME|seconds|Mop/s|MB/s|Rate|GFLOP|elapsed|clock|duration|FLAGS|'
                        r'microseconds|Compile date|ORPUS_ENV|/bin\.|^(Copy|Scale|Add|Triad):|^..:..:..:')


def programs():
    return list(W.PROGRAMS) + M5


def workloads(program):
    if program in W.PROGRAMS:
        return [w for w in W.workloads() if w['program'] == program]
    return [dict(id=program, program=program, timed=True, mask=None, est=SECONDS[program], kind='m5')]


def numbers(text, program, mask):  # tokens split at blanks and ,;()[] (MilkyWay prints [x,y,z])
    return [t for t in re.split(r'[\s,;()\[\]<>]+', ' '.join(l for l in text.splitlines() if not (
        mask and re.search(mask, l)) and not (program not in W.PROGRAMS and NOT_RESULT.search(l)))) if t]


def compare_text(ref, out, program, mask=None):
    """Token-wise comparison with the exact arm's output: numbers within ABSTOL or RELTOL, words equal."""
    a, b = numbers(ref, program, mask), numbers(out, program, mask)
    res = dict(tokens=len(a), inexact=0, max_abs=0.0, max_rel=0.0, ok=True, why='')
    if len(a) != len(b):
        return dict(res, ok=False, why='output length differs (%d / %d tokens)' % (len(a), len(b)))
    for x, y in zip(a, b):
        if x == y:
            continue
        try:
            u, v = float(x.replace('D', 'E')), float(y.replace('D', 'E'))  # Fortran 1.5D+08
        except ValueError:
            return dict(res, ok=False, why='text differs: %.30s / %.30s' % (x, y))
        d = abs(u - v)
        res['inexact'] += 1
        if math.isnan(d) or math.isinf(d):
            res.update(ok=False, why='nonfinite: %s / %s' % (x, y), max_abs=math.inf, max_rel=math.inf)
            continue
        res['max_abs'] = max(res['max_abs'], d)
        res['max_rel'] = max(res['max_rel'], d / max(abs(u), abs(v)))
        if not (d <= ABSTOL or d <= RELTOL * max(abs(u), abs(v))) and res['ok']:
            res.update(ok=False, why='%s / %s' % (x, y))
    return res


def own_check(program, w, run, ref_text):
    """The program's own check: True, False, or None where it has none."""
    text = '\n'.join(run['stdout'] + run['stderr'])
    if program in W.PROGRAMS:
        return W.verify(w, dict(run, stderr=None))
    if program.startswith('NPB-'):
        return bool(re.search(r'Verification\s*=\s*SUCCESSFUL', text)) and 'UNSUCCESSFUL' not in text
    if program == 'STREAM':
        return 'Solution Validates' in text
    if program in ('zlib', 'SQLite'):
        return 'CORPUS_CHECK pass' in text
    if program in ('Q1', 'Q2', 'Q4', 'Q6'):
        import genset
        return genset.matches(program, genset.payload(ref_text, ''), genset.payload(text, ''))
    return None


def parse_capture(text):
    runs, arrays, run, lines, i = {}, {}, None, text.splitlines(), 0
    while i < len(lines):
        line = lines[i]
        fields = dict(x.split('=', 1) for x in line.split()[1:] if '=' in x)
        if line.startswith('S15B '):
            run = dict(key=fields['key'], cfg=fields['cfg'], stdout=[], stderr=[], exit=None, timeout=True, ns=0)
        elif line.startswith('S15T ') and run:
            run.update(ns=int(fields['ns']), exit=int(fields.get('exit', -1)), timeout=fields.get('timeout') == '1')
        elif line in ('S15O-BEGIN', 'S15E-BEGIN') and run:
            j = lines.index(line[:4] + '-END', i)
            body = lines[i + 1:j]
            run['stdout' if line[3] == 'O' else 'stderr'] = body[:-1] if body and body[-1] == '' else body
            i = j
        elif line.startswith('S15X ') and run:
            runs.setdefault((run['key'], run['cfg']), []).append(run)
            run = None
        elif line.startswith('S77C '):
            stats, verdict = lines[i + 1], lines[i + 3]
            st = dict(x.split('=', 1) for x in stats.split()[2:] if '=' in x)
            now, old = dict(
                ok=verdict.startswith('S15C pass'), why=verdict, max_abs=float(st.get('worst_abs', 'inf' if
                'fail' in stats else 0)), max_rel=float(st.get('worst_rel', 'inf' if 'fail' in stats else 0))), \
                arrays.get((fields['key'], fields['arm']))  # compared again: every verdict kept, a failed one stays
            arrays[(fields['key'], fields['arm'])] = dict(now if old is None or old['ok'] else old,
                                                          verdicts=(old['verdicts'] if old else []) + [verdict])
            i += 3
        i += 1
    return dict(runs=runs, arrays=arrays)


def ratio(ref, mine):
    """Program speedup: median over timed workloads of median(ref seconds) / median(mine seconds)."""
    per = [statistics.median(ref[k]) / statistics.median(mine[k]) for k in mine if ref.get(k) and mine[k]]
    return statistics.median(per) if per else None


def evaluate(captures):
    table = {}
    for program, cap in captures.items():
        rows = table[program] = {}
        for arm in ARMS:
            row = rows[arm] = dict(ok=True, ran=True, why=[], max_abs=0.0, max_rel=0.0, seconds={}, own=None)
            for w in workloads(program):
                runs, key = cap['runs'].get((w['id'], arm), []), (w['id'], arm)
                ref = [r for r in cap['runs'].get((w['id'], REFERENCE), []) if r['stdout'] or r['stderr']]
                shown = [r for r in runs if r['stdout'] or r['stderr']]
                if not runs or any(r['exit'] != 0 or r['timeout'] for r in runs):
                    row.update(ok=False, ran=False)
                    row['why'].append('%s: not run or failed launch' % w['id'])
                    continue
                if w['timed']:
                    row['seconds'][w['id']] = [r['ns'] / 1e9 for r in runs]
                if shown and ref:
                    own = own_check(program, w, shown[0], '\n'.join(ref[0]['stdout'] + ref[0]['stderr']))
                    row['own'] = False if own is False else (row['own'] or own)
                    if own is False:
                        row.update(ok=False, ran=False)
                        row['why'].append('%s: own check failed' % w['id'])
                    pick = (lambda r: r['stdout']) if program in W.PROGRAMS else (lambda r: r['stdout'] + r['stderr'])
                    c = compare_text('\n'.join(pick(ref[0])), '\n'.join(pick(shown[0])), program, w.get('mask'))
                    c['why'] = c['ok'] or 'tolerance: ' + c['why']
                else:
                    c = cap['arrays'].get(key, dict(ok=True, max_abs=0.0, max_rel=0.0))
                    c['why'] = c['ok'] or 'arrays: ' + c['why']
                arr = cap['arrays'].get(key)
                for x in [c] + ([dict(arr, why=arr['ok'] or 'arrays: ' + arr['why'])] if arr and c is not arr else []):
                    row['max_abs'], row['max_rel'] = max(row['max_abs'], x['max_abs']), max(row['max_rel'], x['max_rel'])
                    if not x['ok']:
                        row['ok'] = False
                        row['why'].append('%s: %s' % (w['id'], x['why']))
            row['why'] = '; '.join(row['why'])
        for arm, row in rows.items():
            exact, base = rows.get(EXACT_OF.get(arm)), rows[BASELINE]
            row['speedup_vs_exact'] = ratio(exact['seconds'], row['seconds']) if exact and exact['ran'] and row['ok'] else None
            row['speedup_vs_gcc5'] = ratio(base['seconds'], row['seconds']) if base['ran'] and row['ok'] else None
    return table


def collect(paths):
    slugs = {W_slug(p): p for p in programs()}
    table = evaluate({slugs[Path(p).stem]: parse_capture(Path(p).read_text(errors='replace')) for p in paths})
    common = [p for p, rows in table.items() if all(rows[a]['ok'] for a in EXACT_OF)]  # every fast arm passes
    geo = lambda v: math.exp(statistics.fmean(math.log(x) for x in v))
    summary = {'%s %s' % (a, k): (len(v), statistics.median(v), geo(v)) for a in ARMS for k in
               ('speedup_vs_gcc5', 'speedup_vs_exact') for v in [[table[p][a][k] for p in common]] if None not in v}
    (OUT / 'report.json').write_text(json.dumps(dict(table=table, common=common, summary=summary), indent=1) + '\n')
    fmt = lambda v: '-' if v is None else '%.3f' % v
    print('| program | arm | vs exact arm | vs GCC 5.1.1 -O2 | max abs | max rel | own check | pass |\n' + '|---' * 8 + '|')
    for program, rows in table.items():
        print('\n'.join('| %s | %s | %s | %s | %.3g | %.3g | %s | %s |' % (
            program, arm, fmt(r['speedup_vs_exact']), fmt(r['speedup_vs_gcc5']), r['max_abs'], r['max_rel'],
            r['own'], 'yes' if r['ok'] else 'no: ' + r['why'][:120]) for arm, r in rows.items()))
    print('\n'.join('%s over the %d programs all fast arms pass: median %.3f geomean %.3f' % ((k,) + v)
                    for k, v in summary.items()))


def W_slug(name):
    return re.sub(r'[^A-Za-z0-9_.-]+', '_', name)


def load_builds():
    data = {}
    for f in sorted((OUT / 'results').glob('*.json')):  # one file per program and arm: build processes never race
        r = json.loads(f.read_text())
        data.setdefault(r['program'], {})[r['arm']] = r
    return data


def save_build(program, arm, result):
    (OUT / 'results').mkdir(parents=True, exist_ok=True)
    here = lambda f: Path(f).resolve().relative_to(OUT.resolve()).as_posix()  # Windows and Cygwin Python both read it
    result = dict(result, **({'binary': here(result['binary']), 'files': [here(f) for f in result['files']]}
                             if result['status'] == 'built' else {}))
    (OUT / 'results' / ('%s@%s.json' % (W_slug(program), arm))).write_text(json.dumps(dict(result, program=program, arm=arm)))


def build_wp():
    W.CONFIGS.clear()
    W.CONFIGS.update({a: dict(compiler=c, flags=f, tag=a) for a, (c, f) in ARMS.items()})
    W.OUT = OUT  # build_one writes OUT/build/<arm>/<program>; this process does nothing else with W
    units = [(p, a) for p in W.PROGRAMS for a in ARMS]
    with ThreadPoolExecutor(4) as pool:
        for (p, a), r in zip(units, pool.map(lambda u: W.build_one(*u), units)):
            save_build(p, a, dict(r, args=[], files=[]))
            print('%-15s %-15s %s %s' % (p, a, r['status'], r.get('cause', '')), flush=True)


def recipes():
    spec = importlib.util.spec_from_file_location('s15_28_stage', TOOLS / 's15_28/stage.py')
    T = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(T)
    return T


def build_m5(arm, units):
    T = recipes()
    compiler, flags = ARMS[arm]
    prefix = W.SHARED / ('gcc-knc-16.2.0-5' if compiler == 'knc' else 'toolchain/cross')
    T.corpus.compiler_prefix = lambda name: prefix  # S15-09's recipes name 'gcc-knc'; this arm's prefix wins
    for unit in units:
        out = OUT / 'build' / arm / W_slug(unit)
        shutil.rmtree(out, ignore_errors=True)
        out.mkdir(parents=True)
        try:  # GCC 5.1.1 -O2 fails to assemble SQLite (kmov); M4's recorded fallback is -O3 (m4-baseline.md)
            binary, args, files = T.S.build_uncached(unit, ['-O3'] if (unit, arm) == ('SQLite', BASELINE) else flags, out)
            result = dict(status='built', binary=str(binary), args=list(args), files=[str(f) for f in files[1:]])
        except Exception as error:  # recorded, never hidden: the table shows the arm as not built
            result = dict(status='failed', cause=str(error)[:300], log=str(out / 'build.log'))
        save_build(unit, arm, result)
        print('%-15s %-15s %s %s' % (unit, arm, result['status'], result.get('cause', '')), flush=True)


def plan(program, args, reps):
    lines, first = [], [REFERENCE] + [a for a in ARMS if a != REFERENCE]
    rm = 'nbody_checkpoint' if program == 'MilkyWay-Nbody' else '-'
    arrays = program.startswith(ARRAYS)
    for rep in range(reps):
        order = first[rep % len(first):] + first[:rep % len(first)]  # rep 1 starts with the exact arm
        for w in workloads(program):
            if rep and not w['timed']:
                continue
            tmo = int(max(300, 10 * w['est']))
            for arm in order:
                if w.get('kind') == 'lox':
                    binary, words = 'loxtest', './bin.%s lox-tests.bundle' % arm
                else:
                    binary, words = '-', w['args'].replace('../', '') if program in W.PROGRAMS else ' '.join(args)
                lines.append('|'.join(['run', w['id'], arm, '1' if rep == 0 else '0', str(tmo), rm, binary, words]))
                if rep == 0 and arrays and arm != REFERENCE:
                    lines += ['cmp|%s|%s|%s|%g|%g' % (w['id'], REFERENCE, arm, ABSTOL, RELTOL), 'drop|' + arm]
            if rep == 0 and arrays:
                lines.append('drop|' + REFERENCE)
    return lines


def stage():
    builds = load_builds()
    shutil.rmtree(CARD, ignore_errors=True)
    (CARD / 'tools').mkdir(parents=True)
    for src, name in (('s15tool.c', 's15tool'), ('loxtest.c', 'loxtest')):
        subprocess.run([W.driver('gcc5-O2', 'c'), '-O2', '-s',
                        W.posix(W.HERE / src)] + W.LINK + ['-lm', '-o', W.posix(CARD / 'tools' / name)],
                       check=True, env=W.env())
    W.write_lf(CARD / 'driver.sh', (TOOLS / 's15_77/driver.sh').read_text())
    root = W.ROOT.parent.parent if W.ROOT.parent.name == '.work' else W.ROOT
    rel = lambda p: Path(p).resolve().relative_to(root).as_posix()
    commands, skipped, total = [], [], 0
    for program in programs():
        b = builds.get(program, {})
        if any(b.get(a, {}).get('status') != 'built' for a in ARMS):
            skipped.append('%s: %s' % (program, {a: b.get(a, {}).get('cause', 'not built') for a in ARMS
                                                 if b.get(a, {}).get('status') != 'built'}))
            continue
        job = CARD / W_slug(program)
        job.mkdir()
        for arm in ARMS:
            shutil.copyfile(OUT / b[arm]['binary'], job / ('bin.' + arm))
            for f in (OUT / f for f in b[arm]['files']):  # runtimes: one stripped set per compiler (stage limit)
                lib = f.name.startswith('lib') and '.so' in f.name
                target = job / (arm.split('-')[0] + '@' + f.name if lib else f.name)
                if not target.exists():
                    shutil.copyfile(f, target)
                    if lib:
                        subprocess.run([W.posix(W.DONOR_BIN / 'k1om-mpss-linux-strip'), '--strip-debug',
                                        W.posix(target)], check=True, env=W.env())
        shutil.copyfile(CARD / 'tools/s15tool', job / 's15tool')
        if program in W.PROGRAMS:
            for w in workloads(program):
                for i in w['inputs']:
                    shutil.copyfile(i, job / Path(i).name)
                if w.get('kind') == 'lox':
                    shutil.copyfile(CARD / 'tools/loxtest', job / 'loxtest')
        else:
            recipes().S.inputs(program, job)
        reps = M5_REPS.get(program, REPS)
        W.write_lf(job / 'plan', '\n'.join(plan(program, b[REFERENCE]['args'], reps)) + '\n')
        names = sorted(p for p in job.iterdir() if p.name != 'files.txt')
        (job / 'files.txt').write_text(''.join(rel(p) + '\n' for p in names))
        seconds = sum(w['est'] * len(ARMS) * (reps if w['timed'] else 1) for w in workloads(program))
        mib = sum(p.stat().st_size for p in names) / 2 ** 20
        total += seconds
        commands.append('python tools/card_run --benchmark --threads 1 --timeout %d --file-list %s %s plan > '
                        '%s 2>&1  # est %.0f min, %.1f MiB' % (int(2 * seconds + 600), rel(job / 'files.txt'),
                        rel(CARD / 'driver.sh'), rel(CARD) + '/out/' + W_slug(program) + '.txt', seconds / 60, mib))
    W.write_lf(CARD / 'lead.sh', '#!/bin/sh\n# S15-77 card jobs (tools/s15_77.py stage), lead only, from the main checkout root. '
               '%d launches per timed workload and arm (HPCG 1); estimate %.1f h at Turbo-on -O2 seconds.\n# Then: python '
               'tools/s15_77.py collect %s/out/*.txt\nmkdir -p %s/out\n' % (REPS, total / 3600, rel(CARD), rel(CARD))
               + '\n'.join(commands + ['# not staged: ' + s for s in skipped]) + '\n')
    print('%d jobs, %.1f h estimated, %d not staged; %s' % (len(commands), total / 3600, len(skipped), CARD / 'lead.sh'))


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('command', choices=['build-wp', 'build-m5', 'stage', 'collect'])
    p.add_argument('captures', nargs='*')
    p.add_argument('--arm', choices=list(ARMS), help='build-m5: the arm (one process per arm)')
    p.add_argument('--units', help='build-m5: comma list (default: every development unit)')
    a = p.parse_args(argv)
    OUT.mkdir(parents=True, exist_ok=True)
    {'build-wp': build_wp, 'stage': stage, 'collect': lambda: collect(a.captures),
     'build-m5': lambda: build_m5(a.arm, a.units.split(',') if a.units else M5)}[a.command]()


if __name__ == '__main__':
    main()
