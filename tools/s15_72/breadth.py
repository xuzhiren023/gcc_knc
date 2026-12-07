"""S15-72 breadth builds: S15-62's dlsoda-time (ODEPACK) with slot 1's build tree at -O2 -march=knc.
Breadth check only, never tuned on.  Cygwin python3 from the worktree root:
  python3 tools/s15_72/breadth.py TAG [FLAG...]   (TAG: head before the change, fix or tN after it;
  FLAGs follow -O2 -march=knc, e.g. --param=vect-masked-epilogue-min-niters=4)
Needs .work/_shared/S15-72/wrap/bin (wrappers that run the build tree), or S1572_CC_BIN set to an
installed prefix's bin/, and S15-62's sources."""
import os, shutil, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
PROJECT = ROOT.parent.parent if ROOT.parent.name == '.work' else ROOT
sys.path.insert(0, str(PROJECT / 'tools'))
import s15_62 as m
S72 = PROJECT / '.work/_shared/S15-72'
tag = sys.argv[1]
TC = PROJECT / '.work/_shared/toolchain'
os.environ['PATH'] = os.pathsep.join([str(TC / 'cross/bin'), str(TC / 'cygwin/bin'), os.environ['PATH']])
m.KNC_BIN = Path(os.environ['S1572_CC_BIN']) if 'S1572_CC_BIN' in os.environ else S72 / 'wrap/bin'
m.OUT = S72 / 'breadth'
name = 'knc-%s-O2' % tag
m.CONFIGS[name] = dict(compiler='knc', flags=['-O2', '-march=knc'] + sys.argv[2:], tag=tag)
r = m.build_one('dlsoda-time', name)
print(name, r['status'], r.get('reason', ''))
if r['status'] != 'built':
    sys.exit(1)
card = S72 / 'card'
shutil.copyfile(m.OUT / 'build' / tag / 'dlsoda-time/program', card / ('dlsoda-time.' + tag))
(card / ('dlsoda-time.' + tag)).chmod(0o755)
for f in ('s62run', 'driver.sh'):
    shutil.copyfile(PROJECT / '.work/_shared/S15-62/card' / f, card / f)
    (card / f).chmod(0o755)
shutil.copyfile(PROJECT / '.work/_shared/S15-62/diag/files/dlsoda-time.d', card / 'dlsoda-time.d')
(card / 'dlsoda-time.d').chmod(0o755)
