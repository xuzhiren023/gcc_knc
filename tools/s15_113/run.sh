#!/bin/sh
# S15-113 driver (BusyBox sh; on the card lead only, through tools/card_run, inside the staged run directory).
#   run.sh cmp A B                    byte comparison of two outputs: prints BYTES ... EQUAL|DIFFER
#   run.sh check EXT                  qualification: bptest, then both sources x both packed arms on small
#                                     shapes, every generation compared with the byte program's
#   run.sh time EXT SRC REPS W H GENS [W H GENS ...]
#                                     per shape and rep: dense, words, imci (packed for the whole run), then
#                                     words and imci converting after every update; final bytes compared
# Exit 1 if a program fails or an output is not byte-equal to the byte program's.
set -u
same() {
    if [ -s "$1" ] && [ -s "$2" ] && cmp -s "$1" "$2"; then echo "BYTES $3 EQUAL"; return 0; fi
    echo "BYTES $3 DIFFER"; return 1
}
# go LABEL PROGRAM ARGS...: run, relabel its S113 lines, fail on a nonzero exit or a missing result line
go() {
    label=$1; shift
    "$@" > out.txt 2> err.txt
    rc=$?
    if [ $rc -ne 0 ] || ! grep -q '^S113 ' out.txt; then echo "FAIL $label rc=$rc"; tail -n 3 err.txt; return 1; fi
    sed -n "s/^S113P* /& $label /p" out.txt
}
[ "$1" = cmp ] && { same "$2" "$3" "$2 $3"; exit $?; }
mode=$1 ext=$2 bad=0
shift 2
chmod u+x ./*"$ext" 2> /dev/null
if [ "$mode" = check ]; then
    ./bptest"$ext" || bad=1
    for src in life morph; do
        for shape in "5 3 4" "63 9 6" "64 7 6" "65 5 6" "109 31 8" "513 6 5" "600 9 6" "1030 4 4"; do
            set -- $shape
            rm -f final-*.bin trace-*.bin
            go "arm=dense" ./$src-dense"$ext" $1 $2 $3 11 final-dense.bin trace-dense.bin > /dev/null || bad=1
            for arm in words imci; do
                go "arm=$arm" ./$src-$arm"$ext" $1 $2 $3 11 final-$arm.bin trace-$arm.bin > /dev/null || bad=1
                same trace-dense.bin trace-$arm.bin "src=$src arm=$arm w=$1 h=$2 gens=$3 bytes=$(($1 * $2 * $3))" || bad=1
                same final-dense.bin final-$arm.bin "final src=$src arm=$arm w=$1 h=$2" > /dev/null || bad=1
            done
        done
    done
    rm -f final-*.bin trace-*.bin out.txt err.txt
    exit $bad
fi
src=$1 reps=$2
shift 2
while [ $# -ge 3 ]; do
    rep=0
    while [ "$rep" -lt "$reps" ]; do
        go "arm=dense mode=chain rep=$rep" ./$src-dense"$ext" $1 $2 $3 11 final-dense.bin || bad=1
        for arm in words imci; do
            go "arm=$arm mode=chain rep=$rep" ./$src-$arm"$ext" $1 $2 $3 11 final-$arm.bin || bad=1
            same final-dense.bin final-$arm.bin "src=$src arm=$arm mode=chain w=$1 h=$2 gens=$3 rep=$rep" || bad=1
            (export S113_ONESHOT=1; go "arm=$arm mode=oneshot rep=$rep" ./$src-$arm"$ext" $1 $2 $3 11 final-$arm.bin) || bad=1
            same final-dense.bin final-$arm.bin "src=$src arm=$arm mode=oneshot w=$1 h=$2 gens=$3 rep=$rep" || bad=1
        done
        rep=$((rep + 1))
    done
    shift 3
done
rm -f final-*.bin out.txt err.txt
exit $bad
