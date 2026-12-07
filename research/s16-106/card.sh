#!/bin/sh
set -eu
snapshot() {
    echo "BEGIN environment $1"
    date -u
    for f in /sys/devices/system/cpu/cpu1/cpufreq/scaling_cur_freq \
             /sys/devices/system/cpu/cpu1/cpufreq/scaling_max_freq \
             /sys/devices/system/cpu/cpu1/cpufreq/scaling_governor \
             /sys/class/micras/freq /sys/class/micras/turbo /sys/class/micras/ecc; do
        if [ -r "$f" ]; then echo "$f"; cat "$f" || echo unavailable; fi
    done
    echo "END environment $1"
}
snapshot before
case "${1:-probe}" in
    probe) ./probe.mic ;;
    extended) ./extended.mic ;;
    *) exit 2 ;;
esac
snapshot after
