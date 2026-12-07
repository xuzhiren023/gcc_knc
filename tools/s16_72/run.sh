#!/bin/sh
# One exclusive card allocation, one class-A process per arm.
set -eu
cd "$(dirname "$0")"
export LC_ALL=C LD_LIBRARY_PATH="$PWD" NPB_TIMER_FLAG=1
export OMP_DYNAMIC=FALSE OMP_PLACES=cores OMP_PROC_BIND=spread
unset GOMP_CPU_AFFINITY
chmod 700 launch mg-serial mg-private

for arm in serial private; do
    case "$arm" in serial) workers=1 ;; private) workers=60 ;; esac
    export OMP_NUM_THREADS="$workers"
    ./launch panel "$workers" 90 /dev/null "$arm.out" "$arm.err" "./mg-$arm" > "$arm.stats"
    echo "--- $arm ---"
    cat "$arm.stats" "$arm.err" "$arm.out"
    grep -Eq " workers=$workers exit=0 timeout=0$" "$arm.stats"
    grep -Eq '^ *Class *= *A *$' "$arm.out"
    grep -Eq '^ *Verification *= *SUCCESSFUL *$' "$arm.out"
    for field in 'Final norm bits [0-9A-Fa-f]{16} [0-9A-Fa-f]{16}' \
                 'L2 Norm is +[^ ]+' 'Error is +[^ ]+'; do
        test "$(grep -Ec "^ *$field *$" "$arm.out")" -eq 1
    done
    grep -E '^ *(Final norm bits|L2 Norm is|Error is) ' "$arm.out" > "$arm.values"
done
if ! cmp -s serial.values private.values; then
    echo 'Exact MG comparison failed'
    exit 1
fi

# The NPB resid section includes all timed residual calls; mg-resid is a subtotal.
awk '
    /wall_seconds=/ { split($1, wall, "="); time[arm,"wall"] = wall[2] }
    $1 ~ /^(resid|psinv|benchmk):?$/ {
        key = $1
        sub(/:$/, "", key)
        sub(/^[^:]*:[[:space:]]*/, "")
        time[arm,key] = $1
    }
    END {
        names[1]="resid"; names[2]="psinv"; names[3]="kernel"; names[4]="benchmk"; names[5]="wall"
        for (i=1; i<=5; ++i) {
            key = names[i]
            if (key == "kernel")
                for (a=1; a<=2; ++a) time[a,key] = time[a,"resid"] + time[a,"psinv"]
            if (time[1,key]+0 <= 0 || time[2,key]+0 <= 0) exit 1
            printf "MG %-7s serial_s=%.6f private_s=%.6f speedup=%.4fx\n", key,
                   time[1,key], time[2,key], time[1,key]/time[2,key]
        }
    }' arm=1 serial.stats serial.out arm=2 private.stats private.out
echo 'PASS class A verification, both final norm bit patterns and printed Error is match'
