#!/bin/sh
# S15-36 (P8), lead only, inside card_run's staged working directory. Read-only: no system
# setting is written. BusyBox sh: shell builtins, cat, echo and chmod only.
#   p8     stage 1: C1 loop body (cext, 32 register stores per burst) against the current body (wext,
#          pattern load + NGO store) at 4 and 9 MiB per worker, 240 workers, equal written work,
#          completion envelope; one 2 MiB-page mapping for both bodies; 4 KiB-page control at 4 MiB
#   burst  stage 2, only if p8 finds a gap: short (sext, 4 stores) against long (cext) register
#          bursts and the current body at 240 and 60 threads, equal written work
#   plan   print the probe command lines without running them
set -u
phase=${1:-plan}
bin=./bwprobe.mic
rc=0
state() {
    echo "STATE $1"
    for f in /proc/sys/kernel/random/boot_id /proc/version /sys/class/micras/freq /sys/class/micras/gfreq \
        /sys/class/micras/temp /sys/kernel/mm/hugepages/hugepages-2048kB/free_hugepages; do
        if [ -r "$f" ]; then echo "FILE $f"; cat "$f"; else echo "UNAVAILABLE $f"; fi
    done
}
probe() {
    echo "PROBE $*"
    if [ "$plan" = 1 ]; then return; fi
    "$bin" "$@" || { echo "FAILED $?"; rc=1; }
}
team="--repeats 5 --alarm 300 --cores 60 --siblings 4"
run_phase() {
    case "$1" in
    p8)
        probe --mib 2160 --pages huge $team --case wblock@60 \
            wext4!18 cext4!18 wext9!8 cext9!8 cext9!8 wext9!8 cext4!18 wext4!18 wblock@60
        probe --mib 960 --pages small $team --case wext4!18 cext4!18 cext4!18 wext4!18
        ;;
    burst)
        probe --mib 2160 --pages huge $team --case wext4!18 cext4!18 sext4!18 \
            wext16@60!18 cext16@60!18 sext16@60!18 sext16@60!18 cext16@60!18 wext16@60!18 sext4!18 cext4!18 wext4!18
        ;;
    *) echo "expected p8, burst or plan" >&2; exit 2;;
    esac
}
plan=0
if [ "$phase" = plan ]; then
    plan=1
    for p in p8 burst; do echo "PHASE $p"; run_phase "$p"; done
    exit 0
fi
chmod u+x "$bin"
state before
echo "PHASE $phase"
run_phase "$phase"
state after
exit $rc
