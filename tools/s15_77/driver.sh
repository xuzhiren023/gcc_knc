#!/bin/sh
# S15-77 card driver: one program's plan, all arms, serially in the job directory (runtimes knc|gcc5@LIB -> rt.*/).
#   run|KEY|ARM|SHOW|TIMEOUT|RM|BIN|ARGS  BIN (- = bin.ARM), LD_LIBRARY_PATH=rt.(knc|gcc5), RM deleted first; SHOW=1
#                                         prints stdout/stderr and keeps arrays.bin as keep.ARM
#   cmp|KEY|REF|ARM|ABSTOL|RELTOL         arrays: statistics, then the tolerance verdict;  drop|ARM
cd "$(dirname "$0")" || exit 2
here=$PWD
for f in *@*; do
  [ -f "$f" ] || continue
  mkdir -p "rt.${f%%@*}" && mv "$f" "rt.${f%%@*}/${f#*@}"
done
echo "S15J start plan=$1 uname=$(uname -r)"
echo "S15D probe"
while IFS='|' read -r kind key arm show tmo rm bin args; do
  case "$kind" in
  run)
    [ "$rm" = - ] || rm -f "$rm"
    rm -f arrays.bin
    [ "$bin" = - ] && bin=bin.$arm
    echo "S15B key=$key cfg=$arm"
    # shellcheck disable=SC2086
    LD_LIBRARY_PATH=$here/rt.${arm%%-*} ./s15tool run "$tmo" - out.txt err.txt "./$bin" $args
    if [ "$show" = 1 ]; then
      echo "S15O-BEGIN"; dd if=out.txt bs=1024 count=256 2>/dev/null; echo; echo "S15O-END"
      echo "S15E-BEGIN"; dd if=err.txt bs=1024 count=64 2>/dev/null; echo; echo "S15E-END"
      [ -f arrays.bin ] && mv arrays.bin "keep.$arm"
    fi
    echo "S15X key=$key cfg=$arm"
    ;;
  cmp)
    echo "S77C key=$key ref=$arm arm=$show"
    if [ -f "keep.$arm" ] && [ -f "keep.$show" ]; then
      ./s15tool cmp bin 1e308 1e308 "keep.$arm" "keep.$show"
      echo "S77V"
      ./s15tool cmp bin "$tmo" "$rm" "keep.$arm" "keep.$show"
    else
      echo "S15C fail missing-arrays"; echo "S77V"; echo "S15C fail missing-arrays"
    fi
    ;;
  drop) rm -f "keep.$key" ;;
  esac
done < "$1"
rm -f out.txt err.txt arrays.bin keep.*
echo "S15J end plan=$1"
