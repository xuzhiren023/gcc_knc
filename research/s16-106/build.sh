set -eu
cc=../_shared/gcc-knc-16.2.0-5/bin/k1om-mpss-linux-gcc
tc=$(cd ../_shared/toolchain && pwd)
name=${2:-probe}
src=research/s16-106/$name.c
out=../_shared/S16-106
export PATH="$tc/cygwin/bin:$tc/cross/bin:$PATH"
export KNC_TOOLCHAIN="$tc"
export TMPDIR="$PWD/.scratch"
case "$1" in
host)
    gcc -O2 -Wall -Wextra -Werror -std=gnu11 -pthread "$src" -o ".scratch/${name}-host"
    ".scratch/${name}-host" check ;;
card)
    "$cc" --version
    "$cc" -O3 -march=knc -Wall -Wextra -Werror -std=gnu11 -pthread -save-temps=obj "$src" \
        -Wl,-rpath-link,"$tc/sysroot/lib64" -Wl,-rpath-link,"$tc/sysroot/usr/lib64" \
        -lrt -o ".scratch/$name.mic"
    python3.12 tools/knc_lint ".scratch/$name.mic"
    k1om-mpss-linux-readelf -d ".scratch/$name.mic" | sed -n '/NEEDED/p'
    cp ".scratch/$name.mic" "$out/$name.mic" ;;
esac
