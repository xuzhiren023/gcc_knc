#!/bin/sh
# S15-40, lead only, inside card_run's staged working directory (BusyBox sh).
#   identity   read-only: the lines that must be equal before the switch and after the restore
#   facts      read-only: boot identity, command line, services, interfaces P3/P13 need
#   measure    read-only: OS noise probe, then read/write bandwidth with interrupt counts
#   quiet-on   root: steer every steerable interrupt to the service core (saved first)
#   quiet-off  root: put the saved interrupt masks back
set -u
mode=${1:-facts}
save=/tmp/s15-40-irq.save
show() {
    for f in "$@"; do
        if [ -r "$f" ]; then echo "FILE $f"; cat "$f"; else echo "UNAVAILABLE $f"; fi
    done
}
counts() {
    echo "COUNTS $1"
    show /proc/interrupts /proc/softirqs /proc/stat
}
case "$mode" in
identity)
    echo "ID kernel $(uname -r)"
    echo "ID cmdline $(cat /proc/cmdline)"
    echo "ID hugepages $(cat /sys/kernel/mm/hugepages/hugepages-2048kB/nr_hugepages 2>&1)"
    echo "ID default_irq_mask $(cat /proc/irq/default_smp_affinity 2>&1)"
    echo "ID cpus_online $(cat /sys/devices/system/cpu/online 2>&1)"
    ;;
facts)
    echo "FACTS $(date -u)"
    uname -a
    show /proc/cmdline /proc/sys/kernel/random/boot_id /proc/meminfo \
        /proc/sys/kernel/perf_event_paranoid /proc/irq/default_smp_affinity \
        /sys/devices/system/cpu/cpu0/topology/thread_siblings \
        /sys/devices/system/cpu/online \
        /sys/kernel/mm/hugepages/hugepages-2048kB/nr_hugepages \
        /sys/kernel/mm/hugepages/hugepages-2048kB/free_hugepages \
        /sys/kernel/mm/transparent_hugepage/enabled /proc/modules /proc/iomem
    echo "LIST"; ls -l /proc/self/pagemap /proc/kpageflags /dev/mem /dev/cpu/0/msr \
        /sys/bus/event_source/devices /sys/class/micras 2>&1
    # One 8-byte entry: 8 means an unprivileged process can read page frame numbers.
    echo "PAGEMAP_BYTES $(dd if=/proc/self/pagemap bs=8 count=1 2>/dev/null | wc -c)"
    echo "IRQ_MASKS"
    for d in /proc/irq/[0-9]*; do echo "${d##*/} $(cat "$d/smp_affinity" 2>&1)"; done
    echo "PROCESSES"; ps
    ;;
measure)
    chmod u+x ./s15-40-noise.mic ./membw.mic
    uname -r; show /proc/cmdline /proc/sys/kernel/random/boot_id /proc/irq/default_smp_affinity
    counts before-noise
    ./s15-40-noise.mic --seconds 20 || exit 1
    counts before-read
    common="--mib 2048 --passes 32 --repeats 5 --placement spread --pages huge --store ngo --pf0 8 --pf1 64"
    echo "CASE read120"; ./membw.mic $common --threads 120 --workload read || exit 1
    counts before-write
    echo "CASE write60"; ./membw.mic $common --threads 60 --workload write || exit 1
    counts end
    show /sys/class/thermal/thermal_zone0/temp /sys/kernel/mm/hugepages/hugepages-2048kB/free_hugepages
    ;;
quiet-on)
    if [ -e "$save" ]; then echo "already on: $save exists" >&2; exit 2; fi
    mask=$(cat /sys/devices/system/cpu/cpu0/topology/thread_siblings) || exit 2
    echo "default $(cat /proc/irq/default_smp_affinity)" > "$save" || exit 2
    for d in /proc/irq/[0-9]*; do echo "${d##*/} $(cat "$d/smp_affinity")" >> "$save"; done
    echo "$mask" > /proc/irq/default_smp_affinity
    for d in /proc/irq/[0-9]*; do
        echo "$mask" > "$d/smp_affinity" 2>/dev/null || echo "NOT_STEERABLE ${d##*/}"
    done
    echo "QUIET on, service mask $mask, saved $(wc -l < "$save") masks in $save"
    ;;
quiet-off)
    if [ ! -e "$save" ]; then echo "nothing saved (a reboot also restores the masks)" >&2; exit 2; fi
    while read -r irq mask; do
        if [ "$irq" = default ]; then echo "$mask" > /proc/irq/default_smp_affinity
        else echo "$mask" > "/proc/irq/$irq/smp_affinity" 2>/dev/null || echo "NOT_STEERABLE $irq"; fi
    done < "$save"
    rm "$save"
    echo "QUIET off; default mask $(cat /proc/irq/default_smp_affinity)"
    ;;
*) echo "expected identity, facts, measure, quiet-on or quiet-off" >&2; exit 2;;
esac
