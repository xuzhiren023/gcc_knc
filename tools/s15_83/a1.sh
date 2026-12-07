#!/bin/sh
set -eu
cd "$(dirname "$0")"
action=$1
if [ "$action" != plan ] && [ "$action" != gaps ]; then
  variant=$1; shift
  case "$variant" in
    reference) set -- ./bin.one "$@" ;;
    profile) set -- LD_PRELOAD="$PWD/profile.so" ./bin.one "$@" ;;
    guards) set -- S64_DIRECT=1 LD_PRELOAD="$PWD/dispatch.so" ./bin.guards "$@" ;;
    direct) set -- S64_DIRECT=1 LD_PRELOAD="$PWD/dispatch.so" ./bin.par "$@" ;;
    dispatch) set -- LD_PRELOAD="$PWD/dispatch.so" ./bin.par "$@" ;;
    *) set -- "./bin.$variant" "$@" ;;
  esac
  printf '%s\0' env "$@" > "argv.$variant"
  cat /proc/self/environ > "env.$variant"
  exec env "$@"
fi
export LC_ALL=C LD_LIBRARY_PATH="$PWD" OMP_NUM_THREADS=60
unset OMP_DYNAMIC OMP_PROC_BIND OMP_PLACES GOMP_CPU_AFFINITY
ulimit -s unlimited
chmod 700 launch bin.*

invoke() {
  arm=$1
  shift
  export CORPUS_ENV_FILE="$PWD/environment.$arm"
  rm -f "$CORPUS_ENV_FILE" app.stdout app.stderr result dispatch.out blocks.out nbody_checkpoint HPCG-Benchmark_*.txt $outputs
  workers=1
  case "$arm" in par|dispatch) workers=60 ;; esac
  stats=$(./launch panel "$workers" "$limit" /dev/null app.stdout app.stderr "$0" "$arm" "$@")
  if [ "$arm" = profile ] && grep -q '^PROFILE_BLOCKED overflow or no samples$' app.stderr &&
     grep -q ' samples=0 overflow=0$' app.stderr; then return 3; fi
  case "$stats" in *' exit=0 timeout=0') ;; *) echo "S64 FAILED $key $arm $stats"; tail -n 3 app.stderr; exit 1 ;; esac
  input=$source
  case "$input" in
    stdout|stderr) input=app.$input ;;
    hpcg) set -- HPCG-Benchmark_*.txt; input=$1; cp "$input" "$arm.report"; reports='*.report' ;;
  esac
  case "$arm" in reference|par) cp app.stdout "$arm.stdout"; cp app.stderr "$arm.stderr";; esac
  [ -z "$input" ] || ./launch filter "$mode" "$pattern" "$input" > result || exit 1
  extra=semantic.stderr
  case "$key:$arm" in
    NPB-*:profile) sed -r '/^PROFILE_(ACCOUNT wall=|PC [[:xdigit:]]+ tid=)/d; /^PROFILE_MAPS_BEGIN$/,/^PROFILE_MAPS_END$/{/^[[:xdigit:]]+-[[:xdigit:]]+ [r-][w-][x-][sp] /d;}; /^PROFILE_((MAPS|SAMPLES)_(BEGIN|END)|SAMPLER_COMPLETE)$/d' app.stderr > "$extra" ;;
    NPB-MG:count) sed '/^S64M [^ ]* [0-9]* [0-9]*$/d' app.stderr > "$extra" ;;
    NPB-*:*) cp app.stderr "$extra" ;;
    *) extra= ;;
  esac
  for f in ${input:+result} $outputs $extra; do
    if [ "$arm" = reference ]; then
      if [ "$f" != "$extra" ] && { [ "$f" != result ] || [ "$empty_ok" = 0 ]; }; then test -s "$f" || exit 1; fi
      if [ -n "$check" ]; then grep -Eq "$check" "$input" || { echo "S64 INVALID $key $arm"; cat "$input"; exit 1; }; fi
      cp "$f" "ref.$f" || exit 1
    else
      { cmp -s "$f" "ref.$f" && { [ -z "$check" ] || grep -Eq "$check" "$input"; }; } || {
        echo "S64 DIFFERENT $key $arm $f"
        echo "S64 BUILD s16base 7fabe5e308c"; wc -c bin.*
        for payload in ref.* reference.stdout reference.stderr par.* app.stdout app.stderr environment.* argv.* env.* blocks.out dispatch.out ${input:+result} ${reports:-} $outputs $extra; do
          [ -f "$payload" ] || { echo "S64 MISSING $payload"; continue; }
          echo "S64 BYTES $payload"
          od -v -b "$payload"
          echo "S64 BYTES END"
        done
        exit 1
      }
      if [ "$arm" = par ]; then cp "$f" "par.$f"; fi
    fi
  done
}

workload() {
  key=$1
  shift
  echo "S64 BEGIN $key"
  unset S64_TIMED
  invoke reference "$@"
  invoke par "$@"
  if [ "$action" = gaps ]; then
    S64_TIMED=1 invoke dispatch "$@"
    echo "S64 REGIONS dispatch"; cat dispatch.out
    echo "S64 END $key"; return
  fi
  if [ -f bin.count ]; then
    export GCOV_PREFIX="$PWD/gcda" GCOV_PREFIX_STRIP=128
    mkdir -p gcda
    rm -f gcda/*.gcda
    invoke count "$@"
    if [ "$key" = NPB-MG ]; then grep '^S64M ' app.stderr; fi
    for f in gcda/*.gcda; do
      [ "$key" != NPB-MG ] || break
      test -s "$f"
      echo "GCDA ${f##*/}"
      od -b -v "$f"
      echo END
    done
    invoke guards "$@"
    cat blocks.out
    echo "S64 GUARDS"
    cat dispatch.out
    for variant in direct dispatch; do invoke "$variant" "$@"; done
  fi
  echo "S64 EXACT $key"
  for measured in one par; do
    invoke "$measured" "$@"
    echo "S64 TIME $measured $stats"
  done
  samples=0
  attempts=0
  while [ "$samples" -lt 20 ] && [ "$attempts" -lt 20 ]; do
    attempts=$((attempts + 1))
    if ! invoke profile "$@"; then continue; fi
    grep -q '^PROFILE_SAMPLER_COMPLETE$' app.stderr
    grep '^PROFILE_ACCOUNT ' app.stderr
    sed -n '/^PROFILE_MAPS_BEGIN$/,/^PROFILE_MAPS_END$/p' app.stderr
    grep '^PROFILE_PC ' app.stderr | cut -d' ' -f2 | sort | uniq -c | sed 's/^ */S83P /'
    samples=$((samples + $(grep -c '^PROFILE_PC ' app.stderr)))
  done
  [ "$samples" -gt 0 ] || echo "S64 NO SAMPLES $key"
  if [ -f bin.count ]; then
    export S64_TIMED=1
    for measured in direct dispatch; do
      invoke "$measured" "$@"
      echo "S64 REGIONS $measured"
      cat dispatch.out
    done
  fi
  echo "S64 END $key"
}
. ./plan
echo 'S64 COMPLETE'
