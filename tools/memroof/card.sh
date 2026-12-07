#!/bin/sh
set -eu
cd "$(dirname "$0")"
export LD_LIBRARY_PATH="$PWD${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}" OMP_DYNAMIC=FALSE
chmod 700 memroof.mic
echo "BEGIN memroof $1"
if [ "$1" = check ]; then
    export OMP_NUM_THREADS=1 OMP_THREAD_LIMIT=1
    ./memroof.mic 1 check
else
    clock=$(cat /sys/devices/system/cpu/cpu0/cpufreq/cpuinfo_cur_freq)
    echo "CLOCK $clock"
    [ "$clock" = 1333332 ]
    for layout in "60 1" "60 2" "60 4" "30 2"; do
        set -- $layout
        affinity=$(awk -F: -v cores="$1" -v density="$2" '
          /^processor[[:space:]]*:/ {cpu=$2+0}
          /^core id[[:space:]]*:/ {c=$2+0; if (cpu>0 && c>=0 && c<cores) ids[c,seen[c]++]=cpu}
          END {for (t=0;t<density;t++) for (c=0;c<cores;c++) {
                 if (seen[c]<=t) exit 2; printf "%d ",ids[c,t] }}' /proc/cpuinfo)
        export OMP_NUM_THREADS=$(($1*$2)) OMP_THREAD_LIMIT=$(($1*$2)) GOMP_CPU_AFFINITY="$affinity"
        ./memroof.mic "$1" dram
    done
fi
echo "END memroof"
