#!/bin/sh
# One exclusive job per unit/size. The plan contains only host-generated arguments.
set -eu
cd "$(dirname "$0")"
gzip -dc ablation.tgz > ablation.tar; tar -xf ablation.tar; rm -f ablation.tar
chmod 700 bin.* place launch
. ./settings
schedule=${1:-full}
[ "$schedule" != cg-retry ] || limit=600
if [ "$schedule" = mixed ]; then
  selection=$(tr -d '\000\015' < HPCG-small.txt | awk '
    $1=="S65" && $2=="workload=HPCG" && $5=="output_status=exact" {
      a=substr($3,5); r=substr($4,7); t=substr($7,14)+0
      if(t>0) { ok[a,r]++; wall[a,r]=t }
    }
    /^S65 COMPLETE$/ { complete=1 }
    function valid(a, j) { for(j=0;j<5;j++) if(ok[a,j]!=1) return 0; return 1 }
    END {
      winner="E60"; reason=complete ? "no_exact_small" : "incomplete_small"; best=0
      n=split("E15 E30 E60 E240 Eauto", arms, " ")
      if(complete && ok["original",0]==1 && valid("C")) for(i=1;i<=n;i++) {
        a=arms[i]; if(!valid(a)) continue
        sum=0; lo=hi=wall[a,1]
        for(j=1;j<=4;j++) { t=wall[a,j]; sum+=t; if(t<lo)lo=t; if(t>hi)hi=t }
        median=(sum-lo-hi)/2
        if(!best || median<best) { winner=a; best=median; reason="exact_small" }
      }
      print winner,reason,best
    }')
  set -- $selection
  challenger=$1
  forward="C A2 A3 C2 E120 $challenger H2 H3 G"
  reverse="G H3 H2 $challenger E120 C2 A3 A2 C"
  echo "S65_PLAN schedule=mixed challenger=$challenger selection=$2 small_median_s=$3 forward=$forward"
fi
export LC_ALL=C OMP_STACKSIZE=16M
ulimit -s unlimited

launch_arm() {
  arm=$1
  shift
  runtime=knc
  case "$arm" in A*|H*) runtime=donor ;; esac
  bin=bin.$arm
  [ "$arm" != D ] || bin=bin.E60
  unset OMP_DYNAMIC OMP_THREAD_LIMIT OMP_NUM_THREADS OMP_PROC_BIND OMP_PLACES GOMP_CPU_AFFINITY S91_DUMP S91_TEAM S91_REGIONS
  read team < "team.$arm"
  if [ "$team" -gt 0 ]; then export OMP_NUM_THREADS="$team" OMP_DYNAMIC=FALSE; fi
  if [ "$arm" = D ]; then export OMP_THREAD_LIMIT=1; fi
  case "$arm" in Ghand|HH*) export S91_TEAM=60 ;; esac
  files=$outputs
  if [ "$round" = 0 ] && [ "$vectors" = 1 ] && [ "$arm" != original ]; then export S91_DUMP=1; files="$files dump.bin"; fi
  rm -f panel.stdout panel.stderr result nbody_checkpoint HPCG-Benchmark_*.txt $files
  unset LD_PRELOAD S65_PLACEMENT
  if [ "$round" = 0 ] && [ -f loxtest ] && [ ! -e "lox.$arm" ]; then
    chmod 700 loxtest
    LD_LIBRARY_PATH="$PWD/$runtime" ./place "$team" ./loxtest "./$bin" lox-tests.bundle > "lox.$arm" || :
    tail -1 "lox.$arm" | sed "s/^/S65_CONFORMANCE arm=$arm /"
  fi
  if [ "$round" = 0 ]; then export S65_PLACEMENT="$workload/$arm"; fi
  rm -f s65.ns
  case "$round.$arm" in 0.D|0.E*) export LD_PRELOAD="$PWD/team.so" ;; esac
  stats=$(CORPUS_ENV_FILE=panel.env LD_LIBRARY_PATH="$PWD/$runtime" ./place "$team" ./launch panel "$team" "$limit" /dev/null panel.stdout panel.stderr "./$bin" "$@") || stats=''
  unset LD_PRELOAD
  if [ "$round" = 0 ] && [ -f panel.stderr ]; then
    sed -n "s/^S65_TEAM /S65_TEAM workload=$workload arm=$arm /p" panel.stderr
  fi
  verdict=failed
  ns=''
  case "$stats" in *' exit=0 timeout=0')
    verdict=exact
    input=''
    case "$source" in
      stdout|stderr) input=panel.$source ;;
      hpcg) set -- HPCG-Benchmark_*.txt; input=$1 ;;
    esac
    if [ -n "$input" ]; then
      files="result $files"
      ./launch filter "$mode" "$pattern" "$input" > result || verdict=unverified
      if [ -n "$check" ] && ! grep -Eq "$check" "$input"; then verdict=unverified; fi
    fi
    if [ "$verdict" = exact ]; then
      for file in $files; do
        if [ ! -s "$file" ] && ! { [ "$file" = result ] && [ -s panel.stdout ] && [ -f loxtest ]; }; then verdict=unverified; break; fi
        ref="ref.$workload.$file"
        if [ "$round" = 0 ] && { [ "$arm" = original ] || { [ "$arm" = C ] && [ "$file" = dump.bin ]; }; }; then
          cp "$file" "$ref" || verdict=unverified
        elif [ ! -f "$ref" ]; then verdict=unverified
        elif ! cmp -s "$file" "$ref"; then verdict=different; fi
      done
    fi
    if [ -f loxtest ] && ! grep -Eq '^S15L pass=[1-9][0-9]* fail=0$' "lox.$arm"; then verdict=unverified; fi
    if [ -s s65.ns ]; then ns=$(tr ' ' ',' < s65.ns); elif [ "$arm" != original ]; then verdict=unverified; fi
  esac
  echo "S65 workload=$workload arm=$arm round=$round output_status=$verdict ns=$ns $stats"
  [ "$verdict" != exact ] || return 0
  : > "skip.$workload.$arm"
}

workload_run() {
  workload=$1
  shift
  for round in 0 1 2 3 4; do
    order=$forward
    case "$round" in 0) order="original $forward" ;; 2|3) order=$reverse ;; esac
    for a in $order; do
      if [ "$schedule" = mixed ] && [ "$round" -gt 2 ]; then
        case "$a" in C|G|E120|"$challenger") ;; *) continue ;; esac
      fi
      if [ "$round" != 0 ] && { [ -e "skip.$workload.original" ] || [ -e "skip.$workload.C" ] || [ -e "skip.$workload.$a" ]; }; then continue; fi
      launch_arm "$a" "$@"
      if [ "$schedule" != full ] && [ "$round" = 0 ] && [ -e "skip.$workload.$a" ]; then
        case "$a" in original|C) echo "S65_STOP invalid anchor $a"; return ;; esac
      fi
    done
  done
}
. ./workloads
echo "S65 COMPLETE"
