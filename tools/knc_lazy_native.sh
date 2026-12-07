#!/bin/sh
# Stage from the worktree with --stage DIRECTORY, then run on the card beside the files.
set -eu
if [ "${1:-}" = --stage ]; then
  stage=$(cd "$2" && pwd)
  build=${KNC_GCC_BUILD:?}
  slot=$(PYTHONPATH=tools python3.12 -c 'import storage; print(storage.gcc_tree(storage.main_root()))')
  sysroot=$(dirname "$slot")/toolchain/sysroot
  gomp=$build/k1om-mpss-linux/libgomp
  scratch=.scratch/lazy-native
  mkdir -p "$scratch"
  cc() {
    "$build/gcc/xgcc" "-B$build/gcc/" "-B$gomp/" "-L$gomp/.libs" "-I$gomp" \
      "--sysroot=$sysroot" -march=knc -O2 "$@"
  }
  fixture=tests/t1/knc-autopar-runtime.c
  sweep=tests/tools/knc-sweep-compiled.c
  adaptive() { cc -ftree-parallelize-loops -mknc-adaptive-autopar -fno-tree-vectorize "$@"; }
  driver() { cc -DTEST_DRIVER "$fixture" "$@"; }
  adaptive -mknc-phinix-region-report -c "$fixture" -o "$scratch/loops.o"
  driver "$scratch/loops.o" -o "$stage/adaptive.mic"
  driver -DTEST_TLS_DRIVER "$scratch/loops.o" -ldl -o "$stage/tls-driver"
  cc -shared -fPIC -DTEST_IE_DSO "$fixture" -o "$stage/tls-pressure.so"
  driver -DTEST_MISSING "$scratch/loops.o" -Wl,--wrap=dlopen -ldl -o "$stage/missing.mic"
  cc -DTEST_ROW_SUM "-I$slot/include" "$fixture" -o "$stage/row-sum.mic"
  # The target sysroot supplies shared libc and pthread only.
  cc -DTEST_ROW_SUM "-I$slot/include" "$fixture" "$gomp/libknc-direct.a" \
    "$gomp/.libs/libgomp.a" -pthread -o "$stage/row-sum-static.mic"
  adaptive -O3 -mknc-phinix-region-report -c "$sweep" -o "$scratch/sweep.o"
  k1om-mpss-linux-nm -u "$scratch/sweep.o" | grep -q ' U __knc_sweep$'
  cc -DTEST_LAZY_SWEEPS "$sweep" "$scratch/sweep.o" -ldl -o "$stage/sweep.mic"
  cc -DTEST_RACE "-I$slot/include" "$fixture" -Wl,--wrap=dlopen -lpthread -ldl \
    -o "$stage/race.mic"
  cp -L "$gomp/.libs/libgomp.so.1" "$stage/libgomp.so.1"
  k1om-mpss-linux-nm "$stage/libgomp.so.1" | awk '
    $3 == "gomp_knc_card_done" {init=$1} $3 == "knc_started_team" {team=$1}
    END {if (!init || !team) exit 1; print init, team}' > "$stage/offsets"
  for binary in adaptive.mic tls-driver tls-pressure.so missing.mic row-sum.mic \
                row-sum-static.mic sweep.mic race.mic libgomp.so.1; do
    python3.12 tools/knc_lint "$stage/$binary"
  done
  exit
fi

cd "$(dirname "$0")"
export LD_LIBRARY_PATH="$PWD" LC_ALL=C OMP_NUM_THREADS=15 GCC_KNC_PHINIX_REPORT=1
unset LD_PRELOAD OMP_DYNAMIC OMP_THREAD_LIMIT OMP_PLACES OMP_PROC_BIND GOMP_CPU_AFFINITY
failure=0
probe() {
  label=$1 expected=$2 pattern=$3
  shift 3
  echo "BEGIN $label"
  rc=0
  "$@" > native.out 2>&1 || rc=$?
  cat native.out
  if [ "$rc" = "$expected" ] && { [ -z "$pattern" ] || grep -Eq "$pattern" native.out; }; then
    echo "END $label status=$rc expected=$expected"
  else
    echo "END $label status=$rc expected=$expected FAIL"
    failure=1
  fi
}
if [ "${1:-}" = --with-red ]; then
  (
    mkdir -p red review-red && ln -sf ../red-libgomp.so.1 red/libgomp.so.1 \
      && ln -sf ../red-review-libgomp.so.1 review-red/libgomp.so.1 \
      && chmod 700 red-*.mic || exit 2
    export LD_LIBRARY_PATH="$PWD/red"
    probe red-nested 0 '^sweep_forward .* guard-serial=1 .* nesting-serial=0 ' ./red-sweep.mic nested
    probe red-alternating 0 '^sweep_forward .* parallel=0 .* guard-serial=64 ' ./red-sweep.mic alternating
    probe red-mapped 0 '^sweep_forward .* parallel=0 .* guard-serial=64 ' env OMP_NUM_THREADS=1 ./red-sweep.mic mapped
    probe red-concurrent 1 '^first workers=[1-9][0-9]* concurrent reason=5$' ./red-race.mic
    probe review-red-five 0 '^sweep_forward .* parallel=0 .* guard-serial=64 ' \
      env LD_LIBRARY_PATH="$PWD/review-red" ./red-review-sweep.mic alternating
    probe review-red-fork 1 '^first workers=[1-9][0-9]* child failed=1$' \
      env LD_LIBRARY_PATH="$PWD/review-red" ./red-review-race.mic fork
    unset OMP_NUM_THREADS
    export OMP_THREAD_LIMIT=15
    probe red-row-sum 1 '^first=.* workers=[1-9][0-9]* warm=.* workers=0$' ./red-row-sum.mic
    probe red-row-sum-static 1 '^first=.* workers=0 ' ./red-row-sum-static.mic
    exit "$failure"
  ) || failure=1
fi
read -r init team < offsets
chmod 700 adaptive.mic tls-driver missing.mic row-sum.mic row-sum-static.mic sweep.mic race.mic
unset OMP_NUM_THREADS
export OMP_THREAD_LIMIT=15
probe row-sum 0 '' ./row-sum.mic
probe row-sum-static 0 '' ./row-sum-static.mic
unset OMP_THREAD_LIMIT
export OMP_NUM_THREADS=15
probe cold 0 '^adaptive_fill .* cost-serial=1 .*workers=1:1$' ./adaptive.mic cold "$init" "$team"
probe proven 0 '' ./tls-driver proven "$init" "$team"
probe unloaded-repeat 0 '' ./adaptive.mic unloaded-repeat "$init" "$team"
probe missing 0 '^proven_fill .* load-serial=[1-9][0-9]* ' ./missing.mic
probe nested 0 '^sweep_forward .* guard-serial=0 .* nesting-serial=1 ' ./sweep.mic nested
probe alternating 0 '^sweep_forward .* parallel=[1-9][0-9]* ' ./sweep.mic alternating
probe mapped 0 '^sweep_forward .* parallel=[1-9][0-9]* ' env OMP_NUM_THREADS=1 ./sweep.mic mapped
probe concurrent 0 '' ./race.mic
probe fork 0 '^first workers=[1-9][0-9]* child failed=0$' ./race.mic fork
exit "$failure"
