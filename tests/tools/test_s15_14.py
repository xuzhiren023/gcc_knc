"""Host checks for S15-14: large allocations on 2 MiB pages (MAP_HUGETLB) in the GCC-KNC runtime.

Run with KNC_GCC_SLOT set to the lane's slot (gcc4: 4). No card execution.
- the allocator itself (tests/regress/s15_14/huge_alloc_host.c);
- the driver: -mknc-huge-alloc links knc-huge-alloc.o, with or without -fopenmp; nothing else links
  it (no option, -fopenmp alone, -shared), and x64 architectures map to KNC;
- a linked program defines malloc and its siblings itself and exports them, so glibc's own calls
  (and C++ new, gfortran ALLOCATE) reach them; without the option it defines none of them.
"""
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'tools'))
import storage                                          # noqa: E402

SHARED = ROOT.parent / '_shared' if ROOT.parent.name == '.work' else ROOT / '.work/_shared'
TREE = SHARED / storage.GCC_SLOTS[storage.gcc_slot()][0]
BUILD = Path(storage.gcc_build_dir(SHARED.parent.parent))
TC = SHARED / 'toolchain'
CYGWIN = TC / 'cygwin/bin'
XGCC = BUILD / 'gcc/xgcc'
GOMP = BUILD / 'k1om-mpss-linux/libgomp'               # its libgomp.spec, for -fopenmp
ENTRIES = ('malloc', 'free', 'calloc', 'realloc', 'posix_memalign', 'aligned_alloc', 'memalign')


def env():
    return dict(os.environ, PATH=os.pathsep.join([str(CYGWIN), str(TC / 'cross/bin'), os.environ['PATH']]))


def cc(*args, check=True):
    """The lane's build-tree driver for k1om, as the stage scripts use it."""
    # forward slashes: collect2 hands a backslashed -B path to ld's plugin loader mangled
    return subprocess.run([str(XGCC), '-B' + (BUILD / 'gcc').as_posix() + '/', '--sysroot=' + (TC / 'sysroot').as_posix(),
                           *(a.as_posix() if isinstance(a, Path) else a for a in args)], env=env(), text=True, stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT, check=check)


class Allocator(unittest.TestCase):
    def test_host_allocator(self):
        with tempfile.TemporaryDirectory() as folder:
            subprocess.run([str(CYGWIN / 'gcc'), '-std=gnu11', '-O2', '-Wall', '-pthread',
                            '-I' + str(TREE / 'libgcc/config/i386'),
                            str(ROOT / 'tests/regress/s15_14/huge_alloc_host.c'), '-o', 'alloc'],
                           cwd=folder, env=env(), check=True)
            result = subprocess.run([str(Path(folder) / 'alloc.exe')], env=env(), text=True,
                                    stdout=subprocess.PIPE)
        lines = result.stdout.splitlines()
        self.assertEqual((result.returncode, lines[-1] if lines else ''), (0, 'PASS huge-alloc: 0 failed'),
                         [line for line in lines if line.startswith('FAIL')])


class Driver(unittest.TestCase):
    def link_line(self, *flags):
        out = cc('-###', '-B' + GOMP.as_posix() + '/', *flags, 'x.o', '-o', 'x').stdout
        return [line for line in out.splitlines() if 'collect2' in line or re.search(r'\bld(\.exe)?"? ', line)][-1]

    def test_link_objects(self):
        cases = [((), ()), (('-mknc-huge-alloc',), ('knc-huge-alloc.o',)),
                 (('-fopenmp',), ()),
                 (('-fopenmp', '-mknc-huge-alloc'), ('knc-huge-alloc.o',)),
                 (('-shared', '-mknc-huge-alloc', '-fopenmp'), ())]
        for flags, want in cases:
            with self.subTest(flags=flags):
                line = self.link_line(*flags)
                got = tuple(sorted(set(re.findall(r'knc-huge-alloc[-\w]*\.o', line))))
                self.assertEqual(got, want, line)
                for name in want:                   # found, not left as a bare name
                    self.assertRegex(line, r'[/\\]' + re.escape(name))

    def test_x64_arch_maps_to_knc(self):
        result = cc('-mknc-huge-alloc', '-march=x86-64', '-###', 'x.o')
        self.assertRegex(result.stdout, r'warning: .*?-march=x86-64.* maps to .*?-march=knc')

    def test_program_defines_and_exports_the_allocator(self):
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / 'p.c'
            source.write_text('#include <stdlib.h>\nint main (void) { char *p = malloc (3 << 20);\n'
                              '  p[0] = 1; free (p); return 0; }\n')
            links = ['-Wl,-rpath-link,' + (TC / 'sysroot' / d).as_posix() for d in ('lib64', 'usr/lib64')]
            for flags, defined in ((['-mknc-huge-alloc'], True), ([], False)):
                with self.subTest(flags=flags):
                    elf = Path(folder) / 'p.mic'
                    cc('-O2', *flags, source, *links, '-o', elf)
                    syms = subprocess.run([str(TC / 'cross/bin/k1om-mpss-linux-readelf'), '--dyn-syms', '-W',
                                           str(elf)], env=env(), text=True, stdout=subprocess.PIPE,
                                          check=True).stdout
                    exported = {f.split()[7].split('@')[0] for f in syms.splitlines()
                                if len(f.split()) >= 8 and f.split()[6] != 'UND' and f.split()[3] == 'FUNC'}
                    self.assertEqual(set(ENTRIES) <= exported, defined, sorted(exported))
                    if not defined:
                        self.assertFalse(set(ENTRIES) & exported, sorted(exported))


if __name__ == '__main__':
    unittest.main()
