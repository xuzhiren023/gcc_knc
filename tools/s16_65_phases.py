"""Coarse program timers for the pinned A2 workload sources. Insert before the named line."""
import re
from pathlib import Path

PHASES = ('setup', 'kernel', 'verify', 'harness', 'application_init')
MARKS = {
    'HPCG': ('main.cpp', [('TestCGData testcg_data', 2), ('// Optimized CG Setup Phase', 0),
                          ('for (int i=0; i< numberOfCgSets', 1), ('// Compute difference between known', 2),
                          ('// Report results to YAML', 3)]),
    'MilkyWay-Nbody': ('nbody.c', [('rc = nbResumeOrNewRun(ctx', 4), ('rc = nbRunSystem(ctx', 1),
                                   ('//mw_printf("After nbReportResults', 3)]),
    'tramp3d-v4': ('tramp3d-v4.cpp', [('Pooma::initialize(argc,argv)', 4), ('if (!a_constant_timestep_f)', 1),
                  ('out << "i = " << it', 3), ('Adv5::advect(dt', 1), ('Hacks::checkRegularity(rh);', 2),
                  ('out << "Correctness:"', 2), ('Pooma::finalize();', 3)]),
    'bullet': ('main.cpp', [('demoArray[d]->initPhysics()', 4), ('demoArray[d]->clientMoveAndDisplay()', 1),
                            ('float frameTime = CProfileManager', 3)]),
    'clox': ('main.c', [('InterpretResult result = interpret(source)', 1), ('free(source); // [owner]', 3)]),
    'nbody': ('nbody.gcc', [('for (i = 1; i <= n;', 1), ('printf ("%.9f', 2), ('return 0;', 3)]),
    'fannkuch-redux': ('fannkuchredux.gcc', [('printf("Pfannkuchen', 1), ('printf("%d\\n", checksum)', 3)]),
    'spectral-norm': ('spectralnorm.gcc-8.gcc', [('for(i=0;i<10;', 1), ('printf("%0.9f', 3)]),
    'NPB-CG': ('cg.f90', [('call timer_start( T_bench )', 1), ('if( it .eq. 1 ) write( *,9000 )', 3), ('call timer_stop( T_bench )', 2),
                         ("call print_results('CG'", 3)]),
    'NPB-MG': ('mg.f90', [('call timer_start(T_bench)', 1), ('call timer_stop(T_bench)', 2),
                         ("call print_results('MG'", 3)]),
    'NPB-EP': ('ep.f90', [('call timer_start(1)', 1), ('call verify(m', 2), ('nit=0', 3)]),
    'NPB-IS': ('is.c', [('timer_start( 0 )', 1), ('/* This is the partial verify', 5),
                         ('/*  Make copies of rank info', 6), ('timer_stop( 0 )', 2), ('c_print_results( "IS"', 3)]),
    'STREAM': ('stream.c', [('scalar = 3.0;', 1), ('/*\t--- SUMMARY', 3), ('checkSTREAMresults();', 2)]),
    'zlib': ('roundtrip.c', [('uLongf compressed', 1), ('good = restored ==', 2), ('packed_size = compressed;', 3)]),
    'SQLite': ('sqlite.c', [('for (i = 1; i <= 100000', 2), ('status = sqlite3_exec', 1),
                            ('++rows;', 2), ('if (error) fprintf', 3)]),
    'Q1': ('q1.cpp', [('// Analytic hit and rejection', 2), ('color pixels[', 0), ('kernel_clock timer(', 1), ('std::printf("Q1 ', 3)]),
    'Q2': ('q2.cpp', [('std::vector<vec3> a(', 0), ('plain *ro=', 2), ('if(mode==1) disjoint', 1),
                      ('for(size_t i=0;i<n+4;++i) for(int c=0;c<3;++c)\n', 2), ('std::printf("Q2 ', 3)]),
    'Q4': ('q4.cpp', [('{ kernel_clock t(', 1), ('for(int j=0;j<ld;++j) for(int i=0;i<ld;++i)', -1)]),
    'Q6': ('q6.c', [('int result=lex(', 1), ('if(result!=expected', 2), ('printf("%lu %d', 3)]),
}


def instrument(unit, source, dest):
    name, marks = MARKS.get(unit, (unit[3:] + '.c', [('polybench_start_instruments;', 1),
                                                        ('polybench_stop_instruments;', 3)]))
    if source.name == 'spectral_hand.c':
        name, marks = source.name, [('if (team == 0)', 1), ('s91_dump(2,', 3)]
    if source.name != name:
        return source
    code = source.read_text()
    if unit == 'STREAM':
        # A second scalar assignment belongs to validation.
        marks = [('/*\t--- MAIN LOOP', 1), *marks[1:]]
    for prefix, phase in marks:
        pattern = r'(?m)^([ \t]*)' + re.escape(prefix)
        matches = list(re.finditer(pattern, code))
        if unit == 'tramp3d-v4' and prefix == 'Pooma::finalize();':
            matches = [m for m in matches if m.start() > code.index('int main(int argc, char** argv)')]
        expected = 4 if phase == -1 else 2 if unit == 'Q4' or unit == 'nbody' and phase == 2 else 1
        if unit == 'zlib' and prefix in ('good = restored ==', 'packed_size = compressed;'):
            expected = 2
        if len(matches) != expected:
            raise ValueError(f'{source.name}: expected {expected} occurrences of {prefix!r}, got {len(matches)}')
        for i, match in reversed(list(enumerate(matches))):
            value = (0, 2, 0, 2)[i] if phase == -1 else phase
            call = f'      call s65phase({value})' if name.endswith('.f90') else f's65phase({value});'
            code = code[:match.start()] + call + '\n' + code[match.start():]
    if not name.endswith('.f90'):
        code = '#ifdef __cplusplus\nextern "C"\n#endif\nvoid s65phase(int);\n' + code
    if unit == 'STREAM':
        code = code.replace('    checkSTREAMresults();', '    checkSTREAMresults();\n    s65phase(3);')
    if unit == 'NPB-CG':
        code = code.replace('write( *,9001 ) it, rnorm, zeta', 'write( *,9001 ) it, rnorm, zeta\n      call s65phase(1)')
    target = dest / name
    target.write_text(code)
    return target
