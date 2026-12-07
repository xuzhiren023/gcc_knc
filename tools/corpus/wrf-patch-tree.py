#!/usr/bin/env python3
"""S15-02: build-system-only changes to a copied WRF 4.8.0 tree for a k1om cross build (S12-35 recipe).

Run in the project Cygwin from the tree root. No model source is touched:
- configure: the gfortran-version probe and the rpc/types.h probe execute target programs on the host; the
  version test uses the compiler's -dumpversion, and RPC_TYPES is set in the arch entry instead.
- phys/Makefile: the submodule update calls (no git here) become directory checks; .NOTPARALLEL orders module generation.
"""
import re
import sys
from pathlib import Path


def write(path, value):
    with path.open('w', newline='\n') as stream:
        stream.write(value)


if sys.argv[1:2] == ['--arch']:
    # --arch <stock configure.defaults> <entry> <output>: insert the entry before the first stock #ARCH stanza.
    stock, entry, output = (Path(a) for a in sys.argv[2:5])
    lines = stock.read_text().splitlines(keepends=True)
    first = next(i for i, line in enumerate(lines) if line.startswith('#ARCH'))
    while lines[first - 1].startswith('#####'):
        first -= 1
    write(output, ''.join(lines[:first]) + entry.read_text() + ''.join(lines[first:]))
    raise SystemExit(0)

NOOPT = ('module_ra_cam', 'module_ra_goddard', 'module_mp_nssl_2mom')
# `error stop` with a non-constant code is Fortran 2018 and GCC 5.1.1 rejects it; constant text instead
# (the stops are the missing-table and wrong-table-size aborts, never reached with pinned tables).
TEMPO_STOPS = (
    ("error stop '--- file \"' // filename // '\" needed for TEMPO microphysics was not found.'",
     "error stop '--- a file needed for TEMPO microphysics was not found.'"),
    ("error stop '--- size of file \"' // filename // '\" needed for TEMPO microphysics is inconsistent with expected size.'",
     "error stop '--- size of a file needed for TEMPO microphysics is inconsistent with expected size.'"))
RULE = ('\t$(RM) $@\n\t$(SED_FTN) $*.F > $*.b\n'
        '\t$(CPP) -I$(WRF_SRC_ROOT_DIR)/inc $(CPPFLAGS) $(OMPCPP) $*.b  > $*.f90\n\t$(RM) $*.b\n'
        '\t$(FC) -c $(PROMOTION) $(FCSUFFIX) $(FCNOOPT) $(FCBASEOPTS) $(MODULE_DIRS) $(OMP) $*.f90\n')


def late():
    """GCC 5.1.1 control-arm patches (S15-02, lead 2026-11-18): idempotent, applied to both arms."""
    marker = '# S15-02 no-optimisation exceptions'
    p = Path('arch/noopt_exceptions_f')
    value = p.read_text()
    if marker not in value:
        block = marker + ' (GCC 5.1.1 cannot allocate registers for these at -O1/-O2; both arms use -O0)\n'
        for name in NOOPT:
            block += '\n%s.o : %s.F\n\n%s.o :\n%s' % (name, name, name, RULE)
        write(p, value + '\n' + block)
    p = Path('phys/TEMPO/src/module_mp_tempo_driver.F90')
    value = p.read_text()
    for old, new in TEMPO_STOPS:
        value = value.replace(old, new)
    write(p, value)


if sys.argv[1:2] == ['--late']:
    late()
    raise SystemExit(0)

p = Path('configure')
value = p.read_text()
start = value.index('    cat > ${foo}.F << EOF\n      PROGRAM GFORTRAN_VERSION_CHECK')
end = value.index('    then\n', start)
value = value[:start] + '    gcc_major=`$SFC -dumpversion | cut -d. -f1`\n    if [ "$gcc_major" -gt 9 ]\n' + value[end:]
value = value.replace('    rm ${foo} ${foo}.F 2> /dev/null\n', '')
start = value.index('# testing for location of rpc/types.h file, used in landuse')
end = value.index('# testing for netcdf4 IO features', start)
value = value[:start] + '# Cross build: RPC_TYPES selected from target headers.\n' + value[end:]
write(p, value)
p = Path('phys/Makefile')
value = p.read_text()
dirs = re.findall(r'path\s*=\s*phys/(\S+)', Path('.gitmodules').read_text())
assert len(dirs) == 7 and all((Path('phys') / d).is_dir() for d in dirs)
old = '( cd .. ; git submodule update --init --recursive )'
assert value.count(old) == 6, value.count(old)
value = value.replace(old, '( ' + ' && '.join('test -d ' + d for d in dirs) + ' )')
write(p, '.NOTPARALLEL:\n' + value)
late()
