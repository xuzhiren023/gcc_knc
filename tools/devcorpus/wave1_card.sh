#!/bin/sh
set -eu
job=$1
dimension=${2:-}
site=${3:-unknown}
root=$PWD
export GCC_KNC_PHINIX_REPORT=1 OMP_THREAD_LIMIT=60
export LD_LIBRARY_PATH="$root${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
for packed in ./*.gz; do
    gzip -dc "$packed" > "${packed%.gz}"
done

run() (
    arm=$1
    label=$2
    mkdir "$label"
    cd "$label"
    case "$job" in
        W1) ln -s "$root/hash.bin" "$root/keys.bin" .; set -- ;;
        W2) ln -s "$root/vectors.bin" .; set -- "$dimension" ;;
        W3) ln -s "$root/bitmaps.bin" .; set -- ;;
        W4) ln -s "$root/mixed.bin" .; set -- ;;
        W5) ln -s "$root/images.ppm" .; set -- ${3:+"-mt"} ;;
        W6) threads=${3:-1}; ln -s "$root/scene.yuv" .
            set -- -i scene.yuv --input-res 832x480 --frames 32 --preset ultrafast \
                --wpp --owf 0 --no-info --threads "$threads" -o scene.hevc ;;
    esac
    echo "BEGIN $job $dimension $label"
    if [ "$job" = W6 ]; then
        echo "Kvazaar encoder workers requested $threads"
        { time -p sh -c 'exec "$@" 2>encoder.log' _ "$root/$arm" "$@" > result.txt; } 2>&1 || {
            status=$?; tail -n 8 encoder.log
            exit "$status"
        }
        sed -n '/^In use:/p; /^PHINIX report/,$p' encoder.log
    else
        { time -p "$root/$arm" "$@" > result.txt; } 2>&1
    fi
    case "$job" in
        W1|W4) cat result.txt ;;
        W2) tail -n 1 result.txt ;;
    esac
    echo "END $job $dimension $label"
)

compare() {
    echo "BEGIN $job $dimension $1 vs $2"
    status=0
    for file in $outputs; do
        if [ -s "$1/$file" ] && cmp -s "$1/$file" "$2/$file"; then
            echo "$job $dimension $1 vs $2 $file exact"
        else
            echo "$job $dimension $1 vs $2 $file differs or is missing"
            status=1
        fi
    done
    echo "END $job $dimension $1 vs $2"
    return "$status"
}

case "$job" in
    W1|W2|W3) outputs=result.txt ;;
    W4) outputs='streams.zlib result.txt' ;;
    W5) outputs='images.webp images.pam' ;;
    W6) outputs=scene.hevc ;;
    *) exit 2 ;;
esac
echo "$job $dimension par60 compile-time region entry $site"
run serial serial-out
run par60 par60-out
failed=0
compare serial-out par60-out || failed=1
if [ -f simde ]; then
    run simde simde-out
    compare serial-out simde-out || failed=1
fi
case "$job" in
    W5|W6)
        run serial mt-first 4
        run serial mt-second 4
        compare mt-first mt-second || failed=1
        compare serial-out mt-first || failed=1 ;;
esac
exit "$failed"
