#!/bin/sh
# S15-33 (bandwidth P5) card job: one measurement block at the card's current clock policy.
# Lead only, through tools/card_run, inside its staged run directory. It reads sysfs and writes only
# its own files in the run directory; it never changes a card or host setting.
#   clockblock.sh facts      read-only snapshot (no workload)
#   clockblock.sh A1|B|A2    snapshot, 1 s clock/temperature/power sampler, read, NGO write,
#                            GEMV int8, GEMV fp32 (membw S11-06/S11-09 cases 2/40/18/14) and C12
set -eu
label=${1:?usage: clockblock.sh facts|A1|B|A2}
here=$(pwd)
up() { cut -d' ' -f1 /proc/uptime; }
first() { if [ -r "$1" ]; then head -n 1 "$1" | tr ' ' ','; else echo unavailable; fi; }

echo "CLOCK start=$(up) label=$label"
echo "SNAPSHOT $label $(date -u)"
uname -a
cat /proc/cmdline || true
for f in /sys/devices/system/clocksource/clocksource0/current_clocksource \
    /sys/devices/system/clocksource/clocksource0/available_clocksource \
    /sys/devices/system/cpu/cpu0/cpufreq/* /sys/devices/system/cpu/cpu60/cpufreq/* \
    /sys/devices/system/cpu/cpufreq/* /sys/class/micras/freq /sys/class/micras/temp \
    /sys/class/micras/power; do
    [ -f "$f" ] || continue
    if [ -r "$f" ]; then echo "FILE $f"; cat "$f"; else echo "UNREADABLE $f"; fi
done
echo "LIST /sys/class/micras"; ls /sys/class/micras 2>/dev/null || echo unavailable
if [ "$label" = facts ]; then echo "CLOCK end=$(up)"; exit 0; fi

chmod u+x ./membw.mic ./knc-char.mic
echo idle > "$here/s15_33.phase"
: > "$here/s15_33.run"
( while [ -f "$here/s15_33.run" ]; do
      echo "SAMPLE t=$(up) phase=$(cat "$here/s15_33.phase") khz=$(first /sys/devices/system/cpu/cpu0/cpufreq/scaling_cur_freq) micras_freq=$(first /sys/class/micras/freq) temp=$(first /sys/class/micras/temp) power=$(first /sys/class/micras/power)"
      sleep 1
  done > "$here/s15_33.samples" ) &
sampler=$!
stop() { rm -f "$here/s15_33.run"; wait "$sampler" 2>/dev/null || true; cat "$here/s15_33.samples"; }
trap stop EXIT

phase() { echo "$1" > "$here/s15_33.phase"; echo "PHASE $1 start=$(up)"; }
case_run() {
    name=$1; shift
    phase "$name"
    echo "CASE $label $name $*"
    ./membw.mic "$@"
    echo "PHASE_END t=$(up)"
}
# Exact argument lists of the third sweep (cases 2, 40) and GEMV sweep (cases 18, 14); last occurrence wins.
case_run read --mib 256 --passes 8 --repeats 5 --threads 60 --placement spread --pages huge --store ngo --pf0 8 --pf1 64 --mib 2048 --passes 32 --workload read --pages small --pf0 16 --pf1 32 --threads 120 --pf0 8 --pf1 64
case_run write --mib 256 --passes 8 --repeats 5 --threads 60 --placement spread --pages huge --store ngo --pf0 8 --pf1 64 --mib 2048 --passes 32 --workload write --pf0 8 --pf1 32 --threads 60 --chunk-lines 65536
case_run gemv_int8 --mib 256 --passes 8 --repeats 5 --workload gemv --mib 2048 --passes 32 --threads 120 --placement spread --pages small --pf0 8 --pf1 64 --prefetch shared --unroll 4 --columns 4096 --row-streams 4 --column-block 1024 --format int8 --threads 240
case_run gemv_fp32 --mib 256 --passes 8 --repeats 5 --workload gemv --mib 2048 --passes 32 --threads 120 --placement spread --pages small --pf0 8 --pf1 64 --prefetch shared --unroll 4 --columns 4096 --row-streams 4 --column-block 1024 --format fp32 --columns 11008
phase c12
./knc-char.mic --native --cores 60 --threads 4 --check c12 --phase-seconds 10
echo "PHASE_END t=$(up)"
echo "CLOCK end=$(up)"
