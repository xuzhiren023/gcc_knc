#!/usr/bin/env bash
# Run through tools/run.py from the ticket worktree, first with "base" on
# c40de1d8101, then with "candidate" after the private compiler rebuild.
# MEMROOF_DIR may point to tools/memroof in the S16-217 worktree.
set -eu
arm=${1:?expected base or candidate}
case "$arm" in base|candidate) ;; *) exit 2 ;; esac
build=${KNC_GCC_BUILD:?}
dest=$(dirname "$build")
sys=$(realpath "$dest/../toolchain/sysroot")
cc=("$build/gcc/xgcc" "-B$build/gcc/" "--sysroot=$sys" -O2 -march=knc)
gomp="$build/k1om-mpss-linux/libgomp"
link=("-B$gomp/" "-L$gomp/.libs" -fopenmp "-Wl,-rpath-link,$sys/lib64"
      "-Wl,-rpath-link,$sys/usr/lib64")
mem=${MEMROOF_DIR:-tools/memroof}
obj=.scratch
here=tools/s16_220
mkdir -p "$obj"
if test "$arm" = base; then
    python3.12 "$mem/hand.py" "$obj"
    "${cc[@]}" -c "$obj/hand.s" -o "$obj/hand.o"
    "${cc[@]}" -fno-tree-vectorize -DENTRY=reference -c "$mem/compiled.c" -o "$obj/reference.o"
    "${cc[@]}" -fno-tree-vectorize -DPREFIX=truth_ -c tools/s12_30_precision.c -o "$obj/truth-csr.o"
fi
"${cc[@]}" -fopenmp -DEXPLICIT -DENTRY="$arm" -c "$mem/compiled.c" -o "$obj/$arm-lookup.o"
"${cc[@]}" -fno-signed-zeros -fno-trapping-math -fassociative-math -ffp-contract=off \
    -DPREFIX="${arm}_" -c tools/s12_30_precision.c -o "$obj/$arm-csr.o"
python3.12 tools/knc_lint "$obj/$arm-lookup.o" "$obj/$arm-csr.o"
if test "$arm" = candidate; then
    "${cc[@]}" -fopenmp -I"$gomp" -I"$mem" -I"$obj" -ffunction-sections -fdata-sections \
        -c "$here/bench.c" -o "$obj/bench.o"
    "${cc[@]}" "${link[@]}" -Wl,--gc-sections "$obj/bench.o" "$obj/reference.o" \
        "$obj/truth-csr.o" "$obj/hand.o" "$obj/base-lookup.o" "$obj/base-csr.o" \
        "$obj/candidate-lookup.o" "$obj/candidate-csr.o" -lm -o "$dest/bench.mic"
    "${cc[@]}" -fopenmp -c tests/t1/knc-indexed-reduction.c -o "$obj/reductions.o"
    "${cc[@]}" -O3 -fvect-cost-model=unlimited -c tests/t1/knc-gather16-masked.c -o "$obj/masked.o"
    "${cc[@]}" -fopenmp -ffp-contract=off -c tests/t2/knc-indexed-reduction.c -o "$obj/driver.o"
    "${cc[@]}" "${link[@]}" "$obj/driver.o" "$obj/reductions.o" "$obj/masked.o" -o "$dest/known.mic"
    python3.12 tools/knc_lint "$dest/bench.mic" "$dest/known.mic"
    cp -L "$gomp/.libs/libgomp.so.1" "$here/card.sh" "$dest/"
fi
