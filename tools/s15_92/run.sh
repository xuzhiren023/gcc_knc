#!/bin/sh
# S15-92 card driver (BusyBox sh; lead only, through tools/card_run, inside the staged run directory).
#   run.sh cmp A B                         byte comparison of two dumps: prints BYTES ... EQUAL|DIFFER
#   run.sh PROG TAG REPS ARM... [-- ARGS]  each rep runs ./PROG-stock-TAG.mic, then every ./PROG-ARM-TAG.mic,
#                                          one after the other, and compares each arm's dump with stock's.
# A dump holds the intermediate matrix and the right-hand sides (S92_DUMP, written outside the timers).
# Exit 1 if a program fails or an arm other than "naive" (expected to differ) is not byte-equal to stock.
set -u
same() {
    if [ -s "$1" ] && [ -s "$2" ] && cmp -s "$1" "$2"; then echo "BYTES $3 EQUAL"; return 0; fi
    echo "BYTES $3 DIFFER"; return 1
}
if [ "$1" = cmp ]; then same "$2" "$3" "$2 $3"; exit $?; fi
prog=$1 tag=$2 reps=$3
shift 3
arms=
while [ $# -gt 0 ] && [ "$1" != -- ]; do arms="$arms $1"; shift; done
[ $# -gt 0 ] && shift
bad=0 rep=0
while [ "$rep" -lt "$reps" ]; do
    for arm in stock $arms; do
        exe=./$prog-$arm-$tag.mic
        chmod u+x "$exe"
        S92_DUMP=$prog-$arm.bin "$exe" "$@" > out.txt 2> err.txt
        rc=$?
        if [ $rc -ne 0 ] || ! grep -q '^S92 ' out.txt; then
            echo "FAIL prog=$prog arm=$arm tag=$tag rep=$rep rc=$rc"; tail -n 3 err.txt; bad=1; continue
        fi
        sed -n "s/^S92 /S92 tag=$tag rep=$rep /p" out.txt
        [ "$arm" = stock ] && continue
        same "$prog-stock.bin" "$prog-$arm.bin" "prog=$prog arm=$arm tag=$tag rep=$rep" || [ "$arm" = naive ] || bad=1
        rm -f "$prog-$arm.bin"
    done
    rep=$((rep + 1))
done
exit $bad
