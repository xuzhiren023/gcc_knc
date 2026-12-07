"""Host check for S15-86: a team start that leaves pool threads off their places keeps
gomp_managed_threads equal to the threads libgomp manages.

Run with KNC_GCC_SLOT set to the lane's slot (gcc4: 4). No build and no card execution.
The lane tree's gomp_team_start runs in S15-60's host harness with 240 places (OMP_PLACES=threads on
the card) and OMP_PROC_BIND=spread, in the order of S15-85's probe: 16 threads, 240, 16, then 60 twice.
The 60-thread team after 16 finds old threads on places it does not use (affinity_count > 0). If the
count goes wrong there, every later wait in libgomp sees more managed threads than CPUs (wait.h,
do_spin) and spins only the throttled count before it sleeps in the kernel.
"""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_s15_60 as h                                 # noqa: E402

MAIN = r'''
int
main (void)
{
  static unsigned place[MAXT];
  static int id[MAXT];
  static const unsigned order[] = { 16, 240, 16, 60, 60 };
  unsigned k, bad = 0;

  master.thread_pool = &the_pool;
  master.ts.place_partition_off = 0;
  master.ts.place_partition_len = NPLACES;
  for (k = 0; k < sizeof order / sizeof order[0]; k++)
    {
      region (order[k], place, id);
      /* The harness starts the count at 0, not 1: the threads besides the master.  */
      printf ("S15-86 team=%u managed=%ld want=%u\n", order[k], gomp_managed_threads, order[k] - 1);
      bad += gomp_managed_threads != (long) order[k] - 1;
    }
  return bad != 0;
}
'''


class ManagedThreadsCount(unittest.TestCase):
    def test_spread_240_places_16_240_16_60_60(self):
        harness = h.HARNESS.replace('#define NPLACES 60', '#define NPLACES 240')
        harness = harness[:harness.index('int\nmain (void)')] + MAIN
        source = harness.replace('@KNC_HOOKS@', h.knc_hooks()).replace('@TEAM_START@', h.team_start_source())
        with tempfile.TemporaryDirectory(dir=os.environ.get('TMPDIR')) as tmp:
            src = Path(tmp) / 'team_host.c'
            exe = Path(tmp) / 'team_host.exe'
            src.write_text(source)
            subprocess.run([str(h.CYGWIN / 'gcc'), '-O1', '-w', str(src), '-o', str(exe)], env=h.env(), check=True)
            result = subprocess.run([str(exe)], env=h.env(), text=True, stdout=subprocess.PIPE, timeout=60)
        print(result.stdout)
        self.assertEqual(result.returncode, 0, result.stdout[-2000:])


if __name__ == '__main__':
    unittest.main()
