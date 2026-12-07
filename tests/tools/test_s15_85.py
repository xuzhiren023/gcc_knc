"""S15-85: the OpenMP PSTL backend runs a small range in the calling thread (no parallel region) and still
splits a large one. Host only: the backend header is compiled with the tag types declared by hand."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
PROJECT = ROOT.parents[1] if ROOT.parent.name == '.work' else ROOT
ENV = dict(os.environ, PATH=str(PROJECT / '.work/_shared/toolchain/cygwin/bin') + os.pathsep + os.environ['PATH'])
SRC = r'''
#include <cstdio>
#include <vector>
namespace __pstl { namespace __internal { struct __openmp_backend_tag {}; struct __serial_backend_tag {}; } }
#include "parallel_backend_omp.h"
using namespace __pstl::__omp_backend;
struct Pol {};
// prints "<what> n=<n> calls=<calls> max_team=<largest omp_get_num_threads() seen in a body>"
template <class Run> void line(const char *what, long n, Run run)
{
    int calls = 0, team = 0;
    run(n, [&](int t) {
#pragma omp critical
        { ++calls; team = t > team ? t : team; }
    });
    std::printf("%s n=%ld calls=%d max_team=%d\n", what, n, calls, team);
}
int main()
{
    omp_set_num_threads(8);
    Pol pol;
    for (long n : {100L, 1L << 20}) {
        std::vector<char> v(n);
        line("for", n, [&](long n, auto note) {
            __parallel_for(__omp_tag{}, pol, v.begin(), v.end(), [&](auto, auto) { note(omp_get_num_threads()); });
        });
        line("reduce", n, [&](long n, auto note) {
            __parallel_reduce(__omp_tag{}, pol, v.begin(), v.end(), 0L, [&](auto, auto, long x) { note(omp_get_num_threads()); return x; },
                              [](long a, long b) { return a + b; });
        });
    }
}
'''


class SmallRange(unittest.TestCase):
    def test_small_range_is_serial_large_range_splits(self):
        with tempfile.TemporaryDirectory() as tmp:
            src, exe = Path(tmp) / 't.cc', Path(tmp) / 't.exe'
            src.write_text(SRC)
            subprocess.run([str(PROJECT / '.work/_shared/toolchain/cygwin/bin/g++'), '-std=c++17', '-O1', '-fopenmp', '-I', str(ROOT / 'contrib/knc-pstl'), src, '-o', exe],
                           env=ENV, check=True)
            out = subprocess.run([str(exe)], env=ENV, capture_output=True, text=True, check=True).stdout.split('\n')
        rows = {l.split(' n=')[0] + l.split(' ')[1]: l for l in out if l}
        for what in ('for', 'reduce'):
            self.assertEqual(rows[what + 'n=100'], what + ' n=100 calls=1 max_team=1')
            big = rows[what + 'n=1048576']
            self.assertNotIn('calls=1 ', big)
            self.assertNotIn('max_team=1', big)


if __name__ == '__main__':
    unittest.main()
