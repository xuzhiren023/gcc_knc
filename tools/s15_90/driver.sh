#!/bin/sh
cd "$(dirname "$0")" || exit 2
export LC_ALL=C OMP_STACKSIZE=16M
unset OMP_NUM_THREADS OMP_THREAD_LIMIT OMP_DYNAMIC OMP_PROC_BIND OMP_PLACES GOMP_CPU_AFFINITY
ulimit -s unlimited || exit 2
rm -f ref.*
for f in *@*; do
  [ -f "$f" ] || continue
  mkdir -p "rt.${f%%@*}" && mv "$f" "rt.${f%%@*}/${f#*@}" || exit 2
done

run() {
  arm=$1 team=$2 limit=$3 runtime=$4
  shift 4
  # card_run owns stdout and stderr in this directory.
  rm -f panel.stdout panel.stderr "panel.environment.$arm" result nbody_checkpoint HPCG-Benchmark_*.txt $outputs
  unset OMP_NUM_THREADS OMP_THREAD_LIMIT
  if [ "$team" != auto ]; then export OMP_NUM_THREADS="$team" OMP_THREAD_LIMIT="$team"; fi
  stats=$(CORPUS_ENV_FILE="panel.environment.$arm" LD_LIBRARY_PATH="$PWD/rt.$runtime" \
    ./launch panel "$team" "$limit" /dev/null panel.stdout panel.stderr "./bin.$arm" "$@")
  verdict=unverified
  kernel_ms=
  if [ -n "$stats" ] && [ "${stats#* exit=0 timeout=0}" = "" ]; then
    if [ "${lud_timer:-0}" = 1 ]; then
      kernel_ms=$(awk '/^Time consumed\(ms\): [0-9]+(\.[0-9]+)?$/ { print $3; exit }' panel.stdout)
    fi
    input=$source
    case "$input" in
      stdout|stderr) input=panel.$input ;;
      hpcg) set -- HPCG-Benchmark_*.txt; input=$1 ;;
    esac
    text=${input:+result}
    if { [ -z "$input" ] || ./launch filter "$mode" "$pattern" "$input" > result; } &&
       { [ -z "$check" ] || grep -Eq "$check" "$input"; } && ! grep -q '^dismatch at' panel.stdout; then
      verdict=exact
      for f in $text $outputs; do
        if [ ! -s "$f" ]; then verdict=unverified; continue; fi
        # Carry the compared bytes through card_run's stdout capture.
        if [ "${retain:-0}" = 1 ]; then
          echo "S90_BYTES_BEGIN arm=$arm file=$f"
          od -v -b "$f" || exit 2
          echo 'S90_BYTES_END'
        fi
        if [ "$arm" = one ]; then
          mv "$f" "ref.$f" || verdict=unverified
        elif [ ! -s "ref.$f" ]; then verdict=unverified
        else
          cmp -s "$f" "ref.$f"
          case $? in 0) ;; 1) [ "$verdict" = unverified ] || verdict=different ;; *) verdict=unverified ;; esac
        fi
      done
    fi
  fi
  echo "S90 arm=$arm $stats${kernel_ms:+ kernel_ms=$kernel_ms} output_status=$verdict"
}

. "./$1"
