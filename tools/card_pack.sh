#!/bin/sh
# card_run --pack driver (S15-81, from S15-79's tools/s15_79/pack.sh; BusyBox sh). Rules: docs/card-run.md.
#   claude-program [--memory-mib MIB] MANIFEST CPU [CPU ...]: job j runs in wave j/K on slot j%K, idle and
#   finished slots run filler until the wave's measured jobs finish. Per job it prints "PACK begin NAME cpu=C
#   start=EPOCH", the job's output, "PACK end NAME status=N end=EPOCH" (plus peak=KiB for memory jobs)
#   or "PACK missing NAME". Exits 1 if any measured job failed.
cd "$(dirname "$0")" || exit 2
stage=$PWD
self=$stage/$(basename "$0")
if [ -n "$CLAUDE_SIDECAR_TIMEOUT" ]; then
  cd sidecars || exit 2
fi
here=$PWD
if [ "$1" = slot ]; then # slot MANIFEST LINE WAVE SLOT MEASURED M MEMORY_MIB
  line=$(sed -n "$3p" "$stage/$2")
  if [ -n "$CLAUDE_SIDECAR_TIMEOUT" ]; then
    line=${line%"$(printf '\r')"}
    set -f
  fi
  rest=${line#*|}
  rest=${rest#*|}
  cmd=${rest%%|*} links=${rest#*|} w=$4 i=$5 measured=$6 m=$7 memory_mib=$8 n=0
  done0() { echo "$1" > "$here/rc.$w.$i"; set -- "$here/rc.$w".*; [ $# -ge "$m" ] && : > "$here/stop.$w"; }
  while :; do
    first=$n$measured
    [ "$first" != 01 ] && [ -f "$here/stop.$w" ] && exit 0
    d=$here/w.$w.$i.$n
    mkdir "$d" && cd "$d" || { [ "$first" = 01 ] && done0 "2 0 0"; exit 2; }
    for l in $links; do ln -s "$stage/${l%%:*}" "${l#*:}"; done
    # shellcheck disable=SC2086
    set -- $cmd
    p=$1
    shift
    [ -f "$stage/$p" ] && p=$stage/$p
    if [ "$first" = 01 ]; then
      start=$(date +%s)
      if [ -n "$CLAUDE_SIDECAR_TIMEOUT" ]; then
        cd "$here" || exit 2
        (cd "$stage" && exec sh ./claude-watchdog.sh "$stage" "$CLAUDE_SIDECAR_BOOT" \
          "$CLAUDE_SIDECAR_TIMEOUT" "${d##*/}") > /dev/null 2>&1 &
        (cd "$d" && [ ! -e "$here/cancel" ] && ulimit -f "$CLAUDE_SIDECAR_BLOCKS" && exec "$p" "$@") \
          > "$here/out.$w.$i" 2>/dev/null
        printf '%s %s %s\n' "$?" "$start" "$(date +%s)" > "part.$w.$i"
        mv "part.$w.$i" "rc.$w.$i"
        : > "end.${d##*/}"
        exit 0
      fi
      if [ "$memory_mib" != 0 ]; then
        set -- "$p" "$@"
        p=$stage/claude-pin
        set -- --peak-file "$here/peak.$w.$i" "$@"
      fi
      "$p" "$@" > "$here/out.$w.$i" 2>&1
      done0 "$? $start $(date +%s)"
    else
      "$p" "$@" > /dev/null 2>&1
    fi
    cd "$here" && rm -rf "$d"
    n=$((n + 1))
  done
fi
memory_mib=0
if [ "$1" = --memory-mib ]; then
  memory_mib=$2
  shift 2
fi
manifest=$1
shift
K=$# J=$(grep -c . "$stage/$manifest")
mkdir -p pin # claude-pin writes its marker in its working directory, never the job's
bad=0 s=0
while [ $((s * K)) -lt "$J" ]; do
  [ -n "$CLAUDE_SIDECAR_TIMEOUT" ] && [ -e cancel ] && break
  m=$((J - s * K))
  [ $m -gt "$K" ] && m=$K
  i=0
  for cpu in "$@"; do
    j=$((s * K + i))
    measured=0
    [ $j -lt "$J" ] && measured=1
    [ -n "$CLAUDE_SIDECAR_TIMEOUT" ] && [ "$measured" = 0 ] && break
    (
      cd pin || exit 2
      set -- "$stage/claude-pin" "$cpu" "$memory_mib" /bin/sh "$self" slot "$manifest" \
        $((j % J + 1)) "$s" "$i" "$measured" "$m" "$memory_mib"
      [ "$memory_mib" = 0 ] && exec "$@"
      "$@" || : > "$here/stop.$s" # A pinning failure must also let the fillers exit.
    ) &
    i=$((i + 1))
  done
  wait
  if [ -n "$CLAUDE_SIDECAR_TIMEOUT" ]; then
    rm -rf "w.$s".*
    s=$((s + 1))
    continue
  fi
  i=0
  for cpu in "$@"; do
    j=$((s * K + i))
    if [ $j -lt "$J" ]; then
      name=$(sed -n "$((j + 1))p" "$stage/$manifest" | cut -d'|' -f1)
      if [ -f "rc.$s.$i" ] && read -r st t0 t1 < "rc.$s.$i"; then
        echo "PACK begin $name cpu=$cpu start=$t0"
        cat "out.$s.$i" 2>/dev/null
        [ -n "$(tail -c 1 "out.$s.$i" 2>/dev/null)" ] && echo
        peak_field=
        if [ "$memory_mib" != 0 ]; then
          if [ -f "peak.$s.$i" ] && read -r peak < "peak.$s.$i"; then
            peak_field=" peak=$peak"
          fi
          [ -n "$peak_field" ] || bad=1
        fi
        echo "PACK end $name status=$st end=$t1$peak_field"
        [ "$st" = 0 ] || bad=1
      else
        echo "PACK missing $name"
        bad=1
      fi
    fi
    i=$((i + 1))
  done
  rm -rf "w.$s".* "rc.$s".* "out.$s".* "stop.$s"
  [ "$memory_mib" = 0 ] || rm -f "peak.$s".*
  s=$((s + 1))
done
exit $bad
