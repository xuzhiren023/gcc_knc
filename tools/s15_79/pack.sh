#!/bin/sh
# S15-79 packed serial A/B driver (card, BusyBox sh). Lead only: one exclusive card_run --benchmark job.
#   pack.sh K [K ...]  one stage per K, in order. jobs: NAME|CLASS|AB ARGS|STAGED:LINK ... (J lines).
#   A stage runs K slots at once, slot i pinned (claude-pin) to the first logical CPU of physical core
#   i*60/K; slot i of sub-stage s runs job (s*K+i) mod J, with ceil(J/K) sub-stages when K < J. K=1 is
#   every job alone, one after another. A slot reruns its job (filler, not measured) until every slot of
#   its sub-stage has finished round 0, so each measured round 0 runs with K-1 busy neighbours.
#   Output per sub-stage: P79S lines, then per slot and round a P79R line, ab's output and "status N".
cd "$(dirname "$0")" || exit 2
here=$PWD
self=$here/$(basename "$0")
if [ "$1" = slot ]; then # slot NAME TAG K
  name=$2 tag=$3 k=$4
  line=$(grep "^$name|" "$here/jobs")
  abargs=$(echo "$line" | cut -d'|' -f3)
  links=$(echo "$line" | cut -d'|' -f4)
  n=0
  while :; do
    d=$here/w.$tag.r$n
    mkdir "$d" && cd "$d" || exit 2
    for l in $links; do ln -s "$here/${l%%:*}" "${l#*:}"; done
    # shellcheck disable=SC2086
    "$here/ab" $abargs > ab.txt 2>&1
    echo "status $?" >> ab.txt
    rm -f arrays.bin out.* err.* # STREAM's arrays.bin is 384 MiB of card RAM
    if [ $n = 0 ]; then
      : > "$here/done.$tag"
      set -- "$here/done.${tag%.*}".*
      [ $# -ge "$k" ] && : > "$here/stop.${tag%.*}"
    fi
    n=$((n + 1))
    [ -f "$here/stop.${tag%.*}" ] && exit 0
  done
fi
cpu_of() { awk -F: -v c="$1" '$1 ~ /^processor/ {p = $2 + 0} $1 ~ /^core id/ && $2 + 0 == c {print p; exit}' /proc/cpuinfo; }
memfree() { awk '/^MemFree/ {print $2}' /proc/meminfo; }
J=$(grep -c . jobs)
mkdir -p pin # claude-pin writes its marker in its working directory, never the job's
echo "P79J start uname=$(uname -r) jobs=$J stages=$*"
bad=0 st=0
for k in "$@"; do
  subs=1
  [ "$k" -lt "$J" ] && subs=$(((J + k - 1) / k))
  s=0
  while [ $s -lt $subs ]; do
    tag=$st.$s
    echo "P79S stage=$st k=$k sub=$s start=$(date +%s) memfree_kb=$(memfree)"
    i=0
    while [ $i -lt "$k" ]; do
      name=$(sed -n "$(((s * k + i) % J + 1))p" jobs | cut -d'|' -f1)
      cpu=$(cpu_of $((i * 60 / k)))
      (cd pin && exec "$here/claude-pin" "$cpu" 0 /bin/sh "$self" slot "$name" "$tag.$i" "$k") &
      i=$((i + 1))
    done
    wait
    echo "P79S stage=$st k=$k sub=$s end=$(date +%s) memfree_kb=$(memfree)"
    i=0
    while [ $i -lt "$k" ]; do
      name=$(sed -n "$(((s * k + i) % J + 1))p" jobs | cut -d'|' -f1)
      core=$((i * 60 / k))
      for d in "w.$tag.$i".r*; do
        [ -d "$d" ] || continue
        echo "P79R stage=$st k=$k sub=$s slot=$i core=$core cpu=$(cpu_of $core) job=$name round=${d##*.r}"
        cat "$d/ab.txt"
        [ "${d##*.r}" = 0 ] && ! grep -q '^status 0$' "$d/ab.txt" && bad=1
      done
      [ -d "w.$tag.$i.r0" ] || { echo "P79R stage=$st slot=$i job=$name missing"; bad=1; }
      i=$((i + 1))
    done
    rm -rf w.$tag.* done.$tag.* stop.$tag
    s=$((s + 1))
  done
  st=$((st + 1))
done
echo "P79J end bad=$bad"
exit $bad
