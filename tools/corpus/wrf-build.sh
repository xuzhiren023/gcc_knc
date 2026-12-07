#!/bin/sh
# S15-02: WRF 4.8.0 em_real dm+sm for k1om with one compiler arm (donor = GCC 5.1.1, knc = GCC-KNC).
# Same configure options for both arms; only the compiler and the libgomp link differ (configure adds -fallow-* itself for GCC > 9).
# Run from the project Cygwin: wrf-build.sh donor|knc <shared> <jobs> [configure-only]
set -eu
export PATH=/usr/bin:/bin
unset MSYSTEM MSYSTEM_PREFIX MINGW_PREFIX MSYSTEM_CHOST
arm=$1; shared=$2; jobs=${3:-6}; only=${4:-}
here=$(cd "$(dirname "$0")" && pwd)
trial=$shared/wrf-trial
install=$trial/install-$arm
tree=$trial/build-$arm
case $arm in
  donor) bin=$shared/toolchain/cross/bin
         fcinc=" -I$trial/donor-omp-include"
         ldextra="-fopenmp -B$shared/donor-libgomp/lib64 -L$shared/donor-libgomp/lib64" ;;
  knc)   bin=$shared/gcc-knc-16.2.0/bin; fcinc=
         ldextra='-fopenmp' ;;
esac
export PATH=$bin:$shared/toolchain/cross/bin:/usr/bin:/bin LC_ALL=C GIT_CEILING_DIRECTORIES=$trial
if [ ! -f "$tree/.prepared" ]; then
  mkdir -p "$tree"
  (cd "$trial/WRF" && tar --exclude=.git -cf - .) | (cd "$tree" && tar -xf -)
  cd "$tree"
  python3.12 "$here/wrf-patch-tree.py"
  touch .prepared
fi
cd "$tree"
python3.12 "$here/wrf-patch-tree.py" --late
# The entry goes before the first stock entry: configure's reader appends the postamble when it meets the next #ARCH.
sed -e "s|@INSTALL@|$install|g" -e "s|@LDEXTRA@|$ldextra|" -e "s|@FCINC@|$fcinc|g" "$here/wrf-arch.entry" > arch/entry.tmp
python3.12 "$here/wrf-patch-tree.py" --arch "$trial/WRF/arch/configure.defaults" arch/entry.tmp arch/configure.defaults
rm -f arch/entry.tmp
export NETCDF=$install NETCDF_classic=1
export NETCDF_LDFLAGS="-L$install/lib -lnetcdff -lnetcdf -lm -ldl"
unset NETCDFPAR NETCDF4 WRF_CHEM WRF_KPP WRF_HYDRO PNETCDF HDF5 PHDF5 ADIOS2
printf '1\n1\n' | ./configure -os Linux -mach k1om > configure.out 2>&1
[ -z "$only" ] || { echo CONFIGURE-DONE $arm; exit 0; }
./compile -j "$jobs" em_real > compile.log 2>&1 || { echo WRF-FAILED $arm; exit 1; }
ls -l main/wrf.exe main/real.exe
echo WRF-DONE $arm
