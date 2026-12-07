#!/bin/sh
# Lead only, inside card_run's staged working directory. No system writes.
set -eu
phase=${1:-first}
binary=./membw.mic
plan=0
case "$phase" in second-plan|third-plan|gemv-plan|p2-plan|p2-confirm-plan|p1-plan) plan=1;; esac
if [ "$plan" = 0 ]; then chmod u+x "$binary"; fi
case_no=0
snapshot() {
    echo "METADATA $(date -u)"
    uname -a
    for f in /proc/meminfo /proc/loadavg /proc/sys/kernel/perf_event_paranoid \
        /sys/kernel/mm/transparent_hugepage/enabled \
        /sys/kernel/mm/transparent_hugepage/defrag \
        /sys/devices/system/cpu/cpu1/cpufreq/scaling_governor \
        /sys/devices/system/cpu/cpu1/cpufreq/scaling_cur_freq \
        /sys/devices/system/cpu/cpu1/cpufreq/cpuinfo_max_freq \
        /sys/devices/system/cpu/cpufreq/boost \
        /sys/class/thermal/thermal_zone*/temp; do
        if [ -r "$f" ]; then echo "FILE $f"; cat "$f"; else echo "UNAVAILABLE $f"; fi
    done
}
run() {
    case_no=$((case_no+1))
    echo "CASE $case_no --mib 256 --passes 8 --repeats 5 $*"
    if [ "$plan" = 1 ]; then return; fi
    "$binary" --mib 256 --passes 8 --repeats 5 "$@"
}
second_case() {
    workload=$1
    shift
    # Preserve separate first-sweep candidates, without accepting small offsets
    # or fence differences that lie inside the observed variation.
    case "$workload" in
        read) set -- --pages small --pf0 16 --pf1 32 "$@";;
        write) set -- --pf0 8 --pf1 32 "$@";;
        rmw) set -- --pf0 16 --pf1 32 --evict both "$@";;
    esac
    run --threads 60 --placement spread --pages huge --store ngo \
        --pf0 8 --pf1 64 --mib 2048 --passes 32 --workload "$workload" "$@"
}
third_case() {
    workload=$1
    shift
    # Long references; retain the plain STREAM-equivalent triad calibration.
    # NGO write has no prefetch instructions, so do not sweep its distances.
    case "$workload" in
        read) set -- --threads 120 --pf0 8 --pf1 64 "$@";;
        copy|stencil) set -- --pf0 32 --pf1 128 "$@";;
    esac
    second_case "$workload" "$@"
}
gemv_case() {
    workload=$1
    shift
    run --workload "$workload" --mib 2048 --passes 32 --threads 120 \
        --placement spread --pages small --pf0 8 --pf1 64 --prefetch shared \
        --unroll 4 --columns 4096 --row-streams 4 --column-block 1024 "$@"
}
p2_case() {
    # S15-30 (bandwidth P2): historical class configurations, 2 MiB pages so
    # page offsets equal physical offsets; schedules share one allocation.
    label=$1
    shift
    case "$label" in
        read120) set -- --workload read --threads 120 --pf0 8 --pf1 64 "$@";;
        triad120) set -- --workload triad --threads 120 --pf0 8 --pf1 64 "$@";;
        triad60) set -- --workload triad --threads 60 --pf0 16 --pf1 128 "$@";;
        *) echo "P2 label must be read120, triad120 or triad60" >&2; exit 2;;
    esac
    run --mib 2048 --passes 32 --placement spread --pages huge --store ngo         --prefetch shared --unroll 4 --chunk-lines 4096 --permute-lines 32768 "$@"
}
# The card's BusyBox 1.27 head has no -c; p1 uses only shell builtins, cat and
# echo. Seconds since boot (integer part of /proc/uptime) time the p1 budget.
p1_now() { read -r up rest < /proc/uptime; echo "${up%%.*}"; }
# Read-only card clock state (core frequency set point, GDDR rate, temperatures).
p1_clock() {
    echo "P1CLOCK $1 $2"
    for f in /sys/class/micras/freq /sys/class/micras/gfreq /sys/class/micras/temp; do
        if [ -f "$f" ] && [ -r "$f" ]; then echo "FILE $f"; cat "$f"; fi
    done
}
p1_case() {
    # S15-29 (bandwidth P1): read reference configuration at fixed work. Every
    # granted CPU initializes and validates; only the timed team changes. The
    # phase stops starting cases rather than overrun its 900-second budget.
    if [ "$plan" = 0 ] && [ $(( $(p1_now) + 64 + 5 )) -gt "$p1_end" ]; then
        case_no=$((case_no+1))
        echo "CASE $case_no $*"
        echo "SKIP $case_no p1 budget"
        return 0
    fi
    if [ "$plan" = 0 ]; then p1_clock before $((case_no+1)); fi
    # A failed or alarm-killed case is recorded and the phase goes on.
    if ! run --mib 2048 --passes 32 --placement spread --pages small --store ngo --prefetch shared --pf0 8 --pf1 64 --unroll 4 --chunk-lines 4096 --alarm 64 "$@"; then
        echo "FAILED $case_no"
    fi
    if [ "$plan" = 0 ]; then p1_clock after "$case_no"; fi
}
if [ "$plan" = 0 ]; then snapshot; fi
case "$phase" in
    p1|p1-plan)
        # docs/research/s15-29-delivery-curve.md. Core sets are evenly spaced over
        # the granted cores and never contain core 59, the reserved chase core.
        if [ "$plan" = 0 ]; then
            p1_end=$(( $(p1_now) + 900 ))
            for f in /proc/sys/kernel/random/boot_id /proc/version /sys/class/micras/*; do
                if [ -f "$f" ] && [ -r "$f" ]; then echo "FILE $f"; cat "$f"; echo; fi
            done
            # Registered PMU names only; nothing is opened or enabled.
            for d in /sys/bus/event_source/devices/*; do
                if [ -d "$d" ]; then echo "PMU $d"; fi
            done
        fi
        # No --cycles: perf_event_open is unverified on this kernel and the prime
        # suspect for case 1 outliving its alarm on the second attempt.
        t="--workload read --init-team all"
        # 1-8: 60/45/30/15 cores x 2/1 siblings.
        for n in 60 45 30 15; do
            for s in 2 1; do p1_case $t --cores "$n" --siblings "$s"; done
        done
        # 9-12: chase alone, with 30-core background, 59-core control, with 59-core background.
        p1_case --workload chase --chase-core 59 --chase-ms 400
        p1_case $t --cores 30 --siblings 2 --chase-core 59
        p1_case $t --cores 59 --siblings 2
        p1_case $t --cores 59 --siblings 2 --chase-core 59
        # 13: closing repeat of case 1 (drift).
        p1_case $t --cores 60 --siblings 2
        ;;
    p2|p2-plan)
        # 1-3: block / cyclic 4096 / rotated cyclic / permuted 2 MiB, all with
        # block-owned initialization; 4: cyclic-owned initialization control.
        p2_case read120 --schedule block,cyclic,rotate,permute --init-schedule block
        p2_case triad120 --schedule block,cyclic,rotate,permute --init-schedule block
        p2_case triad60 --schedule block,cyclic --init-schedule block
        p2_case triad120 --schedule block,cyclic --init-schedule cyclic
        ;;
    p2-confirm|p2-confirm-plan)
        # One surviving pair: fresh mapping, reversed ownership, other size.
        label=${2:-}
        pick=${3:-}
        case "$pick" in cyclic|rotate|permute) ;; *)
            echo "usage: sweep.sh p2-confirm read120|triad120|triad60 cyclic|rotate|permute" >&2; exit 2;;
        esac
        p2_case "$label" --schedule "block,$pick" --init-schedule block
        p2_case "$label" --schedule "block,$pick" --init-schedule "$pick"
        p2_case "$label" --schedule "block,$pick" --init-schedule block --mib 1536
        ;;
    gemv|gemv-plan)
        # 1-9: plain-read calibration for every memory/prefetch configuration.
        for t in 120 60 180 240; do gemv_case read --threads "$t"; done
        gemv_case read --pf0 32 --pf1 256
        gemv_case read --pf0 0 --pf1 128
        gemv_case read --pf0 8 --pf1 0
        gemv_case read --pages huge
        gemv_case read --unroll 8
        # 10-24: independent density ladders, then the larger vector shape.
        for f in fp32 int8 fp16; do
            for t in 120 60 180 240; do gemv_case gemv --format "$f" --threads "$t"; done
            gemv_case gemv --format "$f" --columns 11008
        done
        # 25-51: row streams, vector windows, coverage, pages and unroll.
        for f in fp32 int8 fp16; do
            gemv_case gemv --format "$f" --row-streams 1
            gemv_case gemv --format "$f" --row-streams 8
            gemv_case gemv --format "$f" --columns 11008 --column-block 256
            gemv_case gemv --format "$f" --columns 11008 --column-block 0
            gemv_case gemv --format "$f" --pf0 32 --pf1 256
            gemv_case gemv --format "$f" --pf0 0 --pf1 128
            gemv_case gemv --format "$f" --pf0 8 --pf1 0
            gemv_case gemv --format "$f" --pages huge
            gemv_case gemv --format "$f" --unroll 8
        done
        # 52-55: fresh allocations of the opening read and format references.
        gemv_case read
        for f in fp32 int8 fp16; do gemv_case gemv --format "$f"; done
        ;;
    third|third-plan)
        # 1-6: long calibration/references, including the read density winner.
        for w in triad read write copy rmw stencil; do third_case "$w"; done
        # 7-26: matched 1/2-thread-per-core tests, deeper prefetch per class.
        for w in read copy triad rmw stencil; do
            for t in 60 120; do
                third_case "$w" --threads "$t" --pf0 16 --pf1 128
                third_case "$w" --threads "$t" --pf0 32 --pf1 256
            done
        done
        # 27-38: isolate the 120-thread triad collapse, one control at a time.
        third_case triad --threads 120
        third_case triad --threads 120 --prefetch none
        third_case triad --threads 120 --pf0 0 --pf1 128
        third_case triad --threads 120 --pf0 16 --pf1 0
        third_case triad --threads 120 --pages small
        third_case triad --threads 120 --schedule cyclic
        third_case triad --threads 120 --chunk-lines 65536
        third_case triad --threads 120 --evict l2
        third_case triad --threads 120 --prefetch l2
        third_case triad --threads 120 --store nr
        third_case triad --threads 120 --store normal
        third_case triad --threads 120 --offset-lines 62
        # 39-46: write issue/dispatch/density and completion/eviction controls.
        for t in 60 240; do
            third_case write --threads "$t" --unroll 8
            third_case write --threads "$t" --chunk-lines 65536
        done
        third_case write --threads 120 --unroll 8
        third_case write --evict l2
        third_case write --fence chunk
        third_case write --schedule cyclic --chunk-lines 1024
        # 47-51: isolate eviction from the previously combined RMW changes.
        for t in 60 120; do
            third_case rmw --threads "$t" --evict none
            third_case rmw --threads "$t" --evict l2
        done
        third_case rmw --threads 120
        # 52: repeat the collapse reference; 53-58 close all opening references.
        third_case triad --threads 120
        for w in triad read write copy rmw stencil; do third_case "$w"; done
        ;;
    second|second-plan)
        # 1-18: triad calibration first; separate size from sample duration.
        for w in triad read write copy rmw stencil; do
            second_case "$w" --mib 256 --passes 8
            second_case "$w" --passes 8
            second_case "$w"
        done
        # 19-24: keep the final completion fence, remove intermediate fences.
        for w in triad read write copy rmw stencil; do
            second_case "$w" --pass-fence final
        done
        # 25-42: density x coordinated prefetch, with long samples.
        for w in read write copy triad rmw stencil; do
            second_case "$w" --threads 120 --pf0 8 --pf1 64
            second_case "$w" --threads 120 --pf0 32 --pf1 128
            second_case "$w" --threads 60 --pf0 32 --pf1 128
        done
        # 43-52: instruction issue, store density and combined class winners.
        second_case read --read-chains 1
        second_case read --read-chains 4
        second_case write --threads 240
        second_case write --store nr
        second_case write --store normal --prefetch exclusive
        second_case copy --schedule cyclic --chunk-lines 1024 --evict l2
        second_case triad --offset-lines 62 --unroll 8
        second_case triad --split 1 --chunk-lines 1024
        second_case rmw --schedule cyclic --chunk-lines 1024
        second_case stencil --chunk-lines 128 --evict l1
        # 53-58: new allocations, closing long references for every class.
        for w in triad read write copy rmw stencil; do second_case "$w"; done
        ;;
    probe)
        # Expose the actual registered PMUs/aliases rather than assuming Xeon
        # server event encodings work on KNC. Nothing is installed or enabled.
        "$binary" --probe 1
        for d in /sys/bus/event_source/devices/*; do
            [ -d "$d" ] || continue
            echo "PMU $d"
            for f in "$d"/type "$d"/cpumask "$d"/events/* "$d"/format/*; do
                if [ -r "$f" ]; then echo "FILE $f"; cat "$f"; fi
            done
        done
        ;;
    first)
        # 1: store semantics, then density and huge pages (8 cases).
        for s in normal nr ngo; do run --store "$s" --threads 0; done
        for t in 60 120; do run --threads "$t" --placement spread; done
        for t in 60 120 240; do run --threads "$t" --placement spread --pages huge; done
        # 2: two-level prefetch and exclusive ownership (6 cases).
        run --threads 60 --pages huge --prefetch none
        for pair in '8 32' '8 64' '16 64' '32 128'; do
            set -- $pair
            run --threads 60 --pages huge --pf0 "$1" --pf1 "$2"
        done
        run --threads 60 --pages huge --store normal --prefetch exclusive
        # 3: placement/channel conflicts, reusing the same allocation size (7).
        for off in 1 62 124 992; do run --threads 60 --pages huge --offset-lines "$off"; done
        run --threads 60 --pages huge --padding-lines 17
        run --threads 60 --pages huge --placement compact
        run --threads 60 --pages huge --placement reverse
        # 4: batching/blocking and first-touch order (6).
        for chunk in 128 1024; do
            run --threads 60 --pages huge --chunk-lines "$chunk" --split 1
            run --threads 60 --pages huge --chunk-lines "$chunk" --schedule cyclic
        done
        run --threads 60 --pages huge --first-touch serial --workload triad
        run --threads 60 --pages small --first-touch serial --workload triad
        # 5: instruction overhead, eviction, fence and far hint (7).
        for u in 1 8; do run --threads 60 --pages huge --unroll "$u"; done
        for ev in l1 l2 both; do run --threads 60 --pages huge --evict "$ev"; done
        run --threads 60 --pages huge --fence chunk
        run --threads 60 --pages huge --prefetch l2
        # 6: core scaling; then a closing reference for drift (4).
        for t in 16 32 48; do run --threads "$t" --pages huge --placement spread; done
        run --threads 60 --pages huge
        ;;
    confirm)
        # Append a chosen configuration to sweep.sh confirm arguments. Pair
        # reference/candidate twice to distinguish tuning from thermal drift.
        shift
        run --threads 60 --pages huge
        run "$@"
        run "$@"
        run --threads 60 --pages huge
        ;;
    *) echo "expected probe, first, second, second-plan, third, third-plan, gemv, gemv-plan, p2, p2-plan, p2-confirm, p2-confirm-plan, p1, p1-plan, or confirm" >&2; exit 2;;
esac
if [ "$plan" = 0 ]; then snapshot; fi
