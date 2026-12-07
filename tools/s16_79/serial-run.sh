#!/bin/sh
# The census launcher pins the child and writes its two streams to local files.
set -eu
cd "$(dirname "$0")"
export LC_ALL=C LD_LIBRARY_PATH="$PWD"
status=$(./launch panel 1 "$1" /dev/null hpcg.stdout hpcg.stderr ./symgs-serial)
cat hpcg.stdout
cat hpcg.stderr >&2
printf '%s\n' "$status"
case "$status" in
  *' workers=1 exit=0 timeout=0') exit 0 ;;
  *) exit 1 ;;
esac
