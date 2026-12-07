#!/bin/sh
# S15-02: MPICH 3.4.3 for k1om with one compiler arm (donor|knc); identical configuration.
# Run from the project Cygwin: PATH=/usr/bin:/bin first. Usage: wrf-build-mpich.sh donor|knc <shared> <jobs>
set -eu
export PATH=/usr/bin:/bin
unset MSYSTEM MSYSTEM_PREFIX MINGW_PREFIX MSYSTEM_CHOST
arm=$1; shared=$2; jobs=${3:-6}
trial=$shared/wrf-trial
case $arm in
  donor) fflags=; bin=$shared/toolchain/cross/bin; flags='-O2' ;;
  knc)   bin=$shared/gcc-knc-16.2.0/bin;  flags='-O2 -march=knc'; fflags=' -fallow-argument-mismatch' ;;
esac
prefix=$trial/install-$arm
build=$shared/../_state/s15-02/build-mpich-$arm
mkdir -p "$build" "$prefix"
export PATH=$bin:$shared/toolchain/cross/bin:/usr/bin:/bin LC_ALL=C
export CC=$bin/k1om-mpss-linux-gcc FC=$bin/k1om-mpss-linux-gfortran F77=$bin/k1om-mpss-linux-gfortran
export AR=$shared/toolchain/cross/bin/k1om-mpss-linux-ar RANLIB=$shared/toolchain/cross/bin/k1om-mpss-linux-ranlib
export CFLAGS="$flags" FCFLAGS="$flags$fflags" FFLAGS="$flags$fflags"
export LDFLAGS='-static-libgcc -static-libgfortran -Wl,--strip-debug'
# GCC-KNC's installed .la files name their build-time libdir, which no longer exists: libtool needs
# corrected copies first on the search path (the installation itself is not touched).
if [ "$arm" = knc ]; then
  la=$trial/knc-la; mkdir -p "$la"
  for f in "$bin"/../k1om-mpss-linux/lib64/*.la; do
    sed "s|^libdir=.*|libdir='$bin/../k1om-mpss-linux/lib64'|" "$f" > "$la/$(basename "$f")"
  done
  LDFLAGS="-L$la $LDFLAGS"
fi
cd "$build"
[ -f Makefile ] || "$trial/src/mpich-3.4.3/configure" --build=x86_64-pc-cygwin --host=x86_64-linux-gnu \
  --prefix="$prefix" --disable-shared --enable-static --disable-cxx --enable-fortran=all \
  --with-device=ch3:nemesis:tcp --with-pm=gforker --with-shared-memory=mmap \
  --with-cross="$trial/src/measured-cross.env" > configure.log 2>&1
make -j"$jobs" LDFLAGS="$LDFLAGS" > make.log 2>&1
make install LDFLAGS="$LDFLAGS" > install.log 2>&1
# The installed mpif.h keeps fixed-form "C" comments (this configure skipped its own C -> ! step); WRF includes it
# from free-form source, so apply that step by hand (comment lines only).
sed -i 's/^C/!/' "$prefix/include/mpif.h"
echo MPICH-DONE $arm
