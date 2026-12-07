#!/bin/sh
# From the ticket worktree, with bundled cross/bin and cygwin/bin on PATH.
set -eu
src=tools/xcost/probes/knc
tool=../_shared/gcc-knc-16.2.0-ce1f78844d1
cc=$tool/bin/k1om-mpss-linux-gcc
stage=../_shared/S16-243
scratch=.scratch
mkdir -p "$scratch"
export TMPDIR="$(cd "$scratch" && pwd)"

for name in place process team math; do
  "$cc" -march=knc -O2 -Wall -fno-builtin -I contrib/knc-vecmath/libknc_vmath \
    $([ "$name" != team ] || printf %s -fopenmp) "$src/$name.c" -lm -o "$stage/$name.mic"
done
for mode in serial adaptive fixed; do
  case $mode in
    serial)   set -- -fno-tree-parallelize-loops ;;
    adaptive) set -- -ftree-parallelize-loops -mknc-adaptive-autopar ;;
    fixed)    set -- -ftree-parallelize-loops=60 -mno-knc-adaptive-autopar ;;
  esac
  "$cc" -march=knc -O3 -mphinix "$@" -DKERNEL="$mode" -c "$src/visit.c" -o "$scratch/$mode.o"
done
symbols="$(k1om-mpss-linux-nm -u "$scratch/fixed.o")"
printf 'Fixed undefined symbols:\n%s\n' "$symbols"
case $symbols in
  *__knc_autopar_choose*) echo "fixed path unexpectedly calls selector"; exit 2 ;;
  *GOMP_parallel*) ;;
  *) echo "fixed path has no parallel call"; exit 2 ;;
esac
"$cc" -march=knc -O2 "$src/visit.c" "$scratch/serial.o" "$scratch/adaptive.o" "$scratch/fixed.o" \
  -fopenmp -Wl,--wrap=__knc_autopar_choose_v4,--wrap=__knc_GOMP_parallel,--wrap=GOMP_parallel \
  -o "$stage/visit.mic"
cp "$tool/k1om-mpss-linux/lib64/libgomp.so.1.0.0" "$stage/libgomp.so.1"
cp "$src/card.sh" "$stage/card.sh"
chmod +x "$stage/card.sh"
python3.12 tools/knc_lint "$stage/"*.mic "$stage/libgomp.so.1"
