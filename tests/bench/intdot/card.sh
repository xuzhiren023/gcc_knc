#!/bin/sh
# S15-67, lead only, inside card_run's staged working directory (BusyBox sh).
#   x1      knc-char X1 rows on one core at 1, 2 and 4 threads, plus the existing
#           vpmulld/vpmadd231d/vfmadd213ps/vpaddd rt rows at 2 and 4 threads
#   serial  intdot, every option: L1 (4 KiB) and streaming (256 Mi elements), one thread
#   par60   intdot, every option: streaming, 60 threads, one per core
#   check   intdot --check, every option: untimed, odd lengths and offset pointers
# Every launch runs even if an earlier one fails; the exit status is the worst one.
set -u
mode=${1:-}
status=0
note() { echo "RUN $*"; }
go() {
    note "$@"
    "$@"
    rc=$?
    echo "RC $rc $*"
    [ $rc -gt $status ] && status=$rc
}
OPTIONS="knc-O2 knc-O3 knc-mphinix gcc511-O2"
# card.sh serial|par60|check NAME... runs only those binaries (for example a hand-written kernel).
[ $# -gt 1 ] && { shift; OPTIONS="$*"; }
chmod u+x ./*.mic
uname -r
cat /proc/sys/kernel/random/boot_id
case "$mode" in
x1)
    for t in 1 2 4; do
        go ./knc-char.mic --native --cores 1 --threads $t --check x1
    done
    for t in 2 4; do
        for c in vpmulld.rt vpmadd231d.rt vfmadd213ps.rt vpaddd.rt; do
            go ./knc-char.mic --native --cores 1 --threads $t --case $c
        done
    done
    ;;
serial)
    for o in $OPTIONS; do
        go ./intdot-$o.mic --size l1
        go ./intdot-$o.mic --size stream --seconds 0 --samples 5
    done
    ;;
par60)
    for o in $OPTIONS; do
        go ./intdot-$o.mic --size stream --threads 60
    done
    ;;
check)
    for o in $OPTIONS; do
        go ./intdot-$o.mic --check
    done
    ;;
*)
    echo "usage: card.sh x1|serial|par60|check [NAME...]" >&2
    exit 2
    ;;
esac
exit $status
