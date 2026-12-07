"""S15-72 reproducer builds for the card.  Run with the Cygwin python3 from the worktree root:
  python3 tools/s15_72/stage.py TAG COMPILER_DIR VARIANT...   (VARIANT = name:flag,flag or name:)
COMPILER_DIR is a GCC build's gcc/ directory (xgcc -B) or an installed prefix's bin/.
Writes .work/_shared/S15-72/card/s1572-TAG-NAME and refreshes run.sh, plan and s1572.list.
S1572_SET=name writes plan-name and name.list with this TAG's builds only, plus the existing
builds named in S1572_WITH (comma-separated, e.g. s1572-base-O2,s1572-base-novec)."""
import os, subprocess, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
PROJECT = ROOT.parent.parent if ROOT.parent.name == '.work' else ROOT
CARD = PROJECT / '.work/_shared/S15-72/card'
SRC = Path(__file__).resolve().parent
TC = PROJECT / '.work/_shared/toolchain'
SYSROOT = TC / 'sysroot'

def cc(cdir):
    cdir = Path(cdir)
    if (cdir / 'xgcc.exe').exists() or (cdir / 'xgcc').exists():
        return [str(cdir / 'xgcc'), '-B' + str(cdir) + '/']
    return [str(cdir / 'k1om-mpss-linux-gcc')]

def main():
    tag, cdir, variants = sys.argv[1], sys.argv[2], sys.argv[3:]
    CARD.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ, PATH=os.pathsep.join([str(TC / 'cross/bin'), str(TC / 'cygwin/bin'), os.environ['PATH']]))
    base = cc(cdir) + ['--sysroot=' + str(SYSROOT), '-march=knc']
    for v in variants:
        name, _, flags = v.partition(':')
        out = CARD / ('s1572-%s-%s' % (tag, name))
        extra = [f for f in flags.split(',') if f]
        subprocess.run(base + ['-O2'] + extra + ['-c', str(SRC / 'kern.c'), '-o', str(out) + '.o'], check=True, env=env)
        subprocess.run(base + ['-O2', '-fno-tree-vectorize', str(SRC / 'main.c'), str(out) + '.o',
                               '-lm', '-o', str(out)], check=True, env=env)
        os.remove(str(out) + '.o')
        os.chmod(out, 0o755)
        print('built', out.name)
    prefix = os.environ.get('S1572_SET', 's1572')
    bins = sorted(p.name for p in CARD.glob('s1572-*') if p.suffix == ''
                  and (prefix == 's1572' or p.name.startswith('s1572-' + tag + '-')
                       or p.name in os.environ.get('S1572_WITH', '').split(',')))
    planname = 'plan' if prefix == 's1572' else 'plan-' + prefix
    plan = []
    for rep in range(5):
        plan += bins if rep % 2 == 0 else bins[::-1]
    (CARD / planname).write_text('\n'.join(plan) + '\n', newline='\n')
    (CARD / 'run.sh').write_text('''#!/bin/sh
# S15-72 card driver: each line of plan is one launch of one build, run serially.
# Output lines: "R <build> <launch> <n> <ns per call> <mean result> <checksum>".
cd "$(dirname "$0")" || exit 2
echo "J start uname=$(uname -r)"
k=0
while read -r b; do
  [ -n "$b" ] || continue
  k=$((k+1))
  ./$b | while read -r n t s c; do echo "R $b $k $n $t $s $c"; done
done < "${1:-plan}"
echo "J end"
''', newline='\n')
    os.chmod(CARD / 'run.sh', 0o755)
    rel = lambda p: p.relative_to(PROJECT).as_posix()
    lines = [rel(CARD / b) for b in bins + [planname]]
    (CARD / (prefix + '.list')).write_text(chr(10).join(lines) + chr(10), newline=chr(10))

main()
