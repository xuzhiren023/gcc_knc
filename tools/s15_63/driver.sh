#!/bin/sh
# S15-63 card driver (project code). Runs one plan serially; every launch starts in a fresh directory.
#   run|KEY|CONFIG|BINARY|STDIN|OUTPUTS|MASK|SHOW|HASH|TIMEOUT|ARGS...   launch, keep OUTPUTS (comma list;
#                                      stdout/stderr name the streams, MASK is an ERE of lines to drop)
#   cmp|KEY|REFCONFIG|CONFIG|OUTPUTS|MODE|ABSTOL|RELTOL                  compare kept outputs (text|bin)
#   drop|KEY                                                              free the kept outputs of KEY
# Every result line starts with S15; the host collector (tools/s15_63.py collect) reads them.
cd "$(dirname "$0")" || exit 2
here=$PWD
plan=$1
export LD_LIBRARY_PATH=$here
echo "S15J start plan=$plan uname=$(uname -r) cpus=$(grep -c ^processor /proc/cpuinfo)"
mkdir -p keep || exit 2
echo "S15D probe head=$(echo abc | head -c 2 2>&1) dd=$(echo abc | dd bs=1 count=2 2>/dev/null)"
while IFS='|' read -r kind key a b c d e f g h args; do
  case "$kind" in
  run)
    cfg=$a bin=$b stdin=$c outs=$d mask=$e show=$f hash=$g tmo=$h
    rm -rf run && mkdir run && cd run || exit 2
    if [ "$stdin" = - ]; then in=-; else in=../$stdin; fi
    echo "S15B key=$key cfg=$cfg"
    # shellcheck disable=SC2086
    status=$(../s15tool run "$tmo" "$in" out.txt err.txt "../$bin" $args)
    echo "$status"
    code=$(echo "$status" | sed -n 's/.* exit=\([0-9]*\) .*/\1/p')
    if [ "$show" = 1 ]; then
      echo "S15O-BEGIN"; dd if=out.txt bs=1024 count=256 2>/dev/null; echo; echo "S15O-END"
    fi
    echo "S15E-BEGIN"; tail -n 5 err.txt | cut -c1-300; echo "S15E-END"
    for o in $(echo "$outs" | tr ',' ' '); do
      [ "$o" = - ] && continue
      case $o in stdout) src=out.txt ;; stderr) src=err.txt ;; *) src=$o ;; esac
      if [ ! -f "$src" ]; then echo "S15K missing file=$o"; continue; fi
      if [ "$mask" != - ] && { [ "$o" = stdout ] || [ "$o" = stderr ]; }; then
        grep -v -E "$mask" "$src" > "$src.masked"; src=$src.masked
      fi
      mv "$src" "../keep/$key.$cfg.$o" && echo "S15K kept file=$o bytes=$(wc -c < "../keep/$key.$cfg.$o")"
    done
    echo "S15X key=$key cfg=$cfg"
    cd "$here" || exit 2
    ;;
  cmp)
    for o in $(echo "$c" | tr ',' ' '); do
      echo "S15F key=$key ref=$a cfg=$b file=$o"
      if [ -f "keep/$key.$a.$o" ] && [ -f "keep/$key.$b.$o" ]; then
        ./s15tool cmp "$d" "$e" "$f" "keep/$key.$a.$o" "keep/$key.$b.$o"
      else
        echo "S15C fail missing-output"
      fi
    done
    ;;
  drop) rm -f keep/"$key".* ;;
  esac
done < "$plan"
rm -rf run keep
echo "S15J end plan=$plan"
