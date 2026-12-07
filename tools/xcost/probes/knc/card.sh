#!/bin/sh
set -u
cd "$(dirname "$0")" || exit 2
export LD_LIBRARY_PATH="$PWD"
status=0
section() {
  label=$1
  shift
  echo "BEGIN $label"
  "$@"
  rc=$?
  echo "END $label status=$rc"
  [ "$rc" = 0 ] || status=1
}
clock() {
  date -u +%Y-%m-%d
  cat /sys/devices/system/cpu/cpu0/cpufreq/cpuinfo_cur_freq
}
echo "S16-243 compiler=ce1f78844d1"
section start_clock clock
section math ./place.mic pack ./math.mic
section process ./place.mic 1 ./process.mic
section visit_adaptive ./place.mic 60 ./visit.mic adaptive
section visit_fixed ./place.mic 60 ./visit.mic fixed
for team in 15 30 60 120 240; do
  section team_$team ./place.mic "$team" ./team.mic "$team"
done
section end_clock clock
exit "$status"
