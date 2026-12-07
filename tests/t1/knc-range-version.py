"""S16-289: range-proved versioning (a) and the alias-point split (b) in C++ and Fortran.

Usage: knc-range-version.py STAGE DRIVER... (the C driver with its -B and --sysroot options).
Also builds the abort-order program for the card into STAGE (a k1om binary cannot run on the host).
"""
import re
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

SHARED = Path(__file__).resolve().parents[2].parent / '_shared'
HEADERS = max(SHARED.glob('gcc-knc-16.2.0-[0-9]*/k1om-mpss-linux/include/c++/16.2.0'), key=lambda p: (len(str(p)), str(p)))

CXX_ASSERT = r'''#include <cassert>
#include <vector>
template <typename T> class Matrix {
  std::vector<T> data_;
  int at (int i, int j) const { assert (i >= 0 && i < nx); assert (j >= 0 && j < ny); return i * ny + j; }
public:
  int nx, ny;
  T &operator() (int i, int j) { return data_[at (i, j)]; }
  const T &operator() (int i, int j) const { return data_[at (i, j)]; }
};
void evolve (Matrix<double> &u, const Matrix<double> &v, double c)
{
  for (int i = 1; i < u.nx - 1; i++)
    for (int j = 1; j < u.ny - 1; j++)
      u(i, j) = v(i, j) + c * (v(i + 1, j) + v(i - 1, j) + v(i, j + 1) + v(i, j - 1) - 4.0 * v(i, j));
}
'''
CXX_MINPLUS = r'''#include <climits>
#include <vector>
void relax (std::vector<std::vector<int> > &d)
{
  for (std::size_t k = 0; k < d.size (); k++)
    for (std::size_t i = 0; i < d.size (); i++)
      for (std::size_t j = 0; j < d.size (); j++)
        if (d[i][k] != INT_MAX && d[k][j] != INT_MAX && d[i][k] + d[k][j] < d[i][j])
          d[i][j] = d[i][k] + d[k][j];
}
'''
F_BOUNDS = '''subroutine smooth (u, v, n)
  integer, intent(in) :: n
  real(8), intent(inout) :: u(:)
  real(8), intent(in) :: v(:)
  integer :: i
  do i = 2, n - 1
    u(i) = 0.5d0 * (v(i - 1) + v(i + 1))
  end do
end subroutine smooth
'''
F_MINPLUS = '''subroutine relax (d, n, k)
  integer, intent(in) :: n, k
  integer, intent(inout) :: d(n, n)
  integer :: i, j
  do j = 1, n
    do i = 1, n
      d(i, j) = min (d(i, j), d(i, k) + d(k, j))
    end do
  end do
end subroutine relax
'''
# The exit fires at j == 37 of 64: the original loop runs, so 37 stores precede the abort.
ABORT_ORDER = r'''#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <unistd.h>
static int out[64];
static void stop (int sig)
{
  int n = 0;
  for (int j = 0; j < 64; j++)
    n += out[j] != 0;
  printf ("abort after %d stores\n", n);
  fflush (stdout);
  _exit (sig == SIGABRT ? 0 : 1);
}
__attribute__ ((noinline)) void fill (int *a, int n, int lim)
{
  for (int j = 0; j < n; j++)
    {
      if (j >= lim)
        abort ();
      a[j] = 3 * j + 1;
    }
}
int main (int argc, char **argv)
{
  signal (SIGABRT, stop);
  fill (out, 64, argc > 1 ? atoi (argv[1]) : 37);
  printf ("no abort\n");
  return 1;
}
'''
# A min-plus loop counts two main vector loops: head may vectorize one behind an overlap check that always fails.
EXITCALL_C = '''#include <stdlib.h>
int g_bad;
__attribute__ ((noinline)) static void check (int i) { if (g_bad) exit (3); }
void f (long *a, int n, int *p)
{
  for (int i = 0; i < n; i++)
    {
      check (i);
      if (i >= *p)
        abort ();
      a[i] = i;
    }
}
'''
EXITCALL_CXX = '''#include <cstdlib>
#include <vector>
int g_bad;
__attribute__ ((noinline)) static void validate (const std::vector<double> *pv) noexcept
{
  if (!pv || g_bad)
    std::exit (3);
}
void scale (double *out, const std::vector<double> *pv, int n)
{
  for (int i = 0; i < n; i++)
    {
      validate (pv);
      out[i] = 2.0 * (*pv)[i];
    }
}
'''
EXITCALL_F = '''module m
  type t
    integer :: n
  end type t
contains
  subroutine check (q)
    !GCC$ ATTRIBUTES NOINLINE :: check
    type(t), pointer :: q
    if (.not. associated (q)) stop 3
  end subroutine check
  subroutine fill (a, q, n)
    real(8), intent(inout) :: a(:)
    type(t), pointer :: q
    integer, intent(in) :: n
    integer :: i
    do i = 1, n
      call check (q)
      if (i > q%n) error stop 4
      a(i) = 1.0d0
    end do
  end subroutine fill
end module m
'''
LATTICE_C = '''#include <string.h>
void half (short *s, int k, int lo, int hi)
{
  for (int j = lo; j < hi; j += 2)
    {
      int v, w;
      memcpy (&v, s + k, 4);
      memcpy (&w, s + j, 4);
      w += v;
      memcpy (s + j, &w, 4);
    }
}
'''
EXIT_USES_IV_C = '''#include <stdio.h>
#include <stdlib.h>
void fill (long *a, int n, int lim)
{
  for (int j = 0; j < n; j++)
    {
      if (j >= lim)
        {
          printf ("bad %d\\n", j);
          abort ();
        }
      a[j] = 5 * j + 2;
    }
}
'''
CASES = [  # name, source, extension, driver, options, (line, message, times) that must appear
    ('assert-vector', CXX_ASSERT, '.cc', 'xg++', [], [(14, 'loop versioned on a range check', 1),
                                                      (14, 'loop vectorized using', 1)]),
    ('minplus-vector', CXX_MINPLUS, '.cc', 'xg++', [], [(7, 'loop split at the iteration', 1),
                                                        (7, 'loop vectorized using', 2)]),
    ('bounds-fortran', F_BOUNDS, '.f90', 'gfortran', ['-fcheck=bounds'],
     [(6, 'loop versioned on a range check', 1), (6, 'loop vectorized using', 1)]),
    ('minplus-fortran', F_MINPLUS, '.f90', 'gfortran', [], [(6, 'loop split at the iteration', 1),
                                                           (6, 'loop vectorized using', 2)]),
    ('abort-order', ABORT_ORDER, '.c', None, [], [(17, 'loop versioned on a range check', 1)]),
    # Negatives: a call that may exit runs before the load, so the load cannot move before the loop.
    ('exitcall-c', EXITCALL_C, '.c', None, [], [(6, 'loop versioned on a range check', 0)]),
    ('exitcall-cxx', EXITCALL_CXX, '.cc', 'xg++', ['-D_GLIBCXX_ASSERTIONS'],
     [(11, 'loop versioned on a range check', 0)]),
    ('exitcall-fortran', EXITCALL_F, '.f90', 'gfortran', [], [(16, 'loop versioned on a range check', 0)]),
    # Negative: j steps by 2 shorts, so for an odd k two stores each write half of the loaded int.
    ('lattice-c', LATTICE_C, '.c', None, [], [(4, 'loop split at the iteration', 0)]),
    # The exit blocks use the IV: with -fchecking no ICE, and no undefined (default-def) index.
    ('exit-uses-iv-c', EXIT_USES_IV_C, '.c', None, ['-fchecking'],
     [(5, 'loop versioned on a range check', 1)], r'printf \([^;]*\(D\)'),
    ('exit-uses-iv-fortran', F_BOUNDS, '.f90', 'gfortran', ['-fcheck=bounds', '-fchecking'],
     [(6, 'loop versioned on a range check', 1)], r'_gfortran_runtime_error_at \([^;]*\(D\)'),
]


def main():
    stage, driver = Path(sys.argv[1]), sys.argv[2:]
    failures = []
    with TemporaryDirectory() as tmp:
        for name, text, ext, tool, options, wanted, *forbidden in CASES:
            source = Path(tmp) / (name + ext)
            source.write_text(text)
            command = list(driver)
            if tool:
                command[0] = str(Path(driver[0]).with_name(tool + Path(driver[0]).suffix))
            if tool == 'xg++':
                options = options + ['-nostdinc++'] + [
                    arg for d in (HEADERS, HEADERS / 'k1om-mpss-linux') for arg in ('-isystem', str(d))]
            output = stage / (name + '.mic') if name == 'abort-order' else Path(tmp) / (name + '.s')
            mode = ['-o', output] if name == 'abort-order' else ['-S', '-o', output]
            if forbidden:
                options = options + ['-fdump-tree-optimized']
            result = subprocess.run(command + ['-O2', '-mphinix', '-fno-tree-parallelize-loops',
                                               '-fopt-info-optimized', *options, '-J', tmp, source, *mode],
                                    cwd=tmp, text=True, capture_output=True)
            text_out = result.stdout + result.stderr
            if result.returncode:
                failures.append(name + ': compile failed: ' + text_out[-800:])
                continue
            for line, message, times in wanted:
                found = len(re.findall(r'%s:%d:\d+: optimized: %s' % (re.escape(source.name), line, message), text_out))
                if times > found:
                    failures.append('%s:%d: missing "%s" x%d' % (name, line, message, times))
                if not times and found:
                    failures.append('%s:%d: unexpected "%s"' % (name, line, message))
            for pattern in forbidden:
                dumps = list(Path(tmp).glob(name + '*.optimized'))
                if not dumps or any(re.search(pattern, d.read_text()) for d in dumps):
                    failures.append('%s: optimized dump %s /%s/' % (name, 'missing' if not dumps else 'has', pattern))
    print('\n'.join(failures) or 'ok')
    return 1 if failures else 0


if __name__ == '__main__':
    sys.exit(main())
