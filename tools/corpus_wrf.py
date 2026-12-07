#!/usr/bin/env python3
"""Prepare the frozen M5 WRF case on the host; never launch card jobs."""
import argparse
import json
import math
import re
import shutil
import struct
import subprocess
import sys
from pathlib import Path

import corpus


def local_path(value):
    """Resolve manifest paths under Windows or the project Cygwin."""
    if value.startswith(('.work/_shared/', '../', 'tools/')):
        return corpus.resolve_manifest_path(value)
    if sys.platform == 'cygwin' and re.match(r'^[A-Za-z]:[/\\]', value):
        return Path('/cygdrive/' + value[0].lower() + '/' + value[3:].replace('\\', '/'))
    return Path(value)


def wrf_dependencies(compiler=corpus.DONOR):
    """Return {name: path} of the host dependencies the WRF dm+sm build needs.

    Each compiler builds its own netCDF and MPICH (Fortran .mod files differ).
    """
    trial = corpus.SHARED / 'wrf-trial'
    install = trial / ('install-donor' if compiler == corpus.DONOR else 'install-knc')
    return {'WRF 4.8.0 source tree (configure)': trial / 'WRF/configure',
            'netCDF classic install (libnetcdff.a) for ' + compiler: install / 'lib/libnetcdff.a',
            'MPICH install (libmpi.a) for ' + compiler: install / 'lib/libmpi.a',
            'MPI use-module (mpi.mod) for ' + compiler: install / 'include/mpi.mod'}


def cygwin_path(path):
    path = Path(path).resolve().as_posix()
    return '/cygdrive/' + path[0].lower() + path[2:]


def build_wrf(compiler, flags, out, log, runtime_stager=None, jobs=6):
    """Build WRF 4.8.0 em_real dm+sm from the host WRF source, or name what is missing.

    The recipe is tools/corpus/wrf-build.sh (Cygwin; see wrf-recipe.md): one pristine tree copy per
    compiler under wrf-trial/build-donor|knc, identical configure options. `flags` do not apply:
    WRF's own optimisation rules and the arch entry set them. An already linked tree is not rebuilt.
    No downloads.
    """
    missing = ['%s: %s' % (name, path) for name, path in wrf_dependencies(compiler).items()
               if not path.is_file()]
    if missing:
        raise RuntimeError('missing dependency for WRF build: ' + '; '.join(missing))
    arm = 'donor' if compiler == corpus.DONOR else 'knc'
    tree = corpus.SHARED / 'wrf-trial' / ('build-' + arm)
    files = [tree / 'main/wrf.exe', tree / 'main/real.exe']
    if not all(f.is_file() for f in files):  # the MPICH launcher is staged with them below
        shell = corpus.SHARED / 'toolchain/cygwin/bin/bash.exe'
        log.write('WRF build %s: %s' % (arm, tree) + chr(10))
        log.flush()
        corpus.execute([shell, cygwin_path(corpus.SUPPORT / 'wrf-build.sh'), arm,
                        cygwin_path(corpus.SHARED), str(jobs)], out, log,
                       env=dict(MSYS_NO_PATHCONV='1'))
    files.append(corpus.SHARED / 'wrf-trial' / ('install-' + arm) / 'bin/mpiexec')
    for binary in list(files):
        corpus.execute([sys.executable, corpus.ROOT / 'tools/knc_lint', binary], out, log)
        files.extend((runtime_stager or corpus.stage_runtimes)(binary, compiler, out, log))
    return list(dict.fromkeys(files))


def read_classic_header(stream):
    """Parse a classic netCDF (CDF-1/2) header: return (version, numrecs, dims, {var: (dimids, type, vsize, begin)})."""
    def take(fmt):
        data = stream.read(struct.calcsize(fmt))
        return struct.unpack('>' + fmt, data)

    def name():
        (length,) = take('i')
        text = stream.read((length + 3) // 4 * 4)[:length].decode()
        return text

    def attributes():
        tag, count = take('ii')
        sizes = {1: 1, 2: 1, 3: 2, 4: 4, 5: 4, 6: 8}
        for _ in range(count):
            name()
            kind, n = take('ii')
            stream.read((sizes[kind] * n + 3) // 4 * 4)
        if tag not in (0, 12) or (tag == 0 and count):
            raise ValueError('bad attribute list')
    magic = stream.read(4)
    if magic not in (b'CDF', b'CDF'):
        raise ValueError('not a classic netCDF file')
    version = magic[3]
    (numrecs,) = take('i')
    tag, count = take('ii')
    dims = []
    for _ in range(count):
        label = name()
        (size,) = take('i')
        dims.append((label, size))
    attributes()
    tag, count = take('ii')
    variables = {}
    for _ in range(count):
        label = name()
        (rank,) = take('i')
        ids = take('%di' % rank) if rank else ()
        attributes()
        kind, vsize = take('ii')
        (begin,) = take('q' if version == 2 else 'i')
        variables[label] = (ids, kind, vsize, begin)
    return version, numrecs, dims, variables


def perturb_theta(source, destination, base=300.0):
    """Copy a wrfinput file with the dry potential temperature T raised by one float32 ULP of THM = T + 300.

    T is stored as theta - 300; the perturbed value is nextafter(float32(T + 300), +inf) - 300, which is
    exact in float32, so the model's THM = T + t0 is exactly one ULP above the original at every point.
    Returns the number of values changed.
    """
    shutil.copyfile(source, destination)
    f32 = struct.Struct('>f')
    base32 = f32.unpack(f32.pack(base))[0]
    changed = 0
    with open(destination, 'r+b') as stream:
        version, numrecs, dims, variables = read_classic_header(stream)
        ids, kind, vsize, begin = variables['T']
        if kind != 5 or dims[ids[0]][1] != 0:
            raise ValueError('T is not a float record variable')
        counts = [dims[i][1] for i in ids[1:]]
        n = 1
        for c in counts:
            n *= c
        stride = sum(v[2] for v in variables.values() if v[0] and dims[v[0][0]][1] == 0)
        for record in range(numrecs):
            offset = begin + record * stride
            stream.seek(offset)
            values = struct.unpack('>%df' % n, stream.read(4 * n))
            out = []
            for value in values:
                theta = struct.unpack('>f', struct.pack('>f', value + base32))[0]
                bits = struct.unpack('>I', struct.pack('>f', theta))[0]
                bits += 1 if theta >= 0 else -1  # next float32 toward +infinity for positive theta
                raised = struct.unpack('>f', struct.pack('>I', bits))[0]
                out.append(struct.unpack('>f', struct.pack('>f', raised - base32))[0])
                changed += 1
            stream.seek(offset)
            stream.write(struct.pack('>%df' % n, *out))
    return changed


def read_record(path, name, record):
    """Return the float values of one record of a float variable in a classic netCDF file."""
    with open(path, 'rb') as stream:
        version, numrecs, dims, variables = read_classic_header(stream)
        ids, kind, vsize, begin = variables[name]
        if kind != 5:
            raise ValueError('not a float variable: ' + name)
        record_vars = [v for v in variables.values() if v[0] and dims[v[0][0]][1] == 0]
        stride = sum(v[2] for v in record_vars)
        n = 1
        for i in ids[1:]:
            n *= dims[i][1]
        if not 0 <= record < numrecs:
            raise ValueError('no such record')
        stream.seek(begin + record * stride)
        return list(struct.unpack('>%df' % n, stream.read(4 * n)))


def read_times(path):
    """Return the Times strings of a wrfout file."""
    with open(path, 'rb') as stream:
        version, numrecs, dims, variables = read_classic_header(stream)
        ids, kind, vsize, begin = variables['Times']
        width = dims[ids[1]][1]
        stride = sum(v[2] for v in variables.values() if v[0] and dims[v[0][0]][1] == 0)
        times = []
        for record in range(numrecs):
            stream.seek(begin + record * stride)
            times.append(stream.read(width).decode())
        return times


def normalize_run(directory, when='2024-01-06_13:00:00'):
    """Collect the checker's complete payload from one finished run directory.

    completion comes from the rank-0 log; every field is read from the history frame at `when`.
    """
    directory = Path(directory)
    logs = [directory / name for name in ('rsl.out.0000', 'rsl.error.0000') if (directory / name).is_file()]
    if not any('SUCCESS COMPLETE WRF' in log.read_text(errors='replace') for log in logs):
        raise ValueError('run did not complete: no SUCCESS COMPLETE WRF in rank 0 log')
    fields = {}
    for domain in ('d01', 'd02'):
        path = directory / ('wrfout_%s_%s' % (domain, when))
        times = read_times(path)
        if when not in times:
            raise ValueError('%s has no frame at %s' % (path.name, when))
        for field in corpus.WRF_FIELDS:
            fields[domain + '/' + field] = dict(values=read_record(path, field, times.index(when)))
    return dict(completion='SUCCESS COMPLETE WRF', fields=fields)


def make_reference(plain, perturbed):
    """Frozen reference from two GCC 5.1.1 card runs: the plain run's fields, rms_bound = RMS(plain - THM+1ULP)."""
    base, other = normalize_run(plain), normalize_run(perturbed)
    for name, field in base['fields'].items():
        deltas = [a - b for a, b in zip(field['values'], other['fields'][name]['values'])]
        field['rms_bound'] = math.sqrt(math.fsum(d * d for d in deltas) / len(deltas))
    return base


def prepare_case(stage):
    """Copy static inputs once per case, retaining the shared classic files.

    The supplied plan also names old binaries and deleted classic inputs.
    Only its static files are copied; the three netCDF paths come from the
    corrected ticket pin. The result is a case file list, not a runnable job.
    """
    pin = corpus.M5_SOURCES['WRF']
    case = stage / 'wrf-case'
    case.mkdir(parents=True, exist_ok=True)
    files = {}
    for name in ('wrfinput_d01', 'wrfinput_d02', 'wrfbdy_d01'):
        record = pin['inputs'][name]
        source = local_path(record['source'])
        with source.open('rb') as stream:
            if stream.read(4) != b'CDF\x02':
                raise ValueError('expected NETCDF3_64BIT_OFFSET: ' + str(source))
        for key in ('script', 'note'):
            if not local_path(record['conversion'][key]).is_file():
                raise FileNotFoundError(record['conversion'][key])
        files[name] = corpus.windows_path(source)

    source = local_path(pin['inputs']['namelist.input']['source'])
    namelist = source.read_text()
    expected = dict(run_hours='25', end_day='7,7', end_hour='13,13',
                    run_days='0', run_minutes='0', run_seconds='0',
                    start_day='6,6', start_hour='12,12', time_step='60',
                    parent_time_step_ratio='1,3', nproc_x='2', nproc_y='4',
                    numtiles_x='5', numtiles_y='3')
    for key, value in expected.items():
        matches = re.findall(r'^\s*' + key + r'\s*=\s*([^!\n]+)', namelist, re.M)
        if len(matches) != 1 or re.sub(r'\s+', '', matches[0]).rstrip(',') != value:
            raise ValueError('frozen WRF namelist changed: ' + key)
    for key, value in pin['inputs']['namelist.input']['edits'].items():
        namelist, count = re.subn(r'(^\s*' + key + r'\s*=)[^\n]*',
                                  lambda m: m[1] + ' ' + value, namelist, flags=re.M)
        if count != 1:
            raise ValueError('ambiguous namelist edit: ' + key)
    destination = case / 'namelist.input'
    destination.write_text(namelist)
    # One-off table-writing run (GCC 5.1.1 control, card): timed arms then read these files.
    tables = re.sub(r'(force_read_thompson\s*=)[^\n]*', r'\1 .false.', namelist)
    tables = re.sub(r'(write_thompson_tables\s*=)[^\n]*', r'\1 .true.', tables)
    if tables == namelist:
        raise ValueError('namelist lacks the Thompson table switches')
    (case / 'namelist.thompson-tables').write_text(tables)
    files['namelist.thompson-tables'] = corpus.windows_path(case / 'namelist.thompson-tables')
    files[destination.name] = corpus.windows_path(destination)

    run = local_path(pin['static_tables'])
    if not run.is_dir():
        raise FileNotFoundError('missing dependency: WRF run/ static tables ' + str(run))
    for source in sorted(run.iterdir()):
        name = source.name
        if (not source.is_file() or source.stat().st_size < 64 or name.startswith(('README', 'create_'))
                or name.endswith(('.exe', '.f90-v5.4')) or name in files):
            continue  # symlink stubs from a Windows checkout are a few bytes
        destination = case / name
        shutil.copyfile(source, destination)
        files[name] = corpus.windows_path(destination)
    if 'RRTMG_LW_DATA' not in files or 'LANDUSE.TBL' not in files:
        raise ValueError('WRF run/ static tables incomplete')
    result = dict(program='WRF', input=corpus.INPUTS['WRF'], source=pin,
                  files=files, check='pending-build', layout=pin['layout'],
                  steps=pin['steps'], output_time='2024-01-06_13:00:00',
                  fields=list(corpus.WRF_FIELDS),
                  reference='GCC 5.1.1 unperturbed and THM-1-ULP card runs required')
    corpus.write_json(stage / 'wrf-case.json', result)
    print('WRF fixed-step case prepared: %d files; builds and card checks pending' % len(files))
    return result


TABLES = ('qr_acr_qg_V4.dat', 'qr_acr_qsV2.dat', 'freezeH2O.dat')


def run_job(name, compiler, record, case, namelist, inputs=None, produces=(), depends_on=(), reference=None):
    """One WRF dm+sm card run for the lead: a run-directory layout, the command and what to collect.

    `case` is the wrf-case.json files map. The run directory is assembled by copying each layout value to its
    key; the lead runs `command` there (ulimit -s unlimited first) and collects `collect`. The OpenMP
    runtime of GCC-KNC is a shared library staged beside wrf.exe, so LD_LIBRARY_PATH starts with the run directory.
    """
    layout = {Path(f).name: f for f in record['files'] if not f.endswith('runtime-prefix.json')}
    skip = ('namelist.input', 'namelist.thompson-tables')
    layout.update({n: f for n, f in case.items() if n not in skip})
    layout.update(inputs or {})
    layout['namelist.input'] = case[namelist]
    pinned = corpus.SHARED / 'S14-56/wrf-case/thompson-tables'
    if name != 'thompson-tables':
        layout.update({t: corpus.windows_path(pinned / t) for t in TABLES})
    return dict(job=name, program='WRF', compiler=compiler, variant='dm+sm', ranks=8, threads_per_rank=15,
                threads=120, layout=layout, namelist=namelist if name == 'thompson-tables' else 'namelist.input',
                command=['./mpiexec', '-n', '8', './wrf.exe'],
                env=dict(OMP_NUM_THREADS='15', OMP_STACKSIZE='512M', LD_LIBRARY_PATH='.'),
                collect=list(produces) or ['wrfout_d01_2024-01-06_13:00:00', 'wrfout_d02_2024-01-06_13:00:00',
                                           'rsl.out.0000', 'rsl.error.0000'],
                depends_on=list(depends_on), needs_card=True, reference=reference)


def check_openmp_runtime():
    """Fail before an expensive WRF build if its compiler runtime is absent."""
    missing = []
    for compiler in (corpus.DONOR, corpus.KNC):
        # Select this prefix's runtime with the same driver as stage_runtimes.
        driver = corpus.compiler_path(compiler)
        for name in ('libgomp.spec', 'libgomp.so'):
            value = subprocess.check_output([str(driver), '-print-file-name=' + name],
                                            text=True).strip()
            if value == name or not local_path(value).is_file():
                missing.append(compiler + ': ' + name)
            print(compiler + ' ' + name + ': ' + value)
    if missing:
        raise RuntimeError('WRF dm+sm needs compiler OpenMP runtime: ' + ', '.join(missing))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('prepare-case', 'check-runtime', 'make-reference'))
    parser.add_argument('--plain', type=Path, help='make-reference: finished unperturbed GCC 5.1.1 run directory')
    parser.add_argument('--thm', type=Path, help='make-reference: finished THM+1ULP GCC 5.1.1 run directory')
    parser.add_argument('--stage', type=Path, default=corpus.SHARED / 'S14-56')
    args = parser.parse_args()
    if args.action == 'prepare-case':
        prepare_case(args.stage.resolve())
    elif args.action == 'make-reference':
        reference = make_reference(args.plain, args.thm)
        target = args.stage.resolve() / 'references/WRF.txt'
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(reference))
        print('WRF reference written: ' + str(target))
    else:
        check_openmp_runtime()


if __name__ == '__main__':
    main()
