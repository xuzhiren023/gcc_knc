#!/bin/sh
# Run with the project's Cygwin shell from the ticket worktree.
set -eu
src=tools/memroof
obj=.scratch/memroof
shared=../_shared
dst=$shared/S16-217
prefix=$shared/gcc-knc-16.2.0-bd2f2d7d6f9
cc=$prefix/bin/k1om-mpss-linux-gcc.exe
sys=$shared/toolchain/sysroot
mkdir -p "$obj"
python3.12 "$src/hand.py" "$obj"
flags="-O2 -march=knc -std=gnu11 -fno-strict-aliasing"
compile() {
    arm=$1
    shift
    "$cc" $flags "$@" -DENTRY="$arm" -c "$src/compiled.c" -o "$obj/$arm.o"
}
compile reference -O1 -fno-tree-vectorize -fno-tree-loop-distribute-patterns
compile plain -DEXPLICIT -fopenmp
compile fast -DEXPLICIT -fopenmp -ffast-math
compile indexed -DEXPLICIT -fopenmp -mknc-indexed-prefetch
compile fastindexed -DEXPLICIT -fopenmp -ffast-math -mknc-indexed-prefetch
for team in 60 120 240; do
    : > "$obj/auto$team.txt"
    compile auto$team -ftree-parallelize-loops=$team "-fopt-info-loop-optimized=$obj/auto$team.txt"
done
"$cc" -march=knc -c "$obj/hand.s" -o "$obj/hand.o"
"$cc" $flags -fopenmp -I"$obj" "$src/sweep.c" "$obj"/*.o -Wl,-rpath-link,"$sys/lib64" \
    -Wl,-rpath-link,"$sys/usr/lib64" -lm -o "$dst/memroof.mic"
cp -L "$prefix/k1om-mpss-linux/lib64/libgomp.so.1" "$dst/libgomp.so.1"
cp "$src/card.sh" "$dst/card.sh"
python3.12 tools/knc_lint "$dst/memroof.mic"
