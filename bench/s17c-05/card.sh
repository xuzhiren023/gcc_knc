#!/bin/sh
set -eu
cd "$(dirname "$0")"
export LC_ALL=C
for arm in copy-off copy-on; do
  echo "BEGIN $arm"
  "./$arm" 2>&1
  echo "END $arm"
done
