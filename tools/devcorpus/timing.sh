#!/bin/sh
set -eu
export LC_ALL=C OMP_DYNAMIC=FALSE OMP_THREAD_LIMIT=60
root=$PWD
if [ -f "$root/compiler.txt" ]; then
    export KNC_CORPUS_ROUND2=1 GCC_KNC_PHINIX_REPORT=1
fi

clock_cs() {
    read -r uptime rest </proc/uptime
    echo "$(( ${uptime%.*} * 100 + 1${uptime#*.} - 100 ))"
}

diff_evidence() (
    printf 'BEGIN diff %s\n' "${1##*/}"
    hash=sha256sum
    command -v "$hash" >/dev/null 2>&1 || hash=md5sum
    for file do
        if [ -f "$file" ]; then
            printf 'BYTES %s %s\n' "$(wc -c <"$file")" "$file"
            "$hash" "$file" || printf 'Hash unavailable for %s\n' "$file"
        else
            printf 'MISSING %s\n' "$file"
        fi
    done
    if [ -f "$1" ] && [ -f "$2" ]; then
        echo 'CMP (one-based offset, left and right octal bytes)'
        cmp -l "$1" "$2" 2>&1 | head -n 8
        if grep -Iq . "$1" && grep -Iq . "$2"; then
            diff "$1" "$2" | awk '
                /^---([[:blank:]]|$)|^\+\+\+ / { next }
                /^[-<]/ && left++ < 5 { print substr($0, 1, 240) }
                /^[+>]/ && right++ < 5 { print substr($0, 1, 240) }
                left >= 5 && right >= 5 { exit }'
        fi
    fi
    printf 'END diff %s\n' "${1##*/}"
)

compare() {
    left=$1 right=$2 name=
    for file in "$left"/* "$right"/*; do
        [ -f "$file" ] || continue
        name=${file##*/}
        [ -s "$left/$name" ] && [ -s "$right/$name" ] &&
            cmp -s "$left/$name" "$right/$name" && continue
        printf 'Different or missing %s\n' "$name"
        diff_evidence "$left/$name" "$right/$name"
        return 1
    done
    [ -n "$name" ] || { printf 'Both capture directories are empty\n'; return 1; }
}

report_regions() {
    read -r site <"$stage/parloops-site" || return 2
    if [ "$site" = 0 ]; then
        printf 'REGIONS 0 MULTITHREAD 0\nno parloops site\n'
        return
    fi
    awk '
        /^PHINIX report v[0-9]+ / { report = 1 }
        / region=[0-9]+ parallel=[0-9]+ / {
            for (j = 1; j <= NF; j++) {
                split($j, kv, "=")
                if (kv[1] == "parallel") total += kv[2]
                if (kv[1] ~ /-serial$/) reasons[kv[1]] += kv[2]
                if (kv[1] == "dropped") dropped += kv[2]
                if (kv[1] == "workers") {
                    n = split(kv[2], workers, ",")
                    for (k = 1; k <= n; k++) {
                        split(workers[k], team, ":")
                        count[team[1]] += team[2]
                    }
                }
            }
        }
        END {
            for (i = 2; i <= 240; i++) multi += count[i]
            if (!report || dropped || total != multi) {
                print "Missing or incomplete PHINIX region data"
                exit 2
            }
            print "REGIONS", total+0, "MULTITHREAD", multi+0
            for (i = 1; i <= 240; i++) if (count[i]) print "TEAM", i, count[i]
            for (reason in reasons) if (reasons[reason]) print "SERIAL_REASON", reason, reasons[reason]
            if (!total) {
                if (count[1]) print "site present, no region ran (guard)"
                else print "site present, no region ran (input path)"
            }
        }' trial/stderr
}

precision64() (
    printf 'BEGIN %s precision64\n' "$id"
    mkdir -p precision64/stage
    for file in "$stage"/*; do
        dest=precision64/stage/${file##*/}
        case "$file" in
            *.mic)
                printf '#!/bin/sh\nLD_PRELOAD="%s/precision64.so" exec "%s" "$@"\n' "$root" "$file" >"$dest"
                chmod 700 "$dest" ;;
            *) ln -s "$file" "$dest" ;;
        esac
    done
    cd precision64
    export KNC_CORPUS_STAGE="$PWD/stage"
    if (unset GOMP_CPU_AFFINITY
        "$root/claude-pin" "$serial_cpu" 0 /bin/sh "$root/compare.sh" "$id" serial) >serial.log 2>&1 &&
        /bin/sh "$root/compare.sh" "$id" parallel >parallel.log 2>&1; then
        if compare serial/result parallel/result; then
            echo 'PRECISION64 byte match'
        else
            echo 'PRECISION64 different'
            for name in concentrations.bin solution.bin; do
                if [ -s "serial/result/$name" ] && [ -s "parallel/result/$name" ] &&
                    ! cmp -s "serial/result/$name" "parallel/result/$name"; then
                    printf 'BEGIN field %s\n' "$name"
                    "$root/evidence-fields.mic" raw "serial/result/$name" "parallel/result/$name"
                    printf 'END field %s\n' "$name"
                fi
            done
        fi
    else
        echo 'PRECISION64 arm failed'
        for log in serial.log parallel.log; do [ ! -f "$log" ] || tail -n 12 "$log"; done
    fi
    printf 'END %s precision64\n' "$id"
)

measure() {
    id=$1 arm=$2 stage=$root/$1/stage
    export KNC_CORPUS_STAGE="$stage" KNC_REGION_PROBE="$root/regions.so"
    total=0 repeat=0 bad=0
    if [ "${KNC_CORPUS_ROUND2:-}" = 1 ]; then
        limit=1
        [ "$arm" != serial ] || limit=2
    elif [ "$arm" = parallel ]; then read -r limit <repeats || return 2
    else limit=10000; fi
    while [ "$repeat" -lt "$limit" ]; do
        repeat=$((repeat + 1))
        rm -rf trial
        mkdir trial
        before=$(clock_cs)
        (cd trial; /bin/sh "$root/compare.sh" "$id" "$arm") >trial/stdout 2>trial/stderr || {
            code=$?
            head -n 10 trial/stderr
            tail -n 10 trial/stderr
            printf 'ARM %s exit=%s\n' "$arm" "$code"
            return "$code"
        }
        if [ "${KNC_CORPUS_ROUND2:-}" != 1 ] || [ "$repeat" -eq 1 ]; then
            total=$((total + $(clock_cs) - before))
        fi
        if [ "$arm" = serial ] && [ "$repeat" -eq 1 ]; then
            mv trial/serial/result reference
        elif [ "$bad" -eq 0 ]; then
            compare reference "trial/$arm/result" || bad=1
        fi
        if [ "$arm" = parallel ] && [ "${KNC_CORPUS_ROUND2:-}" != 1 ]; then
            awk '/^GOMP start$/ { ++starts } /^GOMP loaded$/ { ++loads }
                 /^GOMP [0-9]+ / { print }
                 END { if (!starts || starts != loads) exit 1 }' trial/stderr >>regions ||
                { echo 'Missing region probe data'; return 2; }
        elif [ "${KNC_CORPUS_ROUND2:-}" != 1 ] && [ "$total" -ge 1200 ]; then
            break
        fi
    done
    if [ "${KNC_CORPUS_ROUND2:-}" = 1 ] && [ "$arm" = serial ]; then
        printf 'SERIAL_REPEAT untimed=1 results_differ=%s\n' "$bad"
        repeat=1
    fi
    printf 'ARM %s seconds=%d.%02d repeats=%s results_differ=%s\n' \
        "$arm" "$((total / 100))" "$((total % 100))" "$repeat" "$bad"
    if [ "$id" = G2 ] && [ "${KNC_CORPUS_ROUND2:-}" = 1 ]; then
        printf 'G2_CAPTURE_BYTES %s %s\n' "$arm" "$(wc -c <"trial/$arm/result/concentrations.bin")"
    fi
    if [ "$arm" = serial ]; then
        printf '%s\n' "$repeat" >repeats
    elif [ "${KNC_CORPUS_ROUND2:-}" = 1 ]; then
        region_status=0
        report_regions || region_status=$?
        if [ "$bad" -eq 1 ] && [ -f "$root/precision64.so" ]; then precision64; fi
        return "$region_status"
    else
        awk '/^GOMP [0-9]+ / { count[$2]+=$3; total+=$3; if ($2>1) multi+=$3 }
             END { print "REGIONS", total+0, "MULTITHREAD", multi+0
                   for (i=1; i<=240; i++) if (count[i]) print "TEAM", i, count[i]
                   if (!total) print "no parloops site" }' regions
    fi
}

if [ "${1:-}" = --report ]; then
    stage=$2
    report_regions
    exit
fi
if [ "${1:-}" = --arm ]; then
    root=$2
    measure "$3" "$4"
    exit
fi
cores=$(awk -F: '
    FNR == NR && /^Cpus_allowed_list:/ {
        n = split($2, ranges, ",")
        for (i = 1; i <= n; i++) {
            m = split(ranges[i], bounds, "-")
            for (j = bounds[1]+0; j <= bounds[m]+0; j++) allowed[j] = 1
        }
    }
    FNR != NR && /^processor/ { cpu = $2+0 }
    FNR != NR && /^core id/ && allowed[cpu] && !seen[$2+0]++ { print cpu }
' /proc/self/status /proc/cpuinfo)
export GOMP_CPU_AFFINITY="$cores"
[ "$(printf '%s\n' "$cores" | wc -l)" -eq 60 ] || exit 2
ulimit -s 65536
for id do
    mkdir -p "$id/stage"
    for file in "$root"/lib*.so.*; do
        [ ! -f "$file" ] || ln -s "$file" "$id/stage/${file##*/}"
    done
    for file in "$root/$id"__*; do
        dest=$id/stage/${file##*__}
        case "$dest" in
            *-parallel.mic)
                if [ "${KNC_CORPUS_ROUND2:-}" = 1 ]; then
                    ln -s "$file" "$dest"
                    continue
                fi
                printf '#!/bin/sh\necho "GOMP start" >&2\nLD_PRELOAD="$KNC_REGION_PROBE" exec "%s" "$@"\n' "$file" >"$dest"
                chmod 700 "$dest" ;;
            *) ln -s "$file" "$dest" ;;
        esac
    done
done
ids="$*"
set -- $cores
serial_cpu=$1
for id in $ids; do
    cpu=$1
    shift
    (cd "$id"; code=0
        unset GOMP_CPU_AFFINITY
        printf 'SERIAL_CPU %s\n' "$cpu"
        "$root/claude-pin" "$cpu" 0 /bin/sh "$root/claude-program" --arm "$root" "$id" serial || code=$?
        echo "$code" >serial.exit) >"$id/serial.log" 2>&1 &
done
wait
for id in $ids; do
    printf 'BEGIN %s\n' "$id"
    if [ "${KNC_CORPUS_ROUND2:-}" = 1 ]; then cat "$root/compiler.txt"; fi
    cat "$id/serial.log"
    if [ "$(cat "$id/serial.exit")" -eq 0 ]; then
        (cd "$id"; measure "$id" parallel) || printf 'Pair failed with exit %s\n' "$?"
    fi
    printf 'END %s\n' "$id"
done
