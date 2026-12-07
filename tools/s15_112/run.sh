#!/bin/sh
# S15-112 card driver (BusyBox sh; lead only, through tools/card_run, inside the staged run directory).
#   run.sh cmp A B               byte comparison of two dumps: prints BYTES ... EQUAL|DIFFER
#   run.sh REPS WORKLOAD ARM...  each rep runs ./ed-c.mic WORKLOAD (the natural C source, unchanged), then every
#                                ./ed-ARM.mic WORKLOAD, and compares each arm's score dump with ed-c's.
# Exit 1 if a program fails or an arm's scores are not byte-equal to ed-c's.
set -u
same() {
    if [ -s "$1" ] && [ -s "$2" ] && cmp -s "$1" "$2"; then echo "BYTES $3 EQUAL"; return 0; fi
    echo "BYTES $3 DIFFER"; return 1
}
if [ "$1" = cmp ]; then same "$2" "$3" "$2 $3"; exit $?; fi
reps=$1 work=$2
shift 2
bad=0 rep=0
while [ "$rep" -lt "$reps" ]; do
    for arm in c "$@"; do
        exe=./ed-$arm.mic
        chmod u+x "$exe"
        rm -f "ed-$arm.bin"
        S112_DUMP=ed-$arm.bin "$exe" "$work" > out.txt 2> err.txt
        rc=$?
        if [ $rc -ne 0 ] || ! grep -q '^S112 ' out.txt; then
            echo "FAIL arm=$arm work=$work rep=$rep rc=$rc"; tail -n 3 err.txt; bad=1; continue
        fi
        sed -n "s/^S112 /S112 rep=$rep /p" out.txt
        [ "$arm" = c ] && continue
        same ed-c.bin "ed-$arm.bin" "arm=$arm work=$work rep=$rep" || bad=1
    done
    rep=$((rep + 1))
done
rm -f ed-*.bin
exit $bad
