#!/usr/bin/env bash
set -eux -o pipefail
shopt -s nullglob dotglob
id=$1
sources=$2
here=$(cd "$(dirname "$0")" && pwd)
output=$PWD
jobs=${KNC_BUILD_JOBS:-12}
round2=${KNC_CORPUS_ROUND2:-0}
host=$($CC -dumpmachine)
sysroot=$($CC -print-sysroot)
AR=$host-ar
RANLIB=$host-ranlib
export AR RANLIB
export PKG_CONFIG_LIBDIR="$sysroot/usr/lib64/pkgconfig:$sysroot/usr/lib/pkgconfig"
source_dir() {
    local dirs=("$sources"/$1*)
    if [[ ${#dirs[@]} != 1 || ! -d ${dirs[0]} ]]; then
        printf 'Expected one unpacked archive under %s for %s\n' "$sources" "$1" >&2
        return 1
    fi
    local entries=("${dirs[0]}"/*)
    if [[ ${#entries[@]} == 1 && -d ${entries[0]} ]]; then
        printf '%s\n' "${entries[0]}"
    else
        printf '%s\n' "${dirs[0]}"
    fi
}

copy_source() {
    local src
    src=$(source_dir "${1:-}")
    mkdir "$output/source"
    cp -a "$src/." "$output/source/"
    cd "$output/source"
}

mk() {
    make --output-sync=target -j "$jobs" CC="$CC" CXX="$CXX" FC="$FC" \
        AR="$AR" RANLIB="$RANLIB" "$@"
}

configure() {
    bash "$(source_dir "${1:-}")/configure" --build="$(gcc -dumpmachine)" --host="$host" "${@:2}"
}

cmconfigure() {
    local src=$1
    shift
    cmake -S "$(cygpath -m "$src")" -B . -G 'Unix Makefiles' \
        -DCMAKE_MAKE_PROGRAM="$(cygpath -m "$(command -v make).exe")" \
        -DCMAKE_SYSTEM_NAME=Linux -DCMAKE_SYSTEM_PROCESSOR=k1om \
        -DCMAKE_FIND_ROOT_PATH="$(cygpath -m "$sysroot")" \
        -DCMAKE_FIND_ROOT_PATH_MODE_LIBRARY=ONLY -DCMAKE_FIND_ROOT_PATH_MODE_INCLUDE=ONLY \
        -DCMAKE_FIND_ROOT_PATH_MODE_PACKAGE=ONLY \
        -DCMAKE_C_COMPILER="$(cygpath -m "$CC.exe")" \
        -DCMAKE_CXX_COMPILER="$(cygpath -m "$CXX.exe")" \
        -DCMAKE_Fortran_COMPILER="$(cygpath -m "$FC.exe")" \
        -DCMAKE_C_COMPILER_LAUNCHER="$(cygpath -m "$(command -v bash).exe");$(cygpath -m "$here/compiler.sh")" \
        -DCMAKE_CXX_COMPILER_LAUNCHER="$(cygpath -m "$(command -v bash).exe");$(cygpath -m "$here/compiler.sh")" \
        -DCMAKE_POLICY_VERSION_MINIMUM=3.5 -DFETCHCONTENT_FULLY_DISCONNECTED=ON "$@"
}

cmbuild() {
    cmake --build . --parallel "$jobs" --verbose -- "$@"
}
case "$id" in
N1) copy_source
    if [[ $round2 == 1 ]]; then
        sed -i -E '/^av_info_t av_info\[\]/,/NULL}};/s/[0-9]+,([[:blank:]]*)"%[0-9]+\.[0-9]+[fg]"/25,\1"%25.17g"/' values.c
    fi
    mk moldy XDR= CFLAGS0="$CFLAGS -std=gnu17" LDFLAGS0="$LDFLAGS" ;;
N2) src=$(source_dir '')
    exercise=mpi/exercises/heat-equation
    mkdir -p "$exercise"
    cp -a "$src/heat-shared" .
    cp -a "$src/$exercise"/{cpp,fortran} "$exercise/"
    if [[ $round2 == 1 ]]; then
        sed -i '/^#include <chrono>/a #include <cstdio>' "$exercise/cpp/serial/main.cpp"
        sed -i '/^    initialize(/a\    auto save = [](Field& field, const char* name) {\n        auto file = std::fopen(name, "wb");\n        if (!file) return false;\n        auto size = static_cast<size_t>(field.nx + 2) * (field.ny + 2);\n        auto written = std::fwrite(field.temperature.data(), sizeof(double), size, file);\n        return std::fclose(file) == 0 && written == size;\n    };\n    if (!save(current, "initial.bin")) return 1;' "$exercise/cpp/serial/main.cpp"
        sed -i '/^    write_field(previous, nsteps);/a\    if (!save(previous, "final.bin")) return 1;' "$exercise/cpp/serial/main.cpp"
        sed -i '/^  integer :: iter/a\  integer :: field_unit' "$exercise/fortran/serial/main.F90"
        sed -i '/^  call initialize(/a\  open(newunit=field_unit, file="initial.bin", access="stream", form="unformatted", status="replace")\n  write(field_unit) current%data\n  close(field_unit)' "$exercise/fortran/serial/main.F90"
        sed -i '/^  call finalize(/i\  open(newunit=field_unit, file="final.bin", access="stream", form="unformatted", status="replace")\n  write(field_unit) previous%data\n  close(field_unit)' "$exercise/fortran/serial/main.F90"
    fi
    for lang in cpp fortran; do
        mk -C "$exercise/$lang" SOLUTION=serial CCFLAGS="$CFLAGS -DSTBI_NO_SIMD" \
            FCFLAGS="$FFLAGS" LDFLAGS="$LDFLAGS"
    done ;;
N3) copy_source
    # Translate the Sun make shell assignment and hard-coded f77 link command.
    sed -i 's/^SRCS:sh.*/SRCS = $(wildcard *.f)/; s/^\([[:blank:]]*\)f77 -O /\1$(FC) $(LDFLAGS) /' Makefile
    sed -i 's/SECOND(1)/SECOND()/g' polar.f writmo.f
    if [[ $round2 == 1 ]]; then
        sed -i '/FINAL HEAT OF FORMATION\|TOTAL ENERGY /s/F17.5/G24.17/' writmo.f
    fi
    mk mopac.exe FFLAGS="$FFLAGS -std=legacy -fno-automatic -c" LDFLAGS="$LDFLAGS" ;;
N4) copy_source
    if [[ $round2 == 1 ]]; then
        sed -i '/^      INTEGER IBDT(8)/a\      INTEGER HEADUNIT' src/mf2005.f
        sed -i '/^      CALL GETNAMFIL(FNAME)/a\      OPEN(NEWUNIT=HEADUNIT,FILE="heads.bin",FORM="UNFORMATTED",\n     &     ACCESS="STREAM",STATUS="REPLACE")' src/mf2005.f
        sed -i '/^          CALL GWF2BAS7OT(/a\          WRITE(HEADUNIT) HNEW' src/mf2005.f
    fi
    cd make; mk -j1 F90="$FC" CFLAGS="$CFLAGS" F90FLAGS="$FFLAGS -std=legacy -fallow-argument-mismatch"; test -s mf2005 ;;
N5) copy_source
    # The graph owns its edge matrix. Borrow it while computing distances.
    sed -i 's/FloydWarshall(Graph graph)/FloydWarshall(const Graph\& graph)/' dynamic_programming/floyd_warshall.cpp
    sed -i '/^    ~Graph()/i\    Graph(const Graph\&) = delete;\n    Graph\& operator=(const Graph\&) = delete;\n' dynamic_programming/floyd_warshall.cpp
    cd "$output"; cmconfigure "$output/source" -DUSE_OPENMP=OFF; cmbuild floyd_warshall ;;
N6) copy_source; cp config.mk.in config.mk
    env -u CFLAGS make -C buildtools -j "$jobs" CC_FOR_BUILD=gcc LD_FOR_BUILD=gcc CFLAGS_CONFIG=-O2 LDFLAGS_FOR_BUILD=
    env -u CFLAGS -u CXXFLAGS make -j "$jobs" CC="$CC" AR="$AR" RANLIB="$RANLIB" \
        CC_FOR_BUILD=gcc LD_FOR_BUILD=gcc CFLAGS_FOR_BUILD=-O2 CFLAGS_CONFIG="$CFLAGS -std=gnu17" \
        NETPBMLIBTYPE=unixstatic WANT_SSE=N LDFLAGS_FOR_BUILD= LDFLAGS="$LDFLAGS" ;;
N7) src=$(source_dir ''); "$CXX" $CXXFLAGS -DSTBI_NO_SIMD -std=c++17 "$src/main.cpp" -o fastblur ;;
N8) copy_source; sed -i 's/add_executable(c-ray ${CSources})/add_executable(c-ray ${CSources} ${SOURCES})/; s/^get_git_head_revision.*/set(GIT_SHA1 "archive")/' CMakeLists.txt
    cd "$output"; cmconfigure source -DNO_SDL2=ON
    CMAKE_FLAGS="$CFLAGS -DSTBI_NO_SIMD -D_GNU_SOURCE -include unistd.h -iquote $output/source/src/utils" cmbuild ;;
N9) copy_source seq-align
    for dependency in string_buffer seq_file sort_r; do
        src=$(source_dir "$dependency")
        cp -a "$src/." "libs/$dependency/"
    done
    # Build the CLI without the submodule test programs.
    "$CC" $CFLAGS -std=gnu99 -Isrc -Ilibs -I"${KNC_ZLIB_INCLUDE:?}" \
        src/*.c src/tools/sw_cmdline.c libs/string_buffer/string_buffer.c \
        "${KNC_ZLIB_ARCHIVE:?}" -pthread -o smith_waterman ;;
N10) copy_source
    sed -i 's/srand(time(0));/srand(1);/' example4.c
    if [[ $round2 == 1 ]]; then sed -i 's/int loops = 5000;/int loops = 25000;/' example4.c; fi
    mk example4 CFLAGS="$CFLAGS -std=gnu17" LDFLAGS="$LDFLAGS -lm" ;;
N11) src=$(source_dir ''); "$CC" $CFLAGS "$src/run.c" -o run -lm ;;
N12) configure '' --disable-shared --without-libltdl --without-magic --without-png --without-oggvorbis --without-flac --without-mad --without-lame --without-amrnb --without-amrwb
    make -C lpc10 -j "$jobs" liblpc10.la
    make -C libgsm -j "$jobs" libgsm.la
    make -C src -j "$jobs" sox ;;
N13) src=$(source_dir '')
    file=$src/minimp3_test.c
    if [[ $round2 == 1 ]]; then
        sed -e 's/int i, ref_size,/int i, ref_size = 0,/' \
            -e 's/file_ref = ref_file_name ?/file_ref = ref_file_name \&\& strcmp(ref_file_name, "-") ?/' \
            "$file" > minimp3_test.c
        file=minimp3_test.c
    fi
    "$CC" $CFLAGS -DMINIMP3_NO_SIMD -I"$src" "$file" -o minimp3 -lm ;;
S1) copy_source; sed -i "s|^CXXFLAGS *:= .*|CXXFLAGS := $CXXFLAGS|" config.mk
    if [[ $round2 == 1 ]]; then
        sed -i '/^#define LATTICE_STATISTICS_HH/a #include <iomanip>' src/core/latticeStatistics.hh
        sed -i 's/clout << "step="/clout << std::setprecision(17) << "step="/' src/core/latticeStatistics.hh
    fi
    mk -C examples/laminar/cavity2d PLATFORMS=CPU_SISD PARALLEL_MODE=OFF CFLAGS="$CFLAGS" EXTRA_LDFLAGS="$LDFLAGS" ;;
S2) copy_source; cd SRC
    sed -i 's/^#if defined PGI || defined ARM$/& || defined KNC_NO_QUAD/' storage.F90
    if [[ $round2 == 1 ]]; then sed -i 's/4(e14.6,1x)/4(es25.16e3,1x)/' diagno.F90; fi
    mk -j1 serial SFC="$FC" SCC="$CC" FOPT="$FFLAGS -DKNC_NO_QUAD" OPT="$FFLAGS" COPT="$CFLAGS" ;;
S3) copy_source
    if [[ $round2 == 1 ]]; then sed -i 's/1pe18.10/1pe26.17e3/' src/main/evwrite.f90; fi
    mk -j1 -C build SYSTEM=gfortran SETUP=sedov OPENMP=no CCFLAGS="$CFLAGS" \
        FFLAGS="$FFLAGS -ffree-line-length-none -fdefault-real-8 -fdefault-double-8 -frecord-marker=4" phantom phantomsetup ;;
S4) copy_source
    sed -i 's/^#if (defined(__i386__) || defined(__x86_64__) || defined(_M_AMD64)).*/#if 0/' src/integrator_whfast512.c
    cd examples/selfgravity_disc
    # Make the interactive example finite and print the integrated state.
    sed -i '/reb_simulation_start_server(r, 1234);/c\    r->rand_seed = 1;' problem.c
    sed -i '/r->heartbeat = heartbeat;/d; s/reb_simulation_integrate(r, INFINITY);/if (reb_simulation_integrate(r, 0.3) != REB_STATUS_SUCCESS) return 1;\n    for (size_t i = 0; i < r->N; ++i) {\n        struct reb_particle p = r->particles[i];\n        printf("%.17g %.17g %.17g %.17g %.17g %.17g\\n", p.x, p.y, p.z, p.vx, p.vy, p.vz);\n    }/' problem.c
    mk OS=Linux UNAME_M=k1om FFTW=0 SERVER=0 OPT="$CFLAGS -std=c99 -D_GNU_SOURCE -fPIC" ;;
S5) copy_source
    # Use classic NetCDF and stabilize the history attribute for comparison.
    sed -i 's/nf90_def_var_fill, nf90_put_att/nf90_put_att/' utilities/easy_netcdf.F90
    sed -i '/^    if (present(prior_history_str)) then/i\    date_time_str = "development corpus"\n    command_line_str = ""' \
        utilities/easy_netcdf.F90
    mk -j1 directories libdummydrhook driver PROFILE=gfortran OMPFLAG=-DNO_OPENMP OPTFLAGS="$FFLAGS" LDFLAGS="$LDFLAGS" \
        NETCDF_INCLUDE="${KNC_NETCDF_INCLUDE:?}" NETCDF_LIB="${KNC_NETCDF_LIBS:?}" ;;
S6) copy_source
    if [[ $round2 == 1 ]]; then sed -i 's/sol_ofs.precision(8)/sol_ofs.precision(17)/' examples/ex{1,2}.cpp; fi
    mk serial MFEM_CXX="$CXX" CXXFLAGS="$CXXFLAGS" MFEM_USE_METIS=NO
    mk -C examples ex1 ex2 MFEM_EXT_LIBS="-lrt $LDFLAGS -Wl,-rpath-link,$sysroot/lib64" ;;
S7) for suite in cvode arkode; do
        mkdir "$output/$suite"
        cd "$output/$suite"
        target=cvDiurnal_kry
        [[ $suite != arkode ]] || target=ark_brusselator1D
        src=$(source_dir "$suite")
        if [[ $round2 == 1 ]]; then
            mkdir source
            cp -a "$src/." source/
            src=$PWD/source
            if [[ $suite == cvode ]]; then
                sed -i -e 's/#define NOUT    12/#define NOUT    720/' \
                    -e 's/%12.3Le/%25.17Le/g; s/%12.3e/%25.17e/g; s/%.2Le/%.17Le/g; s/%.2e/%.17e/g' \
                    "$src/examples/cvode/serial/$target.c"
            else
                sed -i 's/N     = 201;/N     = 1201;/' "$src/examples/arkode/C_serial/$target.c"
            fi
        fi
        cmconfigure "$src" -DEXAMPLES_ENABLE_C=ON -DEXAMPLES_INSTALL=OFF -DBUILD_SHARED_LIBS=OFF
        cmbuild "$target"
    done ;;
S8) src=$(source_dir '')
    "$CXX" $CXXFLAGS -std=c++17 -DRICHDEM_NO_PROGRESS -DKNC_CORPUS_ROUND2="$round2" -I"$src/include" \
        "$here/richdem.cpp" -o richdem ;;
S9) copy_source
    # The snapshot lacks Makefile.simde. Use its single-SSE2 object set
    # with SIMDe and drop the one remaining explicit native ISA flag.
    sed -i 's/ -msse2 / /' Makefile
    sed -i 's/^#ifdef __SSE2__$/#if defined(__SSE2__) || defined(USE_SIMDE)/' ksw2_ext?2_sse.c
    cp -R "${KNC_SIMDE_INCLUDE:?}/simde" "$output/"
    # SIMDe 0.8.2's double-to-float shuffle also needs a vector representation.
    sed -i 's/#elif HEDLEY_HAS_BUILTIN(__builtin_shufflevector)/#elif !defined(SIMDE_NO_VECTOR) \&\& HEDLEY_HAS_BUILTIN(__builtin_shufflevector)/' \
        "$output/simde/x86/sse2.h"
    mk sse2only=1 CFLAGS="$CFLAGS -D_GNU_SOURCE -DUSE_SIMDE -DSIMDE_NO_NATIVE -DSIMDE_NO_VECTOR" \
        CPPFLAGS="-DHAVE_KALLOC -DSIMDE_ENABLE_NATIVE_ALIASES" \
        INCLUDES="-I$output -I${KNC_ZLIB_INCLUDE:?}" LIBS="${KNC_ZLIB_ARCHIVE:?} -lm -pthread" ;;
S10) copy_source; cd bin; mk -j1 MPI=0 NDIM=2 F90="$FC $LDFLAGS" \
        FC="$FC -ffree-line-length-none -fimplicit-none" FFLAGS_OPT="$FFLAGS -fno-tree-vectorize" ;;
H1) copy_source; PYTHON=$(command -v python3.12) bash ./configure --disable-threading --disable-shared generic
    mk COPTFLAGS="$CFLAGS" ;;
H2) src=$(source_dir '')
    "$CXX" $CXXFLAGS -std=c++11 -DAMGCL_NO_BOOST -I"$src" "$src/tutorial/1.poisson3Db/poisson3Db.cpp" -o poisson3Db ;;
H3) copy_source
    if [[ $round2 == 1 ]]; then
        sed -i -e 's/^#define BLOCK_SIZE 100000$/#define BLOCK_SIZE 10000000/' \
            -e '1,/^void speed32(void) {/s/\<10000\>/BLOCK_SIZE/g' \
            -e '/^    uint32_t r32;/a\    FILE *capture = fopen("sequence.bin", "wb");\n    if (!capture) exit(1);' \
            -e '/^    sfmt_fill_array32(\&sfmt, array32, BLOCK_SIZE);/a\    if (fwrite(array32, sizeof(*array32), BLOCK_SIZE, capture) != BLOCK_SIZE || fflush(capture)) exit(1);' test.c
    fi
    mk test-std-M19937 CCFLAGS="$CFLAGS -fno-strict-aliasing" ;;
H4) copy_source
    if [[ $round2 == 1 ]]; then sed -i 's/10000000UL/160000000UL/; s/%.8g/%.17g/; s/%.2g/%.17g/g' examples/pi_check.h; fi
    mk -C examples pi_capi pi_cppapi CFLAGS="$CFLAGS" CXXFLAGS="$CXXFLAGS" ;;
H5) cmconfigure "$(source_dir '')" -DPFFFT_USE_SIMD=OFF -DPFFFT_USE_SCALAR_VECT=OFF \
        -DPFFFT_USE_BENCH_FFTW=OFF -DPFFFT_USE_BENCH_KISS=OFF -DPFFFT_USE_BENCH_GREEN=OFF -DPFFFT_USE_BENCH_POCKET=OFF
    cmbuild PFFFT ;;
H6) command -v meson; command -v ninja
    math_flags=-fno-fast-math
    if [[ $round2 == 1 ]]; then math_flags=; fi
    cat > cross.ini <<EOF
[binaries]
c = '$CC'
ar = '$AR'
[host_machine]
system = 'linux'
cpu_family = 'x86_64'
cpu = 'k1om'
endian = 'little'
[properties]
needs_exe_wrapper = true
EOF
    meson setup obj "$(source_dir '')" --cross-file cross.ini --default-library=static \
        -Denable_asm=false -Denable_tests=false -Denable_tools=true \
        --optimization=2 "-Dc_args=$CFLAGS $math_flags" "-Dc_link_args=$LDFLAGS"
    if [[ ${KNC_WINDOWS_NINJA:-0} == 1 ]]; then
        # The Windows wheel runs native commands. Keep Meson's commands in Cygwin bash.
        shell=$(cygpath -am /usr/bin/bash.exe)
        vcs=$(cygpath -am /usr/bin/git.exe)
        sed -i -E -e "s#^( command = )(.*)#\1\"$shell\" -c \"\2\"#" \
            -e '/^build /s#/cygdrive/([a-z])/#\1$:/#g' \
            -e "/^build /s#/usr/bin/git(\\.exe)?([[:space:]]|$)#${vcs/:/\$:}\\2#g" \
            -e '/^build /s#(/bin/git)([[:space:]]|$)#\1.exe\2#g' obj/build.ninja
        ninja -C obj -j "$jobs"
    else
        meson compile -C obj -j "$jobs"
    fi ;;
H7) cmconfigure "$(source_dir '')" -DWITH_SIMD=OFF -DWITH_TURBOJPEG=OFF -DENABLE_SHARED=OFF -DWITH_TESTS=OFF
    CMAKE_FLAGS="$CFLAGS -DSPNG_DISABLE_OPT" cmbuild ;;
H8) configure '' --disable-asm --disable-rtcd --disable-intrinsics --disable-doc --disable-shared
    make -j "$jobs" opus_demo ;;
H9) copy_source; sed -i 's/^#if defined(__i386__) || defined(__x86_64__)$/#if defined(__SSE2__)/' src/core/src/runtime.c
    cd "$output"; cmconfigure source -DFIND_SIMD=OFF -DENABLE_SIMD=OFF -DFIND_FFTW=OFF \
        -DBUILD_SHARED_LIBS=OFF -DBUILD_STATIC_LIBS=ON -DBUILD_EXAMPLES=OFF -DBUILD_AUTOTESTS=OFF -DBUILD_BENCHMARKS=OFF
    cmbuild ;;
H10) copy_source
     sed -i '/prctl(PR_SET_PTRACER, child_pid);/i #ifdef PR_SET_PTRACER' ggml/src/ggml.c
     sed -i '/prctl(PR_SET_PTRACER, child_pid);/a #endif' ggml/src/ggml.c
     sed -i '/^#if defined(__x86_64__) || (defined(_MSC_VER)/s/defined(__x86_64__)/defined(__SSE2__)/; /^#elif defined(__x86_64__)/s/__x86_64__/__SSE2__/' ggml/src/ggml-cpu/ggml-cpu.c
     sed -i '/getcpu_ret = syscall(SYS_getcpu/i #ifdef SYS_getcpu' ggml/src/ggml-cpu/ggml-cpu.c
     sed -i '/getcpu_ret = syscall(SYS_getcpu/a #else\n    getcpu_ret = -1;\n#endif' ggml/src/ggml-cpu/ggml-cpu.c
     sed -i '/ctx_params.n_ctx =/a\    ctx_params.n_threads = ctx_params.n_threads_batch = 1;' examples/simple/simple.cpp
     cd "$output"
     cmconfigure source -DGGML_NATIVE=OFF -DGGML_LLAMAFILE=OFF -DGGML_OPENMP=OFF \
         -DGGML_SSE42=OFF -DGGML_AVX=OFF -DGGML_AVX2=OFF -DGGML_BMI2=OFF -DGGML_FMA=OFF -DGGML_F16C=OFF \
         -DCMAKE_UNITY_BUILD_RELOCATABLE=ON \
         -DLLAMA_CURL=OFF -DLLAMA_BUILD_TESTS=OFF -DLLAMA_BUILD_SERVER=OFF -DBUILD_SHARED_LIBS=OFF
     cmbuild llama-simple ;;
H11) copy_source
     sed -i '/^#if defined( _M_X64 )/s/defined( __x86_64__ ) || defined( _M_IX86 ) || defined( __i386__ )/defined( _M_IX86 ) || defined( __SSE__ )/' src/platform.h
     sed -i '/^#if .*defined( __GNUC__ ).*defined( __i386__ ).*defined( __x86_64__ )/s/( defined( __i386__ ) || defined( __x86_64__ ) )/defined( __SSE2__ )/' src/platform.h
     cd "$output"
     cmconfigure source -DCMAKE_BUILD_TYPE=Release -DCMAKE_C_FLAGS_RELEASE=-DNDEBUG \
         -DCMAKE_CXX_FLAGS_RELEASE=-DNDEBUG -DBOX2D_DISABLE_SIMD=ON -DBOX2D_SAMPLES=OFF -DBOX2D_UNIT_TESTS=OFF \
         -DBOX2D_BENCHMARKS=ON "-DCMAKE_EXE_LINKER_FLAGS=$LDFLAGS -pthread"
     cmbuild benchmark ;;
C1|C2) eigen=("$sources"/../lightgbm/*/external_libs/eigen)
    [[ ${#eigen[@]} == 1 && -f "${eigen[0]}/Eigen/Core" ]]
    src=$(source_dir '')
    if [[ $id == C1 ]]; then
        mkdir eigen
        (cd eigen; cmconfigure "${eigen[0]}" -DBUILD_TESTING=OFF -DEIGEN_BUILD_DOC=OFF \
            -DCMAKE_EXPORT_NO_PACKAGE_REGISTRY=ON)
        if [[ $round2 == 1 ]]; then
            copy_source; src=$PWD; cd "$output"
            sed -i '/int main(/a\  std::cout.precision(17);' "$src/examples/curve_fitting.cc"
            sed -i 's/i < kNumObservations;/i < 4096 * kNumObservations;/; s/data\[2 \* i/data[2 * (i % kNumObservations)/g' \
                "$src/examples/curve_fitting.cc"
        fi
        cmconfigure "$src" -DEigen3_DIR="$(cygpath -m "$PWD/eigen")" \
            -DMINIGLOG=ON -DGFLAGS=OFF -DSUITESPARSE=OFF -DLAPACK=OFF -DUSE_CUDA=OFF \
            -DBUILD_TESTING=OFF -DBUILD_BENCHMARKS=OFF -DSCHUR_SPECIALIZATIONS=OFF
        cmbuild curve_fitting
    else
        example="$src/examples/DavidsonSymEigs_example.cpp"
        if [[ $round2 == 1 ]]; then
            sed -e 's/n = 1000;/n = 4096;/' -e '/^    Eigen::Index n =/i\    std::cout.precision(17);' \
                "$example" > davidson.cpp
            example=davidson.cpp
        fi
        "$CXX" $CXXFLAGS -std=c++17 -I"${eigen[0]}" -I"$src/include" \
            "$example" -o spectra
    fi ;;
C3) copy_source
    for dep in openexr glog ptex zlib; do
        cp -a --no-preserve=ownership "${KNC_PBRT_DEPS:?Supply pbrt submodule sources}/$dep/." "src/ext/$dep/"
    done
    exr=$PWD/src/ext/openexr
    half=IlmBase/Half
    imf=OpenEXR/IlmImf
    # CMake's build tools run on the host and produce static lookup tables.
    sed -i -E 's/COMMAND (eLut|toFloat) ARGS/COMMAND $<TARGET_FILE:\1>/' "$exr/$half/CMakeLists.txt"
    env -u CFLAGS -u CXXFLAGS -u LDFLAGS cmake -S "$(cygpath -m "$exr")" -B exr-host -G 'Unix Makefiles' \
        -DCMAKE_SYSTEM_NAME=CYGWIN -DCMAKE_POLICY_VERSION_MINIMUM=3.5 \
        -DCMAKE_MAKE_PROGRAM="$(cygpath -m "$(command -v make).exe")" \
        -DCMAKE_C_COMPILER="$(cygpath -m "$(command -v gcc).exe")" \
        -DCMAKE_CXX_COMPILER="$(cygpath -m "$(command -v g++).exe")" -DCMAKE_CXX_STANDARD=11 \
        -DZLIB_INCLUDE_DIR="$(cygpath -m /usr/include)" -DZLIB_LIBRARY="$(cygpath -m /usr/lib/libz.a)" \
        -DILMBASE_BUILD_SHARED_LIBS=OFF -DOPENEXR_BUILD_SHARED_LIBS=OFF
    cmake --build exr-host --parallel "$jobs" --target b44ExpLogTable dwaLookups
    gen=$(cygpath -m "$PWD/exr-host")
    sed -i -E 's~COMMAND \$<TARGET_FILE:(eLut|toFloat)>~COMMAND "'"$gen/$half"'/\1.exe"~;
        /DEPENDS (eLut|toFloat)/d; /^ADD_DEPENDENCIES \( Half /d' "$exr/$half/CMakeLists.txt"
    sed -i -E 's~COMMAND .*\/(b44ExpLogTable|dwaLookups) >~COMMAND "'"$gen/$imf"'/\1.exe" >~;
        /DEPENDS (b44ExpLogTable|dwaLookups)/d; /^ADD_DEPENDENCIES \( IlmImf /d' "$exr/$imf/CMakeLists.txt"
    mkdir "$output/obj"; cd "$output/obj"
    cmconfigure ../source -DHAVE_ITIMER=OFF
    cmbuild pbrt_exe ;;
C4) mkdir tbb-source tbb-build
    cp -a --no-preserve=ownership "${KNC_TBB_SOURCE:?Supply oneTBB sources}/." tbb-source/
    sed -i 's/^    #if __x86_64__$/    #if __x86_64__ \&\& defined(__SSE2__)/' \
        tbb-source/include/oneapi/tbb/detail/_config.h
    tbb=$(cygpath -m "$output/tbb")
    (cd tbb-build
     cmconfigure ../tbb-source -DBUILD_SHARED_LIBS=OFF -DTBBMALLOC_BUILD=OFF \
         -DTBB_TEST=OFF -DTBB_STRICT=OFF -DCMAKE_INSTALL_PREFIX="$tbb" -DCMAKE_INSTALL_LIBDIR=lib
     cmbuild
     cmake --install .)
    copy_source
    sed -i '/^include(Docopt)$/d' CMakeLists.txt
    mkdir "$output/obj"; cd "$output/obj"
    cmconfigure ../source -DNWGRAPH_FETCH_TBB=OFF -DNWGRAPH_BUILD_TESTS=OFF \
        -DNWGRAPH_BUILD_EXAMPLES=ON -DCMAKE_FIND_PACKAGE_PREFER_CONFIG=ON \
        -DTBB_DIR="$tbb/lib/cmake/TBB"
    cmbuild ch3_toposort ;;
C5) cmconfigure "$(source_dir '')/examples" -DDLIB_NO_GUI_SUPPORT=ON -DDLIB_USE_BLAS=OFF \
        -DDLIB_USE_LAPACK=OFF -DDLIB_USE_CUDA=OFF -DDLIB_JPEG_SUPPORT=OFF -DDLIB_PNG_SUPPORT=OFF \
        -DDLIB_GIF_SUPPORT=OFF -DDLIB_WEBP_SUPPORT=OFF -DDLIB_JXL_SUPPORT=OFF \
        -DDLIB_USE_FFMPEG=OFF -DDLIB_USE_MKL_FFT=OFF
    cmbuild dnn_introduction_ex ;;
C6) src=$(source_dir '')
    if [[ $round2 == 1 ]]; then
        copy_source; src=$PWD; cd "$output"
        sed -i -E 's/ArrayToString\((split_gain_|internal_value_|internal_weight_),/ArrayToString<true>(\1,/g' \
            "$src/src/io/tree.cpp"
    fi
    cmconfigure "$src" -DUSE_OPENMP=OFF -DUSE_GPU=OFF -DUSE_CUDA=OFF \
        -DCMAKE_RUNTIME_OUTPUT_DIRECTORY="$(cygpath -m "$output")"
    cmbuild lightgbm ;;
C7) src=$(source_dir '')
    if [[ $round2 == 1 ]]; then
        copy_source; src=$PWD; cd "$output"
        sed -i -e 's/std::fixed/std::defaultfloat/g; s/{ 35, 14, 14, 14 }/{ 35, 26, 26, 26 }/' \
            -e '/Size widths\[\]/a\        std::cout.precision(17);' "$src/Examples/EquityOption/EquityOption.cpp"
    fi
    cmconfigure "$src" -DQL_BUILD_TEST_SUITE=OFF -DQL_BUILD_EXAMPLES=ON \
        -DBUILD_SHARED_LIBS=OFF -DCMAKE_POLICY_DEFAULT_CMP0167=OLD -DBoost_NO_BOOST_CMAKE=ON \
        -DBoost_INCLUDE_DIR="$(cygpath -m "${KNC_BOOST_INCLUDE:?Supply Boost headers}")"
    cmbuild EquityOption ;;
C8) src=$(source_dir ''); "$CXX" $CXXFLAGS -I"$src/include" "$here/json.cpp" -o json ;;
G1) copy_source; cp make.inc.example make.inc
    flags="$CFLAGS -std=gnu89 -I$PWD/INCLUDE"
    (cd F2CLIBS/libf2c
     gcc -std=gnu89 -DNO_FPINIT arithchk.c -lm -o arithchk.exe
     ./arithchk.exe > arith.h
     sed -i -e '/^[[:blank:]]\+ld -r -x /d; /^[[:blank:]]\+mv \$\*\.xxx /d' \
         -e 's/ar r libf2c.a/$(AR) r libf2c.a/; s/-ranlib libf2c.a/-$(RANLIB) libf2c.a/' Makefile
     mk CFLAGS="$CFLAGS -std=gnu89 -D_GNU_SOURCE")
    mk -C BLAS/SRC ARCH="$AR" CFLAGS="$flags"
    mk -C INSTALL slamch.o dlamch.o lsame.o second.o dsecnd.o ilaver.o CFLAGS="$flags" NOOPT="$flags"
    mk -C SRC ARCH="$AR" CFLAGS="$flags" NOOPT="$flags" ;;
G2) copy_source; make -C src -j1 CC=gcc
    if [[ $round2 == 1 ]]; then
        sed -i -e '/^  Initialize();/a\  enum { corpus_days = 120 };\n  TEND = TSTART + 3600.0 * 24.0 * corpus_days;' \
            -e '/^  InitSaveData();/a\  FILE *concentrations = fopen("concentrations.bin", "wb");\n  if (!concentrations) return 1;' \
            -e '/^    SaveData();/a\    if (fwrite(C, sizeof(*C), NSPEC, concentrations) != NSPEC) return 1;' \
            -e '/^  CloseSaveData();/a\  long capture_bytes = ftell(concentrations);\n  if (fclose(concentrations)\n      || capture_bytes != (24L * corpus_days + 1) * NSPEC * (long) sizeof(*C)) return 1;' drv/general.c
    fi
    printf '#MODEL saprc99\n#LANGUAGE C\n#INTEGRATOR rosenbrock\n#DRIVER general\n' > corpus.kpp
    KPP_HOME="$PWD" "$PWD/bin/kpp" corpus.kpp
    mk -f Makefile_corpus COPT="$CFLAGS" ;;
G3) cmconfigure "$(source_dir '')" -DBUILD_TESTING=OFF -DENABLE_FORTRAN=OFF; cmbuild ;;
G3-O0|G3-O1|G3-O2|G3-O2-novec|G3-gcc5)
    opt=-${id#G3-}
    if [[ $id == G3-O2-novec ]]; then opt='-O2 -fno-tree-vectorize'; fi
    if [[ $id == G3-gcc5 ]]; then opt=-O0; export CC="$CC-5.1.1"; fi
    copy_source
    sed -i -e '/^  xc_version(/i\  puts("before xc_version"); fflush(stdout);' \
        -e '/^  if(xc_func_init(/i\  printf("functional %d (XC_LDA_X, src/lda_x.c): init\\n", func_id); fflush(stdout);' \
        -e '/^    xc_lda_exc(/i\    puts("functional 1: xc_lda_exc"); fflush(stdout);' \
        -e '/^  for(i=/i\  puts("functional 1: xc_lda_exc returned"); fflush(stdout);' \
        -e '/^  xc_func_end(/i\  puts("functional 1: xc_func_end"); fflush(stdout);' examples/basic.c
    cd "$output"
    export CFLAGS="$opt -march=knc" CMAKE_FLAGS="$opt -march=knc"
    cmconfigure source -DBUILD_TESTING=OFF -DENABLE_FORTRAN=OFF -DCMAKE_C_FLAGS_RELEASE=-DNDEBUG
    cmbuild basic ;;
G4) copy_source
    for dependency in blasfeo hpipm; do
        archives=("$sources/../$dependency"/*/*/)
        [[ ${#archives[@]} == 1 ]]
        cp -a "${archives[0]}/." "external/$dependency/"
    done
    if [[ $round2 == 1 ]]; then
        sed -i 's/num_controls = 2, N = 20;/num_controls = 2, N = 800;/' examples/c/simple_dae_example.c
        sed -i '/^void print_ocp_nlp_out/i\static void print_solution_vector(int count, struct blasfeo_dvec *v, int start)\n{\n    for (int i = 0; i < count; ++i)\n        printf(" %.17g", BLASFEO_DVECEL(v, start + i));\n    putchar('\''\\n'\'');\n}\n' \
            acados/utils/print.c
        sed -i '/^void print_ocp_nlp_out/,/^}/s/blasfeo_print_tran_dvec/print_solution_vector/g' acados/utils/print.c
    fi
    cmconfigure "$PWD" -DBLASFEO_TARGET=GENERIC -DHPIPM_TARGET=GENERIC -DACADOS_WITH_OPENMP=OFF -DACADOS_EXAMPLES=ON
    cmbuild ;;
G5) printf '%s\n' 'not built: no host Halide 22.1.0 generator'; exit 77 ;;
G6) copy_source; cd "$output"
    cmconfigure source -DFLATCC_TEST=OFF; cmbuild ;;
G7) src=$(source_dir ''); "$CXX" $CXXFLAGS -std=c++17 -c "$src/src/harfbuzz.cc" -o harfbuzz.o ;;
G8) cmconfigure "$(source_dir '')" -DBUILD_TESTS=OFF -DBUILD_EXAMPLES=OFF; cmbuild ;;
B1) copy_source; mk -C programs lz4 OS=Linux TARGET_OS=Linux CFLAGS="$CFLAGS" LDFLAGS="$LDFLAGS" ;;
B2) copy_source; mkdir "$output/obj"; cd "$output/obj"
    sed -i '/^#if .*defined(__x86_64__)/s/$/ \&\& defined(__SSE2__)/' ../source/c/blake3_impl.h
    cmconfigure ../source/c -DBLAKE3_SIMD_TYPE=none; cmbuild ;;
B3) copy_source
    sed -i '/^equal(signed char b, signed char c)/,+2 s/defined(__x86_64__)$/defined(__SSE2__)/' \
        src/libsodium/crypto_core/ed25519/ref10/ed25519_ref10.c
    if [[ $round2 == 1 ]]; then
        # Keep the capability macros in sync with the portable --disable-asm build.
        sed -i -E '/^target_cpu_aarch64=no$/,/checking for ARM crypto instructions set/s/^if test "x\$EMSCRIPTEN" = "x"$/& \&\& test "$enable_asm" != "no"/' configure
    fi
    cd "$output"; sources=$output configure source --disable-asm --disable-shared
    make -j "$jobs" -C src/libsodium ;;
B4) configure '' --disable-jit --disable-shared --disable-pcre2grep-libz --disable-pcre2grep-libbz2 \
        --disable-pcre2test-libreadline --disable-pcre2test-libedit
    make -j "$jobs" pcre2grep pcre2test ;;
B5) cp "$sources"/simdjson.{cpp,h} .; sed -i 's/^#elif defined(__x86_64__) || defined(_M_AMD64) \/\/ x64$/#elif defined(__SSE2__)/' simdjson.cpp
    "$CXX" $CXXFLAGS -std=c++17 -DSIMDJSON_EXPERIMENTAL_HAS_SSE2=0 -DSIMDJSON_IMPLEMENTATION_ICELAKE=0 \
        -DSIMDJSON_IMPLEMENTATION_HASWELL=0 -DSIMDJSON_IMPLEMENTATION_WESTMERE=0 \
        -c simdjson.cpp -o simdjson.o ;;
B6) copy_source quickjs-2026
    sed -i -e '/^#elif defined(__linux__) || defined(__GLIBC__)$/s/$/ || defined(__CYGWIN__)/' \
        -e 's/^#elif defined(__x86_64) || defined(__i386__)$/#elif defined(__SSE2__)/' quickjs.c
    env -u CFLAGS -u LDFLAGS make -j "$jobs" qjs CONFIG_WIN32= CONFIG_LTO= EXE= \
        CROSS_PREFIX="$host-" CC="$CC $CFLAGS" ;;
B7) cmconfigure "$(source_dir '')" -DLEVELDB_BUILD_TESTS=OFF -DLEVELDB_BUILD_BENCHMARKS=OFF
    cmbuild leveldb ;;
B8) configure '' --disable-nls --without-selinux --without-libgmp --without-openssl
    if [[ $round2 == 1 ]]; then
        # Leave stderr available to the PHINIX atexit callback.
        mkdir -p lib
        sed -e '/^#include <stdio.h>/a #include <stdlib.h>' \
            -e '/^  if (!SANITIZE_ADDRESS && close_stream (stderr) != 0)/c\  if (!SANITIZE_ADDRESS\n      \&\& (getenv ("GCC_KNC_PHINIX_REPORT")\n          ? fflush (stderr) != 0 || ferror (stderr) : close_stream (stderr) != 0))' \
            "$(source_dir '')/lib/closeout.c" > lib/closeout.c
    fi
    make -j "$jobs" --eval=$'.SECONDEXPANSION:\ncorpus-headers: $$(BUILT_SOURCES)' corpus-headers
    make -j "$jobs" src/sort src/wc src/uniq src/cut ;;
B9) mkdir libpcap tcpdump
    src=$(sources="$sources/../libpcap" source_dir '')
    cp -a "$src/." libpcap/
    cd libpcap; sources="$output" configure libpcap --disable-remote --without-libnl \
        --disable-dbus --disable-rdma --disable-bluetooth --disable-shared
    make -j "$jobs" libpcap.a
    cd ../tcpdump; configure '' --without-crypto --without-smi; make -j "$jobs" tcpdump ;;
B10) src=$(source_dir ''); "$CC" $CFLAGS -c "$src/picohttpparser.c" -o picohttpparser.o ;;
W1|W1-simde) src=$(source_dir '')
    vector=(-DXXH_VECTOR=XXH_SCALAR)
    if [[ $id == W1-simde ]]; then vector=(-DXXH_VECTOR=XXH_SSE2 -include immintrin.h); fi
    "$CC" $CFLAGS "${vector[@]}" -I"$src" "$here/wave1.c" -DWORK_XXHASH \
        "$src/xxhash.c" -o workload ;;
W2|W2-simde) src=$(source_dir '')
    vector=-DNO_MANUAL_VECTORIZATION
    if [[ $id == W2-simde ]]; then vector=-DUSE_SSE; fi
    "$CXX" $CXXFLAGS -std=c++17 -ffp-contract=off $vector -I"$src" \
        "$here/wave1_hnsw.cpp" -static-libstdc++ -static-libgcc -pthread -o workload ;;
W3|W3-simde) src=$(source_dir '')
    vector=-DROARING_DISABLE_X64
    if [[ $id == W3-simde ]]; then vector=-DCROARING_COMPILER_SUPPORTS_AVX512=0; fi
    "$CC" $CFLAGS $vector -I"$src" "$here/wave1.c" -DWORK_ROARING \
        "$src/roaring.c" -o workload ;;
W4|W4-simde) copy_source
    if [[ $id == W4 ]]; then
        sed -i 's/^#  if defined(__x86_64__)$/#  if defined(__x86_64__) \&\& !defined(__k1om__)/' common_defs.h
    fi
    "$CC" $CFLAGS -I. "$here/wave1.c" -DWORK_DEFLATE \
        lib/{deflate_compress,deflate_decompress,adler32,zlib_compress,zlib_decompress,utils,x86/cpu_features}.c -o "$output/workload" ;;
W5|W5-simde) src=$(source_dir '')
    mkdir -p source obj
    cp -a "$src/." source/
    cd source
    sed -i 's/^#if defined(__i386__) || defined(__x86_64__) || defined(WEBP_HAVE_MSC_CPUID)$/#if 0/' src/dsp/cpu.c
    sed -i '/^if test "x\$enable_avx2".*"x\$enable_sse4_1"/s/$/ \\/' configure
    vector=
    if [[ $id == W5-simde ]]; then vector='-DWEBP_USE_SSE2 -include immintrin.h'; fi
    cd "$output/obj"
    bash ../source/configure --no-create --build="$(gcc -dumpmachine)" --host="$host" \
        --disable-shared --disable-sse2 --disable-sse4.1 --disable-avx2 \
        --disable-png --disable-jpeg --disable-tiff --disable-gif --disable-wic --disable-gl --disable-sdl
    bash config.status src/webp/config.h
    printf '%s\0' ../source/{sharpyuv,src/{dec,dsp,enc,utils}}/*.c |
        xargs -0 -n 8 -P "$jobs" "$CC" $CFLAGS $vector -DHAVE_CONFIG_H -I. -I../source -c
    "$CC" $CFLAGS $vector -I../source -I../source/src "$here/wave1.c" -DWORK_WEBP \
        ./*.o -pthread -lm -o "$output/workload" ;;
W6|W6-simde)
    if [[ -d source ]]; then cd source; else copy_source; fi
    sed -i 's/^#if defined(_M_IX86).*defined(__x86_64__)$/#if 0/' src/global.h
    if [[ $id == W6-simde ]]; then
        CFLAGS+=" -DCOMPILE_INTEL_SSE2=1 -include immintrin.h"
        sed -i '/if (kvz_g_hardware_flags.intel_flags.sse2) {/s/if (.*) {/if (1) {/' src/strategies/strategies-picture.c
    fi
    CFLAGS+=" -pthread"
    cd "$output"; mkdir -p obj; cd obj
    bash ../source/configure --no-create --build="$(gcc -dumpmachine)" --host="$host" --disable-shared --without-cryptopp
    bash config.status config.h
    printf '%s\0' ../source/src/{,strategies/,strategies/*/}*.c ../source/src/extras/libmd5.c |
        xargs -0 -n 8 -P "$jobs" "$CC" $CFLAGS -DHAVE_CONFIG_H -I. -I../source/src -I../source/src/extras -c
    "$CC" $CFLAGS ./*.o -lm -lrt -o "$output/workload" ;;
W5-sse41|W5-avx2|W6-sse41|W6-avx2) src=$(source_dir '')
    isa=${id#*-}
    case "$id" in
        W5-*) set -- -DWEBP_USE_SSE2 -DWEBP_USE_"${isa^^}" -I"$src" "$src"/src/dsp/*_"$isa".c ;;
        W6-*) set -- -DCOMPILE_INTEL_"${isa^^}"=1 -I"$src/src" "$src/src/strategies/$isa"/*.c ;;
    esac
    "$CC" $CFLAGS -include immintrin.h -c "$@" ;;
*) printf 'Recipe unavailable for %s\n' "$id"; exit 77 ;;
esac
