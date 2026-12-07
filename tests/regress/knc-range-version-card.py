"""S16-289 card correctness program for the lrangever pass (exit-check versioning and alias-point split).

Usage: knc-range-version-card.py STAGE CC CXX FC   (each driver one quoted command, e.g. with -B)
Builds STAGE/rv-check.mic and STAGE/rv-check.sh. Every kernel is compiled twice, with the pass
("new") and with -fdisable-tree-lrangever ("ref"); the program runs both arms of each case in a
forked child on shared memory and compares the outcome (return, exit code, signal) and every byte
the kernel may write. It prints one S289C line per case and "S289C SUMMARY pass=N fail=M".
The build also checks that the pass fired (or not) where expected in the new objects.
"""
import re
import shlex
import subprocess
import sys
from pathlib import Path

C_KERNELS = r'''#include <stdlib.h>
#include <string.h>
#define CAT2(a, b) a##b
#define CAT(a, b) CAT2 (a, b)
#define K(x) CAT (x, SFX)
extern int g_bad;
__attribute__ ((noinline)) static void check (int i) { if (g_bad) exit (3); }
__attribute__ ((noinline)) void K (relax) (int n, int *d, int i, int k)
{
  for (int j = 0; j < n; j++)
    if (d[i * n + k] + d[k * n + j] < d[i * n + j])
      d[i * n + j] = d[i * n + k] + d[k * n + j];
}
__attribute__ ((noinline)) void K (half) (short *s, int k, int lo, int hi)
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
__attribute__ ((noinline)) void K (bytes) (unsigned char *buf, int n, int k)
{
  for (int j = 0; j < n; j += 4)
    {
      unsigned v, w;
      memcpy (&v, buf + 2 * k, 4);
      memcpy (&w, buf + j, 4);
      w += v;
      memcpy (buf + j, &w, 4);
    }
}
__attribute__ ((noinline)) void K (fill) (int *a, int n, int lim)
{
  for (int j = 0; j < n; j++)
    {
      if (j >= lim)
        abort ();
      a[j] = 3 * j + 1;
    }
}
__attribute__ ((noinline)) void K (narrow) (int *a, int n, unsigned char lim)
{
  for (int j = 0; j < n; j++)
    {
      if ((unsigned char) (j + 200) >= lim)
        abort ();
      a[j] = j;
    }
}
__attribute__ ((noinline)) void K (clob) (int *a, int *lim, int n)
{
  for (int j = 0; j < n; j++)
    {
      if (j >= *lim)
        abort ();
      a[j] = 0;
    }
}
__attribute__ ((noinline)) void K (exitcall) (long *a, int n, int *p)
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
CXX_KERNELS = r'''#include <cassert>
#include <climits>
#include <vector>
#define CAT2(a, b) a##b
#define CAT(a, b) CAT2 (a, b)
#define K(x) CAT (x, SFX)
extern "C" void K (fw) (int *flat, int v)
{
  std::vector<std::vector<int>> dist (v, std::vector<int> (v));
  for (int i = 0; i < v; i++)
    for (int j = 0; j < v; j++)
      dist[i][j] = flat[i * v + j];
  for (int k = 0; k < v; k++)
    for (int i = 0; i < v; i++)
      for (int j = 0; j < v; j++)
        if (dist[i][k] != INT_MAX && dist[k][j] != INT_MAX && dist[i][k] + dist[k][j] < dist[i][j])
          dist[i][j] = dist[i][k] + dist[k][j];
  for (int i = 0; i < v; i++)
    for (int j = 0; j < v; j++)
      flat[i * v + j] = dist[i][j];
}
struct Mat
{
  std::vector<double> d;
  int nx, ny;
  Mat (int x, int y) : d (x * y), nx (x), ny (y) {}
  double &operator() (int i, int j) { assert (i >= 0 && i < nx); assert (j >= 0 && j < ny); return d[i * ny + j]; }
};
extern "C" void K (mat) (double *out, int ux, int uy, int vx, int vy)
{
  Mat u (ux, uy), v (vx, vy);
  for (int i = 0; i < vx * vy; i++)
    v.d[i] = i * 0.5;
  for (int i = 1; i < ux - 1; i++)
    for (int j = 1; j < uy - 1; j++)
      {
        u (i, j) = v (i, j - 1) + v (i, j + 1);
        out[i * uy + j] = u.d[i * uy + j];
      }
}
'''
F_KERNELS = r'''subroutine frelax_SFX (d, n, k) bind (c)
  use iso_c_binding
  integer (c_int), value :: n, k
  integer (c_int), intent (inout) :: d(n, n)
  integer :: i, j
  do j = 1, n
    do i = 1, n
      d(i, j) = min (d(i, j), d(i, k) + d(k, j))
    end do
  end do
end subroutine frelax_SFX
'''
FB_KERNELS = r'''subroutine fsmooth_SFX (u, v, m, n) bind (c)
  use iso_c_binding
  integer (c_int), value :: m, n
  real (c_double), intent (inout) :: u(m)
  real (c_double), intent (in) :: v(m)
  integer :: i
  do i = 2, n - 1
    u(i) = 0.5d0 * (v(i - 1) + v(i + 1))
  end do
end subroutine fsmooth_SFX
'''
DRIVER = r'''#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/wait.h>
#include <unistd.h>
int g_bad;
#define BOTH(r, name, args) void name##_new args; void name##_ref args;
BOTH (void, relax, (int, int *, int, int)) BOTH (void, half, (short *, int, int, int))
BOTH (void, bytes, (unsigned char *, int, int))
BOTH (void, fill, (int *, int, int)) BOTH (void, narrow, (int *, int, unsigned char))
BOTH (void, clob, (int *, int *, int)) BOTH (void, exitcall, (long *, int, int *))
BOTH (void, fw, (int *, int)) BOTH (void, mat, (double *, int, int, int, int))
BOTH (void, frelax, (int *, int, int)) BOTH (void, fsmooth, (double *, const double *, int, int))
enum { WORK = 1 << 20 };
static unsigned char *work, init[WORK], got[2][WORK];
static char err[2][4096];
static int errfd;
static int pass, fail;
static long a0, a1, a2, a3, a4;   /* case arguments */
static unsigned seed = 12345;
static int rnd (int m) { seed = seed * 1103515245u + 12345u; return (int) ((seed >> 8) % (unsigned) m); }

/* Run one arm in a child; the result is its outcome and the work area it left.  */
static int run (void (*job) (int), int arm, size_t len)
{
  memcpy (work, init, len);
  fflush (stdout);
  ftruncate (errfd, 0);
  lseek (errfd, 0, SEEK_SET);
  pid_t p = fork ();
  if (!p)
    {
      dup2 (errfd, 2);
      signal (SIGABRT, SIG_DFL);
      alarm (20);
      job (arm);
      _exit (100);
    }
  int st;
  waitpid (p, &st, 0);
  memcpy (got[arm], work, len);
  memset (err[arm], 0, sizeof err[arm]);
  pread (errfd, err[arm], sizeof err[arm] - 1, 0);
  return WIFEXITED (st) ? WEXITSTATUS (st) : 1000 + WTERMSIG (st);
}
static void compare (const char *name, void (*job) (int), size_t len)
{
  int ref = run (job, 0, len), now = run (job, 1, len);
  int same = ref == now && !memcmp (got[0], got[1], len) && !strcmp (err[0], err[1]);
  same ? pass++ : fail++;
  printf ("S289C %s %s a=%ld,%ld,%ld,%ld,%ld outcome ref=%d new=%d\n", same ? "PASS" : "FAIL", name,
          a0, a1, a2, a3, a4, ref, now);
  if (strcmp (err[0], err[1]))
    printf ("S289C   stderr differs: ref=[%.100s] new=[%.100s]\n", err[0], err[1]);
}
static void j_relax (int arm) { (arm ? relax_new : relax_ref) (a0, (int *) work, a1, a2); }
static void j_half (int arm) { (arm ? half_new : half_ref) ((short *) work, a0, a1, a2); }
static void j_bytes (int arm) { (arm ? bytes_new : bytes_ref) (work, a0, a1); }
static void j_fill (int arm) { (arm ? fill_new : fill_ref) ((int *) work, a0, a1); }
static void j_narrow (int arm) { (arm ? narrow_new : narrow_ref) ((int *) work, a0, a1); }
static void j_clob (int arm) { (arm ? clob_new : clob_ref) ((int *) work, (int *) work + a1, a0); }
static void j_exitcall (int arm)
{
  g_bad = a2;
  (arm ? exitcall_new : exitcall_ref) ((long *) work, a0, a1 ? (int *) (work + 4096) : 0);
}
static void j_fw (int arm) { (arm ? fw_new : fw_ref) ((int *) work, a0); }
static void j_mat (int arm) { (arm ? mat_new : mat_ref) ((double *) work, a0, a1, a2, a3); }
static void j_frelax (int arm) { (arm ? frelax_new : frelax_ref) ((int *) work, a0, a1); }
static void j_fsmooth (int arm)
{
  (arm ? fsmooth_new : fsmooth_ref) ((double *) work, (double *) work + 4096, a0, a1);
}
static void fill_ints (int n, int lo, int span)
{
  for (int i = 0; i < n; i++)
    ((int *) init)[i] = lo + rnd (span);
}
int main (void)
{
  work = mmap (0, WORK, PROT_READ | PROT_WRITE, MAP_SHARED | MAP_ANONYMOUS, -1, 0);
  char path[] = "/tmp/s289c-XXXXXX";
  errfd = mkstemp (path);
  unlink (path);
  /* (b) min-plus row, negative entries and diagonal: the store at H changes d[i][k].  */
  for (int n = 1; n <= 40; n += 3)
    for (int t = 0; t < 4; t++)
      {
        a0 = n; a1 = rnd (n); a2 = t == 0 ? 0 : t == 1 ? n - 1 : rnd (n); a3 = a4 = 0;
        fill_ints (n * n, -50, 100);
        compare ("relax", j_relax, n * n * 4);
      }
  /* (b) refused: odd k is off the step-2 lattice; even k is on it.  */
  for (int k = 0; k < 8; k++)
    {
      a0 = k; a1 = 0; a2 = 40; a3 = a4 = 0;
      fill_ints (64, 0, 1000);
      compare ("half", j_half, 256);
    }
  /* (b) refused: a 4-byte field at byte 2k against 4-byte words at step 4; odd k straddles two words.  */
  for (int k = 0; k < 60; k++)
    for (int c = 0; c < 3; c++)
      {
        a0 = c == 0 ? 128 : c == 1 ? 4 : (2 * k) & ~3; a1 = k; a2 = a3 = a4 = 0;
        for (int x = 0; x < 200; x++)
          init[x] = (unsigned char) rnd (256);
        compare ("bytes", j_bytes, 200);
      }
  /* (a) abort order, including the last iteration.  */
  static const int lims[] = { 0, 1, 37, 63, 64, 100 };
  for (int i = 0; i < 6; i++)
    {
      a0 = 64; a1 = lims[i]; a2 = a3 = a4 = 0;
      memset (init, 0, 256);
      compare ("fill", j_fill, 256);
    }
  /* (a) narrow compare that wraps inside the range.  */
  static const int nlim[][2] = { { 50, 255 }, { 56, 255 }, { 60, 255 }, { 10, 210 }, { 10, 205 }, { 0, 0 } };
  for (int i = 0; i < 6; i++)
    {
      a0 = nlim[i][0]; a1 = nlim[i][1]; a2 = a3 = a4 = 0;
      memset (init, 0, 256);
      compare ("narrow", j_narrow, 256);
    }
  /* (a) the exit load is clobbered by the loop's own store.  */
  for (int i = 0; i < 4; i++)
    {
      a0 = 40; a1 = 5 + 10 * i; a2 = a3 = a4 = 0;
      fill_ints (64, 20, 40);
      compare ("clob", j_clob, 256);
    }
  /* (a) a call that may exit precedes the exit load; p null or not.  */
  for (int i = 0; i < 4; i++)
    {
      a0 = 20; a1 = i & 1; a2 = i >> 1; a3 = a4 = 0;
      memset (init, 0, 8192);
      ((int *) (init + 4096))[0] = 12;
      compare ("exitcall", j_exitcall, 8192);
    }
  /* (b) C++ N5 form, negative weights included.  */
  for (int v = 1; v <= 24; v += 5)
    {
      a0 = v; a1 = a2 = a3 = a4 = 0;
      fill_ints (v * v, -3, 40);
      compare ("fw", j_fw, v * v * 4);
    }
  /* (a) C++ assert Matrix, in range and out of range.  */
  static const int ms[][4] = { { 20, 30, 20, 30 }, { 20, 30, 20, 29 }, { 20, 30, 19, 30 }, { 3, 3, 3, 3 }, { 20, 30, 20, 2 } };
  for (int i = 0; i < 5; i++)
    {
      a0 = ms[i][0]; a1 = ms[i][1]; a2 = ms[i][2]; a3 = ms[i][3]; a4 = 0;
      memset (init, 0, 8 * 600);
      compare ("mat", j_mat, 8 * 600);
    }
  /* Fortran: (b) min-plus with negative entries, (a) -fcheck=bounds in and out of range.  */
  for (int n = 1; n <= 20; n += 4)
    {
      a0 = n; a1 = 1 + rnd (n); a2 = a3 = a4 = 0;
      fill_ints (n * n, -20, 60);
      compare ("frelax", j_frelax, n * n * 4);
    }
  static const int fs[][2] = { { 40, 40 }, { 40, 41 }, { 40, 60 }, { 3, 3 }, { 1, 3 }, { 40, 2 } };
  for (int i = 0; i < 6; i++)
    {
      a0 = fs[i][0]; a1 = fs[i][1]; a2 = a3 = a4 = 0;
      for (int j = 0; j < 8192; j++)
        ((double *) init)[j] = j * 0.25;
      compare ("fsmooth", j_fsmooth, 8 * 8192);
    }
  printf ("S289C SUMMARY pass=%d fail=%d\n", pass, fail);
  return fail != 0;
}
'''
RUN = """#!/bin/sh
# S16-289 correctness: every case must agree between the arms; one RESULT line.
here=$(cd "$(dirname "$0")" && pwd)
chmod +x "$here/rv-check.mic"; ulimit -c 0
out=$("$here/rv-check.mic" 2>/dev/null); rc=$?
echo "$out"
if [ $rc -eq 0 ] && echo "$out" | grep -q '^S289C SUMMARY pass=[1-9][0-9]* fail=0$'; then
  echo "S289C RESULT PASS"
else
  echo "S289C RESULT FAIL exit=$rc"
fi
"""
# (source, needle of the loop line, message that must appear in the new arm, or must not)
EXPECT = [
    ('c', 'for (int j = 0; j < n; j++)\n    if (d[', 'loop split at the iteration', True),
    ('c', 'for (int j = lo; j < hi; j += 2)', 'loop split at the iteration', False),
    ('c', 'for (int j = 0; j < n; j += 4)', 'loop split at the iteration', False),
    ('c', 'for (int j = 0; j < n; j++)\n    {\n      if (j >= lim)', 'loop versioned on a range check', True),
    ('c', 'for (int j = 0; j < n; j++)\n    {\n      if (j >= *lim)', 'loop versioned on a range check', False),
    ('c', 'for (int i = 0; i < n; i++)\n    {\n      check (i);', 'loop versioned on a range check', False),
    ('cc', 'for (int j = 0; j < v; j++)\n        if (dist', 'loop split at the iteration', True),
    ('cc', 'for (int j = 1; j < uy - 1; j++)', 'loop versioned on a range check', True),
    ('f90', 'do i = 1, n\n      d(i, j)', 'loop split at the iteration', True),
    ('fb', 'do i = 2, n - 1', 'loop versioned on a range check', True),
]


def main():
    stage = Path(sys.argv[1])
    cc, cxx, fc = (shlex.split(arg) for arg in sys.argv[2:5])
    work = stage / 'rv-build'
    work.mkdir(parents=True, exist_ok=True)
    flags = ['-O2', '-mphinix', '-fopt-info-optimized']
    sources = {'c': C_KERNELS, 'cc': CXX_KERNELS, 'f90': F_KERNELS, 'fb': FB_KERNELS}
    tools = {'c': cc, 'cc': cxx, 'f90': fc, 'fb': fc}
    objects, info, failures = [], {}, []
    for ext, text in sources.items():
        for arm in ('new', 'ref'):
            fortran = ext in ('f90', 'fb')
            (work / arm).mkdir(exist_ok=True)
            # Same file name in both arms: assert and runtime-error texts name it.
            src = work / arm / ('kb.f90' if ext == 'fb' else 'k.' + ext)
            src.write_text(text.replace('_SFX', '_' + arm) if fortran else text)
            extra = (['-J', str(work)] + (['-fcheck=bounds'] if ext == 'fb' else [])) if fortran else ['-DSFX=_' + arm]
            if arm == 'ref':
                extra.append('-fdisable-tree-lrangever')
            obj = work / arm / (src.name + '.o')
            r = subprocess.run(tools[ext] + flags + extra + ['-c', src.name, '-o', obj.name], cwd=work / arm,
                               capture_output=True, text=True)
            if r.returncode:
                sys.exit('compile failed: %s\n%s' % (src, r.stderr[-2000:]))
            objects.append(str(obj))
            info[(ext, arm)] = r.stdout + r.stderr
    for ext, needle, message, wanted in EXPECT:
        line = sources[ext][:sources[ext].index(needle)].count('\n') + 1
        name = 'kb.f90' if ext == 'fb' else 'k.' + ext
        found = re.search(r'(?m)^%s:%d:\d+: optimized: %s' % (re.escape(name), line, message), info[(ext, 'new')])
        if bool(found) != wanted:
            failures.append('%s:%d: %s "%s"' % (name, line, 'missing' if wanted else 'unexpected', message))
        if re.search(r'(?m)^%s:%d:\d+: optimized: loop (versioned on a range|split at the)' % (re.escape(name), line),
                     info[(ext, 'ref')]):
            failures.append('%s:%d: the reference arm was transformed' % (name, line))
    driver = work / 'driver.c'
    driver.write_text(DRIVER)
    r = subprocess.run(cc + ['-O2', '-c', str(driver), '-o', str(work / 'driver.o')], capture_output=True, text=True)
    if r.returncode:
        sys.exit('driver: ' + r.stderr[-2000:])
    r = subprocess.run(fc + ['-O2', str(work / 'driver.o')] + objects
                       + ['-static-libgfortran', '-static-libgcc', '-Wl,-Bstatic', '-lstdc++', '-Wl,-Bdynamic',
                          '-o', str(stage / 'rv-check.mic')], capture_output=True, text=True)
    if r.returncode:
        sys.exit('link: ' + r.stderr[-2000:])
    with open(stage / 'rv-check.sh', 'w', newline='\n') as f:
        f.write(RUN)
    print('\n'.join(failures) or 'ok')
    return 1 if failures else 0


if __name__ == '__main__':
    sys.exit(main())
