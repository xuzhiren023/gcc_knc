#!/bin/sh
# S15-68, lead only, inside card_run's staged working directory. Read-only: no
# system setting is written. BusyBox sh: shell builtins, cat, echo and chmod only.
#   map      channel map by concentration, per-channel capacity, front count, bank spacing
#   affine   channel-affine ownership, read/write channel segregation, write delivery curve
#   latency  per-class idle latency from two cores, loaded and cross-channel latency
#   pool     request-pool bursts and one-core stream recipes
#   fronts   follow-up: period check, two fronts from one core, far-hint class (explicit map: run 62, phase 0)
#   fixed    review: fixed-work passes (NAME!32), class queues (qcomb, qgrp0), wrong-map controls, per-thread rates
#   plan     print the probe command lines of every phase without running them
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
big="--mib 2048 --pages huge --seconds 0.4 --repeats 5 --alarm 240"
run_phase() {
    case "$1" in
    map)
        probe $big --cores 60 --siblings 2 --scan --case block block@60 block@16 block@8 \
            conc1@4 conc1@8 conc1@16 conc1@32 conc1@60 conc1@120 conc2@16 conc2x@16 conc4@32 conc8@60 conc8@120 \
            comb@60 comb bank1@16 bank2@16 bank4@16 bank8@16 bank16@16 bank32@16 bank64@16 bank256@16 bank1024@16 \
            wblock@60 wconc1@4 wconc1@8 wconc1@16 wconc2@16 wcomb@60 conc1@2 block
        ;;
    affine)
        probe $big --cores 60 --siblings 2 --scan --case block comb grp0 grp2 grp4 grp6 grp8 grp10 grp12 grp14 block \
            block@60 wblock@15 wblock@30 wblock@45 wblock@60 rhalf@60 whalf@60 rwmix@60 rset@60 wset@60 rwseg@60 rwsegx@60 rwmix@60
        probe $big --cores 48 --siblings 2 --scan --case block comb grp0 grp4 grp8 grp12 block
        ;;
    latency)
        probe $big --cores 59 --siblings 2 --chase-core 59 --scan --case idle/all \
            idle/c0 idle/c1 idle/c2 idle/c3 idle/c4 idle/c5 idle/c6 idle/c7 \
            idle/c8 idle/c9 idle/c10 idle/c11 idle/c12 idle/c13 idle/c14 idle/c15 \
            block/all comb/all conc1@16/c0 conc1@16/c1 conc1@16/c8 wblock@59/all block/all
        probe --mib 256 --pages huge --seconds 0.4 --repeats 5 --alarm 240 --cores 59 --siblings 1 --chase-core 29 --scan --case \
            idle/c0 idle/c1 idle/c2 idle/c3 idle/c4 idle/c5 idle/c6 idle/c7 \
            idle/c8 idle/c9 idle/c10 idle/c11 idle/c12 idle/c13 idle/c14 idle/c15
        ;;
    pool)
        probe --pool 1 --alarm 120
        probe --pool 2 --alarm 120
        probe --mib 512 --pages huge --seconds 0.4 --repeats 5 --alarm 240 --cores 1 --siblings 2 --case block@1 block \
            block@1~0,64 block@1~8,0 block@1~0,0 block~0,64 block~8,0 block~0,0 block@1~8,32 block@1~16,128 wblock@1 wblock block@1
        ;;
    fronts)
        one="--mib 512 --pages huge --seconds 0.4 --repeats 5 --alarm 240 --cores 1 --siblings 2 --run 62 --phase 0"
        probe $big --cores 60 --siblings 2 --run 62 --phase 0 --period 32 --case block conc1@16 conc2x@16 conc2@16 block
        probe $one --case block@1 conc1@1 block conc2 conc1 bank1 bank8 conc2 block@1
        probe $one --far p2 --case block@1 block block@1~8,128 block~8,128 block@1
        probe $one --far e1 --case block@1 block block@1~8,128 block~8,128 block@1
        probe $big --cores 60 --siblings 2 --run 62 --phase 0 --case block grp0 comb block
        probe $big --cores 60 --siblings 2 --run 62 --phase 0 --far p2 --case block grp0 comb block
        probe $big --cores 60 --siblings 2 --run 62 --phase 0 --far e1 --case block grp0 comb block
        ;;
    fixed)
        true_map="--run 62 --phase 0"
        probe $big --cores 60 --siblings 2 $true_map --case block!32 grp0!32 comb!32 qcomb!32 qgrp0!32 block!32 block grp0 comb qcomb
        probe $big --cores 48 --siblings 2 $true_map --case block!32 grp0!32 comb!32 qcomb!32 block!32 block grp0 comb
        probe $big --cores 56 --siblings 2 $true_map --case block!32 comb!32 qcomb!32 block!32 block comb
        probe $big --cores 60 --siblings 2 $true_map --shuffle-map --case block!32 grp0!32 comb!32 block!32 block grp0 comb
        probe $big --cores 48 --siblings 2 $true_map --shuffle-map --case block!32 grp0!32 comb!32 block!32 block grp0 comb
        probe $big --cores 60 --siblings 2 --run 62 --phase 31 --case block!32 grp0!32 comb!32 block!32 block grp0 comb
        ;;
    *) echo "expected map, affine, latency, pool, fronts, fixed or plan" >&2; exit 2;;
    esac
}
plan=0
if [ "$phase" = plan ]; then
    plan=1
    for p in map affine latency pool fronts fixed; do echo "PHASE $p"; run_phase "$p"; done
    exit 0
fi
chmod u+x "$bin"
state before
echo "PHASE $phase"
run_phase "$phase"
state after
exit $rc
