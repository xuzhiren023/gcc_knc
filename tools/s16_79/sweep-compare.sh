#!/bin/sh
set -eu
cd "$(dirname "$0")"
export LC_ALL=C LD_LIBRARY_PATH="$PWD" SYMGS_COMPARE_BYTES=1 GCC_KNC_PHINIX_REPORT=1
unset OMP_NUM_THREADS OMP_THREAD_LIMIT OMP_PLACES OMP_PROC_BIND GOMP_CPU_AFFINITY
case "$1" in 16|104) grid=$1 ;; *) exit 2 ;; esac
for arm in serial sweep combined; do
    echo "BEGIN HPCG $grid $arm"
    chmod +x "hpcg-$arm"
    mkdir -p "$arm"
    (
        cd "$arm"
        cp ../hpcg.dat .
        "../hpcg-$arm" >output 2>&1 || { cat output; exit 1; }
        grep -E '^(CG |HPCG main_|PAIR |VECTOR |PHINIX)|pragma-region|parallel-ticks|HPCG result is' output
        grep '^CG ' output >residuals
        grep '^SWEEP ' output >sweeps
        awk '{sum += $4} END {print "SYMGS calls=" NR, "seconds=" sum}' sweeps
        grep -o 'HPCG result is[ =]*[A-Z]*' output >validity
        if [ "$grid" = 104 ]; then grep -q 'HPCG result is VALID' validity; fi
        if [ "$arm" != serial ]; then
            for item in residuals validity x r z p Ap; do
                cmp "../serial/$item" "$item"
                echo "equal $item"
            done
            awk 'NR==FNR {rows[FNR]=$2; cost[FNR]=$4; n=FNR; next}
                 rows[FNR]!=$2 {bad=1}
                 $3>1 {covered+=cost[FNR]; active++}
                 END {print "eligible=" active, "fallback=" FNR-active, "covered_serial_s=" covered;
                      exit (bad || n!=FNR)}' ../serial/sweeps sweeps
        fi
    )
    echo "END HPCG $grid $arm"
done
