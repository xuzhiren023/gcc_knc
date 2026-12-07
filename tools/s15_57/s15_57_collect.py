"""S15-57 collection: parse card outputs, verify every program's outputs, record times, write the report.

Verification per program and configuration:
  llvm       stdout plus "exit N" matches the upstream reference_output (fpcmp-style tolerance) or its md5
  embench    every launch exits 0 (the benchmark's own verify_benchmark)
  bots       every launch prints the status line exactly "Verification = successful" (-c) and none UNSUCCESSFUL
  tsvc2      every loop's checksum and its own last dummy() value (the reduction result), both printed in hex,
             agree with the other compiler (GCC 5.1.1 vs GCC-KNC -O2) within tolerance
  polybench, rodinia
             every kept output is non-empty and agrees with the other compiler within tolerance (card-side
             s15tool cmp); lud also needs its own -v check silent
Every suite but llvm (whose whole stdout is compared with the reference) also fails on failure text in the shown
stdout or the stderr tail, whatever the exit code. GCC 5.1.1 counts as verified for the agreement checks when
GCC-KNC -O2 agrees with it (two compilers).
Graphite arm (changed programs only): -O3 is checked against GCC 5.1.1 like -O2; -O3 -floop-nest-optimize must
match -O3 exactly (outputs, stdout, TSVC hex values) and pass the suite's own check.
"""
import json
import math
from pathlib import Path
import re
import statistics

import s15_57 as base

EQUAL = 0.02
REGRESSION = 0.05
FAILURE_TEXT = re.compile(r'(?i)\b(error|fail|failed|failure|unsuccessful|dismatch|mismatch|invalid|usage|'
                          r'abort|aborted|cannot|no room)\b')
# A zero error report is not a failure (BOTS fft prints "relative error=0.000000e+00" when it succeeds).
NOT_FAILURE = re.compile(r'(?i)\berrors?\s*[=:]\s*[-+]?0(\.0*)?(e[-+]?\d+)?\s*$')
RERUN_PREFIX = 'y-'  # tools/s15_57/s15_57_stage.py: a rerun's outputs supersede earlier runs of that configuration


def parse(paths):
    runs, cmps = {}, {}
    for path in paths:
        lines = Path(path).read_text(errors='replace').splitlines()
        i, run, pending = 0, None, None
        stem = Path(path).stem
        rerun = stem.startswith(RERUN_PREFIX)
        stem = stem[len(RERUN_PREFIX):] if rerun else stem
        rnd = stem.split('-')[0]
        while i < len(lines):
            line = lines[i]
            if line.startswith('PACK begin '):
                rnd = line.split()[2].split('.')[0]  # pack job NAME is ROUND.KEY
            elif line.startswith('S15B '):
                fields = dict(f.split('=', 1) for f in line.split()[1:])
                run = dict(key=fields['key'], cfg=fields['cfg'], stdout=None, stderr=[], kept={},
                           source=str(path), round=rnd)
            elif line.startswith('S15K ') and run is not None:
                fields = dict(f.split('=', 1) for f in line.split()[2:])
                run['kept'][fields['file']] = int(fields['bytes']) if line.split()[1] == 'kept' else None
            elif line.startswith('S15T ') and run is not None:
                fields = dict(f.split('=', 1) for f in line.split()[1:])
                run.update(ns=int(fields['ns']), timeout=fields.get('timeout') == '1',
                           exit=int(fields['exit']) if 'exit' in fields else None,
                           signal=int(fields['signal']) if 'signal' in fields else None)
            elif line == 'S15O-BEGIN' and run is not None:
                j = i + 1
                while j < len(lines) and lines[j] != 'S15O-END':
                    j += 1
                body = lines[i + 1:j]
                if body and body[-1] == '':
                    body = body[:-1]  # the driver's own newline after the captured stdout
                run['stdout'] = body
                i = j
            elif line == 'S15O-TAIL' and run is not None:
                j = i + 1
                while j < len(lines) and lines[j] != 'S15O-TAIL-END':
                    j += 1
                run['stdout'] = (run.get('stdout') or []) + lines[i + 1:j]  # last lines of a capped stdout
                run['stdout_capped'] = True
                i = j
            elif line.startswith('S15H md5=') and run is not None:
                run['md5'] = line.split('=', 1)[1]
            elif line == 'S15E-BEGIN' and run is not None:
                j = i + 1
                while j < len(lines) and lines[j] != 'S15E-END':
                    j += 1
                body = lines[i + 1:j]
                run['stderr'] = body[:-1] if body and body[-1] == '' else body
                i = j
            elif line.startswith('S15X ') and run is not None:
                run['rerun'] = rerun
                runs.setdefault((run['key'], run['cfg']), []).append(run)
                run = None
            elif line.startswith('S15F '):
                pending = dict(f.split('=', 1) for f in line.split()[1:])
            elif line.startswith('S15C ') and pending is not None:
                ok = line.split()[1] == 'pass'
                k = (pending['key'], pending['cfg'], pending['file'])
                cmps.setdefault(k, []).append((ok, line, pending['ref'], rerun))
                pending = None
            i += 1
    superseded = {k for k, have in runs.items() if any(r['rerun'] for r in have)}
    for k in superseded:
        runs[k] = [r for r in runs[k] if r['rerun']]
    # A comparison from the original output also describes superseded data if either side was rerun.
    comparisons = {(key, config, name): [(ok, line, ref) for ok, line, ref, rerun in results
                                        if rerun or (key, config) not in superseded and (key, ref) not in superseded]
                   for (key, config, name), results in cmps.items()}
    return runs, comparisons


def numbers_match(a, b, abstol, reltol):
    ta, tb = a.split(), b.split()
    if len(ta) != len(tb):
        return False
    for x, y in zip(ta, tb):
        try:
            fx, fy = float(x), float(y)
        except ValueError:
            if x != y:
                return False
            continue
        if math.isnan(fx) or math.isnan(fy):
            if math.isnan(fx) and math.isnan(fy):
                continue
            return False
        if math.isinf(fx) or math.isinf(fy):
            if fx == fy:  # the same infinity
                continue
            return False  # 1.0 vs inf passed before: inf - 1.0 <= reltol * inf
        if fx == fy:
            if abstol == 0 and reltol == 0 and math.copysign(1.0, fx) != math.copysign(1.0, fy):
                return False  # bit-exact check: -0.0 is not 0.0
            continue
        diff = abs(fx - fy)
        if not (diff <= abstol or diff <= reltol * max(abs(fx), abs(fy))):
            return False
    return True


def clean_exit(run):
    return run.get('exit') == 0 and not run.get('timeout')


def failure_text(run):
    """A printed failure counts whatever the exit code (shown stdout and the stderr tail)."""
    return any(FAILURE_TEXT.search(l) and not NOT_FAILURE.search(l)
               for l in (run.get('stdout') or []) + (run.get('stderr') or []))


def outputs_present(p, run):
    """Every kept output exists and is non-empty: two empty files would otherwise compare equal."""
    return all((run.get('kept') or {}).get(f) for f in p['outputs'])


def bots_successful(run):
    words = [re.match(r'^Verification\s*=\s*(.*?)\s*$', l) for l in run.get('stdout') or []]
    words = [m.group(1) for m in words if m]
    return words == ['successful']


def llvm_verified(p, run):
    reference = Path(p['reference']).read_text(errors='replace')
    if p['hash']:
        return run.get('md5') == reference.split()[0] if reference.split() else False
    if run.get('stdout') is None or run.get('exit') is None:
        return False
    return numbers_match(llvm_observed(run), reference, p['tol'][0], p['tol'][1])


def llvm_observed(run):
    # What an LLVM program printed, as the test-suite's reference holds it: one file with both streams.
    # stderr is unbuffered and stdout is block-buffered when redirected, so stderr comes first; then the exit.
    if run.get('stdout') is None or run.get('exit') is None:
        return None
    return '\n'.join((run.get('stderr') or []) + run['stdout']) + '\nexit %d\n' % run['exit']


def tsvc_checksums(run):
    """Loop -> (seconds, checksum, last dummy() value), from the build copy's line: name time %f %a %a."""
    answer = {}
    for line in run.get('stdout') or []:
        parts = line.split()
        if len(parts) == 5 and re.match(r'^[sv]\w+$', parts[0]):
            try:
                answer[parts[0]] = (float(parts[1]), float.fromhex(parts[3]), float.fromhex(parts[4]))
            except ValueError:
                pass
    return answer


def verify(programs, runs, cmps):
    for p in programs:
        key = p['binary_key']
        for config in p['configs']:
            have = runs.get((key, config))
            if not have:
                continue  # not run yet: leave the previous verdict
            omp = base.CONFIGS[config]['omp']
            reference = base.REFERENCE[omp]
            partner = 'gcc-knc-O2-omp' if omp else 'gcc-knc-O2'
            other = partner if config == reference else config
            ok = suite_check(p, have, runs) and agrees(p, runs, cmps, reference, other, p['tol'])
            p['verified'][config] = 'pass' if ok else 'fail'
            p['times'][config] = times_of(p, have)
            p.setdefault('round_times', {})[config] = round_times(p, have)
        verify_graphite(p, runs, cmps)
        verify_fpc(p, runs, cmps)


def verify_fpc(p, runs, cmps):
    """Contraction-off arms: 'pass' means equal with -ffp-contract=off (the round 1 difference was FMA
    contraction); 'fail' means still different (a bug candidate)."""
    for reference, config, tol, exact in base.fpc_pairs(p):
        have = runs.get((p['binary_key'], config))
        if have and runs.get((p['binary_key'], reference)):
            ok = suite_check(p, have, runs) and agrees(p, runs, cmps, reference, config, tol, exact)
            p.setdefault('fpc', {})[config] = 'pass' if ok else 'fail'
            p['times'][config] = times_of(p, have)


def suite_check(p, have, runs=None):
    """The suite's own check on every launch of one configuration."""
    if p['suite'] == 'llvm':
        if all(llvm_verified(p, r) for r in have):
            return True
        # hashed image outputs (sphereflake): the upstream md5 comes from an x86 SSE build; every launch
        # identical to GCC 5.1.1's output counts as verified
        ref = (runs or {}).get((p['binary_key'], base.REFERENCE[False])) or []
        return bool(p['hash'] and ref and ref[0].get('md5')) and all(
            r.get('md5') == ref[0]['md5'] and r.get('exit') == 0 for r in have + ref)
    ok = all(clean_exit(r) and not failure_text(r) and outputs_present(p, r) for r in have)
    if p['suite'] == 'bots':
        ok = ok and all(bots_successful(r) for r in have)
    return ok


def agrees(p, runs, cmps, reference, config, tol, exact=False):
    """CONFIG's outputs agree with REFERENCE's within TOL (llvm and embench have no cross-compiler check)."""
    key = p['binary_key']
    if p['suite'] in ('llvm', 'embench', 'bots'):
        if exact and p['suite'] == 'llvm':  # graphite: same stdout and exit as -O3
            a, b = runs.get((key, reference)) or [], runs.get((key, config)) or []
            return bool(a and b) and all((llvm_observed(x), x.get('md5')) == (llvm_observed(y), y.get('md5'))
                                         for x in a for y in b)
        return True
    if p['suite'] == 'tsvc2':
        return tsvc_agrees(p, runs, reference, config, tol)
    per_file = [[res for res in cmps.get((key, config, f), []) if res[2] == reference] for f in p['outputs']]
    return bool(per_file) and all(results and all(r[0] for r in results) for results in per_file)


def times_of(p, have):
    if p['suite'] == 'tsvc2':
        times = [tsvc_checksums(r).get(p['name'], (None,))[0] for r in have]
        return [t for t in times if t is not None]
    return [r['ns'] / 1e9 for r in have if 'ns' in r and clean_exit(r)]


def verify_graphite(p, runs, cmps):
    if not (p.get('graphite') or {}).get('changed'):
        return
    key = p['binary_key']
    o3, graphite = base.GRAPHITE_CONFIGS
    for config, reference, tol, exact in ((o3, base.REFERENCE[False], p['tol'], False),
                                          (graphite, o3, [0.0, 0.0], True)):
        have = runs.get((key, config))
        if not have:
            continue
        ok = suite_check(p, have, runs) and agrees(p, runs, cmps, reference, config, tol, exact)
        p['verified'][config] = 'pass' if ok else 'fail'
        p['times'][config] = times_of(p, have)
        p.setdefault('round_times', {})[config] = round_times(p, have)


def round_times(p, have):
    # round -> seconds (median of that round's clean launches)
    by = {}
    for r in have:
        t = times_of(p, [r])
        if t:
            by.setdefault(r.get('round', '?'), []).extend(t)
    return {k: statistics.median(v) for k, v in by.items()}


def paired(p, reference, config):
    # Speedup from matched rounds: median over the rounds both configurations ran of reference/config time
    # (min over min mixed 4 GCC 5.1.1 launches, r and g rounds, with 2 GCC-KNC launches).
    a, b = (p.get('round_times') or {}).get(reference) or {}, (p.get('round_times') or {}).get(config) or {}
    ratios = [a[k] / b[k] for k in sorted(set(a) & set(b)) if b[k] > 0]
    return (statistics.median(ratios), statistics.median([a[k] for k in set(a) & set(b)]),
            statistics.median([b[k] for k in set(a) & set(b)]), len(ratios)) if ratios else None


def tsvc_agrees(p, runs, reference, other, tol):
    base_runs, other_runs = runs.get((p['binary_key'], reference)), runs.get((p['binary_key'], other))
    if not base_runs or not other_runs:
        return False
    for a in base_runs:
        for b in other_runs:
            ca, cb = tsvc_checksums(a).get(p['name']), tsvc_checksums(b).get(p['name'])
            if ca is None or cb is None:
                return False
            if not numbers_match('%r %r' % ca[1:], '%r %r' % cb[1:], tol[0], tol[1]):
                return False
    return True


def report(programs):
    rows = []
    for p in programs:
        for config in base.SERIAL_CONFIGS[1:] + base.OMP_CONFIGS[1:]:
            pair = paired(p, base.REFERENCE[base.CONFIGS[config]['omp']], config)
            if pair:
                rows.append(dict(suite=p['suite'], name=p['name'], category=p['category'], config=config,
                                 speedup=pair[0], reference_s=pair[1], seconds=pair[2], rounds=pair[3],
                                 verified=p['verified'].get(config) == 'pass'))
    answer = {}
    for config in base.SERIAL_CONFIGS[1:] + base.OMP_CONFIGS[1:]:
        mine = [r for r in rows if r['config'] == config and r['verified']]  # unverified programs do not count
        planned = [p for p in programs if config in p['configs']]
        if not mine:
            continue
        suites = sorted({r['suite'] for r in mine})
        extra = dict(
            planned=len(planned), verified=sum(1 for p in planned if p['verified'].get(config) == 'pass'),
            summaries=dict(all=distribution(mine),
                           excluding_tsvc2=distribution([r for r in mine if r['suite'] != 'tsvc2']),
                           suite_vote=dict(median=statistics.median(
                               [statistics.median([r['speedup'] for r in mine if r['suite'] == s]) for s in suites]),
                               suites=len(suites))),
            **{'below_0.95': sorted((r for r in mine if r['speedup'] < 0.95), key=lambda r: r['speedup'])})
        speeds = [r['speedup'] for r in mine]
        groups = {}
        for r in mine:
            groups.setdefault('%s / %s' % (r['suite'], r['category']), []).append(r['speedup'])
        answer[config] = dict(
            programs=len(mine), median=statistics.median(speeds),
            faster=sum(s > 1 + EQUAL for s in speeds) / len(speeds),
            equal=sum(abs(s - 1) <= EQUAL for s in speeds) / len(speeds),
            slower=sum(s < 1 - EQUAL for s in speeds) / len(speeds),
            slowest=sorted(mine, key=lambda r: r['speedup'])[:10],
            over_5pct_slower=[r for r in mine if r['speedup'] < 1 / (1 + REGRESSION)],
            per_suite={s: statistics.median([r['speedup'] for r in mine if r['suite'] == s])
                       for s in sorted({r['suite'] for r in mine})},
            per_category={g: dict(median=statistics.median(v), n=len(v)) for g, v in sorted(groups.items())},
            **extra)
    return dict(note='breadth check only: these suites are held out from tuning (like Q3/Q5)', configs=answer, rows=rows,
                graphite=graphite_report(programs))


def distribution(mine):
    speeds = [r['speedup'] for r in mine]
    groups = {}
    for r in mine:
        groups.setdefault('%s / %s' % (r['suite'], r['category']), []).append(r['speedup'])
    return dict(programs=len(mine), median=statistics.median(speeds),
                faster=sum(s > 1 + EQUAL for s in speeds) / len(speeds),
                equal=sum(abs(s - 1) <= EQUAL for s in speeds) / len(speeds),
                slower=sum(s < 1 - EQUAL for s in speeds) / len(speeds),
                slowest=sorted(mine, key=lambda r: r['speedup'])[:10],
                over_5pct_slower=[r for r in mine if r['speedup'] < 1 / (1 + REGRESSION)],
                per_suite={s: statistics.median([r['speedup'] for r in mine if r['suite'] == s])
                           for s in sorted({r['suite'] for r in mine})},
                per_category={g: dict(median=statistics.median(v), n=len(v)) for g, v in sorted(groups.items())})


def graphite_report(programs):
    """-O3 -floop-nest-optimize against -O3: nests per suite over every program, times for changed ones."""
    o3, graphite = base.GRAPHITE_CONFIGS
    nests, rows = {}, []
    for p in programs:
        g = p.get('graphite')
        s = nests.setdefault(p['suite'], dict(programs=0, built=0, with_nests=0, nests=0, changed=0))
        s['programs'] += 1
        if g is None:
            continue
        s['built'] += 1
        s['with_nests'] += g['nests'] > 0
        s['nests'] += g['nests']
        s['changed'] += bool(g['changed'])
        pair = paired(p, o3, graphite)
        if g['changed'] and pair:
            rows.append(dict(suite=p['suite'], name=p['name'], category=p['category'], config=graphite,
                             nests=g['nests'], speedup=pair[0], reference_s=pair[1],
                             seconds=pair[2], rounds=pair[3], verified=p['verified'].get(graphite) == 'pass'))
    tsvc = [p for p in programs if p['suite'] == 'tsvc2' and p.get('graphite')]
    if tsvc:  # one binary: its total is the sum of the per-function counts plus nests outside the loops
        nests['tsvc2']['nests_whole_binary'] = (tsvc[0]['builds'].get(graphite) or {}).get('nests', 0)
    timed = [r for r in rows if r['verified']]
    return dict(note='speedup = -O3 time / -O3 -floop-nest-optimize time; only programs whose code changed and whose '
                     'output matched -O3 exactly are counted', nests=nests, timed=distribution(timed) if timed else None,
                rows=rows)


def collect_outputs(paths):
    data = base.load_manifest()
    programs = data['programs']
    runs, cmps = parse(paths)
    verify(programs, runs, cmps)
    base.write_manifest(programs)
    result = report(programs)
    (base.OUT / 'report.json').write_text(json.dumps(result, indent=1) + '\n')
    problems = base.check_manifest(base.load_manifest())
    print('runs parsed %d; manifest problems %d' % (sum(len(v) for v in runs.values()), len(problems)))
    g = result['graphite']
    print('graphite nests: ' + ', '.join('%s %d nests in %d of %d programs, %d changed' % (
        s, v['nests'], v['with_nests'], v['programs'], v['changed']) for s, v in g['nests'].items()))
    if g['timed']:
        print('graphite: n=%d median %.3f faster %.0f%% equal %.0f%% slower %.0f%%' % (
            g['timed']['programs'], g['timed']['median'], 100 * g['timed']['faster'], 100 * g['timed']['equal'],
            100 * g['timed']['slower']))
    for config, summary in result['configs'].items():
        print('%s: n=%d median %.3f faster %.0f%% equal %.0f%% slower %.0f%%' % (
            config, summary['programs'], summary['median'], 100 * summary['faster'], 100 * summary['equal'],
            100 * summary['slower']))
