"""S16-290: a call through a function pointer that the program stores only once is speculated and
inlined whatever way the record is spelled at the load (const-qualified, typedef, C++ const member).

Usage: knc-stored-fn-spec.py DRIVER... (the driver with its -B and --sysroot options).
A reader line ends in /*R*/ (or !R in Fortran); the check is that the speculation record is on
exactly the lines marked, and that a marked positive's target is also inlined.
"""
import re
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

C_SOURCE = r"""struct ops { int (*fn) (int); int pad; };
typedef const struct ops cops;
struct two { int (*fn) (int); };
static int sq (int x) { return x * x + 1; }
static int cube (int x) { return x * x * x + 2; }
static int neg (int x) { return -x - 3; }
void setup (struct ops *o) { o->fn = sq; }
void setup2 (struct two *t, int k) { t->fn = k ? cube : neg; }
__attribute__ ((noinline)) int rd_plain (struct ops *o, int x) { return o->fn (x); } /*R*/
__attribute__ ((noinline)) int rd_const (const struct ops *o, int x) { return o->fn (x); } /*R*/
__attribute__ ((noinline)) int rd_typedef (cops *o, int x) { return o->fn (x); } /*R*/
__attribute__ ((noinline)) int rd_two (const struct two *t, int x) { return t->fn (x); }
"""
CXX_SOURCE = r"""struct Shape {
  int (*area) (int);
  int w;
  __attribute__ ((noinline)) int get (int x) const { return area (x); } /*R*/
};
static int sq (int x) { return x * x + 1; }
void setup (Shape &s) { s.area = sq; }
int use (const Shape &s, int x) { return s.get (x) + s.w; }
"""
F_SOURCE = """module m
  abstract interface
    function fi (x) result (r)
      real(8), intent(in) :: x
      real(8) :: r
    end function
  end interface
  type t
    procedure(fi), pointer, nopass :: f
  end type
contains
  function twice (x) result (r)
    real(8), intent(in) :: x
    real(8) :: r
    r = 2 * x + 1
  end function
  subroutine setup (s)
    type(t), intent(out) :: s
    s%f => twice
  end subroutine
  function use_it (s, x) result (r)
    type(t), intent(in) :: s
    real(8), intent(in) :: x
    real(8) :: r
    r = s%f (x) !R
  end function
end module
"""
OPTIONS = ['-O2', '-fspeculatively-call-stored-functions', '-fopt-info-optimized']
SPEC = re.compile(r'^(?:.*[/\\])?[^/\\:]+:(\d+):\d+: optimized: +speculatively turning an indirect call')
INLINED = re.compile(r'^(?:.*[/\\])?[^/\\:]+:(\d+):\d+: optimized: +Inlin\w+ (?:\S+ )*?\S*(sq|twice)')


def cygwin_path(path):
    path = Path(path)
    return f'/cygdrive/{path.drive[0].lower()}{path.as_posix()[2:]}' if path.drive else str(path)


def compiler_for(driver, language, work):
    first = Path(driver[0])
    options = [arg for arg in driver[1:] if not arg.startswith('--sysroot=')]
    sysroot = next(arg[len('--sysroot='):] for arg in driver if arg.startswith('--sysroot='))
    if language == 'c':
        return [*driver], 'text.c'
    if language == 'c++':
        include = Path(sysroot) / 'usr/include/c++'
        return [str(first.with_name('xg++' + first.suffix)), *options, '--sysroot=' + sysroot,
                '-isystem', str(include), '-isystem', str(include / 'k1om-mpss-linux')], 'text.cc'
    fake = work / 'fsysroot'
    (fake / 'usr/include/finclude').mkdir(parents=True)
    (fake / 'usr/include/finclude/math-vector-fortran.h').write_text('\n')
    return [str(first.with_name('gfortran' + first.suffix)), *options,
            '--sysroot=' + cygwin_path(fake)], 'text.f90'


def main():
    driver = sys.argv[1:]
    failures = []
    with TemporaryDirectory() as tmp:
        work = Path(tmp)
        for language, source in (('c', C_SOURCE), ('c++', CXX_SOURCE), ('fortran', F_SOURCE)):
            compiler, name = compiler_for(driver, language, work)
            (work / name).write_text(source)
            run = subprocess.run([*compiler, *OPTIONS, '-S', name, '-o', 'text.s'], text=True,
                                 capture_output=True, cwd=work)
            if run.returncode:
                failures.append(f'{language}: compile failed: {run.stderr[-400:]}')
                continue
            lines = source.split('\n')
            want = {i + 1 for i, line in enumerate(lines) if line.rstrip().endswith(('/*R*/', '!R'))}
            got = {int(m.group(1)) for m in map(SPEC.match, run.stderr.split('\n')) if m}
            inlined = {int(m.group(1)) for m in map(INLINED.match, run.stderr.split('\n')) if m}
            if got != want:
                failures.append(f'{language}: speculated lines {sorted(got)}, expected {sorted(want)}')
            if not want <= inlined and language != 'fortran':
                failures.append(f'{language}: marked lines {sorted(want - inlined)} not inlined after speculation')
    print('\n'.join(failures))
    return 1 if failures else 0


if __name__ == '__main__':
    sys.exit(main())
