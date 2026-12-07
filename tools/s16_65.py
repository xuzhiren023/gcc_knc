"""Build A2 from the pinned A1 serial recipes with the S15-90 runtime and exactness helpers."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import math
import os
from pathlib import Path
import shlex
import shutil
import statistics
import subprocess
import sys
import tarfile

import s15_90 as panel
import s15_91 as hand
from s15_83 import a1_build_key as key
from s16_65_phases import PHASES, instrument

W = panel.W
OUT = W.SHARED / 'S16-65'
BUILD, CARD = OUT / 'build', OUT / 'card'
A1 = W.SHARED / 'S16-64'
KNC = W.SHARED / 'gcc-knc-16.2.0-s16base/bin'
DONOR = W.DONOR_BIN
HERE = Path(__file__).resolve().parent
MANUAL = {'NPB-CG', 'NPB-MG', 'NPB-EP', 'NPB-IS', 'HPCG', 'MilkyWay-Nbody', 'STREAM', 'tramp3d-v4'}
UNITS = panel.S.M5 + list(W.PROGRAMS)
SIZES = ('small', 'large')
TEAMS = dict(C=1, A2=1, A3=1, B=1, C2=1, D=60, E15=15, E30=30, E60=60, E120=120,
             E240=240, Eauto=0, H2=60, H3=60, G=60, HG2=60, HG3=60, Ghand=60, HH2=60, HH3=60)


def arms(unit):
    return [a for a in TEAMS if (a not in ('G', 'HG2', 'HG3') or unit in MANUAL)
            and (a not in ('Ghand', 'HH2', 'HH3') or unit in ('NPB-CG', 'spectral-norm'))]


def compiler(arm):
    return DONOR if arm.startswith(('A', 'H')) else KNC


def flags(arm):
    args = ['-O2' if arm in ('A2', 'H2', 'HG2', 'HH2') else '-O3']
    if compiler(arm) == KNC:
        args += ['-march=knc']
    if arm == 'B':
        args += ['-fno-tree-vectorize']
    if arm == 'C2':
        args = list(panel.S.PHINIX)
    if arm.startswith('E') or arm in ('H2', 'H3'):
        args += ['-ftree-parallelize-loops' + ('=' + str(TEAMS[arm]) if TEAMS[arm] else '')]
    manual = arm.startswith(('G', 'HG', 'HH'))
    args += ['-fopenmp' if manual else '-fno-openmp']
    if compiler(arm) == DONOR and (manual or arm.startswith('H')):
        args += ['-B' + str(panel.DONOR_GOMP) + '/', '-L' + str(panel.DONOR_GOMP),
                 '-I' + str(HERE / 's15_57/donor_omp')]
    return args


def commands(original):
    for line in (original / 'build.log').read_text().splitlines():
        if line.startswith('COMMAND '):
            cmd = json.loads(line[8:])
        elif line.startswith('+ '):
            cmd = shlex.split(line[2:])
        else:
            continue
        if Path(cmd[0]).name in ('k1om-mpss-linux-' + s for s in ('gcc', 'g++', 'gfortran')):
            yield cmd


def build(task):
    unit, size, arm = task
    name = key(unit, size)
    original = A1 / 'build/knc-ser' / name / 'obj'
    dest = BUILD / name / arm
    dest.mkdir(parents=True, exist_ok=True)
    binary = dest / ('bin.' + arm)
    if binary.is_file():
        return
    driver = compiler(arm)
    cc = driver / 'k1om-mpss-linux-gcc'
    extra = flags(arm)
    with (dest / 'build.log').open('w') as log:
        def run(command):
            panel.C.execute(command, dest, log)

        run([cc, '-O2', '-std=gnu99', '-c', HERE / 's16_65_clock.c', '-o', 'clock.o'])
        link_objects = [str(dest / 'clock.o')]
        if unit == 'NPB-CG':
            is_hand = arm in ('Ghand', 'HH2', 'HH3')
            hand.cg_sources(dest, is_hand)
            shutil.copyfile(original / 'npbparams.h', dest / 'npbparams.h')
            run([cc, '-O2', '-I' + str(hand.SRC), *(['-DS91_HAND', '-D_GNU_SOURCE'] if is_hand else []),
                 '-c', hand.SRC / 's91_cg.c', '-o', 'dump.o'])
            link_objects.append(str(dest / 'dump.o'))
            if is_hand:
                fc = driver / 'k1om-mpss-linux-gfortran'
                run([fc, *extra, '-fno-openmp', '-I' + str(dest), '-c', hand.NPB / 'CG/cg_data.f90'])
                run([fc, *extra, '-c', hand.SRC / 's91_matvec.f90', '-o', 'matvec.o'])
                link_objects += [str(dest / 'matvec.o'), '-lgomp', '-lpthread', '-ldl']
                extra += ['-fno-openmp']
        if unit.startswith('NPB-') and unit != 'NPB-CG':
            shutil.copyfile(original / 'npbparams.h', dest / 'npbparams.h')
        for cmd in commands(original):
            out = cmd.index('-o')
            local = []
            for word in cmd[1:out]:
                if word in ('-O3', '-march=knc', '-g') or (word == '-fpermissive' and driver == DONOR):
                    continue
                if driver == DONOR and word.startswith('-L' + str(KNC.parent) + '/'):
                    continue  # Q4's recorded Fortran library directory belongs to the frozen GCC-KNC driver.
                if word == '-DHPCG_NO_OPENMP' and arm in ('G', 'HG2', 'HG3'):
                    continue
                path = Path(word)
                if path.is_absolute() and path.suffix.lower() in ('.c', '.cc', '.cpp', '.f90', '.gcc'):
                    if unit == 'NPB-CG' and path.name == 'cg.f90':
                        path = dest / 'cg.f90'
                    if unit == 'STREAM' and path.name == 'stream_capture.c':
                        instrument(unit, panel.T.F.SRC / 'stream.c', dest)
                        # The wrapper searches its own directory, then the include path.
                        local.insert(0, '-I' + str(dest))
                    if unit == 'spectral-norm' and path.name.endswith('.gcc'):
                        if arm in ('Ghand', 'HH2', 'HH3'):
                            path = hand.SRC / 'spectral_hand.c'
                            local += ['-D_GNU_SOURCE']
                        else:
                            code = path.read_text().replace('  printf("%0.9f', '  s91_dump(2,u,(long)N*8,v,(long)N*8);\n  printf("%0.9f')
                            path = dest / path.name
                            path.write_text(code)
                        local += ['-include', str(hand.SRC / 's91_dump.h')]
                    src = instrument(unit, path, dest)
                    if src != path:
                        local += ['-iquote', str(path.parent)]
                    local.append(str(src))
                else:
                    local.append(word.replace(str(original), str(dest)))
            output = dest / Path(cmd[out + 1]).name
            if '-c' not in cmd:
                local += link_objects
                output = dest / 'workload'
            run([driver / Path(cmd[0]).name, *extra, *local, '-o', output])
        run([sys.executable, HERE / 'knc_lint', dest / 'workload'])
        panel.T.S.genset.runtimes(dest / 'workload', 'donor' if driver == DONOR else 'knc', dest, log)
        run([DONOR / 'k1om-mpss-linux-strip', dest / 'workload'])
        (dest / 'workload').replace(binary)
        for obj in dest.glob('*.o'):
            obj.unlink()


def build_all(units):
    hand.NPB = W.SHARED / 'S15-90/src/NPB3.4.2/NPB3.4-OMP'
    panel.C.compiler_prefix = lambda name: (DONOR if name == 'donor' else KNC).parent
    tasks = [(u, s, a) for u in units for s in SIZES if s == 'small' or key(u, s) != key(u, 'small')
             for a in arms(u) if a != 'D']
    def try_build(task):
        try:
            build(task)
        except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as exc:
            message = str(exc).splitlines()[0]
            print(*task, message[:230], flush=True)
            return (*task, message)
    with ThreadPoolExecutor(int(os.environ.get('KNC_BUILD_JOBS', 12))) as pool:
        errors = [e for e in pool.map(try_build, tasks) if e]
    print(f'{len(tasks)} requested binaries, {len(errors)} build failures', flush=True)
    return int(bool(errors))


def source_modes():
    """Exercise both preprocessor guards and Fortran conditional source with each driver mode."""
    CARD.mkdir(parents=True, exist_ok=True)
    with (CARD / 'source-modes.txt').open('w') as log:
        for arm in TEAMS:
            if arm == 'D':
                continue
            manual = arm.startswith(('G', 'HG', 'HH'))
            for name, lang in [('gcc', 'c'), ('g++', 'c++'), ('gfortran', 'f95')]:
                cmd = [compiler(arm) / ('k1om-mpss-linux-' + name), *flags(arm)]
                if lang == 'f95':
                    cmd += ['-x', lang, '-fdump-fortran-original', '-fsyntax-only', '-']
                    source = 'program guard\n!$ call s65sourceomp()\nend program\n'
                else:
                    cmd += ['-x', lang, '-E', '-P', '-']
                    source = '#ifdef _OPENMP\ns65sourceomp\n#endif\n'
                result = subprocess.run(cmd, input=source, capture_output=True, text=True)
                enabled = 's65sourceomp' in result.stdout.lower()
                print(arm, name, 'source_openmp', enabled, 'exit', result.returncode, file=log, flush=True)
                if result.returncode or enabled != manual:
                    raise ValueError(f'{arm}/{name}: unexpected source mode ({result.stderr.strip()})')


def stage(units):
    CARD.mkdir(parents=True, exist_ok=True)
    (CARD / 'out').mkdir(exist_ok=True)
    with (CARD / 'place.log').open('w') as log:
        panel.C.execute([DONOR / 'k1om-mpss-linux-gcc', '-O2', '-std=gnu99', HERE / 's16_65_place.c',
                         *panel.C.link_paths(), '-o', CARD / 'place'], CARD, log)
        panel.C.execute([sys.executable, HERE / 'knc_lint', CARD / 'place'], CARD, log)
        panel.C.execute([DONOR / 'k1om-mpss-linux-gcc', '-O2', '-shared', '-fPIC', HERE / 's16_65_team.c',
                         *panel.C.link_paths(), '-ldl', '-o', CARD / 'team.so'], CARD, log)
        panel.C.execute([sys.executable, HERE / 'knc_lint', CARD / 'team.so'], CARD, log)
    driver = CARD / 'driver.sh'
    W.write_lf(driver, (HERE / 's16_65_card.sh').read_text())
    subprocess.run(['/bin/sh', '-n', driver], check=True)
    minutes = {}
    for r in json.loads((A1 / 'detail-a1.json').read_text())['runs']:
        pair = (r['unit'], r['size'])
        minutes[pair] = minutes.get(pair, 0) + r['times']['one'] / 60
    estimates = {('HPCG', 'small'): 2.22, ('HPCG', 'large'): 716.25,
                 ('MilkyWay-Nbody', 'large'): 153.27, ('clox', 'large'): 171.30}
    for pair, seconds in estimates.items():
        minutes.setdefault(pair, seconds / 60)
    lines, held, runtimes = [], [], {}
    for unit in units:
        for size in SIZES:
            case = unit + '-' + size
            job = CARD / case
            job.mkdir(exist_ok=True)
            old = A1 / 'card' / case
            plan = (old / 'plan').read_text().splitlines()
            commands = [line.replace('workload ', 'workload_run ', 1) for line in plan if line.startswith('workload ')]
            source, mode, pattern, check, outputs = panel.oracle(unit, {})
            if unit == 'HPCG':
                pattern += '|Total number of (reference|optimized) iterations'
            if unit in W.PROGRAMS:
                source, mode, pattern = 'stdout', 'drop', r'^-?[0-9]+\.[0-9]+$' if unit == 'clox' else '^$'
            enabled, files = [], {'launch': panel.CARD / 'launch', 'place': CARD / 'place', 'team.so': CARD / 'team.so'}
            if unit == 'clox':
                files.update(loxtest=W.OUT / 'card/loxtest', **{'lox-tests.bundle': W.OUT / 'lox-tests.bundle'})
            for arm in arms(unit):
                binary_arm = 'E60' if arm == 'D' else arm
                dest = BUILD / key(unit, size) / binary_arm
                binary = dest / ('bin.' + binary_arm)
                if not binary.is_file():
                    continue
                enabled.append(arm)
                files[binary.name] = binary
                family = 'donor' if compiler(arm) == DONOR else 'knc'
                files.update((family + '/' + lib.name, lib) for lib in dest.glob('*.so.*'))
                team = job / ('team.' + arm)
                team.write_text(str(TEAMS[arm]) + '\n')
                files[team.name] = team
            if 'C' not in enabled:
                raise RuntimeError('missing serial reference for ' + case)
            original = json.loads((A1 / 'results' / (key(unit, size) + '@knc-ser.json')).read_text())
            files['bin.original'] = job / 'bin.original'
            subprocess.run([DONOR / 'k1om-mpss-linux-strip', '-o', files['bin.original'],
                            A1 / original['binary']], check=True)
            files['team.original'] = job / 'team.C'
            for library in original['files']:
                files.setdefault('knc/' + Path(library).name, A1 / library)
            for name in [n for n in files if n.startswith(('knc/', 'donor/'))]:
                if name not in runtimes:
                    stripped = CARD / 'runtime' / name
                    stripped.parent.mkdir(parents=True, exist_ok=True)
                    subprocess.run([DONOR / 'k1om-mpss-linux-strip', '--strip-debug', '-o', stripped, files[name]], check=True)
                    runtimes[name] = stripped
                files[name] = runtimes[name]
            limit = int(next(line[6:] for line in plan if line.startswith('limit=')))
            limit = max(limit, math.ceil(3 * minutes[unit, size] * 60))
            fields = dict(source=source, mode=mode, pattern=pattern, check=check, outputs=' '.join(outputs),
                          forward=' '.join(enabled), reverse=' '.join(reversed(enabled)), limit=str(limit),
                          vectors=str(int(unit in ('NPB-CG', 'spectral-norm'))))
            for name, content in dict(settings=[k + '=' + shlex.quote(v) for k, v in fields.items()],
                                      workloads=commands).items():
                files[name] = job / name
                W.write_lf(files[name], '\n'.join(content) + '\n')
            for path in old.iterdir():
                if path.is_file() and path.name not in ('files.txt', 'plan'):
                    files[path.name] = path
            bundle = job / 'ablation.tgz'
            with tarfile.open(bundle, 'w:gz', compresslevel=3) as tar:
                for name, path in files.items():
                    tar.add(path, arcname=name, recursive=False)
            if bundle.stat().st_size > 60 * 2**20:
                raise ValueError(case + ' exceeds staging allowance')
            rel = lambda p: p.relative_to(panel.ROOT).as_posix()
            expected = math.ceil(1 + (1 + 5 * len(enabled)) * minutes[unit, size]
                                 + ((1 + len(enabled)) / 3 if unit == 'clox' else 0))
            launch, timeout, count = rel(driver), 60 * (2 * expected + 5), len(enabled)
            if case == 'NPB-CG-large':
                launch, expected, timeout = f'{launch} cg-retry', 58, 7200
            if case == 'HPCG-large':
                shutil.copyfile(driver, job / 'reduced.sh')
                launch = f'--file {rel(CARD / "out/HPCG-small.txt")} {rel(job / "reduced.sh")} mixed'
                expected, timeout, count = 469, 32400, 9
            queue = held if case == 'HPCG-large' else lines
            queue += [f'# {case}: {expected} estimated exclusive card minutes; {count} arms',
                      f'python tools/card_run --benchmark --threads 240 --timeout {timeout} --file {rel(bundle)} '
                      f'{launch} > {rel(CARD / "out" / (case + ".txt"))} 2>&1']
    lines.extend(held)
    W.write_lf(CARD / 'lead.sh', '\n'.join(lines) + '\n')
    print(f'Staged {len(lines) // 2} exclusive jobs at {CARD}')


def collect(units):
    """One TSV row per expected arm/workload, including failed and unavailable launches."""
    metrics = ['wall', *PHASES, 'compute', 'unassigned']
    print('\t'.join(['unit', 'size', 'workload', 'arm', 'status', 'rounds', 'timed_rounds',
                     *(f'{m}_{s}' for m in metrics for s in ('median', 'min', 'max'))]))
    for unit in units:
        for size in SIZES:
            case = unit + '-' + size
            capture = CARD / 'out' / (case + '.txt')
            data = capture.read_bytes() if capture.exists() else b''
            text = data.decode('utf-16' if data.startswith(b'\xff\xfe') else 'utf-8-sig', errors='replace')
            plan = next((line for line in text.splitlines() if line.startswith('S65_PLAN schedule=mixed ')), '')
            mixed = case == 'HPCG-large' and bool(plan)
            # Lead answer 6 accepts the two timed rounds before this specific owner stop.
            stopped = mixed and any(json.loads(line).get('job_id') == 'claude-09d4796c6ed34ce9a5b7158d4a218a57'
                                    for line in text.splitlines() if line.startswith('{"boot_id_after"'))
            records = {}
            for line in text.splitlines():
                if line.startswith('S65 workload='):
                    r = dict(word.split('=', 1) for word in line.split()[1:] if '=' in word)
                    if {'workload', 'arm', 'output_status'} <= r.keys() and r.get('round') in ('0', '1', '2', '3', '4'):
                        records.setdefault((r['workload'], r['arm']), []).append(r)
            for command in (CARD / case / 'workloads').read_text().splitlines():
                workload = shlex.split(command)[1]
                for arm in [*arms(unit), 'F']:
                    rows = records.get((workload, arm), [])
                    if stopped:
                        rows = [r for r in rows if int(r['round']) <= 2]
                    rounds = [int(r['round']) for r in rows]
                    status = next(('timeout' if r.get('timeout') == '1' else r['output_status']
                                   for r in rows if r['output_status'] != 'exact'), 'exact')
                    values = []
                    expected = [0, 1, 2] if stopped or mixed and arm in ('A2', 'A3', 'C2', 'H2', 'H3') else [0, 1, 2, 3, 4]
                    if status == 'exact' and (rounds != expected or not stopped and 'S65 COMPLETE' not in text.splitlines()):
                        status = 'incomplete' if rows else 'unavailable'
                    if mixed and not rows and arm not in plan.partition(' forward=')[2].split():
                        if arm in ('B', 'D') or arm.startswith('E'):
                            status = 'omitted by budget'
                        elif arm in ('HG2', 'HG3'):
                            status = 'build failed'
                    if status == 'exact':
                        for r in rows[1:]:
                            try:
                                wall = float(r['wall_seconds'])
                                ns = dict(zip(PHASES, map(int, r['ns'].split(',')), strict=True))
                                d = panel.phase_seconds(dict(wall_seconds=wall, phase_totals_ns=ns))
                            except (ValueError, KeyError, OverflowError):
                                status, values = 'invalid timing', []
                                break
                            values.append([wall, *d.values(), d['kernel'] + d['application_init'], wall - sum(d.values())])
                    stats = [f'{f(column):.9g}' for column in zip(*values) for f in (statistics.median, min, max)]
                    print('\t'.join([unit, size, workload, arm, status, ','.join(map(str, rounds)), str(len(values)),
                                     *(stats or [''] * (3 * len(metrics)))]))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('action', choices=['build', 'stage', 'modes', 'collect'])
    parser.add_argument('--units', nargs='+', choices=UNITS, default=UNITS)
    args = parser.parse_args()
    if args.action == 'modes':
        source_modes()
    elif args.action == 'collect':
        collect(args.units)
    else:
        sys.exit(build_all(args.units) if args.action == 'build' else stage(args.units))
