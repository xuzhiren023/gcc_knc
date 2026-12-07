#!/bin/bash
set -eu
slot=${KNC_GCC_BUILD:?private GCC build required}
stage=../_shared/S16-102
mkdir -p .scratch "$stage"
cc=("$slot/gcc/xgcc" -B../_shared/toolchain/cross/k1om-mpss-linux/bin/ "-B$slot/gcc/"
    --sysroot=../_shared/toolchain/sysroot "-I$slot/k1om-mpss-linux/libgomp" -O3 -march=knc)
cp "$slot/k1om-mpss-linux/libgomp/.libs/libgomp.so.1.0.0" "$stage/libgomp.so.1"
cp "$slot/k1om-mpss-linux/libgcc/libgcc_s.so.1" "$stage/libgcc_s.so.1"
if [ "${1:-}" = green ]; then
  density=tests/regress/knc-autopar-density.c
  par=(-ftree-parallelize-loops -mknc-adaptive-autopar)
  link=(-Wl,--wrap=GOMP_parallel "-L$slot/k1om-mpss-linux/libgomp/.libs" -lgomp -Wl,-rpath-link,../_shared/toolchain/sysroot/lib64)
  "${cc[@]}" "${par[@]}" -DKERNELS -c "$density" -o .scratch/green.o
  "${cc[@]}" "$density" .scratch/green.o "${link[@]}" -o "$stage/density"
  src=../_shared/S15-63/src/benchgame/x/spectralnorm/spectralnorm.gcc-8.gcc
  sed '/^  printf("%0.9f/i\  s91_dump(2, u, (long)N*8, v, (long)N*8);' "$src" > .scratch/spectral.c
  spec=(-include ../_shared/S15-91/src/s91_dump.h .scratch/spectral.c)
  "${cc[@]}" "${spec[@]}" -lm -o "$stage/spectral-serial"
  "${cc[@]}" "${par[@]}" "${spec[@]}" -c -o .scratch/spectral.o
  "${cc[@]}" -DSPECTRAL "$density" .scratch/spectral.o "${link[@]}" -lm -o "$stage/spectral-adaptive"
  k1om-mpss-linux-nm -n "$stage/spectral-adaptive" | awk '/ main\._loopfn\.[4-7]$/ {sub(/^0+/, "", $1); print "fn=0x" $1}' > "$stage/matrix-sites.txt"
  test "$(wc -l < "$stage/matrix-sites.txt")" -eq 4
  cp tools/s16_102_green.sh "$stage/green.sh"
  printf '.work/_shared/S16-102/%s\n' density spectral-{adaptive,serial} matrix-sites.txt libgomp.so.1 libgcc_s.so.1 > "$stage/green.files"
  exit
fi
"${cc[@]}" -ffunction-sections -c tests/t1/knc-autopar-workers.c -o .scratch/fixed-stream.o
"${cc[@]}" -ffunction-sections -c tests/t1/knc-parloops-gather-read.c -o .scratch/fixed-gather.o
"${cc[@]}" -DKERNELS -ffunction-sections -c tests/regress/knc-autopar-density.c -o .scratch/fixed-compute.o
"${cc[@]}" -fopenmp -c tools/s16_102_calibrate.c -o .scratch/calibrate.o
"${cc[@]}" .scratch/calibrate.o .scratch/fixed-{stream,gather,compute}.o -Wl,--gc-sections \
  "-L$slot/k1om-mpss-linux/libgomp/.libs" -lgomp -lrt -Wl,-rpath-link,../_shared/toolchain/sysroot/lib64 -o "$stage/calibrate"
"${cc[@]}" tools/s13_02/density_launch.c -o "$stage/density-launch"
cp tools/s16_102_card.sh "$stage/card.sh"
printf '.work/_shared/S16-102/%s\n' libgomp.so.1 libgcc_s.so.1 calibrate density-launch > "$stage/fixed.files"
