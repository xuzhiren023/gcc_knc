#!/bin/sh
# S16-59. Supply staged executable names (one per compiler/optimization arm).
set -eu
[ "$#" -gt 0 ] || exit 2
if [ "$1" = fractional ] || [ "$1" = compare ]; then
    mode=$1
    shift
    [ "$#" -ge 2 ] || exit 2
    for arm do
        echo "fractional arm=$arm"
        "./$arm" fractional
    done
    [ "$mode" = compare ] || exit 0
else
    for arm do
        echo "check arm=$arm"
        "./$arm" check
    done
fi
round=1
while [ "$round" -le 5 ]; do
    for arm do
        echo "round=$round arm=$arm"
        "./$arm" time
    done
    first=$1
    shift
    set -- "$@" "$first"
    round=$((round + 1))
done
