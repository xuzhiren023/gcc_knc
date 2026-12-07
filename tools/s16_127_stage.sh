#!/bin/bash
set -eu
build=${KNC_GCC_BUILD:?set KNC_GCC_BUILD to the KNC build}
stage=${KNC_SIMDE_STAGE:-../_shared/S16-127}
cc=("$build/gcc/xgcc" "-B$build/gcc/" -B../_shared/toolchain/cross/k1om-mpss-linux/bin/
    --sysroot=../_shared/toolchain/sysroot -O2 -march=knc -fno-fast-math -ffp-contract=off)
source=tests/t1/knc-simde-families.c
mkdir -p .scratch
for dialect in c89 gnu89; do
  printf '#include <x86intrin.h>\nvoid f(void){_mm_pause();}\n' |
    "${cc[@]}" "-std=$dialect" -x c -fsyntax-only -
done
if printf '#include <immintrin.h>\nvoid f(void){_MM_SET_FLUSH_ZERO_MODE(0);}\n' |
    "${cc[@]}" -x c -fsyntax-only - 2>.scratch/ftz.err; then exit 1; fi
grep 'KNC does not support FTZ writes' .scratch/ftz.err
"${cc[@]}" -std=c99 -x c -fsyntax-only - <<'EOF'
#include <immintrin.h>
typedef char daz_values[_MM_DENORMALS_ZERO_ON == 0x40 && _MM_DENORMALS_ZERO_OFF == 0
                        && _MM_DENORMALS_ZERO_MASK == 0x40 ? 1 : -1];
#ifdef _MM_SET_DENORMALS_ZERO_MODE
void enable_daz(void) { _MM_SET_DENORMALS_ZERO_MODE(_MM_DENORMALS_ZERO_ON); }
#endif
EOF
"${cc[@]}" -std=c99 -S "$source" -o .scratch/families.s
k1om-mpss-linux-as --march=k1om .scratch/families.s -o .scratch/families.o
"${cc[@]}" .scratch/families.o -lm -o "$stage/families"
"${cc[@]}" -std=c99 -ffast-math -DEDGES_ONLY "$source" -lm -o "$stage/fast-edges"
python3.12 tools/knc_lint .scratch/families.s "$stage/families" "$stage/fast-edges"
cp tools/s16_127_{compare.sh,x64.rows} "$stage/"
