#!/bin/sh
# S15-97 card driver (BusyBox sh; lead only, through tools/card_run, inside the staged run directory).
#   run.sh cmp A B                 byte comparison of two dumps: prints BYTES ... EQUAL|DIFFER
#   run.sh TAG REPS N ARM...       each rep runs ./dgetf2-stock-TAG.mic N, then every ./dgetf2-ARM-TAG.mic N,
#                                  and compares each arm's dump (A, IPIV, INFO after DGETF2) with stock's.
# Exit 1 if a program fails or an arm is not byte-equal to stock.
set -u
same() {
    if [ -s "$1" ] && [ -s "$2" ] && cmp -s "$1" "$2"; then echo "BYTES $3 EQUAL"; return 0; fi
    echo "BYTES $3 DIFFER"; return 1
}
if [ "$1" = cmp ]; then same "$2" "$3" "$2 $3"; exit $?; fi
tag=$1 reps=$2 n=$3
shift 3
bad=0 rep=0
while [ "$rep" -lt "$reps" ]; do
    for arm in stock "$@"; do
        exe=./dgetf2-$arm-$tag.mic
        chmod u+x "$exe"
        rm -f "dgetf2-$arm.bin"
        S97_DUMP=dgetf2-$arm.bin "$exe" "$n" > out.txt 2> err.txt
        rc=$?
        if [ $rc -ne 0 ] || ! grep -q '^S97 ' out.txt; then
            echo "FAIL arm=$arm tag=$tag n=$n rep=$rep rc=$rc"; tail -n 3 err.txt; bad=1; continue
        fi
        sed -n "s/^S97 /S97 tag=$tag rep=$rep /p" out.txt
        [ "$arm" = stock ] && continue
        same dgetf2-stock.bin "dgetf2-$arm.bin" "arm=$arm tag=$tag n=$n rep=$rep" || bad=1
    done
    rep=$((rep + 1))
done
rm -f dgetf2-*.bin
exit $bad
