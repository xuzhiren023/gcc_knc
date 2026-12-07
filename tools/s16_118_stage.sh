#!/bin/bash
set -eu
stage=../_shared/S16-118
src=tests/t1/knc-parloops-flat-rows.c
sysroot=../_shared/toolchain/sysroot
mkdir -p .scratch "$stage"
if [ "${1:-}" = installed ]; then
  prefix=../_shared/gcc-knc-16.2.0-5
  cc=("$prefix/bin/k1om-mpss-linux-gcc")
  gomp=$prefix/k1om-mpss-linux/lib64
  libgcc=$gomp
else
  build=${KNC_GCC_BUILD:?private build required}
  cc=("$build/gcc/xgcc" "-B$build/gcc/")
  gomp=$build/k1om-mpss-linux/libgomp/.libs
  libgcc=$build/k1om-mpss-linux/libgcc
fi
cc+=(-B../_shared/toolchain/cross/k1om-mpss-linux/bin/ "--sysroot=$sysroot" -O3 -march=knc)
cp -L "$gomp/libgomp.so.1" "$libgcc/libgcc_s.so.1" "$stage/"
for workers in 60 240; do
  "${cc[@]}" "-I$gomp/.." -DDRIVER -DWORKERS=$workers -c "$src" -o .scratch/flat-serial.o
  "${cc[@]}" -ftree-parallelize-loops=$workers -fopt-info-loop-optimized \
    -c "$src" -o .scratch/flat-par.o
  "${cc[@]}" .scratch/flat-{par,serial}.o -Wl,--wrap=GOMP_parallel "-L$gomp" -lgomp \
    "-Wl,-rpath-link,$sysroot/lib64" '-Wl,-rpath,$ORIGIN' -o "$stage/flat-$workers"
done
python3.12 tools/knc_lint "$stage/flat-60" "$stage/flat-240"
