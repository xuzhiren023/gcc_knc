#!/bin/sh
# Packed children share the uploaded files. Each child owns its recipe outputs.
set -eu
root=$1 job=$2 phase=$3 threads=${4:-1}
case "$phase" in
    screen) arm=serial; modes='plain plain plain sample' ;;
    confirm) arm=serial; modes='plain sample' ;;
    canary) arm=parallel; modes=plain ;;
    P) arm=parallel; modes=plain; read -r threads < "$root/team-count.txt" ;;
    *) exit 2 ;;
esac
work=$(mktemp -d "$PWD/profile.XXXXXX")
trap 'rm -rf "$work"' EXIT
cd "$work"
unset GOMP_CPU_AFFINITY LD_PRELOAD GCC_KNC_PHINIX_REPORT
export KNC_CORPUS_STAGE="$work/stage" KNC_CORPUS_ROUND2=1 KNC_CORPUS_THREADS="$threads"
export OMP_DYNAMIC=FALSE OMP_THREAD_LIMIT="$threads" OMP_PLACES=cores OMP_PROC_BIND=spread
ulimit -s 65536
mkdir stage
for image in "$root"/lib*.so.* "$root/$job"__*; do
    [ -f "$image" ] || continue
    name=${image##*/}
    dest=stage/${name##*__}
    case "$dest" in
        *.mic)
            cat > "$dest" <<EOF
#!/bin/sh
if [ "\$PROFILE_MODE" = sample ]; then
    echo 'PROFILE_TARGET $name' >> "\$KNC_PROFILE_LOG"
    export LD_PRELOAD='$root/profile-sigprof.so'
    exec '$image' "\$@"
fi
exec '$root/profile-time.mic' measure '$work/targets' '$image' "\$@"
EOF
            chmod 700 "$dest" ;;
        *) ln -s "$image" "$dest" ;;
    esac
done
if [ "$phase" = canary ]; then
    echo 1 > stage/parloops-site
    export GCC_KNC_PHINIX_REPORT=1
fi
export KNC_PROFILE_LOG="$work/trace"
echo "BEGIN ATTR $job $phase"
for PROFILE_MODE in $modes; do
    export PROFILE_MODE
    mkdir trial
    : >targets
    cd trial
    stats=$("$root/profile-time.mic" panel "$threads" 520 - stdout stderr /bin/sh "$root/compare.sh" "$job" "$arm") ||
        { tail -n 12 stderr; echo "$stats"; exit 1; }
    cd ..
    case "$stats" in *' exit=0 timeout=0') ;; *) tail -n 12 trial/stderr; echo "$stats"; exit 1 ;; esac
    echo "LAUNCH $PROFILE_MODE $stats"
    if [ "$PROFILE_MODE" = plain ]; then
        test -s targets && cat targets || exit 1
    else
        awk '/^PROFILE_TARGET / { if (open) exit 1; open=1; starts++; print }
             /^PROFILE_ACCOUNT / || /^PROFILE_MAPS_/ || /^[[:xdigit:]]+-[[:xdigit:]]+ ..x. / { print }
             /^PROFILE_PC / { pc[$2]++ }
             /^PROFILE_SAMPLER_COMPLETE$/ { for (p in pc) { print "S83P", pc[p], p; delete pc[p] }
                                            print; open=0; ends++ }
             END { if (!starts || starts != ends || open) exit 1 }' trace
    fi
    if [ "$phase" = canary ]; then /bin/sh "$root/timing.sh" --report "$work/stage"; fi
    result="trial/$arm/result"
    if [ -d ref ]; then
        for file in ref/* "$result"/*; do
            name=${file##*/}
            cmp -s "ref/$name" "$result/$name" || { echo "Output mismatch $job $name"; exit 1; }
        done
    else
        mv "$result" ref
        for file in ref/*; do test -s "$file"; done
    fi
    rm -rf trial
done
echo "END ATTR $job $phase"
