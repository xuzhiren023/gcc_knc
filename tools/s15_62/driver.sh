#!/bin/sh
# S15-62 card driver (project code). Runs one plan serially, one launch at a time, each in a fresh directory.
#   run|UNIT|CONFIG|BINARY|STDIN|SHOW|TIMEOUT|ARGS...
# SHOW=1 prints the full stdout (first launch of each unit and config); later launches print only S62R, whose
# fnv value must equal the first launch's. Every result line starts with S62; tools/s15_62.py collect reads them.
# LLVM test-suite programs get stdout and stderr in one file, as their reference outputs were made
# (timeit --redirect-output); the solver drivers keep stderr apart.
cd "$(dirname "$0")" || exit 2
here=$PWD
plan=$1
echo "S62J start plan=$plan uname=$(uname -r) cpus=$(grep -c ^processor /proc/cpuinfo)"
while IFS='|' read -r kind unit cfg bin stdin show tmo args; do
  [ "$kind" = run ] || continue
  rm -rf run && mkdir run && cd run || exit 2
  for f in ../*.in ../*.cnf ../input* ../words ../KL-* ../primes.b; do [ -f "$f" ] && ln -s "$f" . ; done
  if [ "$stdin" = - ]; then in=-; else in=$stdin; fi
  case $unit in odepack/*|quadpack/*) err=err.txt ;; *) err=out.txt ;; esac
  : > err.txt
  echo "S62B unit=$unit cfg=$cfg"
  # shellcheck disable=SC2086
  ../s62run "$tmo" "$in" out.txt "$err" "../$bin" $args
  if [ "$show" = 1 ]; then echo "S62O-BEGIN"; cat out.txt; echo "S62O-END"; fi
  echo "S62E-BEGIN"; tail -n 5 err.txt | cut -c1-300; echo "S62E-END"
  echo "S62X unit=$unit cfg=$cfg"
  cd "$here" || exit 2
done < "$plan"
rm -rf run
echo "S62J end plan=$plan"
