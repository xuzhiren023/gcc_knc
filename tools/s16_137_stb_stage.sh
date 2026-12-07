#!/bin/bash
set -eu
stage=${KNC_SIMDE_STAGE:-../_shared/S16-137}
cc=("${KNC_CC:?set KNC_CC to the GCC-KNC driver with the SIMD tier}"
    -B../_shared/toolchain/cross/k1om-mpss-linux/bin/ --sysroot=../_shared/toolchain/sysroot
    -O2 -march=knc -fno-fast-math -ffp-contract=off "$@")
stb=(../_shared/S16-126/src/fastgaussianblur/*/*/stb_image.h)
source=$(dirname "$0")/s16_127_stb.c
mkdir -p .scratch "$stage"
"${cc[@]}" -I"$(dirname "${stb[0]}")" -c "$source" -o .scratch/stb-intrin.o
"${cc[@]}" -I"$(dirname "${stb[0]}")" -DSTBI_NO_SIMD -c "$source" -o .scratch/stb-portable.o
"${cc[@]}" -DDRIVER "$source" .scratch/stb-{intrin,portable}.o -lrt -lm \
    -Wl,-rpath-link,../_shared/toolchain/sysroot/lib64 -o "$stage/stb-rows"
python3.12 tools/knc_lint "$stage/stb-rows"
