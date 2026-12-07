#!/bin/sh
# S15-98 card driver (BusyBox sh; lead only, through tools/card_run): every launch of one plan, in the job directory.
# Plan line: KEY|ARM|REP|TIMEOUT|BIN|ENV|DUMP|ARGS   ENV: VAR=value words for this launch; DUMP=1: verify launch,
# both arrays are dumped and compared with arm ser's dump of the same key (S98V). Output per launch:
#   S98B key arm rep / S98T wall, CPU, exit / S98O program stdout / S98E the program's S98 line / S98V / S98X
cd "$(dirname "$0")" || exit 2
mkdir -p rt
for f in rt@*; do
  [ -f "$f" ] && mv "$f" "rt/${f#rt@}"
done
chmod u+x ./s98run ./bin.* 2>/dev/null
echo "S98J start plan=$1 uname=$(uname -r) hugepages_free=$(sed -n 's/^HugePages_Free: *//p' /proc/meminfo)"
refkey=
while IFS='|' read -r key arm rep tmo bin envs dump args; do
  rm -f dump.bin out.txt err.txt
  [ "$key" = "$refkey" ] || rm -f ref.bin
  echo "S98B key=$key arm=$arm rep=$rep"
  [ "$dump" = 1 ] && envs="$envs S98_DUMP=dump.bin"
  # shellcheck disable=SC2086
  env $envs LD_LIBRARY_PATH="$PWD/rt" ./s98run "$tmo" out.txt err.txt "./$bin" $args
  dd if=out.txt bs=1024 count=8 2>/dev/null | sed 's/^/S98O /'
  grep '^S98 ' err.txt | sed 's/^S98 /S98E /'
  grep -v '^S98 ' err.txt | dd bs=1024 count=2 2>/dev/null | sed 's/^/S98! /'
  if [ "$dump" = 1 ]; then
    if [ "$arm" = ser ]; then
      [ -f dump.bin ] && mv dump.bin ref.bin
      refkey=$key
      ./s98run cmp ref.bin ref.bin
    else
      ./s98run cmp ref.bin dump.bin
    fi
  fi
  echo "S98X"
done < "$1"
rm -f out.txt err.txt dump.bin ref.bin
echo "S98J end plan=$1"
