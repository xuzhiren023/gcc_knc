#!/bin/sh
set -eu
cd "$(dirname "$0")"
export LD_LIBRARY_PATH="$PWD${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}" OMP_DYNAMIC=FALSE
case "$1" in
  known)
    export OMP_NUM_THREADS=1 OMP_THREAD_LIMIT=1
    chmod 700 known.mic
    echo 'BEGIN indexed known-answer'
    ./known.mic
    echo 'END indexed known-answer'
    ;;
  bench)
    chmod 700 bench.mic
    echo "CLOCK kHz $(cat /sys/devices/system/cpu/cpu0/cpufreq/cpuinfo_cur_freq)"
    for threads in 1 2 4; do
      GOMP_CPU_AFFINITY=$(awk -F: -v d="$threads" '
        /^processor[[:space:]]*:/ {cpu=$2+0}
        /^core id[[:space:]]*:/ {c=$2+0; if (cpu>0 && c>=0 && c<60) id[c,n[c]++]=cpu}
        END {for(t=0;t<d;t++) for(c=0;c<60;c++) {
          if(n[c]<=t) exit 2; printf "%d ",id[c,t] }}' /proc/cpuinfo)
      export GOMP_CPU_AFFINITY OMP_NUM_THREADS=$((60*threads)) OMP_THREAD_LIMIT=$((60*threads))
      echo "BEGIN indexed timings workers=$OMP_NUM_THREADS affinity=$GOMP_CPU_AFFINITY"
      ./bench.mic
      echo "END indexed timings workers=$OMP_NUM_THREADS"
    done
    ;;
  *) exit 2 ;;
esac
