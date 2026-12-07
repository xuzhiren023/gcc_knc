#!/bin/sh
set -eu
status=0
./packed-string > actual.rows || status=$?
echo 'BEGIN packed-string'
cat actual.rows
echo 'END packed-string'
cmp x64.rows actual.rows || status=1
exit "$status"
