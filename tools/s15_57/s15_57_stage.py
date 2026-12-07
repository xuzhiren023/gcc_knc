"""S15-57 card staging: plans, file lists and README with exact card_run lines. No card use here."""
import filecmp
import os
from pathlib import Path
import shutil
import statistics
import subprocess

import s15_57 as base
from s15_57_classes import COMPUTE, card_class

CARD = base.OUT / 'card'
FILES = CARD / 'files'
JOB_SECONDS = 2400        # estimated card seconds per job, so jobs fit between other projects' turns
# Rough single-run estimates (seconds, serial, one KNC core) before any card run of these binaries.
# They come from work counts (flops, iterations) at a few hundred Mflop/s scalar; expect 0.3x to 3x error.
PB_EST = {'floyd-warshall': 150, 'seidel-2d': 150, 'lu': 70, 'ludcmp': 70, 'heat-3d': 60, 'cholesky': 40,
          'gramschmidt': 40, 'nussinov': 40, '3mm': 40, 'correlation': 30, 'covariance': 30, 'fdtd-2d': 30,
          'jacobi-2d': 30, '2mm': 30, 'gemm': 20, 'symm': 20, 'syr2k': 30, 'syrk': 15, 'trmm': 15, 'doitgen': 10}
BOTS_EST = {'fft': 30, 'sort': 40, 'strassen': 60, 'nqueens': 60, 'health': 30, 'uts': 30, 'alignment': 60,
            'floorplan': 300, 'knapsack': 300, 'sparselu': 20, 'fib': 1, 'concom': 10}
# pack-1 (2026-11-21) measured BOTS serial runs at 3.5-4.8x these guesses (alignment 220 s, nqueens 280 s, uts
# 157 s per run); floorplan or knapsack ran past its 300 s per-run limit. Unmeasured BOTS runs therefore get the
# 1 h per-run limit, and floorplan/knapsack start from that 300 s lower bound.
UNTRUSTED_GUESS = {'bots'}
# TSVC-2 is one binary running every loop (iterations 10000). Measured on the card 2026-11-20 (r1/r2-tsvc2-1):
# GCC 5.1.1 2152 s (scalar x87 code), GCC-KNC -O2 724-786 s, -mphinix 799 s; -O3 arms assumed like -O2.
# The three runs (about 3700 s) overran the 3300 s job, so TSVC runs one configuration per job.
TSVC_EST = {'gcc-5.1.1-O2': 2160}
TSVC_KNC_EST = 800
SPLIT_SUITES = {'tsvc2'}  # one configuration per job: a single run is a large share of a job
PACK_K = 30               # card_run --pack slots (S15-81: at most 30, one per core)
PACK_JOBS = 120           # card_run: at most 120 jobs per pack manifest
# Restage after card runs (stage --done DIR): jobs whose programs already ran (or are running) in a round are not
# staged again, measured single-run times replace the estimates, and compute-bound serial programs (working set
# in one core's L2, tools/s15_57/s15_57_classes.py) run packed, one A/B job per program and round.
STATE = dict(done=set(), measured={}, packed=[], pack=False, tag='', first_pack=1, prefix='', gave_up=set())
RERUN_PREFIX = 'y-'      # outputs of a rerun (stage --rerun) supersede earlier runs of the same program and config
GIVE_UP = 3600           # a configuration killed twice at this per-run limit is not run again (reported as such)
KNC_GOMP = base.KNC_BIN.parent / 'k1om-mpss-linux/lib64/libgomp.so.1'  # GCC-KNC OpenMP binaries need it at run time
RODINIA_EST = {'cfd': 150, 'heartwall': 200, 'lavaMD': 120, 'lud': 60, 'hotspot3D': 30, 'streamcluster': 300,
               'b+tree': 20, 'srad_v1': 30, 'srad_v2': 10, 'hotspot': 5, 'pathfinder': 10, 'nn': 2, 'nw': 5, 'bfs': 2}


def measured_seconds(unit, omp, config):
    measured = STATE['measured']
    config = base.FPC_BASE.get(config, config) if (unit['binary_key'], config) not in measured else config
    for c in ((config, 'gcc-knc-O2') if config in base.GRAPHITE_CONFIGS else (config,)):
        if (unit['binary_key'], c) in measured:
            return measured[(unit['binary_key'], c)]
    return None


def estimate(unit, omp, config=None):
    suite, name = unit['suite'], unit['name']
    seconds = measured_seconds(unit, omp, config)
    if seconds is not None:
        return seconds
    if suite == 'polybench':
        value = PB_EST.get(name, 5)
    elif suite == 'tsvc2':
        value = TSVC_EST.get(config, TSVC_KNC_EST)
    elif suite == 'llvm':
        value = 20
    elif suite == 'embench':
        value = 6
    elif suite == 'bots':
        value = BOTS_EST[name] * (0.6 if omp else 1)
    else:
        value = RODINIA_EST[name] * (0.15 if omp else 1)
    return value


def units(programs):
    seen = {}
    for p in programs:
        seen.setdefault(p['binary_key'], p)
    return list(seen.values())


def place(path, name):
    target = FILES / name
    if target.exists() and not (os.path.samefile(path, target) or filecmp.cmp(path, target, shallow=False)):
        target.unlink()
    if not target.exists():
        try:
            os.link(path, target)
        except OSError:
            shutil.copyfile(path, target)
        binaries = tuple('.' + c['tag'] for c in base.CONFIGS.values()) + ('s15tool', '.sh')
        os.chmod(target, 0o755 if name.endswith(binaries) else 0o644)
    return target


def plan_lines(unit, configs, order, pairs=None):
    lines = []
    key = unit['binary_key']
    for config in order:
        info = unit['builds'][config]
        args = unit['omp_args'] if base.CONFIGS[config]['omp'] else unit['args']
        seconds = estimate(unit, base.CONFIGS[config]['omp'], config)
        # 10x the estimate, at most 1 h, but always 2x plus 5 min (a measured 36 min TSVC run needs more than 1 h);
        # a run whose only estimate is an untrusted guess gets the full hour
        timeout = int(min(max(3600, 2 * seconds + 300), max(300, 10 * seconds)))
        if unit['suite'] in UNTRUSTED_GUESS and measured_seconds(unit, base.CONFIGS[config]['omp'], config) is None:
            timeout = max(timeout, 3600)
        lines.append('|'.join(['run', key, config, base.card_name(unit, config),
                               Path(unit['stdin']).name if unit['stdin'] else '-',
                               ','.join(unit['outputs']) or '-', unit.get('mask') or '-',
                               '1' if unit['show'] else '0', '1' if unit['hash'] else '0', str(timeout)] +
                              [' '.join(args)]))
    reference = base.REFERENCE[base.CONFIGS[configs[0]]['omp']]
    if pairs is None:
        pairs = [(reference, config, unit['tol']) for config in configs if config != reference]
    if unit['outputs']:
        mode = 'bin' if unit['outputs'] == ['arrays.bin'] else 'text'
        for ref, config, tol in pairs:
            sensitive = {}
            if ref == base.FPC_VS_DONOR[0] and config in base.FPC_VS_DONOR[1:]:
                sensitive = base.FPC_SENSITIVE_MODES.get(key, {})
            outputs = ([(name, sensitive.get(name, mode)) for name in unit['outputs']]
                       if sensitive else [(','.join(unit['outputs']), mode)])
            for names, compare_mode in outputs:
                lines.append('|'.join(['cmp', key, ref, config, names, compare_mode,
                                       repr(tol[0]), repr(tol[1])]))
    lines.append('drop|' + key)
    return lines


def card_runs(done_dir):
    """(round, omp, binary_key) already run or running, and measured serial seconds per (key, config), from the
    card outputs in DONE_DIR (a job with an output file counts whole: it may still be running)."""
    from s15_57_collect import parse
    done, times = set(), {}
    outs = sorted(Path(done_dir).glob('*.out'))
    for out in outs:
        stem = out.stem[len(RERUN_PREFIX):] if out.stem.startswith(RERUN_PREFIX) else out.stem
        if stem.startswith('pack-'):
            # card_run --pack: a job is done when card_pack.sh reported it finished with status 0
            for line in out.read_text(errors='replace').splitlines():
                fields = line.split()
                if len(fields) >= 4 and fields[:2] == ['PACK', 'end'] and fields[3] == 'status=0':
                    label, _, key = fields[2].partition('.')
                    done.add((label, False, key))
            continue
        label, omp = stem.split('-')[0], '-omp-' in stem
        plan = CARD / (out.stem + '.plan')
        keys = ([l.split('|')[1].strip() for l in plan.read_text().splitlines() if l.startswith('drop|')]
                if plan.is_file() else [])
        keys += [l.split()[1][4:] for l in out.read_text(errors='replace').splitlines() if l.startswith('S15B key=')]
        done.update((label, omp, k) for k in keys)
    runs, _ = parse(outs)
    gave_up = set()
    for (key, config), have in runs.items():
        ns = [r['ns'] for r in have if r.get('ns') and r.get('exit') == 0 and not r.get('timeout')]
        killed = [r['ns'] for r in have if r.get('timeout')]
        if ns:
            times[(key, config)] = statistics.median(ns) / 1e9
        elif killed:
            times[(key, config)] = 1.5 * max(killed) / 1e9  # only a lower bound: it was killed at its limit
        if sum(1 for n in killed if n >= 0.99 * GIVE_UP * 1e9) >= 2:
            gave_up.add((key, config))
    STATE['gave_up'] = gave_up
    return done, times


def write_jobs(programs, reps, done_dir=None, rerun=()):
    if done_dir:
        # Restage beside the running batch: never delete staged files a queued job may still read, and give
        # every new job a new name (x = exclusive, pack-N = packed) so no earlier output is overwritten.
        STATE.update(zip(('done', 'measured'), card_runs(done_dir)), pack=True, tag='x')
        # pack numbers are never reused: an earlier pack-N.out holds results (and the record of what is done)
        used = [int(f.stem.split('-')[-1]) for f in list(CARD.glob('*pack-*.pack')) + list(Path(done_dir).glob('*pack-*.out'))
                if f.stem.split('-')[-1].isdigit()]
        STATE['first_pack'] = 1 + max(used, default=0)
        if rerun:
            # rerun these programs in every round (key, or 'omp' for every OpenMP program-round); new outputs
            # are named y-* and the collector prefers them over the earlier runs of the same configuration
            STATE['done'] = {d for d in STATE['done'] if d[2] not in rerun and not (d[1] and 'omp' in rerun)}
            STATE['prefix'] = RERUN_PREFIX
        FILES.mkdir(parents=True, exist_ok=True)
    else:
        shutil.rmtree(CARD, ignore_errors=True)
        FILES.mkdir(parents=True)
    tool = CARD / 's15tool'
    subprocess.run([str(base.DONOR_BIN / 'k1om-mpss-linux-gcc'), '-O2', '-s', str(base.HERE / 's15tool.c')] +
                   base.LINK + ['-lm', '-o', str(tool)], check=True)
    os.chmod(tool, 0o755)
    shutil.copyfile(base.HERE / 'driver.sh', CARD / 'driver.sh')
    os.chmod(CARD / 'driver.sh', 0o755)
    jobs, skipped = [], []
    for omp in (False, True):
        configs = base.OMP_CONFIGS if omp else base.SERIAL_CONFIGS
        for suite in base.SUITES:
            chosen = []
            for unit in units(programs):
                if unit['suite'] != suite or configs[0] not in unit['configs']:
                    continue
                built = [c for c in configs if unit['builds'].get(c, {}).get('status') == 'built']
                if built != list(configs) and not reference_only_missing(unit, configs, built):
                    skipped.append((unit['binary_key'], omp, 'not built: %s' % sorted(set(configs) - set(built))))
                    continue
                chosen.append(unit)
            for rep in range(reps):
                order = list(configs) if rep % 2 == 0 else list(reversed(configs))
                if suite in SPLIT_SUITES:
                    for config in order:
                        pack(jobs, chosen, [config], [config], rep, suite, omp)
                else:
                    pack(jobs, chosen, configs, order, rep, suite, omp)
    graphite_jobs(programs, reps, jobs, skipped)
    if 'fpc' in rerun:
        fpc_jobs(programs, reps, jobs)
    manifests = pack_manifests(STATE['packed'])
    readme(jobs, skipped, reps, manifests)
    return jobs


def fpc_jobs(programs, reps, jobs):
    """Contraction-off arms (rounds f1, f2) of base.FPC_PROGRAMS, checked like the arms they repeat."""
    for suite in base.SUITES:
        for unit in units(programs):
            arms = list(base.FPC_PROGRAMS.get(unit['binary_key'], ()))
            if unit['suite'] != suite or not arms:
                continue
            if any(unit['builds'].get(c, {}).get('status') != 'built' for c in arms):
                raise RuntimeError('%s: contraction-off arms not built (tools/s15_57.py build --configs ...)'
                                   % unit['binary_key'])
            pairs = [(ref, c, tol) for ref, c, tol, _ in base.fpc_pairs(unit)]
            for rep in range(reps):
                order = arms if rep % 2 == 0 else list(reversed(arms))
                if suite in SPLIT_SUITES:
                    for config in order:
                        pack(jobs, [unit], [config], [config], rep, suite, False, label='f', pairs=[])
                else:
                    pack(jobs, [unit], arms, order, rep, suite, False, label='f', pairs=pairs)


def graphite_jobs(programs, reps, jobs, skipped):
    """Graphite arm: programs whose code -floop-nest-optimize changed run GCC 5.1.1, -O3 and -O3 graphite;
    -O3 is compared with GCC 5.1.1 at the suite tolerance, graphite with -O3 exactly."""
    configs = list(base.GRAPHITE_RUN)
    o3, graphite = base.GRAPHITE_CONFIGS
    changed = {p['binary_key'] for p in programs if (p.get('graphite') or {}).get('changed')}
    for suite in base.SUITES:
        chosen = []
        for unit in units(programs):
            if unit['suite'] != suite or unit['binary_key'] not in changed:
                continue
            built = [c for c in configs if unit['builds'].get(c, {}).get('status') == 'built']
            if built != configs and not reference_only_missing(unit, configs, built):
                skipped.append((unit['binary_key'], False, 'graphite arm not built: %s' % sorted(set(configs) - set(built))))
                continue
            chosen.append(unit)
        for rep in range(reps):
            order = configs if rep % 2 == 0 else list(reversed(configs))
            if suite in SPLIT_SUITES:
                # GCC 5.1.1 is the same binary the breadth jobs run; the collector pools runs across jobs,
                # so the split graphite jobs run only -O3 and -O3 graphite.
                for config in [c for c in order if c in (o3, graphite)]:
                    pack(jobs, chosen, [config], [config], rep, suite, False, graphite=True)
            else:
                pack(jobs, chosen, configs, order, rep, suite, False, graphite=True)


def unit_files(unit, configs):
    files = [Path(unit['builds'][c]['binary']) for c in configs]
    names = [base.card_name(unit, c) for c in configs]
    inputs = []
    if any(base.CONFIGS[c]['omp'] and base.CONFIGS[c]['compiler'] == 'knc' for c in configs):
        inputs.append((KNC_GOMP.resolve(), 'libgomp.so.1'))  # round 1: every GCC-KNC OpenMP run failed to load it
    for i in unit['inputs']:
        source, _, name = i.partition('::')
        inputs.append((Path(source), name or Path(source).name))
    return list(zip(files, names)) + inputs


def reference_only_missing(unit, configs, built):
    """An llvm program checks against the upstream reference output, so it runs without a GCC 5.1.1 build
    (e.g. partialsums: GCC 5.1.1 ICEs on 16-byte vector arguments; GCC-KNC compiles it since S14-01)."""
    return unit['suite'] == 'llvm' and built == [c for c in configs if c != base.REFERENCE[False]] and bool(built)


def pack(jobs, chosen, all_configs, all_order, rep, suite, omp, graphite=False, label=None, pairs=None):
    current = None
    o3 = base.GRAPHITE_CONFIGS[0]
    fixed_pairs = pairs
    label = '%s%d' % (label or ('g' if graphite else 'r'), rep + 1)
    for unit in chosen:
        if (label, omp, unit['binary_key']) in STATE['done']:
            continue
        configs = [c for c in all_configs if unit['builds'].get(c, {}).get('status') == 'built'
                   and (unit['binary_key'], c) not in STATE['gave_up']]
        if not configs:
            continue
        order = [c for c in all_order if c in configs]
        files = unit_files(unit, configs)
        size = sum(f.stat().st_size for f, _ in files)
        seconds = sum(estimate(unit, omp, c) for c in configs)
        pairs = ([(base.REFERENCE[False], o3, unit['tol']), (o3, base.GRAPHITE_CONFIGS[1], [0.0, 0.0])]
                 if graphite else fixed_pairs)
        if pairs and len(configs) == 1:
            pairs = []  # split job: no partner on the card (TSVC compares on the host anyway)
        cls, reason = card_class(unit, omp)
        if STATE['pack'] and cls == COMPUTE:
            STATE['packed'].append(dict(name='%s.%s' % (label, unit['binary_key']), label=label, graphite=graphite,
                                        unit=unit, reason=reason, lines=plan_lines(unit, list(configs), order, pairs),
                                        files=dict((n, f) for f, n in files), bytes=size, seconds=seconds))
            continue
        if (current is None or unit.get('alone') or current['alone'] or current['bytes'] + size > base.STAGE_LIMIT
                or current['seconds'] + seconds > JOB_SECONDS):
            prefix = (label, suite, omp, graphite)
            current = dict(name='%s%s-%s%s-%s%d' % (STATE['prefix'], label, suite, '-omp' if omp else '', STATE['tag'],
                                                  1 + sum(1 for j in jobs if j['prefix'] == prefix)),
                           prefix=prefix, omp=omp, graphite=graphite, lines=[], files={}, bytes=0, seconds=0.0,
                           alone=bool(unit.get('alone')))
            jobs.append(current)
        for path, name in files:
            if name in current['files'] and current['files'][name] != path:
                raise RuntimeError('two different files named %s in job %s' % (name, current['name']))
            if name not in current['files']:
                current['files'][name] = path
                current['bytes'] += path.stat().st_size
        current['seconds'] += seconds
        current.setdefault('classes', []).append((unit['binary_key'], cls, reason))
        current['lines'] += plan_lines(unit, list(configs), order, pairs)


def job_limit(job):
    """Longest a packed job can take: the sum of its runs' per-run limits (s15tool kills a run at its limit)."""
    return sum(int(l.split('|')[9]) for l in job['lines'] if l.startswith('run|'))


def waves(jobs):
    """tools/card_pack.sh runs job j in wave j // K, in manifest order; a wave lasts as long as its slowest job
    (finished slots run filler until then)."""
    return [jobs[i:i + PACK_K] for i in range(0, len(jobs), PACK_K)]


def pack_wall(jobs):
    """Estimated packed card seconds: per wave the longest estimated job, summed over the waves."""
    return sum(max(j['seconds'] for j in w) for w in waves(jobs))


def pack_deadline(jobs):
    """card_run --timeout for a pack: per wave the largest job limit, summed over the waves, plus 10 min for
    staging and finalization. pack-1 (2026-11-21) ran past a 3x-estimate deadline because one wave's estimate
    was a 4x-low guess; this bound holds whatever the estimates are."""
    return sum(max(job_limit(j) for j in w) for w in waves(jobs)) + 600


def wave_order(job):
    """Jobs with the largest limits (untrusted guesses) share the first waves; then longest estimate first."""
    return (-job_limit(job), -job['seconds'], job['name'])


def pack_manifests(packed):
    """Group packed jobs into manifests within card_run's limits, in wave order (see wave_order)."""
    manifests, current = [], None
    for job in sorted(packed, key=wave_order):
        size = sum(f.stat().st_size for n, f in job['files'].items()
                   if current is None or n not in current['files'])
        if (current is None or len(current['jobs']) >= PACK_JOBS or current['bytes'] + size > base.STAGE_LIMIT
                or pack_wall(current['jobs'] + [job]) > JOB_SECONDS):
            current = dict(name='%spack-%d' % (STATE['prefix'], STATE['first_pack'] + len(manifests)), jobs=[],
                           files={}, bytes=0)
            manifests.append(current)
            size = sum(f.stat().st_size for f in job['files'].values())
        for n, f in job['files'].items():
            if n in current['files'] and current['files'][n] != f:
                raise RuntimeError('two different files named %s in %s' % (n, current['name']))
            current['files'][n] = f
        current['bytes'] += size
        current['jobs'].append(job)
    return manifests


def write_manifest(m, rel):
    """One pack: per job its plan, run in its own directory (/bin/sh driver.sh PLAN here: staged non-ELF files
    are mode 600) with every file it reads linked in; returns the card_run line."""
    lines, names = [], set()
    for job in m['jobs']:
        plan = CARD / (job['name'] + '.plan')
        plan.write_text('\n'.join(job['lines']) + '\n')
        links = (['driver.sh:driver.sh', 's15tool:s15tool', '%s:%s' % (plan.name, plan.name)] +
                 ['%s:%s' % (n, n) for n in sorted(job['files'])])
        lines.append('%s|compute|/bin/sh driver.sh %s here|%s' % (job['name'], plan.name, ' '.join(links)))
        names.add(plan)
    for n, f in m['files'].items():
        names.add(place(f, n))
    manifest = CARD / (m['name'] + '.pack')
    manifest.write_text('\n'.join(lines) + '\n')
    listing = CARD / (m['name'] + '.list')
    listing.write_text('\n'.join(rel(p) for p in [CARD / 's15tool', CARD / 'driver.sh'] + sorted(names)) + '\n')
    wall = pack_wall(m['jobs'])
    timeout = pack_deadline(m['jobs'])
    m['wall'] = wall
    return ('python tools/card_run --benchmark --pack %d --timeout %d --file-list %s --receipt '
            '.work/_state/s15-57-card/%s.json %s > .work/_state/s15-57-card/%s.out   # est %.0f min, %d jobs, %.1f MiB'
            % (PACK_K, timeout, rel(listing), m['name'], rel(manifest), m['name'], wall / 60, len(m['jobs']),
               m['bytes'] / 2 ** 20))


def readme(jobs, skipped, reps, manifests=()):
    rel = lambda p: p.relative_to(base.SHARED.parent.parent).as_posix()  # repo-relative, as card_run wants
    if manifests:
        return readme_packed(jobs, skipped, manifests, rel)
    commands, total = [], 0.0
    for job in jobs:
        plan = CARD / (job['name'] + '.plan')
        plan.write_text('\n'.join(job['lines']) + '\n')
        names = [place(path, name) for name, path in sorted(job['files'].items())]
        listing = CARD / (job['name'] + '.list')
        listing.write_text('\n'.join(rel(p) for p in [CARD / 's15tool', plan] + names) + '\n')
        run_limit = max(int(l.split('|')[9]) for l in job['lines'] if l.startswith('run|'))
        timeout = max(int(3 * job['seconds'] + 600), run_limit + 300)
        total += job['seconds']
        threads = ' --threads 240' if job['omp'] else ''
        commands.append('python tools/card_run --benchmark%s --timeout %d --file-list %s %s %s.plan > '
                        '.work/_state/s15-57-card/%s.out   # est %.0f min, %.1f MiB'
                        % (threads, timeout, rel(listing), rel(CARD / 'driver.sh'), job['name'], job['name'],
                           job['seconds'] / 60, job['bytes'] / 2 ** 20))
    by_round = {}
    for job in jobs:
        label = '%s round %s' % ('graphite' if job['graphite'] else 'breadth', job['prefix'][0][1:])
        by_round[label] = by_round.get(label, 0) + job['seconds']
    text = ['# S15-57 card runs (staged by tools/s15_57.py stage; breadth check only, never tune to these suites)',
            '',
            'Serial jobs use one core (card_run default --threads 1); OpenMP jobs get every hardware thread.',
            'Each job runs its programs one at a time, every configuration back to back per program, then',
            'compares outputs on the card against GCC 5.1.1. Round 1 runs GCC 5.1.1, GCC-KNC -O2, GCC-KNC -mphinix;',
            'round 2 runs them in reverse order. Round 1 alone gives correctness and a first timing.',
            'GCC-KNC arms are built with gcc-knc-16.2.0-5 (current knc). Graphite jobs (g1-*, g2-*) run only the',
            'programs whose code -floop-nest-optimize changed: GCC 5.1.1, GCC-KNC -O3, GCC-KNC -O3 -floop-nest-optimize;',
            '-O3 must agree with GCC 5.1.1 at the suite tolerance and graphite must match -O3 exactly.',
            '',
            'Estimated card time (before any card run of these binaries; expect 0.3x to 3x error): ' +
            ', '.join('%s %.1f h' % (r, s / 3600) for r, s in sorted(by_round.items())) +
            '; total %.1f h. Each job timeout is 3x its estimate plus 10 min, and at least 5 min over its longest' % (total / 3600),
            'per-run limit. TSVC-2 estimates are measured (2026-11-20 card runs); TSVC runs one configuration per job',
            '(GCC 5.1.1 alone took 36 min), and its graphite jobs run only -O3 and -O3 graphite (GCC 5.1.1 comes from',
            'the breadth jobs).',
            '', '```text', 'mkdir -p .work/_state/s15-57-card'] + commands + [
            '```', '',
            'Collect (any subset of outputs; rerun as more arrive):', '', '```text',
            '.work/_shared/toolchain/cygwin/bin/python3.12.exe tools/s15_57.py collect .work/_state/s15-57-card/*.out',
            '```', '']
    if skipped:
        text += ['Not staged (no complete build set):', ''] + ['- %s%s: %s' % (k, ' (OpenMP)' if o else '', r)
                                                            for k, o, r in skipped] + ['']
    (CARD / 'README.md').write_text('\n'.join(text))
    print('%d jobs; estimated %.1f h; README %s' % (len(jobs), total / 3600, CARD / 'README.md'))


def readme_packed(jobs, skipped, manifests, rel):
    """README after a restage with --done: packed lines first, then the exclusive ones, and the class of every
    program with its reason (classes.txt)."""
    pack_lines = [write_manifest(m, rel) for m in manifests]
    commands, exclusive = [], 0.0
    for job in jobs:
        plan = CARD / (job['name'] + '.plan')
        plan.write_text('\n'.join(job['lines']) + '\n')
        names = [place(path, name) for name, path in sorted(job['files'].items())]
        listing = CARD / (job['name'] + '.list')
        listing.write_text('\n'.join(rel(p) for p in [CARD / 's15tool', plan] + names) + '\n')
        run_limit = max(int(l.split('|')[9]) for l in job['lines'] if l.startswith('run|'))
        timeout = max(int(3 * job['seconds'] + 600), run_limit + 300)
        exclusive += job['seconds']
        threads = ' --threads 240' if job['omp'] else ''
        commands.append('python tools/card_run --benchmark%s --timeout %d --file-list %s %s %s.plan > '
                        '.work/_state/s15-57-card/%s.out   # est %.0f min, %.1f MiB'
                        % (threads, timeout, rel(listing), rel(CARD / 'driver.sh'), job['name'], job['name'],
                           job['seconds'] / 60, job['bytes'] / 2 ** 20))
    packed = [j for m in manifests for j in m['jobs']]
    wall = sum(m['wall'] for m in manifests)
    alone = sum(j['seconds'] for j in packed)
    rows = sorted({(j['label'], j['unit']['binary_key'], 'compute', j['reason']) for j in packed} |
                  {(j['name'].split('-')[0], k, c, r) for j in jobs for k, c, r in j.get('classes', [])})
    (CARD / 'classes.txt').write_text('round|program|class|reason\n' + ''.join('|'.join(r) + '\n' for r in rows))
    text = ['# S15-57 card runs, restaged for card_run --pack (S15-81); breadth check only, never tune to these suites',
            '',
            'Only jobs not yet run are listed (outputs already in .work/_state/s15-57-card/ are kept and collected).',
            'Compute-bound serial programs (working set in one core\'s 512 KB L2) run packed, 30 at once, one A/B job',
            'per program and round (every configuration back to back, round 1 GCC 5.1.1 first, round 2 reversed);',
            'memory-heavy and OpenMP jobs stay exclusive. Class and reason per program: '
            '.work/_shared/S15-57/card/classes.txt (%d compute jobs; %d program-rounds in %d exclusive jobs).'
            % (len(packed), sum(len(j.get('classes', [])) for j in jobs), len(jobs)),
            'A packed A/B within 0.5% of 1.00, or a decision hanging on it, is rerun alone (docs/card-run.md).',
            '',
            'Estimated card time (measured single-run times where a card run exists, else the earlier estimates): '
            'packed %.1f h (%.1f h if run alone), exclusive %.1f h; total %.1f h instead of %.1f h unpacked.'
            % (wall / 3600, alone / 3600, exclusive / 3600, (wall + exclusive) / 3600, (alone + exclusive) / 3600),
            'Exclusive job timeout: 3x its estimate plus 10 min, and at least 5 min over its longest per-run limit.',
            'Pack timeout: per wave of 30 the largest job limit (sum of its per-run limits), summed, plus 10 min;',
            'pack-1 (2026-11-21) hit a 3x-estimate deadline because BOTS guesses were 4x low. BOTS runs without a',
            'card measurement get a 1 h per-run limit and share the first wave.',
            '', '```text', 'mkdir -p .work/_state/s15-57-card'] + pack_lines + commands + [
            '```', '',
            'Collect (any subset of outputs; rerun as more arrive):', '', '```text',
            '.work/_shared/toolchain/cygwin/bin/python3.12.exe tools/s15_57.py collect .work/_state/s15-57-card/*.out',
            '```', '']
    if skipped:
        text += ['Not staged (no complete build set):', ''] + ['- %s%s: %s' % (k, ' (OpenMP)' if o else '', r)
                                                            for k, o, r in skipped] + ['']
    (CARD / 'README.md').write_text('\n'.join(text))
    print('%d packed jobs in %d manifests (%.1f h), %d exclusive jobs (%.1f h); unpacked %.1f h; README %s'
          % (len(packed), len(manifests), wall / 3600, len(jobs), exclusive / 3600, (alone + exclusive) / 3600,
             CARD / 'README.md'))
