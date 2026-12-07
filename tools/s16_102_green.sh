#!/bin/sh
set -eu
cd "$(dirname "$0")"
export LC_ALL=C OMP_DYNAMIC=FALSE
unset OMP_NUM_THREADS OMP_THREAD_LIMIT OMP_PROC_BIND OMP_PLACES GOMP_CPU_AFFINITY GOMP_SPINCOUNT OMP_WAIT_POLICY GOMP_KNC_THREADS_PER_CORE
export LD_LIBRARY_PATH="$PWD"
chmod 700 density spectral-serial spectral-adaptive
for mode in default clip capped repeat inactive grow; do
  echo "BEGIN $mode"
  case $mode in
    default) ./density ;;
    capped) OMP_THREAD_LIMIT=16 ./density clip ;;
    *) ./density "$mode" ;;
  esac
  echo "END $mode"
done
for n in 100 1000; do
  echo "BEGIN spectral n=$n"
  S91_DUMP=1 ./spectral-serial "$n" > strict.txt
  mv dump.bin strict.bin
  S91_DUMP=1 ./spectral-adaptive "$n" > actual.txt 2> forks.txt
  cat actual.txt forks.txt
  bytes=$(wc -c <dump.bin)
  test "$bytes" -eq "$((16*n))"
  cmp strict.txt actual.txt
  cmp strict.bin dump.bin
  echo "exact=1 vector_bytes=$bytes"
  if [ "$n" = 100 ]; then
    if [ -s forks.txt ]; then echo 'unexpected small fork'; exit 1; fi
  else
    awk 'NR == FNR {sites[$1]=1; next}
      $2 in sites {split($4,a,"="); if (a[2]+0>1) {matrix++; teams[a[2]]++}}
      END {
        for (t in teams) print "matrix_workers=" t, "forks=" teams[t]
        print "matrix_parallel_forks=" matrix+0
        exit !matrix
      }' matrix-sites.txt forks.txt
  fi
  echo "END spectral n=$n"
done
