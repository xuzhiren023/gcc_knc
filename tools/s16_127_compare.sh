#!/bin/sh
set -eu
status=0
echo 'BEGIN families'
./families > actual || status=1
cat actual
awk '/^x87-add-pd / { print "known deviation (ADR-0003 point 6)", FILENAME, $0; n++ } END {exit n != 2}' s16_127_x64.rows actual || status=1
sed '/^x87-add-pd /d' s16_127_x64.rows > expected
sed '/^x87-add-pd /d' actual > exact
cmp expected exact || status=1
printf '%s\n' 'END families' 'BEGIN fast-edges'
./fast-edges > fast || status=1
cat fast
sed -n '/^truncate /p; /^sub-NaN /p' expected > expected-fast
sed '/^x87-add-pd /d' fast > actual-fast
cmp expected-fast actual-fast || status=1
echo 'END fast-edges'
exit "$status"
