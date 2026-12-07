"""S15-57 Rodinia 3.1 OpenMP recipes (serial build without -fopenmp, OpenMP build with all card threads).

Apps that cannot give a comparable result are excluded with the reason in EXCLUDED. Source patches are made
only in build copies, identically for every compiler, each checked to match exactly once.
"""
from pathlib import Path
import s15_57 as base

T = '240'  # OpenMP runs get every hardware thread card_run --threads 240 grants
EXCLUDED = {
    'backprop': 'no result is printed or written; upstream build is not parallel (needs -DOPEN); runs about 1 ms',
    'kmeans': 'cluster-centre printout is commented out upstream (kmeans.c:225-234): no comparable result',
    'leukocyte': 'only input testfile.avi is 184 MB (card staging limit 64 MiB); needs the Meschach library build',
    'mummergpu': 'driver is CUDA (mummergpu.cu, -lcuda); query input 281 MB',
    'myocyte': 'result printout commented out (main.c:317-327); uninitialised private th_id (master.c:63)',
    'particlefilter': 'seeds from time(0) and signed-overflow LCG: output differs run to run',
}
# Validation traps (lead note 2026-11-19 14:58): outputs compared between compilers are printed at full precision
# (%.9g round-trips a float, %.17g a double), so a difference under upstream's print precision is not hidden.
PATCHES = {  # app: [(file, old, new)]
    'cfd': [('euler3d_cpu.cpp', '#define iterations 2000\n', '#define iterations 100\n')] + [
        ('euler3d_cpu.cpp', 'std::ofstream file("%s");\n' % f, 'std::ofstream file("%s"); file.precision(9);\n' % f)
        for f in ('density', 'momentum', 'density_energy')],
    'hotspot': [('hotspot_openmp.cpp', 'sprintf(str, "%d\\t%g\\n", index, vect[i*grid_cols+j]);',
                 'sprintf(str, "%d\\t%.9g\\n", index, vect[i*grid_cols+j]);')],
    'hotspot3D': [('3D.c', 'sprintf(str, "%d\\t%g\\n", index, vect[i*grid_cols+j+k*grid_rows*grid_cols]);',
                   'sprintf(str, "%d\\t%.9g\\n", index, vect[i*grid_cols+j+k*grid_rows*grid_cols]);')],
    'nn': [('nn_openmp.c', '"%s --> %f\\n"', '"%s --> %.17g\\n"')],
    'srad_v2': [('srad.cpp', 'printf("%.5f ", J[i * cols + j]);', 'printf("%.9g ", J[i * cols + j]);')],
    'streamcluster': [('streamcluster_omp.cpp', 'fprintf(fp, "%lf\\n", centers->p[i].weight);',
                       'fprintf(fp, "%.9g\\n", centers->p[i].weight);'),
                      ('streamcluster_omp.cpp', 'fprintf(fp, "%lf ", centers->p[i].coord[k]);',
                       'fprintf(fp, "%.9g ", centers->p[i].coord[k]);')],
    'lavaMD': [('main.c', '\tsrand(time(NULL));\n', '\tsrand(7);\n'),
               ('main.c', '"%f, %f, %f, %f\\n", fv_cpu[i].v', '"%.17g, %.17g, %.17g, %.17g\\n", fv_cpu[i].v')],
    'srad_v1': [('main.c', '"../../../data/srad/image.pgm"', '"../image.pgm"')],
}


def rodinia_root():
    return base.SRC / 'rodinia/rodinia_3.1'


def patched(app, directory):
    """Copy the app directory into the build area and apply its patches; returns the copy."""
    copy = base.OUT / 'build/rodinia-src' / app
    if copy.exists():
        import shutil
        shutil.rmtree(copy)
    import shutil
    shutil.copytree(directory, copy)
    for name, old, new in PATCHES[app]:
        path = copy / name
        text = path.read_text(errors='surrogateescape')
        if text.count(old) != 1:
            raise RuntimeError('Rodinia %s: patch target not found exactly once in %s' % (app, name))
        path.write_text(text.replace(old, new), errors='surrogateescape')
    return copy


def nn_filelist():
    path = base.OUT / 'build/rodinia-inputs/filelist_s15'
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(''.join('../cane4_%d.db\n' % i for i in range(4)))
    return path


def inventory_rodinia():
    root = rodinia_root()
    omp, data = root / 'openmp', root / 'data'
    answer = []

    def add(name, sources, serial_args, omp_args, outputs, tol, check, inputs=(), category='rodinia', **kw):
        kw.setdefault('includes', [])
        answer.append(base.program('rodinia', name, category, sources, args=serial_args, omp_args=omp_args,
                                   inputs=[str(i) for i in inputs], outputs=outputs, tol=tol, omp_stub=True,
                                   check=check, **kw))

    d = omp / 'b+tree'
    add('b+tree', [d / 'main.c', d / 'kernel/kernel_cpu.c', d / 'kernel/kernel_cpu_2.c', d / 'util/timer/timer.c',
                   d / 'util/num/num.c'],
        ['cores', '1', 'file', '../mil.txt', 'command', '../command.txt'],
        ['cores', T, 'file', '../mil.txt', 'command', '../command.txt'],
        ['output.txt'], [0.0, 0.0], 'output.txt (integer query results) identical to GCC 5.1.1',
        inputs=[data / 'b+tree/mil.txt', data / 'b+tree/command.txt'])
    d = omp / 'bfs'
    add('bfs', [d / 'bfs.cpp'], ['1', '../graph65536.txt'], [T, '../graph65536.txt'], ['result.txt'], [0.0, 0.0],
        'result.txt (BFS levels) identical to GCC 5.1.1; graph65536 (run script graph1MW_6 is 64 MB)',
        inputs=[data / 'bfs/graph65536.txt'], defines=['OPEN'])
    d = patched('cfd', omp / 'cfd')
    add('cfd', [d / 'euler3d_cpu.cpp'], ['../fvcorr.domn.193K'], ['../fvcorr.domn.193K'],
        ['density', 'momentum', 'density_energy'], [1e-12, 1e-3],
        'density/momentum/density_energy (precision 9, patched from 6) vs GCC 5.1.1, rel 1e-3; iterations 100 (upstream 2000, over an hour serial)',
        inputs=[data / 'cfd/fvcorr.domn.193K'], defines=['block_length=8'])
    d = omp / 'heartwall'
    add('heartwall', [d / 'main.c', d / 'AVI/avilib.c', d / 'AVI/avimod.c'], ['../test.avi', '20', '1'],
        ['../test.avi', '20', T], ['result.txt'], [0.0, 0.0],
        'result.txt (integer point positions, -DOUTPUT) identical to GCC 5.1.1',
        inputs=[data / 'heartwall/test.avi'], defines=['OUTPUT'], includes=[d / 'AVI'], alone=True)
    d = patched('hotspot', omp / 'hotspot')
    add('hotspot', [d / 'hotspot_openmp.cpp'],
        ['1024', '1024', '2', '1', '../temp_1024', '../power_1024', 'output.out'],
        ['1024', '1024', '2', T, '../temp_1024', '../power_1024', 'output.out'], ['output.out'], [1e-12, 1e-5],
        'output.out (%.9g, patched from %g) vs GCC 5.1.1, rel 1e-5', inputs=[data / 'hotspot/temp_1024', data / 'hotspot/power_1024'])
    d = patched('hotspot3D', omp / 'hotspot3D')
    add('hotspot3D', [d / '3D.c'], ['512', '8', '100', '../power_512x8', '../temp_512x8', 'output.out'],
        ['512', '8', '100', '../power_512x8', '../temp_512x8', 'output.out'], ['output.out'], [1e-12, 1e-5],
        'output.out (%.9g, patched from %g) vs GCC 5.1.1, rel 1e-5',
        inputs=[data / 'hotspot3D/power_512x8', data / 'hotspot3D/temp_512x8'])
    d = patched('lavaMD', omp / 'lavaMD')
    add('lavaMD', [d / 'main.c', d / 'kernel/kernel_cpu.c', d / 'util/num/num.c', d / 'util/timer/timer.c'],
        ['-cores', '1', '-boxes1d', '10'], ['-cores', T, '-boxes1d', '10'], ['result.txt'], [2e-6, 1e-6],
        'result.txt (-DOUTPUT, %.17g patched from %f) vs GCC 5.1.1, abs 2e-6 rel 1e-6; srand(time) patched to srand(7)',
        defines=['OUTPUT'])
    d = omp / 'lud'
    add('lud', [d / 'omp/lud.c', d / 'omp/lud_omp.c', d / 'common/common.c'], ['-n', '1', '-s', '2048', '-v'],
        ['-n', T, '-s', '2048', '-v'], ['stdout'], [0.0, 0.0],
        'built-in -v check against the input matrix (no "dismatch" lines), stdout without timing equal to GCC 5.1.1;'
        ' -s 2048 (run script 8000 is 3.4e11 flops serial)', includes=[d / 'common'], mask='Time consumed', show=True)
    d = patched('nn', omp / 'nn')
    add('nn', [d / 'nn_openmp.c'], ['../filelist_s15', '5', '30', '90'], ['../filelist_s15', '5', '30', '90'],
        ['stderr'], [1e-12, 1e-6], 'five nearest records (stderr, %.17g patched from %f) vs GCC 5.1.1, rel 1e-6',
        inputs=[nn_filelist()] + [data / ('nn/cane4_%d.db' % i) for i in range(4)])
    d = omp / 'nw'
    add('nw', [d / 'needle.cpp'], ['2048', '10', '1'], ['2048', '10', T], ['result.txt'], [0.0, 0.0],
        'result.txt (integer traceback) identical to GCC 5.1.1')
    d = omp / 'pathfinder'
    add('pathfinder', [d / 'pathfinder.cpp'], ['100000', '100'], ['100000', '100'], ['stdout'], [0.0, 0.0],
        'whole printed wall and result (integers) identical to GCC 5.1.1, timer line masked', mask='^timer:')
    d = patched('srad_v1', omp / 'srad/srad_v1')
    add('srad_v1', [d / 'main.c'], ['100', '0.5', '502', '458', '1'], ['100', '0.5', '502', '458', T],
        ['image_out.pgm'], [1.0, 0.0], 'image_out.pgm vs GCC 5.1.1 within 1 grey level (int truncation); input path patched',
        inputs=[data / 'srad/image.pgm'])
    d = patched('srad_v2', omp / 'srad/srad_v2')
    add('srad_v2', [d / 'srad.cpp'], ['2048', '2048', '0', '127', '0', '127', '1', '0.5', '2'],
        ['2048', '2048', '0', '127', '0', '127', T, '0.5', '2'], ['stdout'], [1e-12, 1e-5],
        'printed 2048x2048 result (-DOUTPUT, %.9g patched from %.5f) vs GCC 5.1.1, rel 1e-5', defines=['OUTPUT'])
    d = patched('streamcluster', omp / 'streamcluster')
    add('streamcluster', [d / 'streamcluster_omp.cpp'], ['10', '20', '256', '65536', '65536', '1000', 'none',
                                                         'output.txt', '1'],
        None, ['output.txt'], [1e-12, 1e-6],
        'output.txt (%.9g patched from %lf) vs GCC 5.1.1, rel 1e-6; serial only (the OpenMP version races on lower[], around line 471)')
    for p in answer:
        if p['name'] == 'streamcluster':
            p['configs'] = list(base.SERIAL_CONFIGS)
    return answer
