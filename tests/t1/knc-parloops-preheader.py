"""S16-291: -O2 -mphinix on a constructor that fills two vectors and seeds a Mersenne twister, with a
throwing path that builds a message in an ostringstream, must compile (it died in loop_preheader_edge
when the ranger asked scalar evolution about the loops of the priced copy; the C form is the same shape without EH). Both forms must also carry a knc_parallel copy.

Usage: knc-parloops-preheader.py DRIVER... (the driver with its -B and --sysroot options).
"""
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

CXX_SOURCE = r"""#include <vector>
#include <random>
#include <string>
#include <sstream>
struct Err { Err (const std::string &f, const std::string &fn, const std::string &m); };
struct Clubs {
  Clubs (unsigned long dc, unsigned long tc, unsigned long seed)
  : tc_ (tc), dc_ (dc), b_ (tc, 0), w_ (tc, 0), g_ (seed) {
    if (tc_ < dc_) { std::ostringstream s; throw Err ("f", "g", s.str ()); }
  }
  unsigned long tc_, dc_;
  std::vector<unsigned long> b_, w_;
  std::mt19937 g_;
};
Clubs *mk (unsigned long a, unsigned long b, unsigned long s) { return new Clubs (a, b, s); }
"""
C_SOURCE = r"""#include <stdlib.h>
#include <string.h>
struct C { unsigned long tc, dc; unsigned long *b, *w; unsigned long mt[624]; unsigned long idx; };
void err (const char *);
void init (struct C *c, unsigned long dc, unsigned long tc, unsigned long seed)
{
  c->tc = tc; c->dc = dc;
  c->b = malloc (tc * sizeof *c->b);
  for (unsigned long i = 0; i < tc; i++) c->b[i] = 0;
  c->w = malloc (tc * sizeof *c->w);
  for (unsigned long i = 0; i < tc; i++) c->w[i] = 0;
  c->mt[0] = seed & 0xffffffffUL;
  for (unsigned long i = 1; i < 624; i++)
    c->mt[i] = (1812433253UL * (c->mt[i-1] ^ (c->mt[i-1] >> 30)) + i) & 0xffffffffUL;
  c->idx = 624;
  if (tc < dc) { char buf[64]; strcpy (buf, "f"); err (buf); }
}
"""
OPTIONS = ['-O2', '-march=knc', '-mphinix', '-fPIC']


def main():
    driver = sys.argv[1:]
    first = Path(driver[0])
    options = [arg for arg in driver[1:] if not arg.startswith('--sysroot=')]
    sysroot = next(arg[len('--sysroot='):] for arg in driver if arg.startswith('--sysroot='))
    include = Path(sysroot) / 'usr/include/c++'
    cxx = [str(first.with_name('xg++' + first.suffix)), *options, '-std=c++17', '--sysroot=' + sysroot,
           '-isystem', str(include), '-isystem', str(include / 'k1om-mpss-linux')]
    failures = []
    with TemporaryDirectory() as tmp:
        for name, source, compiler in (('text.cc', CXX_SOURCE, cxx), ('text.c', C_SOURCE, [*driver])):
            (Path(tmp) / name).write_text(source)
            run = subprocess.run([*compiler, *OPTIONS, '-S', name, '-o', name + '.s'], text=True,
                                 capture_output=True, cwd=tmp)
            if run.returncode or 'internal compiler error' in run.stderr:
                failures.append(name + ': compile failed: ' + run.stderr[:400])
            elif 'knc_parallel' not in (Path(tmp) / (name + '.s')).read_text():
                failures.append(name + ': no knc_parallel copy in the asm')
    print('\n'.join(failures))
    return 1 if failures else 0


if __name__ == '__main__':
    sys.exit(main())
