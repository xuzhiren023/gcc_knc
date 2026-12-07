#!/usr/bin/env python3
"""ADR-0017 panel. Stage with Cygwin Python and collect after lead runs card/lead.sh."""
import argparse, json, os, re, shlex, shutil, statistics, subprocess, sys, tarfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import local
import s15_77 as S

W, T = S.W, S.recipes()
C = T.corpus
OUT = W.SHARED / 'S15-90'
CARD, ROOT, HERE = OUT / 'card', T.root(), Path(__file__).with_suffix('')
DONOR_GOMP = W.SHARED / 'donor-libgomp/lib64'
COMPILER = local()
ARMS = dict(one=1, donor=1, one_o3=1, donor_o3=1, choice='auto', phinix_par60=60,
            fixed60=60, fixed120=120, fixed240=240)
PHINIX_ARMS = ('choice', 'phinix_par60')
DONORS = ('donor', 'donor_o3')
ONE_WORKER = ('one', 'one_o3', *DONORS)
Q_INPUTS = {'Q1': ('32', '128'), 'Q2': ('257', '1048576'), 'Q4': ('1', '4'), 'Q6': ('1', '4096')}
SMALL = {
    'bots.alignment': {'prot.100.aa': 'prot.20.aa'},
    'bots.concom': ['-n', '1000', '-c'], 'bots.fft': ['-n', '16384', '-c'],
    'bots.fib': ['-n', '10', '-c'], 'bots.floorplan': {'input.20': 'input.5'}, 'bots.health': {'medium.input': 'small.input'},
    'bots.knapsack': {'knapsack-036.input': 'knapsack-012.input'},
    'bots.nqueens': ['-n', '8', '-c'], 'bots.sort': ['-n', '16384', '-c'],
    'bots.sparselu': ['-n', '8', '-m', '8', '-c'], 'bots.strassen': ['-n', '128', '-c'], 'bots.uts': {'medium.input': 'tiny.input'},
    'rodinia.bfs': {'graph65536.txt': 'graph4096.txt'},
    'rodinia.cfd': {'fvcorr.domn.193K': 'fvcorr.domn.097K'},
    'rodinia.heartwall': ['test.avi', '2', '{team}'],
    'rodinia.hotspot': ['64', '64', '2', '{team}', 'temp_64', 'power_64', 'output.out'],
    'rodinia.hotspot3D': ['512', '8', '2', 'power_512x8', 'temp_512x8', 'output.out'],
    'rodinia.lavaMD': ['-cores', '{team}', '-boxes1d', '2'],
    'rodinia.lud': ['-n', '{team}', '-s', '64', '-v'], 'rodinia.nn': ['filelist_s15', '1', '30', '90'],
    'rodinia.nw': ['128', '10', '{team}'], 'rodinia.pathfinder': ['1000', '20'],
    'rodinia.srad_v1': ['2', '0.5', '502', '458', '{team}'],
    'rodinia.srad_v2': ['128', '128', '0', '31', '0', '31', '{team}', '0.5', '2'],
}

def phase_seconds(run):
    """Durations of explicitly observed, disjoint intervals on one launch clock."""
    totals = dict(run.get('phase_totals_ns', {}))
    last = None
    for phase, begin, end in run.get('phase_intervals_ns', ()):
        if end < begin or (last is not None and begin < last):
            raise ValueError('overlapping or reversed phase intervals')
        totals[phase] = totals.get(phase, 0) + end - begin
        last = end
    if any(ns < 0 for ns in totals.values()) or sum(totals.values()) > round(run['wall_seconds'] * 1e9) + 1:
        raise ValueError('phase durations exceed launch time')
    return {phase: ns / 1e9 for phase, ns in totals.items()}


def evaluate(runs):
    """Summarize each arm; every invocation and both comparison denominators must be verified."""
    base = runs.get('one', [])

    def status(items, expected):
        if any(r['exit'] != 0 or r['timeout'] for r in items):
            return 'failed'
        if items and 'output' in items[0]:
            if not expected or any(not r.get('output') for r in items + expected):
                return 'unverified'
            return 'exact' if all(r['output'] == expected[0]['output'] for r in items) else 'different'
        states = {r.get('output_status') for r in items}
        return 'different' if 'different' in states else 'exact' if states == {'exact'} else 'unverified'

    baseline = status(base, base)
    rows = {}
    for arm, items in runs.items():
        st = status(items, base)
        if baseline != 'exact' and arm != 'one' and st == 'exact':
            st = 'unverified'
        good = [r for r in items if r['exit'] == 0 and not r['timeout']]
        rows[arm] = dict(output_status=st, **{
            k: f([r[k] for r in good]) if good else None for k, f in (
                ('wall_seconds', statistics.median), ('cpu_seconds', statistics.median),
                ('peak_memory_kib', max), ('workers', max))})
        if good and any('phase_intervals_ns' in r or 'phase_totals_ns' in r for r in good):
            durations = [phase_seconds(r) for r in good]
            for phase in set(durations[0]).intersection(*durations[1:]):
                rows[arm][phase + '_seconds'] = statistics.median(d[phase] for d in durations)
        kernel_times = [r['kernel_ms'] for r in good if 'kernel_ms' in r]
        if kernel_times:
            rows[arm]['kernel_ms'] = statistics.median(kernel_times)
    for row in rows.values():
        for name in ('one', 'donor'):
            other = rows.get(name, {})
            row['speedup_vs_' + name] = (other['wall_seconds'] / row['wall_seconds']
                                         if row['output_status'] == other.get('output_status') == 'exact'
                                         and row['wall_seconds'] and other['wall_seconds'] else None)
    return rows

def headline(rows):
    """Use exact measured arms, and require both donor settings for the headline."""
    seconds = {a: r['wall_seconds'] for a, r in rows.items()
               if r['output_status'] == 'exact' and r['wall_seconds'] and r['wall_seconds'] > 0}
    knc = min((a for a in ARMS if a not in DONORS and a in seconds), key=seconds.get, default=None)
    donor = min(DONORS, key=seconds.get) if all(a in seconds for a in DONORS) else None

    def ratio(donor_arm, knc_arm):
        return seconds[donor_arm] / seconds[knc_arm] if donor_arm in seconds and knc_arm in seconds else None

    return dict(knc_arm=knc, knc_wall_seconds=seconds.get(knc),
                donor_arm=donor, donor_wall_seconds=seconds.get(donor), speedup=ratio(donor, knc),
                matched_o2=ratio('donor', 'one'), matched_o3=ratio('donor_o3', 'one_o3'))

def oracle(unit, recipe):
    """S15-83/S15-57 result files and text selectors."""
    if unit.startswith('PB-') or unit == 'STREAM':
        spec = ('stdout', 'keep', 'Solution Validates', 'Solution Validates') if unit == 'STREAM' else ('', '', '', '')
        return (*spec, ['arrays.bin'])
    if unit.startswith('NPB-'):
        # Older binaries can leave either half of a split CORPUS_ENV record.
        env_fragments = (r'^(C|CORPUS_)$|^ENV linked[[:space:]]|'
                         r'(^|[[:space:]])(((/var/volatile)?/tmp/claude/)?(claude-)?'
                         r'-?[[:xdigit:]]*/rt\.[[:alnum:]_]+/|/lib64/|ib64/)'
                         r'lib[[:alnum:]_.-]+\.so(\.[[:digit:]]+)*$')
        return ('stdout', 'drop', '^[[:space:]]*Initialization time[[:space:]]*[:=]|'
                'Time|Mop/s|[Tt]hreads?|FLAGS|Compile date|ORPUS_ENV|/bin\\.|' + env_fragments,
                'Verification[[:space:]]*=[[:space:]]*SUCCESSFUL', [])
    if unit == 'HPCG':
        return 'hpcg', 'keep', 'Scaled residual|iterations per set', 'HPCG result is VALID', []
    if unit in ('zlib', 'SQLite'):
        files = ['packed.bin', 'restored.bin'] if unit == 'zlib' else []
        return 'stdout', 'keep', '^CORPUS_CHECK pass$', 'CORPUS_CHECK pass', files
    if unit == 'MilkyWay-Nbody':
        return 'stderr', 'keep', '<search_likelihood>[-+.0-9eE]+</search_likelihood>', '', []
    if unit.startswith('bots.'):
        return 'stdout', 'keep', '^Verification|^Graph |^Component ', '^Verification[[:space:]]*=[[:space:]]*successful$', []
    outputs = recipe.get('outputs', [])
    files = [f for f in outputs if f not in ('stderr', 'stdout')]
    pattern = '^[[:space:]]*([Tt]otal time|Time consumed|timer:|GENSET_KERNEL)|^$'
    check = '^>>>Verify<<<<' if unit == 'rodinia.lud' else ''
    if check:
        pattern += '|' + check
    return ('' if files else 'stderr' if 'stderr' in outputs else 'stdout',
            'drop', pattern, check, files)

def recipe_inputs(unit, recipe, small, job):
    if not recipe:
        if unit in Q_INPUTS:
            return [Q_INPUTS[unit][0 if small else 1]]
        if unit == 'MilkyWay-Nbody':
            T.S.corpus_milkyway.inputs(job)
            T.S.MW_BODIES = (40, 4) if small else (400, 36)
        T.S.inputs(unit, job)
        if unit == 'zlib' and small:
            f = job / 'input.bin'
            f.write_bytes(f.read_bytes()[:65536])
        if unit == 'SQLite' and not small:
            f = job / 'input.sql'
            f.write_bytes(b'CREATE TEMP TABLE work AS WITH RECURSIVE seq(i) AS (VALUES(1) UNION ALL '
                          b'SELECT i+1 FROM seq WHERE i<400000) SELECT i FROM seq; DROP TABLE work;\n' + f.read_bytes())
        if unit == 'HPCG' and small:
            W.write_lf(job / 'hpcg.dat', 'HPCG fixed work\nOne CG set\n16 16 16\n0\n')
        return T.S.corpus_milkyway.ARGS if unit == 'MilkyWay-Nbody' else []
    args = ['{team}' if a == '240' and b == '1' else a.removeprefix('../')
            for a, b in zip(recipe['omp_args'], recipe['args'], strict=True)]
    changes = SMALL.get(unit) if small else None
    paths = changes if isinstance(changes, dict) else {'1024': '64'} if small and unit == 'rodinia.hotspot' else {}
    def rename(name):
        return next((name.replace(k, v) for k, v in paths.items() if k in name), name)
    for entry in recipe['inputs']:
        source, _, alias = entry.partition('::')
        p = Path(source)
        shutil.copyfile(p.with_name(rename(p.name)), job / rename(alias or p.name))
    if unit == 'rodinia.nn':
        W.write_lf(job / 'filelist_s15', ''.join(f'cane4_{i}.db\n' for i in range(4)))
    if unit == 'rodinia.b+tree' and small:
        W.write_lf(job / 'command.txt', 'j 60 30 \nk 100 \n\n')
    return changes if isinstance(changes, list) else list(map(rename, args))

def build(unit, recipe, small, arm, prefix, flags, out, log):
    COMPILER.prefix = prefix
    donor = arm in DONORS
    team = ARMS[arm]
    omp = bool(recipe) or (unit in C.OPENMP and arm not in ONE_WORKER)
    if arm not in PHINIX_ARMS and omp:
        flags += ['-fopenmp']
    elif arm not in PHINIX_ARMS and not omp and team != 1:
        flags += [f'-ftree-parallelize-loops={team}']
    if donor and omp:
        h = 'tools/s15_57/donor_omp'
        header = W.ROOT / h if (W.ROOT / h).is_dir() else W.SHARED.parent / 'S15-57' / h
        flags += ['-B' + str(DONOR_GOMP) + '/', '-L' + str(DONOR_GOMP), '-I' + str(header)]
    cc, cxx, fc = (C.compiler_path('', lang) for lang in ('gcc', 'g++', 'gfortran'))
    stage_rt = lambda b, c, d, l: T.S.genset.runtimes(b, c, d, l)[1:]
    if recipe:
        driver = cxx if recipe['lang'] == 'c++' else cc
        flags += ['-std=gnu++14'] if driver == cxx else ['-std=gnu11'] if donor else ['-std=gnu11', '-fpermissive']
        if arm in PHINIX_ARMS and unit.startswith('bots.'):
            flags += ['-include', 'omp.h']  # Include before BOTS' serial API macros.
        C.execute([driver, *flags, *recipe['cflags'], *('-I' + i for i in recipe['includes']),
                   *('-D' + d for d in recipe['defines']), *recipe['sources'],
                   *C.link_paths(), *recipe['libs'], '-lgomp', '-lpthread', '-o', out / 'workload'], out, log)
    elif unit in Q_INPUTS:
        T.S.genset.build(unit, out, cc, cxx, fc, flags, log)
    elif unit == 'MilkyWay-Nbody':
        T.S.corpus_milkyway.build(out, cc, cxx, flags, log)
    else:
        sizes = dict(stream_size=65536, npb_class='S') if small else {}
        if small and unit.startswith('PB-'):
            sizes['pb_dims'] = {k: 10 if k == 'TSTEPS' else min(v, 64) for k, v in C.PB[unit[3:]].items()}
        if small and unit == 'zlib':
            flags += ['-DCORPUS_INPUT_SIZE=65536']
        src = OUT / 'src' if unit.startswith('NPB-') else T.F.SRC
        variant = 'serial'
        if unit == 'HPCG':
            variant = 'openmp' if omp and arm not in PHINIX_ARMS else 'serial'
            if arm in PHINIX_ARMS and b'#define _OPENMP ' in subprocess.check_output(
                    [str(cc), *flags, '-dM', '-E', '-x', 'c', '-'], input=b''):
                variant = 'implicit-openmp'
        return C.build_program(unit, C.KNC, flags, src, out, log, T.F.SRC / 'setparams.exe',
                               variant=variant, runtime_stager=stage_rt, **sizes)
    binary = out / 'workload'
    C.execute([sys.executable, W.ROOT / 'tools/knc_lint', binary], out, log)
    return [binary, *stage_rt(binary, C.KNC, out, log)]

def stage_unit(task, capture_tag=''):
    unit, recipe, config = task
    rel = lambda f: f.relative_to(ROOT).as_posix()
    index, commands, builds = [], [], {}
    for size in ('small', 'large'):
        name = S.W_slug(unit) + '-' + size
        capture = name + capture_tag + '.txt'
        (CARD / 'out' / capture).unlink(missing_ok=True)
        info = dict(unit=unit, size=size, name=name, capture=capture, arms={}, omp=bool(recipe) or unit in C.OPENMP)
        index.append(info)
        job = CARD / name
        job.mkdir(exist_ok=True)
        words = recipe_inputs(unit, recipe, size == 'small', job)
        stream, mode, pattern, check, outputs = oracle(unit, recipe)
        plan = [k + '=' + shlex.quote(v) for k, v in dict(
            source=stream, mode=mode, pattern=pattern, check=check,
            outputs=' '.join(outputs), retain='1' if unit.startswith('NPB-') else '0',
            lud_timer='1' if unit == 'rodinia.lud' else '0').items()]
        staged = [f for f in job.iterdir() if f.name not in ('plan', 'files.txt', 'plan.matched', 'files.matched.txt')
                  and not f.name.startswith('bin.') and '@' not in f.name]
        budget = 0
        for arm in config:
            team = ARMS[arm]
            if team == 'auto' and '{team}' in words:
                info['arms'][arm] = 'program requires a thread count argument'
                continue
            prefix, flags = config[arm]
            runtime = next(a for a, (p, _) in config.items() if p == prefix)
            out = OUT / 'build' / name / arm
            out.mkdir(parents=True, exist_ok=True)
            try:
                size_key = size if unit.startswith(('NPB-', 'PB-')) or unit in ('zlib', 'STREAM') else None
                team_key = None if info['omp'] and team != 1 else team
                key = (prefix, tuple(flags), arm in PHINIX_ARMS, arm in DONORS, team_key, size_key)
                if key not in builds:
                    with (out / 'build.log').open('w') as log:
                        builds[key] = build(unit, recipe, size == 'small', arm, prefix, list(flags), out, log)
                binary, *libs = builds[key]
                for f, tag in [(binary, 'bin.' + arm), *((f, runtime + '@' + f.name) for f in libs)]:
                    target = job / tag
                    if target in staged: continue
                    shutil.copyfile(f, target)
                    subprocess.run([str(W.DONOR_BIN / 'k1om-mpss-linux-strip'), str(target)], check=True)
                    staged.append(target)
            except (OSError, RuntimeError, subprocess.SubprocessError) as error:
                info['arms'][arm] = str(error)
                continue
            info['arms'][arm] = None
            limit = recipe.get('timeout', max(30, 3 * S.SECONDS.get(unit, 0)))
            if unit == 'rodinia.lud' and size == 'large': limit = 3600
            budget += limit
            plan.append(shlex.join(['run', arm, str(team), str(limit), runtime,
                                    *(w.replace('{team}', str(team)) for w in words)]))
        if not budget or sum(f.stat().st_size for f in set(staged)) >= 60 * 2**20:
            info['reason'] = 'staging exceeds 60 MiB allowance' if budget else 'no arm built'
            continue
        W.write_lf(job / 'plan', '\n'.join(plan) + '\n')
        W.write_lf(job / 'files.txt', '\n'.join(map(rel, [CARD / 'launch', job / 'plan', *sorted(set(staged))])) + '\n')
        commands.append(f'python tools/card_run --benchmark --threads 240 --timeout {budget + 180} '
                        f'--file-list {rel(job / "files.txt")} {rel(CARD / "driver.sh")} plan > {rel(CARD / "out" / capture)} 2>&1')
    return index, commands

def stage(args):
    data = json.loads((W.SHARED / 'S15-57/manifest.json').read_text())
    units = {**dict.fromkeys(S.M5, {}), **{p['suite'] + '.' + p['name']: p for p in data['programs']
                                         if 'gcc-knc-O2-omp' in p['configs']}}
    selected = args.units.split(',') if args.units else units
    if set(selected) - units.keys() or set(selected) & C.HELD_OUT:
        raise ValueError('stage accepts development units only')
    if any(u.startswith('NPB-') for u in selected):
        with tarfile.open(W.SHARED / 'corpus/NPB3.4.2.tar.gz') as archive:
            archive.extractall(OUT / 'src', (m for m in archive if re.search(
                r'NPB3\.4-OMP/(CG|EP|MG|IS|common)/', m.name)), filter='data')
    CARD.mkdir(parents=True, exist_ok=True)
    with (OUT / 'launch.log').open('w') as log:
        launch = CARD / 'launch'
        C.execute([W.DONOR_BIN / 'k1om-mpss-linux-gcc', '-O2', '-std=gnu99', W.HERE / 's15tool.c',
                   *C.link_paths(), '-lm', '-o', launch], CARD, log)
        C.execute([sys.executable, W.ROOT / 'tools/knc_lint', launch], CARD, log)
    W.write_lf(CARD / 'driver.sh', (HERE / 'driver.sh').read_text())
    commands, index = ['#!/bin/sh', 'mkdir -p ' + (CARD / 'out').relative_to(ROOT).as_posix()], []
    C.compiler_prefix = lambda _: COMPILER.prefix
    with ThreadPoolExecutor(4) as pool:
        for rows, lines in pool.map(stage_unit, [(u, units[u], args.arm_config) for u in selected]):
            index.extend(rows)
            commands.extend(lines)
    W.write_lf(CARD / 'lead.sh', '\n'.join(commands) + '\n')
    (CARD / 'panel.json').write_text(json.dumps(index, indent=2))

METRICS = 'wall_seconds cpu_seconds workers peak_memory_kib'.split()

def compared_payloads(text):
    """Decode the card's octal bytes, skipping od's offsets."""
    pattern = (r'^S90_BYTES_BEGIN arm=(\w+) file=([\w-][\w.-]*)\n'
               r'([0-7 \t\n]+)^S90_BYTES_END$')
    for arm, name, dump in re.findall(pattern, text, re.M):
        data = bytes(int(byte, 8) for line in dump.splitlines() for byte in line.split()[1:])
        yield arm, name, data

def captured(job, compared_dir=None):
    capture = CARD / 'out' / job.get('capture', job['name'] + '.txt')
    runs = {arm: [] for arm in ARMS if arm in job['arms']}
    text = capture.read_text(errors='replace') if capture.exists() else ''
    if compared_dir is not None:
        for arm, name, data in compared_payloads(text):
            if arm in runs:
                folder = compared_dir / job['name'] / arm
                folder.mkdir(parents=True, exist_ok=True)
                (folder / name).write_bytes(data)
    for line in re.findall(r'^S90 (.*)$', text, re.M):
        fields = dict(item.split('=', 1) for item in line.split() if '=' in item)
        arm = fields.pop('arm', None)
        numeric = METRICS + ['exit', 'timeout']
        if 'kernel_ms' in fields:
            numeric.append('kernel_ms')
        if arm in runs and set(numeric + ['output_status']) <= fields.keys():
            runs[arm].append(dict(output_status=fields['output_status'], **{k: float(fields[k]) for k in numeric}))
    return evaluate(runs)

def table(header):
    print('| ' + ' | '.join(header) + ' |')
    print('|---' * len(header) + '|')

def fmt(value):
    return ('%.6g' % value) if isinstance(value, (int, float)) else (value or '-')

def cells(job, *values):
    source_openmp = job['omp'] or job['unit'] == 'MilkyWay-Nbody'
    units = ['', job['unit']] if source_openmp else [job['unit'], '']
    print('| ' + ' | '.join(str(fmt(v)).replace('|', '\\|') for v in [*units, job['size'], *values]) + ' |')

def collect(compared_dir=None):
    jobs = json.loads((CARD / 'panel.json').read_text())
    results = [(job, captured(job, compared_dir)) for job in jobs]
    summaries = [(job, headline(rows)) for job, rows in results]
    print('## Best exact whole-card GCC-KNC mode vs one-worker GCC 5.1.1\n')
    for size in ('small', 'large'):
        pool = [row['speedup'] for job, row in summaries if job['size'] == size]
        exact = [ratio for ratio in pool if ratio is not None]
        stats = f', median {statistics.median(exact):.3f}x, geomean {statistics.geometric_mean(exact):.3f}x' if exact else ''
        print(f'{size}: {len(exact)}/{len(pool)} verified headlines{stats}.')
    print()
    table(('Pragma-free', 'Source OpenMP', 'Input', 'Best KNC arm', 'KNC wall s', 'Donor arm', 'Donor wall s',
           'Headline (x)', 'Matched -O2 (x)', 'Matched -O3 (x)'))
    for job, row in summaries:
        cells(job, *row.values())
    print('\n## All arms\n')
    table(('Pragma-free', 'Source OpenMP', 'Input', 'Arm', 'Wall s', 'CPU s', 'Workers observed', 'Peak RSS KiB',
           'vs one (x)', 'vs donor -O2 (x)', 'Output'))
    for job, rows in results:
        for arm, row in rows.items():
            s = row['speedup_vs_one']
            notes = job.get('reason') or job['arms'].get(arm) or row['output_status']
            if arm not in ONE_WORKER and row['workers'] == 1:
                notes += '; one worker observed'
            if s and s < 1 and arm not in DONORS:
                notes += '; >5% small-input loss' if arm == 'choice' and job['size'] == 'small' and s < 1 / 1.05 else '; regression'
            cells(job, arm, *(row[k] for k in METRICS), s, row['speedup_vs_donor'], notes)

    lud = [(job['size'], arm, row) for job, rows in results if job['unit'] == 'rodinia.lud'
           for arm, row in rows.items() if 'kernel_ms' in row]
    if lud:
        print('\n## LUD kernel time\n')
        table(('Input', 'Arm', 'Kernel ms', 'Wall s', 'Output'))
        for size, arm, row in lud:
            print('| ' + ' | '.join(map(fmt, (size, arm, row['kernel_ms'], row['wall_seconds'],
                                             row['output_status']))) + ' |')

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('command', choices=('stage', 'collect'))
    p.add_argument('--units', help='comma-separated development unit names')
    p.add_argument('--prefix', type=Path, default=W.KNC_BIN.parent)
    p.add_argument('--arm-prefix', action='append', default=[], metavar='ARM=DIR')
    p.add_argument('--flag', action='append', default=[], metavar='ARM=FLAG')
    p.add_argument('--autopar60', action='store_true', help='add the -mphinix arm with automatic loop parallelization at 60')
    p.add_argument('--compared-dir', type=Path, help='collect: extract retained bytes here by job and arm')
    args = p.parse_args()
    if args.command == 'collect': return collect(args.compared_dir)
    os.environ.update(PATH=T.F.env()['PATH'], KNC_TOOLCHAIN=str(W.SHARED / 'toolchain'))
    prefixes = dict(a.split('=', 1) for a in args.arm_prefix)
    args.arm_config = {a: (Path(prefixes.get(a, W.DONOR_BIN.parent if a in DONORS else args.prefix)).resolve(),
                           list(S.PHINIX) if a in PHINIX_ARMS else
                           ['-O3' if a.endswith('_o3') else '-O2'] + ([] if a in DONORS else ['-march=knc']))
                       for a in ARMS if a != 'phinix_par60' or args.autopar60}
    if args.autopar60:
        args.arm_config['phinix_par60'][1].append('-ftree-parallelize-loops=60')
    for extra in args.flag:
        arm, flag = extra.split('=', 1)
        if arm in ONE_WORKER and re.fullmatch(r'-O(?:[0-9gsz]|fast)?', flag):
            p.error(f'{arm} has a fixed optimization level for the matched columns')
        args.arm_config[arm][1].append(flag)
    stage(args)

if __name__ == '__main__': main()
