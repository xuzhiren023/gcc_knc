#!/bin/sh
set -eu
cd "$(dirname "$0")"
export LD_LIBRARY_PATH="$PWD" LC_ALL=C OMP_DYNAMIC=FALSE OMP_PROC_BIND=spread
unset OMP_PLACES OMP_NUM_THREADS OMP_THREAD_LIMIT OMP_WAIT_POLICY
unset GOMP_SPINCOUNT GOMP_CPU_AFFINITY GOMP_KNC_THREADS_PER_CORE
chmod 700 fork-affinity diagnose-launch

case "$1" in
  red) rounds=4 ;;
  green)
    rounds=3
    mkdir -p old
    ln -sf ../libgomp-old.so.1 old/libgomp.so.1 ;;
  *) exit 2 ;;
esac

status=0
round=1
while [ "$round" -le "$rounds" ]; do
  arms=new
  if [ "$1" = green ]; then
    if [ "$round" = 2 ]; then arms='new baseline'; else arms='baseline new'; fi
  fi
  for arm in $arms; do
    densities='1 2 3 4'
    if [ "$1" = red ]; then densities=2; fi
    for density in $densities; do
      echo "BEGIN fork-affinity round=$round runtime=$arm density=$density"
      rc=0
      ./diagnose-launch exec-spread 60 "s$density" /bin/sh -c '
        unset OMP_PLACES
        if [ "$2" = baseline ]; then export LD_LIBRARY_PATH=old:.; fi
        exec ./fork-affinity "$1" "$2"' sh "$density" "$arm" || rc=$?
      echo "END fork-affinity round=$round runtime=$arm density=$density status=$rc"
      if [ "$rc" -gt "$status" ]; then status=$rc; fi
    done
  done
  round=$((round + 1))
done

if [ "$1" = green ]; then
  echo "BEGIN placement sequence"
  rc=0
  OMP_NUM_THREADS=120,2 OMP_PROC_BIND=spread,spread OMP_MAX_ACTIVE_LEVELS=2 \
    ./fork-affinity sequence || rc=$?
  echo "END placement sequence status=$rc"
  if [ "$rc" -gt "$status" ]; then status=$rc; fi
fi
exit "$status"
