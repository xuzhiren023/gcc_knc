#!/bin/sh
# S15-02: classic netCDF-C 4.9.2 + netCDF-Fortran 4.6.1 for k1om, one compiler arm (donor|knc).
# Usage (project Cygwin): wrf-build-netcdf.sh donor|knc <shared> <jobs>
set -eu
export PATH=/usr/bin:/bin
unset MSYSTEM MSYSTEM_PREFIX MINGW_PREFIX MSYSTEM_CHOST
here=$(cd "$(dirname "$0")" && pwd)
arm=$1; shared=$2; jobs=${3:-2}
trial=$shared/wrf-trial
case $arm in
  donor) fflags=; cextra=; bin=$shared/toolchain/cross/bin; flags='-O2' ;;
  knc)   bin=$shared/gcc-knc-16.2.0/bin;  flags='-O2 -march=knc'; fflags=' -fallow-argument-mismatch'; cextra=' -Wno-error=implicit-function-declaration' ;;
esac
prefix=$trial/install-$arm
state=$shared/../_state/s15-02
export PATH=$bin:$shared/toolchain/cross/bin:/usr/bin:/bin LC_ALL=C
export CC=$bin/k1om-mpss-linux-gcc FC=$bin/k1om-mpss-linux-gfortran F77=$bin/k1om-mpss-linux-gfortran
export AR=$shared/toolchain/cross/bin/k1om-mpss-linux-ar RANLIB=$shared/toolchain/cross/bin/k1om-mpss-linux-ranlib
export CFLAGS="$flags" FCFLAGS="$flags$fflags" FFLAGS="$flags$fflags"
export LDFLAGS="-static-libgcc -static-libgfortran -Wl,--strip-debug"
# GCC-KNC's installed .la files name their build-time libdir, which no longer exists: libtool needs
# corrected copies first on the search path (the installation itself is not touched).
if [ "$arm" = knc ]; then
  la=$trial/knc-la; mkdir -p "$la"
  for f in "$bin"/../k1om-mpss-linux/lib64/*.la; do
    sed "s|^libdir=.*|libdir='$bin/../k1om-mpss-linux/lib64'|" "$f" > "$la/$(basename "$f")"
  done
  LDFLAGS="-L$la $LDFLAGS"
fi
mkdir -p "$state/build-netcdf-c-$arm" "$state/build-netcdf-f-$arm" "$prefix"
cd "$state/build-netcdf-c-$arm"
[ -f Makefile ] || "$trial/src/netcdf-c-4.9.2/configure" --build=x86_64-pc-cygwin --host=x86_64-linux-gnu \
  --prefix="$prefix" --disable-shared --enable-static --disable-netcdf-4 --disable-dap --disable-byterange \
  --disable-nczarr --disable-plugins --disable-utilities --disable-testsets --disable-libxml2 \
  --disable-doxygen > configure.log 2>&1
make -j"$jobs" CFLAGS="$CFLAGS$cextra" > make.log 2>&1
# Classic-only netCDF-C 4.9.2 omits libsrc4 but libdispatch still calls into it (NC_getglobalstate,
# NC4_inq_type_fixed_size, ncindex*): compile the libsrc4 objects and add them to libnetcdf.a.
for f in "$trial"/src/netcdf-c-4.9.2/libsrc4/*.c; do
  $CC $CFLAGS$cextra -DHAVE_CONFIG_H -I. -I"$trial/src/netcdf-c-4.9.2/include" -I./include \
    -I"$trial/src/netcdf-c-4.9.2/libsrc4" -c "$f" -o "$(basename "$f" .c).o"
done
$AR r liblib/.libs/libnetcdf.a nc4*.o ncfunc.o ncindex.o
# libdispatch/dcopy.c also calls NC_find_equal_type outside its USE_NETCDF4 guard: a stub (no user types in classic files).
$CC $CFLAGS$cextra -I"$trial/src/netcdf-c-4.9.2/include" -c "$here/wrf-netcdf-stub.c" -o ncstub.o
$AR r liblib/.libs/libnetcdf.a ncstub.o
$RANLIB liblib/.libs/libnetcdf.a
make install > install.log 2>&1
# GCC-KNC's libtool records a stale libstdc++.la path in libnetcdf.la; drop it.
sed -i 's| [^ ]*libstdc++\.la||' "$prefix/lib/libnetcdf.la"
cd "$state/build-netcdf-f-$arm"
[ -f Makefile ] || CPPFLAGS="-I$prefix/include" LDFLAGS="-L$prefix/lib $LDFLAGS" LIBS='-lnetcdf -ldl -lm' \
  "$trial/src/netcdf-fortran-4.6.1/configure" --build=x86_64-pc-cygwin --host=x86_64-linux-gnu \
  --prefix="$prefix" --disable-shared --enable-static --disable-fortran-type-check --disable-doxygen \
  > configure.log 2>&1
# The classic-only C library still lets the Fortran sources be built with their netCDF-4 constants.
# Only the library directories are built and installed (nf_test's tests need netcdf4_f03).
for d in libsrc fortran; do
  make -C $d -j"$jobs" LDFLAGS="-L$prefix/lib $LDFLAGS" FCFLAGS="$FCFLAGS -DUSE_NETCDF4" >> make.log 2>&1
  make -C $d install LDFLAGS="-L$prefix/lib $LDFLAGS" FCFLAGS="$FCFLAGS -DUSE_NETCDF4" >> install.log 2>&1
done
echo NETCDF-DONE $arm
