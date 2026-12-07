#!/bin/sh
set -eu
cd "$(dirname "$0")"
export LD_LIBRARY_PATH="$PWD" LC_ALL=C OMP_DYNAMIC=FALSE
unset OMP_NUM_THREADS OMP_THREAD_LIMIT OMP_PROC_BIND OMP_PLACES GOMP_CPU_AFFINITY GOMP_SPINCOUNT OMP_WAIT_POLICY GOMP_KNC_THREADS_PER_CORE
chmod 700 calibrate density-launch
echo "BEGIN calibration round=$1"
case "$1" in
  0|1) order="0 1 2 3 4 5 6 7 8 9 10 11 12";;
  2) order="12 11 10 9 8 7 6 5 4 3 2 1 0";;
  3) order="6 7 8 9 10 11 12 0 1 2 3 4 5";;
  4) order="5 4 3 2 1 0 12 11 10 9 8 7 6";;
  5) order="0 2 3 4 6 7 8 9 10 11 12";;  # Post-S16-104 dense rows, serial and resize controls.
  *) exit 2;;
esac
for k in $order; do
  if [ "$k" -eq 0 ]; then c=1; d=1
  else c=$((15 << ((k-1)/4))); d=$((1+(k-1)%4))
  fi
  ./density-launch exec-spread "$c" "s$d" ./calibrate "$c" "$d" "$1"
done
echo "END calibration round=$1"
