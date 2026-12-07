#!/bin/sh
set -eu
if [ "${1:-}" = "--check-adaptive" ]; then
  # Check the full-grid observation printed by the adaptive SpMV canary.
  awk '
    $1 == "rows=1124864" && / inspectors=/ {
      ++seen
      for (i = 2; i <= NF; ++i) {
        split($i, field, "=")
        value[field[1]] = field[2]
      }
      print $0
      if (value["inspectors"] !~ /^[1-9][0-9]*$/ || value["inspectors"] + 0 <= 1 ||
          value["inspected_entries"] != (3*104-2)*(3*104-2)*(3*104-2) || value["compute_request"] != 120 ||
          value["inspectors"] != value["compute_request"] ||
          value["compute_request"] != value["compute_actual"]) {
        print "FAIL adaptive SpMV requires 120 inspectors and compute workers"
        bad = 1
      }
    }
    END {exit (seen != 1 || bad)}
  ' "$2"
  exit
fi
cd "$(dirname "$0")"
if [ "${1:-}" = adaptive ]; then
  chmod +x canary-adaptive
  export LD_LIBRARY_PATH="$PWD" OMP_DYNAMIC=FALSE LC_ALL=C
  unset OMP_NUM_THREADS OMP_THREAD_LIMIT OMP_PROC_BIND OMP_PLACES GOMP_CPU_AFFINITY
  echo "BEGIN adaptive SpMV 16 cubed"
  ./canary-adaptive
  echo "END adaptive SpMV 16 cubed"
  echo "BEGIN adaptive SpMV 104 cubed"
  ./canary-adaptive 104 > adaptive.txt || { cat adaptive.txt; exit 1; }
  sh "$0" --check-adaptive adaptive.txt
  sed '/^rows=1124864 inspectors=/d' adaptive.txt
  echo "END adaptive SpMV 104 cubed"
  echo "BEGIN SpMV 104 cubed, close binding"
  OMP_PROC_BIND=close ./canary-adaptive 104
  echo "END SpMV 104 cubed, close binding"
  for workers in 120 60 180 240; do
    echo "BEGIN SpMV 104 cubed, $workers workers"
    ./canary-adaptive 104 "$workers"
    echo "END SpMV 104 cubed, $workers workers"
  done
fi
if [ "${1:-}" = report ]; then
  chmod +x canary
  export LD_LIBRARY_PATH=.
  export GCC_KNC_PHINIX_REPORT=1
  export OMP_THREAD_LIMIT=3
  rc=0
  ./canary 32 3 > canary.log 2>&1 || rc=$?
  echo 'S100_BEGIN canary.log'
  cat canary.log
  echo 'S100_END canary.log'
  [ "$rc" -eq 0 ] || exit "$rc"
  awk '
    $1 == "S100_GUARD" {
      calls[$2]++
      ticks[$2] += $4
      if ($3 <= 0 || ($2 == "parallel" && $5 != 3)) bad=1
    }
    /ComputeSPMV_ref.cpp.* region=/ {
      rows++
      for (i=4; i<=NF; i++) {
        split($i, field, "=")
        report[field[1]]=field[2]
      }
    }
    END {
      if (bad || rows != 1 || calls["parallel"] != 1 || calls["guard-serial"] != 3 ||
          report["dropped"] != "0" || report["workers"] != "1:3,3:1" ||
          report["nesting-serial"] != "0" || report["worker-serial"] != "0" ||
          report["cost-serial"] != "0") exit 2
      for (outcome in calls) {
        printf "S100_TIMING %s calls=%d reported=%.0f timed_guard=%.0f\n",
               outcome, report[outcome], report[outcome "-ticks"], ticks[outcome]
        if (report[outcome] != calls[outcome]) exit 2
        if (report[outcome "-ticks"]+0 < ticks[outcome]) missing=1
      }
      if (missing) { print "FAIL PHINIX omitted guard ticks"; exit 1 }
    }' canary.log
  exit 0
fi
chmod +x launch canary
for workers in 3 15 60; do
  printf '%s\n' '#!/bin/sh' "exec ./canary 16 $workers" > workload
  chmod +x workload
  OMP_THREAD_LIMIT=$workers ./launch one S73
done
