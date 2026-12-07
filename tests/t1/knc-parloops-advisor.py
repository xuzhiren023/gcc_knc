"""S16-269: the advisor's JSON records match its -fopt-info text, and records never change code.

Usage: knc-parloops-advisor.py ASSEMBLER DRIVER... (the driver with its -B and --sysroot options).
"""
import argparse
import gzip
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PROJECT = ROOT.parent.parent if ROOT.parent.name == '.work' else ROOT
CORPUS = (PROJECT / '.work/_shared/S16-126/src/llama2c/llama2.c-350e04fe35433e6d2941dce5a1f53308f87058eb'
          '/llama2.c-350e04fe35433e6d2941dce5a1f53308f87058eb/run.c')
OPTIONS = ['-mphinix', '-mknc-card=7120']
TEXT = re.compile(r'^.*knc-parloops-advisor\.c:(\d+):\d+: (missed|optimized): '
                  r'(loop (?:stays serial|parallelized): .*)$', re.M)


def records(directory):
    """(line, kind, message) of every advisor record in the saved optimization records."""
    found = []
    for path in Path(directory).glob('*.opt-record.json.gz'):
        with gzip.open(path, 'rt', encoding='utf-8') as stream:
            _, _, entries = json.load(stream)
        stack = list(entries)
        while stack:
            entry = stack.pop()
            stack.extend(entry.get('children', []))
            text = ''.join(part if isinstance(part, str) else next(iter(part.values()))
                           for part in entry.get('message', []))
            if text.startswith(('loop stays serial: ', 'loop parallelized: ')):
                kind = {'failure': 'missed', 'success': 'optimized'}[entry['kind']]
                found.append((entry['location']['line'], kind, text.rstrip('\n')))
    return found


def check_records(driver, work):
    source = HERE / 'knc-parloops-advisor.c'
    # Relative outputs: a Cygwin cc1 does not treat C:/ paths as absolute for its records.
    text = subprocess.run([*driver, *OPTIONS, '-fopt-info-loop-missed-optimized', '-S', source,
                           '-o', 'text.s'], text=True, capture_output=True, check=True, cwd=work).stderr
    shown = sorted((int(line), kind, message) for line, kind, message in TEXT.findall(text))
    subprocess.run([*driver, *OPTIONS, '-fsave-optimization-record', '-S', source, '-o', 'json.s'],
                   check=True, cwd=work)
    saved = sorted(records(work))
    failures = []
    if not shown:
        failures.append('no advisor records in the -fopt-info text')
    if shown != saved:
        failures.append(f'JSON records differ from the text: text {shown}, JSON {saved}')
    serial = [line for line, kind, _ in saved if kind == 'missed']
    if len(serial) != len(set(serial)):
        failures.append(f'a loop got more than one serial record: {serial}')
    for line, kind, message in saved:
        if kind == 'missed' and not re.fullmatch(r'loop stays serial: why: [^;]+; form: [^;(]+( \([^)]*\))?(; work: about \d+ ns per call)?',
                                                 message):
            failures.append(f'line {line}: record lacks the why/form fields: {message}')
    return failures


# S16-288: advice text on C, C++ and Fortran programs written the way their users write them.
C_SOURCE = r"""typedef unsigned long u64;
struct K { double last; double arr[8]; };
struct K gk;
static inline u64 mx (u64 x) { x ^= x >> 33; x *= 0xff51afd7ed558ccdUL; return x ^ (x >> 29); }
double fold_ok (int n, const double *a, const int *c) { double s = 0; for (int i = 0; i < n; i++) if (c[i] > 0) s += a[i]; return s; }
double fold_mul (int n, const double *a) { double s = 0; for (int i = 0; i < n; i++) s = s * (s + 1) + a[i]; return s; }
double fold_sub (int n, const double *a) { double s = 0.5; for (int i = 0; i < n; i++) s = s - s * s * a[i]; return s; }
double fold_max (int n, const double *a) { double m = 1; for (int i = 0; i < n; i++) m = __builtin_fmax (m, m * a[i]); return m; }
void iv_ok (int n, int *a) { for (int i = 0; i < n; i++) a[i + 1] = a[i] * 3; }
void iv_alias (int n, int *p) { int *q = p + 3; for (int i = 0; i < n; i++) q[i + 1] = q[i] * 3; }
void iv_local (int n, double *a) { for (int i = 1; i < n; i++) { double *r = a + i; *r = r[-1] * 0.5; } }
void sz_char (int n, char *buf) { for (int i = 0; i < n; i++) ((int *) buf)[i + 1] = ((int *) buf)[i] * 5; }
void sz_view (int n, double *d) { for (int i = 0; i < n; i++) ((float *) d)[i + 1] = ((float *) d)[i] * 3; }
void sz_field (int n, const double *restrict a, double *restrict out, char *restrict c) { for (int i = 0; i < n; i++) { ((struct K *) (c + 8))->last = a[i] * 2; out[i] = ((struct K *) (c + 8))->last + 1; } }
void sz_global (int n, const double *restrict a, double *restrict out) { for (int i = 0; i < n; i++) { gk.arr[2] = a[i] * 2; out[i] = gk.arr[2] + 1; } }
void deref (int n, const double *restrict a, double *restrict out, double *restrict p) { for (int i = 0; i < n; i++) { *p = a[i] * 2; out[i] = *p + 1; } }
void copy_3x10 (double (*restrict a)[10], const double (*restrict b)[10])
{
  for (int i = 0; i < 3; i++)
    for (int j = 0; j < 10; j++)
      a[i][j] = b[i][j] + 1;
}
void jam (int n, double (*a)[64])
{
  for (int i = 1; i < n; i++)
    for (int j = 0; j < 64; j++)
      a[i][j] = a[i - 1][j] * 0.5;
}
void unsw (long n, int flag, u64 *restrict a, u64 *restrict c) { u64 ctr = 7; for (long i = 0; i < n; i++) { ctr += 3; c[i] = a[i]; if (flag) a[i + 1] = mx (ctr); } }
"""
CXX_SOURCE = r"""#include <vector>
#include <array>
struct P { double x, y; };
struct Q { P p[1000]; };
void vec_idx (std::vector<double> &v, int n) { for (int i = 1; i < n; i++) v[i] = v[i - 1] * 0.5; }
void vec_ptr (std::vector<double> &v, int n) { double *d = v.data (); for (int i = 1; i < n; i++) d[i] = d[i - 1] * 0.5; }
void vec_pts (std::vector<P> &v, int n) { for (int i = 1; i < n; i++) v[i].y = v[i - 1].y * 0.5; }
void arr_idx (std::array<double, 100000> &a, int n) { for (int i = 1; i < n; i++) a[i] = a[i - 1] * 0.5; }
void ref_field (Q &q, int n) { for (int i = 1; i < n; i++) q.p[i].x = q.p[i - 1].x * 0.5; }
void ref_store (double &r, const double *a, int n) { for (int i = 0; i < n; i++) { r = a[i] * 2; } }
void iter_walk (std::vector<double> &v) { for (auto p = v.begin () + 1; p != v.end (); ++p) *p = p[-1] * 0.5; }
"""
F_SOURCE = """module m
  type pt
    real(8) :: x, y
  end type
  type box
    real(8), allocatable :: v(:)
    type(pt) :: p(100000)
    real(8) :: last
  end type
contains
  subroutine shape_n (a, n)
    integer :: n, i
    real(8) :: a(n)
    do i = 2, n
      a(i) = a(i - 1) * 0.5d0
    end do
  end subroutine
  subroutine assumed (a)
    real(8) :: a(:)
    integer :: i
    do i = 2, size (a)
      a(i) = a(i - 1) * 0.5d0
    end do
  end subroutine
  subroutine ptr_arr (a, n)
    integer :: n, i
    real(8), pointer :: a(:)
    do i = 2, n
      a(i) = a(i - 1) * 0.5d0
    end do
  end subroutine
  subroutine elems (p, n)
    type(pt) :: p(:)
    integer :: n, i
    do i = 2, n
      p(i)%x = p(i - 1)%x * 0.5d0
    end do
  end subroutine
  subroutine alloc_comp (b, n)
    type(box) :: b
    integer :: n, i
    do i = 2, n
      b%v(i) = b%v(i - 1) * 0.5d0
    end do
  end subroutine
  subroutine copy16 (a, b)
    real(8), intent(out) :: a(16, 4)
    real(8), intent(in) :: b(16, 4)
    integer :: i, j
    do i = 1, 4
      do j = 1, 16
        a(j, i) = b(j, i) + 1
      end do
    end do
  end subroutine
end module
"""
# (function, regexes the loop's records must match, regexes they must not match, loops in it)
EXPECT = {
    'c': [
        ('fold_ok', [r'form: ordered fold'], [], 1),
        ('fold_mul', [r'form: none'], [r'ordered fold'], 1),
        ('fold_sub', [r'form: none'], [r'ordered fold'], 1),
        ('fold_max', [r'form: none'], [r'ordered fold'], 1),
        ('iv_ok', [r'memory a\[i \+ 1\] and a\[i\]'], [], 1),
        ('iv_alias', [r'memory q\[\.\.\.\] and q\[\.\.\.\] \(distance 1'], [r'q\[i'], 1),
        ('iv_local', [r'distance 1'], [r'r\[i'], 1),
        ('sz_char', [r'\(\(int \*\) buf\)'], [r'buf\[\.\.\.\]'], 1),
        ('sz_view', [r'\(\(float \*\) d\)'], [r'\bd\[\.\.\.\]'], 1),
        ('sz_field', [r'\(\(struct K \*\) c\)'], [r'\bc\[\.\.\.\]'], 1),
        ('sz_global', [r'memory gk\.arr\[\.\.\.\] receives'], [r'&gk'], 1),
        ('deref', [r'memory \*p receives'], [r'\bp\[\.\.\.\]'], 1),
        ('copy_3x10', [], [], 2),
        ('jam', [], [], 2),
        ('unsw', [], [], 1),
    ],
    'c++': [
        ('vec_idx', [r'memory v\[\.\.\.\] and v\[\.\.\.\]'], [r'computed in the loop'], 1),
        ('vec_ptr', [r'memory (d|v)\['], [r'computed in the loop'], 1),
        ('vec_pts', [r'memory v\[\.\.\.\]\.y and v\[\.\.\.\]\.y'], [r'computed in the loop'], 1),
        ('arr_idx', [r'memory a\[\.\.\.\] and a\[\.\.\.\]'], [r'_M_elems', r'\]\['], 1),
        ('ref_field', [r'memory q\.p\[\.\.\.\]\.x'], [r'->'], 1),
        ('ref_store', [r'memory r and a\['], [r'\br\['], 1),
        ('iter_walk', [r'computed in the loop'], [], 1),
    ],
    'fortran': [
        ('shape_n', [r'memory a\(\.\.\.\) and a\(\.\.\.\)'], [r'\['], 1),
        ('assumed', [r'memory a\(\.\.\.\) and a\(\.\.\.\)'], [r'\[|data'], 1),
        ('ptr_arr', [r'memory a\(\.\.\.\) and a\(\.\.\.\)'], [r'\[|data'], 1),
        ('elems', [r'memory p\(\.\.\.\)%x and p\(\.\.\.\)%x'], [r'\[|data|\*'], 1),
        ('alloc_comp', [r'memory b%v\(\.\.\.\) and b%v\(\.\.\.\)'], [r'\[|data|\*|->'], 1),
        ('copy16', [], [r'distance \d'], 2),
    ],
}
RECORD = re.compile(r'^(?:.*[/\\])?[^/\\:]+:(\d+):\d+: (missed|optimized): (loop (?:stays serial|parallelized): .*)$', re.M)


def cygwin_path(path):
    path = Path(path)
    return f'/cygdrive/{path.drive[0].lower()}{path.as_posix()[2:]}' if path.drive else str(path)


def text_driver(driver, language, work):
    """The driver for LANGUAGE next to the C driver, and its source file name."""
    first = Path(driver[0])
    options = [arg for arg in driver[1:] if not arg.startswith('--sysroot=')]
    sysroot = next(arg[len('--sysroot='):] for arg in driver if arg.startswith('--sysroot='))
    if language == 'c':
        return [*driver], 'text.c'
    if language == 'c++':
        include = Path(sysroot) / 'usr/include/c++'
        return [str(first.with_name('xg++' + first.suffix)), *options, '--sysroot=' + sysroot,
                '-isystem', str(include), '-isystem', str(include / 'k1om-mpss-linux')], 'text.cc'
    # This sysroot has no Fortran pre-include header: an empty one stands in.
    fake = work / 'fsysroot'
    (fake / 'usr/include/finclude').mkdir(parents=True)
    (fake / 'usr/include/finclude/math-vector-fortran.h').write_text('\n')
    return [str(first.with_name('gfortran' + first.suffix)), *options,
            '--sysroot=' + cygwin_path(fake)], 'text.f90'


def check_text(driver, work):
    """S16-288: fold, naming, element-size, Fortran, C++ and one-record-per-loop text rules."""
    failures = []
    sources = {'c': C_SOURCE, 'c++': CXX_SOURCE, 'fortran': F_SOURCE}
    for language, source in sources.items():
        compiler, name = text_driver(driver, language, work)
        (work / name).write_text(source)
        run = subprocess.run([*compiler, *OPTIONS, '-fopt-info-loop-missed-optimized', '-S', name, '-o', 'text.s'],
                             text=True, capture_output=True, cwd=work)
        if run.returncode:
            failures.append(f'{language}: compile failed: {run.stderr[-400:]}')
            continue
        lines = source.split('\n')
        starts = []
        for function, _, _, _ in EXPECT[language]:
            pattern = re.compile((r'\bsubroutine ' if language == 'fortran' else r'\b') + function + r'\b')
            starts.append((next(i + 1 for i, line in enumerate(lines) if pattern.search(line)), function))
        found = {function: [] for function in [f for _, f in starts]}
        by_line = {}
        for line, kind, message in RECORD.findall(run.stderr):
            line = int(line)
            by_line.setdefault(line, []).append((kind, message))
            function = max(((at, f) for at, f in starts if at <= line), default=(0, None))[1]
            if function:
                found[function].append(message)
        for line, entries in by_line.items():
            kinds = [kind for kind, _ in entries]
            if len({k for k in kinds}) > 1 or kinds.count('missed') > 1:
                failures.append(f'{language} line {line}: more than one record for one loop: {entries}')
        end = next((i + 1 for i, line in enumerate(lines) if line.startswith('end module')), 0)
        if end and end in by_line:
            failures.append(f'{language} line {end}: a record on a compiler-generated procedure: {by_line[end]}')
        for function, must, never, loops in EXPECT[language]:
            records = found[function]
            joined = ' | '.join(records)
            if not records:
                failures.append(f'{language} {function}: no advisor record')
            if len(records) > loops:
                failures.append(f'{language} {function}: {len(records)} records for {loops} source loops: {joined}')
            for pattern in must:
                if not re.search(pattern, joined):
                    failures.append(f'{language} {function}: missing /{pattern}/ in: {joined}')
            for pattern in never:
                if re.search(pattern, joined):
                    failures.append(f'{language} {function}: unwanted /{pattern}/ in: {joined}')
            if 'at line 0' in joined:
                failures.append(f'{language} {function}: enclosing loop at line 0: {joined}')
    return failures


def check_identity(assembler, driver, work):
    if not CORPUS.is_file():
        return [f'missing corpus program {CORPUS}']
    # The advisor runs when dumps are on or the driver hands cc1 a PHINIX summary file, so
    # the plain arm runs the driver's cc1 command without the driver: no summary, no advisor.
    lines = subprocess.run([*driver, *OPTIONS, '-S', CORPUS, '-o', 'plain.s', '-###'], text=True,
                           capture_output=True, check=True, cwd=work).stderr.splitlines()
    cc1 = shlex.split(next(line for line in lines if re.search(r'[/\\]cc1(\.exe)?"? ', line)))
    alone = {k: v for k, v in os.environ.items() if k not in ('COLLECT_GCC', 'GCC_KNC_PHINIX_SUMMARY_FILE')}
    subprocess.run(cc1, check=True, cwd=work, env=alone)
    subprocess.run([*driver, *OPTIONS, '-fopt-info-loop-all=run.opt', '-fsave-optimization-record', '-S',
                    CORPUS, '-o', 'records.s'], check=True, cwd=work)
    images = []
    for arm in ('plain', 'records'):
        subprocess.run([assembler, '--march=k1om', f'{arm}.s', '-o', f'{arm}.o'], check=True, cwd=work)
        images.append((work / f'{arm}.o').read_bytes())
    failures = []
    if 'loop stays serial' not in (work / 'run.opt').read_text(errors='replace'):
        failures.append('run.c produced no advisor record, so the identity check is vacuous')
    if images[0] != images[1]:
        failures.append('object code of llama2c run.c differs between advisor off and advisor on with records')
    return failures


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('assembler')
    parser.add_argument('driver', nargs=argparse.REMAINDER)
    args = parser.parse_args()
    with TemporaryDirectory() as directory:
        work = Path(directory)
        failures = (check_records(args.driver, work) + check_text(args.driver, work)
                    + check_identity(args.assembler, args.driver, work))
    for failure in failures:
        print('FAIL', failure)
    return 1 if failures else 0


if __name__ == '__main__':
    sys.exit(main())
