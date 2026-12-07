#!/bin/sh
# S16-286 (from S16-280's run-prof.sh): sample the serial arm of corpus gate programs with S16-149's
# profile-sigprof.so. usage: profile-run.sh CAP_SECONDS ID SINGLE_SECONDS [ID SINGLE_SECONDS ...]
# SINGLE_SECONDS is the measured wall time of one gate invocation (the S16-215 serial column). Each ID runs
# n = max(1, floor(PROFILE_BUDGET / SINGLE)) times (PROFILE_BUDGET seconds, default 30), never a count from an
# older build: S16-280 took S16-212's counts (B3 278 runs of 13.64 s) and overran its 1200 s cap 3x. The plan is
# printed first; one whose predicted time (sum of n * SINGLE * 1.15: sampler, startup and the 240-thread TBB
# start in C4) exceeds CAP_SECONDS is refused before anything runs (exit 2). PROFILE_PLAN_ONLY=1 stops after the
# plan (host check). All work stays under this script's directory, so card_run owns every process.
# Stage beside it: profile-sigprof.so, lib*.so.*, compare-cb.sh, compare-hns.sh and the ID__* files.
# Output, per target process (prof.py): S280PROF BEGIN id=ID n=N | ACCOUNT ... | PROC | MAP <maps line> |
# PC <hex> | END id=ID rc=RC secs=S
set -u
here=$(cd "$(dirname "$0")" && pwd)
cap=${1:?usage: profile-run.sh CAP_SECONDS ID SINGLE_SECONDS ...}; shift
plan=$(printf '%s\n' "$@" | awk -v budget="${PROFILE_BUDGET:-30}" -v cap="$cap" '
    NR % 2 == 1 { id = $0; next }
    {
        if ($0 !~ /^[0-9]+([.][0-9]*)?$/ || $0 + 0 <= 0) { print "BAD " id; exit }
        n = int(budget / $0); if (n < 1) n = 1
        t = n * $0 * 1.15; total += t
        printf "RUN %s %d %.2f %.2f\n", id, n, $0, t
    }
    END { if (NR % 2) print "BAD odd"; printf "TOTAL %.2f %s\n", total, cap }')
case "$plan" in *BAD*) echo "S280PROF REFUSED usage: ID SINGLE_SECONDS pairs: $plan" | head -n 1; exit 2 ;; esac
echo "$plan" | awk '$1 == "RUN" { printf "S280PROF PLAN id=%s n=%s single=%s predicted=%s\n", $2, $3, $4, $5 }
    $1 == "TOTAL" { printf "S280PROF PLAN total=%s cap=%s\n", $2, $3 }'
if echo "$plan" | awk '$1 == "TOTAL" { exit !($2 > $3) }'; then
    echo "S280PROF REFUSED predicted time is over the cap"; exit 2
fi
[ "${PROFILE_PLAN_ONLY:-}" != 1 ] || exit 0
cd "$here"; chmod +x ./*.mic 2>/dev/null
ulimit -s 65536
cs() { read -r u rest </proc/uptime; echo "${u%.*}${u#*.}"; }
echo "$plan" | awk '$1 == "RUN" { print $2, $3 }' > "$here/profile-plan"
while read -r id n; do
    case "$id" in B*|C*) cmpsh="$here/compare-cb.sh" ;; *) cmpsh="$here/compare-hns.sh" ;; esac
    w=$(mktemp -d "$here/prof.XXXXXX"); mkdir "$w/stage"
    for f in "$here"/lib*.so.* "$here/$id"__*; do
        [ -f "$f" ] || continue
        name=${f##*/}; dest="$w/stage/${name##*__}"
        case "$dest" in
            *-serial.mic) printf '#!/bin/sh\nLD_PRELOAD=%s/profile-sigprof.so exec %s "$@"\n' "$here" "$f" > "$dest"
                          chmod 700 "$dest" ;;
            *-parallel.mic) ;;
            *) ln -s "$f" "$dest" ;;
        esac
    done
    export KNC_CORPUS_STAGE="$w/stage" KNC_CORPUS_ROUND2=1 KNC_PROFILE_LOG="$w/trace" OMP_NUM_THREADS=1
    echo "S280PROF BEGIN id=$id n=$n"
    rc=0; i=0; t0=$(cs)
    while [ "$i" -lt "$n" ]; do
        mkdir "$w/r$i"; cd "$w/r$i"
        sh "$cmpsh" "$id" serial > out.txt 2> err.txt < /dev/null || { rc=$?; tail -n 5 err.txt; }
        cd "$here"; rm -rf "$w/r$i"; i=$((i+1))
    done
    t1=$(cs)
    awk '/^PROFILE_ACCOUNT / { print "S280PROF ACCOUNT " substr($0, 17) }
         /^PROFILE_MAPS_BEGIN$/ { print "S280PROF PROC" }
         /^[[:xdigit:]]+-[[:xdigit:]]+ ..x. / { print "S280PROF MAP " $0 }
         /^PROFILE_PC / { print "S280PROF PC " $2 }
         /^PROFILE_BLOCKED/ { print "S280PROF " $0 }' "$w/trace"
    echo "S280PROF END id=$id rc=$rc secs=$(echo "$t0 $t1" | awk '{printf "%.2f", ($2-$1)/100}')"
    rm -rf "$w"
done < "$here/profile-plan"
rm -f "$here/profile-plan"
