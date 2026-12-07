"""Stage HPCG's frozen serial sweeps or the S16-79 level-scheduled prototype."""
import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import corpus


HERE = Path(__file__).resolve().parent
SRC = corpus.SHARED / 'S15-09/src/hpcg-3.1/src'
CENSUS = corpus.SHARED / 'S16-64'
REF = CENSUS / 'build/knc-ser/HPCG/obj'
TMP = corpus.ROOT / '.scratch'
OUT = corpus.SHARED / 'S16-79'


def insert(text, anchor, replacement):
    if text.count(anchor) != 1:
        raise ValueError(f'Expected one match for {anchor!r} in frozen source')
    return text.replace(anchor, replacement)


def build(host, executor=False, compiled_to=None):
    TMP.mkdir(exist_ok=True)
    main = (SRC / 'main.cpp').read_text()
    entry = 'int main(int argc, char * argv[]) {'
    main = insert(main, entry, '''
#include <cstdio>
#include <cstdlib>
double probe_seconds();
void inspect_hierarchy(const SparseMatrix &);
void report_final_vectors(int, const Vector &, const CGData &);
void prepare_symgs(SparseMatrix &, bool);
void finish_symgs(SparseMatrix &);
''' + entry + '\n  const double started = probe_seconds();')
    if host and not executor:
        main = insert(main, '  CGData data;', '''
  inspect_hierarchy(A);
  DeleteMatrix(A);
  HPCG_Finalize();
  return 0;
  CGData data;''')
    else:
        if executor:
            enable = '!std::getenv("S16_79_HOST_SERIAL")' if host else 'true'
            main = insert(main, '  CGData data;', f'  prepare_symgs(A, {enable});\n  CGData data;')
        for phase, anchor in [('reference', '    totalNiters_ref += niters;'),
                              ('calibration', '    if (niters > optNiters)'),
                              ('benchmark', '    testnorms_data.values[i] =')]:
            main = insert(main, anchor,
                          f'    std::printf("CG phase={phase} set=%d iters=%d normr=%a normr0=%a\\n",'
                          ' i, niters, normr, normr0);\n' + anchor)
        report_sweeps = ('' if compiled_to else
                         'finish_symgs(A);' if executor else 'inspect_hierarchy(A);')
        main = insert(main, '  // Clean up', f'''
  std::printf("HPCG main_through_report_s=%.9f\\n", probe_seconds() - started);
  {report_sweeps}
  report_final_vectors(nx, x, data);
  // Clean up''')
    (TMP / 'main.cpp').write_text(main)

    symgs = (SRC / 'ComputeSYMGS_ref.cpp').read_text()
    entry = 'int ComputeSYMGS_ref( const SparseMatrix & A, const Vector & r, Vector & x) {'
    symgs = insert(symgs, entry, 'double probe_seconds();\n'
                   'void record_sweeps(const SparseMatrix &, double, double);\n' + entry)
    first = '  for (local_int_t i=0; i< nrow; i++) {'
    if executor:
        body = symgs.split(first)[1].split('\n  }', 1)[0]
        if body.count('xv[i] = sum/currentDiagonal;') != 1:
            raise ValueError('Cannot isolate the frozen SYMGS row arithmetic')
        (TMP / 'symgs_row.inc').write_text(body + '\n')
        symgs = insert(symgs, entry, 'int execute_symgs(const SparseMatrix &, const Vector &, Vector &);\n' + entry)
        anchor = '  const local_int_t nrow = A.localNumberOfRows;'
        symgs = insert(symgs, anchor, '  if (A.optimizationData) return execute_symgs(A, r, x);\n' + anchor)
    symgs = insert(symgs, first, '  const double begin = probe_seconds();\n' + first)
    symgs = insert(symgs, '  // Now the back sweep.', '  const double middle = probe_seconds();')
    symgs = insert(symgs, '  return 0;', '  const double end = probe_seconds();\n'
                   '  record_sweeps(A, middle - begin, end - middle);\n  return 0;')
    (TMP / 'ComputeSYMGS_ref.cpp').write_text(symgs)

    # Emit the same full report that the census launcher reads from HPCG's file.
    report = '#include <iostream>\n' + (SRC / 'ReportResults.cpp').read_text()
    line = '    std::string yaml = doc.generate();'
    (TMP / 'ReportResults.cpp').write_text(insert(report, line, line + '\n    std::cout << yaml;'))
    sources = [TMP / p.name if p.name in ('main.cpp', 'ReportResults.cpp', 'ComputeSYMGS_ref.cpp')
               else REF / p.name if p.name == 'ComputeResidual.cpp' else p
               for p in sorted(SRC.glob('*.cpp'))]
    flags = ['-O3', '-g', '-DHPCG_NO_MPI', '-DHPCG_NO_OPENMP', '-I' + str(SRC)]
    if compiled_to:
        return compiled_hpcg(compiled_to, sources, flags)
    if host:
        compiler = 'g++'
        binary = TMP / ('symgs-executor.exe' if executor else 'symgs-inspect.exe')
        link = []
    else:
        compiler = corpus.SHARED / 'gcc-knc-16.2.0-s16base/bin/k1om-mpss-linux-g++'
        binary = OUT / ('symgs-executor' if executor else 'symgs-serial')
        flags.append('-march=knc')
        link = [REF / 'environment.o', *corpus.link_paths(), '-Wl,-rpath,$ORIGIN', '-lrt']
    if executor:
        obj = TMP / ('executor-host.o' if host else 'executor-knc.o')
        subprocess.run([compiler, *flags, '-I' + str(TMP), '-fopenmp', '-c',
                        HERE / 'symgs_executor.cpp', '-o', obj], check=True)
        sources.append(obj)
        link += ['-lgomp', '-lpthread']
    subprocess.run([compiler, *flags, *sources, HERE / 'symgs_probe.cpp', *link, '-lm', '-o', binary],
                   check=True)
    if not host and not executor:
        (OUT / 'serial-run.sh').write_bytes((HERE / 'serial-run.sh').read_bytes().replace(b'\r\n', b'\n'))


def inspect_host():
    for size in ('small', 'large'):
        shutil.copyfile(CENSUS / 'card' / ('HPCG-' + size) / 'hpcg.dat', TMP / 'hpcg.dat')
        subprocess.run([TMP / 'symgs-inspect.exe'], cwd=TMP, check=True)


def check_executor_host():
    # Compare on the same host FP environment. The frozen KNC runs supply
    # their own reference, independent of either host arm.
    for size in ('small', 'large'):
        shutil.copyfile(CENSUS / 'card' / ('HPCG-' + size) / 'hpcg.dat', TMP / 'hpcg.dat')
        outputs = []
        for scheduled in (False, True):
            env = dict(os.environ, OMP_DYNAMIC='FALSE', OMP_NUM_THREADS='4')
            env.pop('S16_79_HOST_SERIAL', None)
            if not scheduled:
                env['S16_79_HOST_SERIAL'] = '1'
            result = subprocess.run([TMP / 'symgs-executor.exe'], cwd=TMP, env=env,
                                    text=True, stdout=subprocess.PIPE, check=True)
            lines = result.stdout.splitlines()
            cg = [s for s in lines if s.startswith('CG phase=')]
            vectors = [s for s in lines if s.startswith('VECTOR ')]
            checks = [s for s in lines if '::Result=' in s]
            valid = any('HPCG result is VALID' in s for s in lines)
            if len(cg) != 3 or len(vectors) != 5 or not checks or (size == 'large' and not valid):
                raise ValueError(f'Incomplete or invalid host evidence for {size}, scheduled={scheduled}')
            pairs = [s for s in lines if s.startswith('PAIR ')]
            expected = (1 if size == 'small' else 3) if scheduled else 0
            if len(pairs) != 4 or sum('workers=4 ' in s for s in pairs) != expected:
                raise ValueError(f'Unexpected host execution path: {pairs}')
            print(size, 'scheduled' if scheduled else 'serial', *pairs, sep='\n', flush=True)
            outputs.append((cg, vectors, checks, valid))
        if outputs[0] != outputs[1]:
            raise ValueError(f'Host serial and scheduled results differ for {size}: {outputs}')
        print(f'{size}: all CG records, five vector fingerprints and HPCG checks agree; VALID={valid}',
              flush=True)


def compiled_hpcg(dest, sources, flags):
    from concurrent.futures import ThreadPoolExecutor
    build = Path(os.environ['KNC_GCC_BUILD'])
    package = corpus.SHARED / 'gcc-knc-16.2.0-5'
    headers = package / 'k1om-mpss-linux/include/c++/16.2.0'
    cc = [build / 'gcc/xg++', '-B' + str(build / 'gcc') + '/', '-march=knc', *flags,
          '--sysroot=' + str(corpus.SHARED / 'toolchain/sysroot'), '-nostdinc++']
    for inc in (headers, headers / 'k1om-mpss-linux', headers / 'backward'):
        cc += ['-isystem', inc]
    def obj(src, *opts):
        target = TMP / (src.stem + ('-parallel' if opts else '') + '.o')
        subprocess.run([*cc, *opts, '-c', src, '-o', target], check=True)
        return target
    kernels = {s.stem: s for s in sources if s.stem in ('ComputeSYMGS_ref', 'ComputeSPMV_ref')}
    with ThreadPoolExecutor(int(os.environ.get('KNC_BUILD_JOBS', '12'))) as pool:
        common = list(pool.map(obj, [s for s in sources if s.stem not in kernels]))
    common.append(obj(HERE / 'symgs_probe.cpp', '-DMEASURE_COMPILED_SWEEPS'))
    kernels['ComputeSYMGS_ref'] = SRC / 'ComputeSYMGS_ref.cpp'
    serial = [obj(s) for s in kernels.values()]
    options = ['-ftree-parallelize-loops', '-mknc-phinix-region-report']
    report = TMP / 'hpcg-sweep.opt'
    report.unlink(missing_ok=True)
    sweep = obj(kernels['ComputeSYMGS_ref'], *options, '-fopt-info-loop-optimized=' + str(report))
    if report.read_text().count('level-scheduled sparse sweep (pair)') != 1:
        raise ValueError('HPCG must dispatch one fused sweep pair')
    spmv = obj(kernels['ComputeSPMV_ref'], *options, '-mknc-adaptive-autopar')
    link = [package / 'bin/k1om-mpss-linux-g++', '-L' + str(dest), '-Wl,-rpath,$ORIGIN',
            '-B' + str(build / 'k1om-mpss-linux/libgcc') + '/',
            *corpus.link_paths(), '-Wl,--wrap=GOMP_knc_sweep,--wrap=_Z16ComputeSYMGS_refRK19SparseMatrix_STRUCTRK13Vector_STRUCTRS2_',
            REF / 'environment.o', *common]
    for arm, objects in [('serial', serial), ('sweep', [sweep, TMP / 'ComputeSPMV_ref.o']),
                         ('combined', [sweep, spmv])]:
        binary = dest / ('hpcg-' + arm)
        subprocess.run([*link, *objects, build / 'k1om-mpss-linux/libgomp/.libs/libgomp.so',
                        '-lpthread', '-lrt', '-lm', '-o', binary], check=True)
        subprocess.run([sys.executable, corpus.ROOT / 'tools/knc_lint', binary], check=True)
    (dest / 'sweep-compare.sh').write_bytes((HERE / 'sweep-compare.sh').read_text().encode())


def runtime_fixture(build, dest, compiled=False):
    """Stage a direct libgomp sweep-pair check using the directed S16-79 matrix."""
    dest.mkdir(parents=True, exist_ok=True)
    cxx = corpus.SHARED / 'gcc-knc-16.2.0-5/bin/k1om-mpss-linux-g++'
    target = build / 'k1om-mpss-linux'
    libs = {'libgomp.so.1': target / 'libgomp/.libs',
            'libstdc++.so.6': target / 'libstdc++-v3/src/.libs',
            'libgcc_s.so.1': target / 'libgcc'}
    binary = dest / 'symgs-fixture'
    extra = []
    if compiled:
        TMP.mkdir(exist_ok=True)
        extra = ['-DTEST_COMPILED_SWEEPS', '-Wl,--wrap=GOMP_knc_sweep']
        for name, option in [('serial', '-DSERIAL_SWEEPS'), ('scheduled', '-ftree-parallelize-loops')]:
            obj = TMP / ('symgs-' + name + '.o')
            subprocess.run([build / 'gcc/xgcc', '-B' + str(build / 'gcc') + '/',
                            '-O3', '-march=knc', option, '-c',
                            corpus.ROOT / 'tests/tools/knc-sweep-compiled.c', '-o', obj], check=True)
            extra.append(obj)
    subprocess.run([cxx, '-O2', '-march=knc', '-ffp-contract=off', '-frounding-math',
                    '-DTEST_RUNTIME_SWEEPS', corpus.ROOT / 'tests/tools/test_symgs_levels.cpp', *extra,
                    *['-L' + str(d) for d in libs.values()], *corpus.link_paths(), '-fopenmp',
                    '-lm', '-Wl,--disable-new-dtags,-rpath,$ORIGIN',
                    '-o', binary], check=True)
    subprocess.run([sys.executable, corpus.ROOT / 'tools/knc_lint', binary], check=True)
    for name, directory in libs.items():
        shutil.copyfile(directory / name, dest / name)
        subprocess.run([corpus.SHARED / 'toolchain/cross/bin/k1om-mpss-linux-strip',
                        '--strip-debug', dest / name], check=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['build-host', 'build-card', 'inspect-host',
                                          'executor-host', 'executor-card', 'check-executor-host',
                                          'runtime-fixture', 'compiled-fixture', 'compiled-hpcg'])
    parser.add_argument('--stage-to', type=Path)
    args = parser.parse_args()
    action = args.action
    if action in ('runtime-fixture', 'compiled-fixture', 'compiled-hpcg'):
        if not args.stage_to:
            parser.error(f'{action} needs --stage-to')
        if action == 'compiled-hpcg':
            args.stage_to.mkdir(parents=True, exist_ok=True)
            build(False, compiled_to=args.stage_to)
        else:
            runtime_fixture(Path(os.environ['KNC_GCC_BUILD']), args.stage_to, action == 'compiled-fixture')
    elif action == 'inspect-host':
        inspect_host()
    elif action == 'check-executor-host':
        check_executor_host()
    else:
        build(action.endswith('-host'), executor=action.startswith('executor-'))
