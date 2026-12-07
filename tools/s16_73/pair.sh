#!/bin/sh
set -eu
cd "$(dirname "$0")"
export LC_ALL=C
case "$1" in 16|104) grid=$1 ;; *) exit 2 ;; esac
mode=${2:-hand}
case "$mode" in hand|compiler|adaptive) ;; *) exit 2 ;; esac
case "${3:-}" in
  '') ;;
  uneven) [ "$mode" = compiler ] && [ "$grid" = 104 ] || exit 2 ;;
  *) exit 2 ;;
esac
chmod +x launch hpcg-serial hpcg-guarded
run_solver() (
    arm=$1
    mkdir "$2"
    cd "$2"
    if [ "$#" -eq 3 ]; then export OMP_THREAD_LIMIT=$3; fi
    if [ "$mode" = adaptive ] && [ "$arm" = guarded ]; then
        printf '%s\n' '#!/bin/sh' \
            'unset OMP_NUM_THREADS OMP_THREAD_LIMIT OMP_PROC_BIND OMP_PLACES GOMP_CPU_AFFINITY' \
            'exec ../hpcg-guarded' > workload
        chmod +x workload
    else
        ln -s "../hpcg-$arm" workload
    fi
    for lib in ../*.so.*; do ln -s "$lib" .; done
    printf 'HPCG fixed work\nS16-73 one CG set\n%d %d %d\n0\n' "$grid" "$grid" "$grid" > hpcg.dat
    density=serial
    threads=1
    if [ "$arm" = guarded ]; then density=one; threads=60; fi
    if [ "$mode" = adaptive ] && [ "$arm" = guarded ]; then density=full; threads=240; fi
    echo "S73_BEGIN $grid $2"
    rc=0
    ../launch "$density" HPCG > run.log 2>&1 || rc=$?
    cat run.log
    [ "$rc" -eq 0 ] || exit "$rc"
    grep '^S73_EXACT ' workload.stdout > residuals
    test -s solution.bin && test -s product.bin
    test "$(wc -c < solution.bin)" -eq "$((8 * grid * grid * grid))"
    test "$(wc -c < product.bin)" -eq "$((8 * grid * grid * grid))"
    grep -q "^CORPUS_META .*\"threads\":$threads," run.log
    if grep -q 'HPCG result is VALID' HPCG-Benchmark_*.txt; then
      echo VALID > validity
    else
      grep -q 'HPCG result is.*INVALID' HPCG-Benchmark_*.txt
      echo INVALID > validity
    fi
    echo "S73_END $grid $2 $(cat validity)"
)

check_exact() {
  for file in residuals product.bin solution.bin validity; do
    cmp "serial/$file" "$1/$file"
  done
  if [ "$grid" -eq 104 ]; then grep -qx VALID "$1/validity"; fi
  awk -v r="$((grid * grid * grid))" '
    $1 == "S73_LEVEL" && $2 == "rows=" r && $4 !~ /^teams=0$/ {ran=1}
    END {exit !ran}' "$1/workload.stdout"
  if [ "$mode" = compiler ]; then
    grep -Fx "S73_FIRST_COMPUTE workers=$2" "$1/workload.stdout"
  elif [ "$mode" = adaptive ]; then
    set -- "$1" "$(sed -n 's/^S73_FIRST_COMPUTE workers=//p' "$1/workload.stdout")"
    test "$2" -gt 1
  fi
  echo "S73_EXACT_PAIR grid=$grid residuals_and_iterations=equal product=equal solution=equal validity=$(cat "$1/validity") workers=$2"
}

run_solver serial serial
run_solver guarded guarded
check_exact guarded 60

# Compare identical per-level work before reporting totals. Clock conversion
# uses the machine file's nominal 1.238 GHz for the production 7120P.
timing_rc=0
awk -v mode="$mode" -v grid="$grid" '
  function value(field) {sub(/^[^=]*=/, "", field); return field+0}
  FNR == 1 {++arm}
  $1 == "CORPUS_TIME" {wall[arm]=$2}
  $1 == "S73_LEVEL" {
    rows=value($2); calls=value($3)
    if (arm == 1) ref[rows]=calls
    else if (!(rows in ref) || calls != ref[rows]) exit 1
    else delete ref[rows]
    kernel[arm]+=value($5); halo[arm]+=value($6)
  }
  $1 == "S73_GUARD" {
    n=value($3); passed=value($4); net=value($5)-value($6)
    if (n <= 0 || passed != n || net <= 0) exit 1
    ns=net/n; cycles=1.238*ns
    printf "S73_GUARD_COST ns_per_call=%.3f nominal_cycles=%.2f serial_row_fraction=%.4f\n", ns, cycles, cycles/784.115
    saved=784.115*(1-1/60)
    printf "S73_BREAK_EVEN_ROWS guard_only=%d warm_team=%d sleeping_team=%d\n", ceil(cycles/saved), ceil((cycles+43906.906*1.238)/saved), ceil((cycles+2672490*1.238)/saved)
  }
  function ceil(x) {return int(x)+(x>int(x))}
  END {
    for (rows in ref) exit 1
    if (kernel[1]<=0 || kernel[2]<=0 || wall[1]<=0 || wall[2]<=0 || (mode=="hand" && !n)) exit 1
    printf "S73_TIMING kernel_s=%.6f/%.6f kernel_speedup=%.4f wall_s=%.6f/%.6f wall_speedup=%.4f halo_delta_s=%.6f\n", kernel[1]/1e9, kernel[2]/1e9, kernel[1]/kernel[2], wall[1], wall[2], wall[1]/wall[2], (halo[2]-halo[1])/1e9
    if ((mode=="compiler" || mode=="adaptive") && grid==104) {
      gain=100*(wall[1]-wall[2])/wall[1]
      printf "S73_PROCESS wall_reduction_percent=%.5f\n", gain
      if (mode=="adaptive") {
        printf "S101_SPMV baseline_s=5.321552 measured_s=%.6f change_percent=%+.2f\n", kernel[2]/1e9, 100*(kernel[2]/5.321552e9-1)
        if (kernel[2]>14.520835e9) exit 1
      }
      if (gain<5) exit 1
    }
  }' serial/run.log guarded/run.log || timing_rc=$?

if [ "$mode" != hand ]; then
  # Both runs execute the same solver calls. Weight each dispatched call by
  # its own serial time, including when only some calls at a grid level pass.
  paste serial/calls.tsv guarded/calls.tsv | awk -v grid="$grid" -v mode="$mode" '
    NF != 10 || $1 != $6 || $2 != "serial" || $3 <= 0 || $8 <= 0 || $5 != 0 {bad=1; exit}
    $7 !~ /^(size|nested|range|guard|cost|parallel)$/ {bad=1; exit}
    {
      r=$1; calls[r]++; count[r,$7]++; guard[r]+=$9; guard_total+=$9
      if ($10 > 0) inspections[r]++
      if ($10 > max_inspectors[r]) max_inspectors[r]=$10
      base[r]+=$3; total+=$3
      if ($7=="parallel") {eligible+= $3; covered[r]+=$3}
    }
    END {
      if (bad || !total) exit 1
      for (r in calls)
        printf "S73_FALLBACK rows=%d calls=%d teams=%d size=%d nested=%d range=%d guard_ns_per_call=%.2f serial_s=%.6f eligible_serial_s=%.6f inspection_teams=%d max_inspectors=%d\n", r, calls[r], count[r,"parallel"], count[r,"size"], count[r,"nested"], count[r,"range"], guard[r]/calls[r], base[r]/1e9, covered[r]/1e9, inspections[r], max_inspectors[r]
      if (grid==104) {
        if (!inspections[grid*grid*grid]) exit 1
        share=100*(210.595/1352.45)*(eligible/total)
        printf "S73_SHARE eligible_serial_fraction=%.8f census_percent=%.5f\n", eligible/total, share
        if (share<5) exit 1
        if (mode=="adaptive") {
          printf "S101_GUARD_TOTAL seconds=%.6f\n", guard_total/1e9
          middle = grid/2
          if (guard_total>=10.3e9 || !inspections[middle*middle*middle]) exit 1
        }
      }
    }'
fi
if [ "$timing_rc" -eq 0 ] && [ "${3:-}" = uneven ]; then
  # Reuse the same serial output. The performance gate is for 60 workers.
  for workers in 3 15; do
    run_solver guarded "guarded-$workers" "$workers"
    check_exact "guarded-$workers" "$workers"
  done
fi
exit "$timing_rc"
