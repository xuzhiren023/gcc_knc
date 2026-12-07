#!/bin/sh
set -eu
export LC_ALL=C OMP_NUM_THREADS=${KNC_CORPUS_THREADS:-1}
stage=${KNC_CORPUS_STAGE:-$PWD}
export LD_LIBRARY_PATH="$stage${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
id=$1
case "$id" in
    G3-O0|G3-O1|G3-O2|G3-O2-novec|G3-gcc5)
        run_libxc() {
            stack=$(ulimit -s)
            printf 'BEGIN %s stack=%s KiB\n' "$id" "$stack"
            result=0
            "$stage/$id.mic" || result=$?
            printf 'END %s stack=%s KiB exit=%s\n' "$id" "$stack" "$result"
            return "$result"
        }
        status=0
        if [ "$id" = G3-O2 ]; then run_libxc || status=$?; fi
        ulimit -s 65536
        run_libxc || status=$?
        exit "$status" ;;
esac
if [ "$#" -eq 2 ]; then
    work=$PWD
else
    work=$(mktemp -d)
    trap 'rm -rf "$work"' EXIT
fi
for arm in ${2:-serial parallel}; do
    mkdir "$work/$arm"
    cd "$work/$arm"
    output=$PWD/result
    mkdir "$output"
    exe="$stage/$id-$arm.mic"
    printf 'RUN %s %s\n' "$id" "$arm"
    case "$id" in
        N1)
            cp "$stage/argon.in" .
            "$exe" "$stage/control.argon" > console
            grep -E '^[[:blank:]]+[+-]?[0-9]+([.][0-9]+)?([eE][+-]?[0-9]+)?[[:blank:]]' console > "$output/thermo.txt" ;;
        N2-cpp|N2-fortran)
            "$exe" 2000 2000 100 > console
            if [ "${KNC_CORPUS_ROUND2:-}" = 1 ]; then
                mv initial.bin final.bin "$output/"
            else
                grep '^Average temperature:' console > "$output/temperature.txt"
                mv heat_0100.png "$output/"
            fi ;;
        N3)
            cp "$stage/test_ef_.dat" input.dat
            FOR005=input.dat FOR006=mopac.out "$exe" < input.dat >&2
            grep 'FINAL HEAT OF FORMATION' mopac.out > "$output/heat.txt"
            grep 'TOTAL ENERGY' mopac.out >> "$output/heat.txt"
            if [ "${KNC_CORPUS_ROUND2:-}" = 1 ]; then
                [ "$(grep -c 'FINAL HEAT OF FORMATION' mopac.out)" -eq 96 ]
            fi ;;
        N4)
            cp "$stage"/bcf2ss.* .
            "$exe" bcf2ss.nam > console
            grep -i 'normal termination' console >&2
            if [ "${KNC_CORPUS_ROUND2:-}" = 1 ]; then mv heads.bin "$output/"
            else sed '/Run end date and time/,$d' bcf2ss.lst > "$output/flow.lst"; fi ;;
        N5)
            "$exe" < "$stage/graph.in" > "$output/distances.out" ;;
        N6)
            side=1024
            [ "$#" -ne 2 ] || side=896
            [ "${KNC_CORPUS_ROUND2:-}" != 1 ] || side=768
            "$exe" -xsize="$side" -ysize="$side" -filter=lanczos "$stage/blur.pgm" > "$output/scaled.pgm" ;;
        N7)
            "$exe" "$stage/blur.pgm" "$output/blur.png" 4 3 >&2 ;;
        N8)
            mkdir output
            "$exe" "$stage/scene.json" >&2
            mv output/rendered_0000.bmp "$output/" ;;
        N9)
            "$exe" --files "$stage/reference.fa" "$stage/query.fa" > "$output/alignments.out" ;;
        N10)
            mkdir example
            cp "$stage/iris.data" example/
            "$exe" > "$output/accuracy.txt"
            grep -q 'correct (' "$output/accuracy.txt" ;;
        N11)
            model="$stage/model.bin"
            if [ ! -s "$model" ]; then model="$stage/stories42M.bin"; fi
            steps=256
            [ "${KNC_CORPUS_ROUND2:-}" != 1 ] || steps=768
            "$exe" "$model" -z "$stage/tokenizer.bin" \
                -t 0 -s 1 -n "$steps" -i 'Once upon a time' > "$output/story.txt" ;;
        N12)
            "$exe" -R -D "$stage/tone.wav" -b 16 "$output/resampled.wav" rate 16000 ;;
        N13)
            ref="$stage/audio.pcm"
            [ "${KNC_CORPUS_ROUND2:-}" != 1 ] || ref=-
            "$exe" "$stage/audio.bit" "$ref" "$output/decoded.pcm" > console ;;
        S1)
            cp "$stage/cavity2d.xml" .
            "$exe" > console
            grep 'avgEnergy=' console > "$output/lattice.txt"
            find tmp -name '*.vti' -exec cp '{}' "$output/" \; ;;
        S2)
            cp "$stage/bgk.input" .
            "$exe" > console
            cp diagno.dat "$output/diagnostics.txt" ;;
        S3)
            cp "$stage/sedov.setup" .
            "$stage/S3-setup-$arm.mic" sedov > setup.log
            sed -i 's/^[[:blank:]]*tmax[[:blank:]]*=.*/tmax = 0.01/' sedov.in
            "$exe" sedov.in > console
            for file in sedov*.ev; do
                grep -v '^[[:blank:]]*#' "$file" > "$output/$file"
            done ;;
        S4)
            cp "$stage/librebound-$arm.so" librebound.so
            LD_LIBRARY_PATH="$PWD:$LD_LIBRARY_PATH" "$exe" > "$output/particles.out" ;;
        S5)
            mkdir data
            cp "$stage"/RAD[RS]RTM "$stage"/*scattering_rrtm.nc "$stage"/aerosol_ifs_50R1.nc "$stage"/mcica_gamma.nc data/
            "$exe" "$stage/configCY50R1.nam" "$stage/ecrad_meridian.nc" "$output/flux.nc" >&2 ;;
        S6-ex1|S6-ex2)
            mesh=square-disc.mesh
            if [ "$id" = S6-ex2 ]; then mesh=beam-tri.mesh; fi
            if [ "$id" = S6-ex2 ] && [ "${KNC_CORPUS_ROUND2:-}" = 1 ]; then
                "$exe" -m "$stage/$mesh" -o 3 -no-vis > console
            else
                "$exe" -m "$stage/$mesh" -no-vis > console
            fi
            cp sol.gf "$output/" ;;
        S7-cvode|S7-arkode)
            "$exe" > console
            if [ "$id" = S7-cvode ]; then
                cp console "$output/concentrations.txt"
            else
                for file in bruss_*.txt; do cp "$file" "$output/${file%.txt}.out"; done
            fi ;;
        S8)
            "$exe" > "$output/terrain.bin" ;;
        S9)
            "$exe" -c -t 1 "$stage/reference.fa" "$stage/query.fa" > "$output/alignment.paf" ;;
        S10)
            "$exe" "$stage/sedov2d.nml" > console
            last=$(ls -d output_[0-9]* | tail -n 1)
            cp "$last"/amr_*.out* "$last"/hydro_*.out* "$output/" ;;
        H1) "$exe" > "$output/result.out" ;;
        G1)
            if [ "${KNC_CORPUS_ROUND2:-}" = 1 ]; then "$exe" > "$output/solution.bin"
            else "$exe" > "$output/result.out"; fi ;;
        H2)
            "$exe" "$stage/poisson.mtx" "$stage/rhs.mtx" > console
            if [ "$#" -eq 2 ]; then mv solution.bin "$output/"
            else grep -E '^(Iters|Error):' console > "$output/solver.txt"; fi ;;
        H3)
            "$exe" -b32 > "$output/sequence.out"
            if [ "${KNC_CORPUS_ROUND2:-}" = 1 ]; then mv sequence.bin "$output/"; fi ;;
        H4) "$exe" > "$output/pi.txt" ;;
        H5)
            if [ "$#" -eq 2 ]; then
                size=1048576
                [ "${KNC_CORPUS_ROUND2:-}" != 1 ] || size=8388608
                "$exe" "$size" > console
                mv spectrum.bin "$output/"
            else
                "$exe" 1024 > "$output/spectrum.out"
                grep -q '^Y\[511\]' "$output/spectrum.out"
            fi ;;
        H6)
            limit=32
            [ "$#" -ne 2 ] || limit=1024
            "$exe" --threads 1 --limit "$limit" --muxer yuv4mpeg2 -i "$stage/clip.ivf" -o "$output/frames.y4m" ;;
        H7)
            "$stage/H7-cjpeg-$arm.mic" -quality 85 -outfile "$output/image.jpg" "$stage/image.ppm"
            "$exe" -ppm -outfile "$output/decoded.ppm" "$output/image.jpg" ;;
        H8)
            "$exe" -e audio 48000 1 48000 -cbr "$stage/tone.pcm" "$output/audio.packets"
            "$exe" -d 48000 1 "$output/audio.packets" "$output/decoded.pcm" ;;
        H9)
            if [ "$#" -eq 2 ]; then
                samples=32768
                [ "${KNC_CORPUS_ROUND2:-}" != 1 ] || samples=131072
                "$exe" -H 2049 -n "$samples" -o filter.m
            else "$exe" -n 2048 -o filter.m; fi
            mv filter.m "$output/" ;;
        H10)
            tokens=32
            [ "$#" -ne 2 ] || tokens=80
            GGML_NO_BACKTRACE=1 "$exe" -m "$stage/model.gguf" -n "$tokens" 'Once upon a time' > "$output/story.txt" ;;
        H11)
            "$exe" --benchmark=joint_grid --workers=1 --repeats=1 > console
            if [ "$#" -eq 2 ]; then mv transforms.bin "$output/"
            else grep -E '^(benchmark: |body |color counts:)' console > "$output/contacts.txt"; fi ;;
        G2)
            "$exe" > console
            if [ "${KNC_CORPUS_ROUND2:-}" = 1 ]; then mv concentrations.bin "$output/"
            else mv corpus.dat "$output/concentrations.out"; fi ;;
        G3|G4|G8)
            for library in "$stage/$arm-"lib*.so*; do
                name=${library##*/}
                cp "$library" "${name#"$arm-"}"
            done
            if [ "$id" = G8 ]; then cp "$stage/example.cfg" .; fi
            LD_LIBRARY_PATH="$PWD:$LD_LIBRARY_PATH" "$exe" > console
            if [ "$id" = G4 ]; then
                sed -n '/^solution$/,/^status =/{ /^status =/!p; }' console > "$output/solution.out"
                grep '^status = 0,' console | sed 's/, avg time = [^,]*//' > "$output/solver.txt"
                test -s "$output/solver.txt"
            else
                mv console "$output/result.txt"
            fi ;;
        G6)
            if [ "${KNC_CORPUS_ROUND2:-}" = 1 ]; then
                "$exe" > console
                mv monster.bin "$output/"
            else "$exe" > "$output/monster.txt"; fi ;;
        G7)
            if [ "${KNC_CORPUS_ROUND2:-}" = 1 ]; then
                "$exe" "$stage/font.ttf" --file "$stage/text.txt"
            else "$exe" "$stage/font.ttf" "$(cat "$stage/text.txt")"; fi > "$output/glyphs.txt" ;;
        C1)
            "$exe" > console
            grep '^Final ' console > "$output/fit.txt" ;;
        C2)
            "$exe" > "$output/eigenvalues.txt"
            grep -q '^5 Eigenvalues found:' "$output/eigenvalues.txt" ;;
        C3)
            "$exe" --quiet --nthreads 1 --outfile "$output/image.pfm" "$stage/scene.pbrt" ;;
        C4)
            cp "$stage/makefile-dependencies.mmio" "$stage/makefile-target-names.dat" .
            "$exe" > "$output/order.txt" ;;
        C5)
            "$exe" > "$output/labels.out" ;;
        C6)
            cp "$stage/training.tsv" .
            "$exe" task=train objective=binary data=training.tsv output_model=model.txt \
                num_iterations=16 num_threads=1 seed=131 deterministic=true force_col_wise=true verbosity=-1
            "$exe" task=predict data=training.tsv input_model=model.txt \
                output_result=predictions.out num_threads=1 verbosity=-1
            mv model.txt "$output/model.out"
            mv predictions.out "$output/" ;;
        C7)
            "$exe" > "$output/option-values.txt" ;;
        C8)
            "$exe" < "$stage/records.json" > "$output/roundtrip.json" ;;
        B1)
            "$exe" -q --single-thread "$stage/records.tsv" "$output/records.lz4"
            "$exe" -q -d "$output/records.lz4" "$output/decoded.tsv"
            cmp "$stage/records.tsv" "$output/decoded.tsv" ;;
        B2)
            "$exe" < "$stage/records.tsv" > "$output/blake3.txt" ;;
        B3)
            "$exe" < "$stage/records.tsv" > "$output/signatures.out" ;;
        B4)
            "$exe" -n '^group-(0[3-9]|2[0-4])[[:blank:]][0-9]{2,3}[[:blank:]]pass$' \
                "$stage/records.tsv" > "$output/matches.out" ;;
        B5)
            "$exe" "$stage/records.json" > "$output/records.out" ;;
        B6)
            "$exe" -m "$stage/workload.js" "$stage/records.json" > "$output/totals.txt" ;;
        B7)
            "$exe" < "$stage/records.tsv" > "$output/ordered-records.out" ;;
        B8)
            "$stage/B8-cut-$arm.mic" -f 1,3 "$stage/records.tsv" > groups.tsv
            "$exe" --parallel=1 groups.tsv > sorted.tsv
            "$stage/B8-uniq-$arm.mic" -c sorted.tsv > "$output/frequencies.txt"
            "$stage/B8-wc-$arm.mic" -l -w -c < sorted.tsv > "$output/counts.txt" ;;
        B9)
            "$exe" -nn -t -r "$stage/capture.pcap" > "$output/packets.txt" ;;
        B10)
            "$exe" < "$stage/requests.http" > "$output/requests.out" ;;
        *) printf 'Unknown workload %s\n' "$id" >&2; exit 2 ;;
    esac
done
[ "$#" -ne 2 ] || exit 0
cd "$work/serial/result"
status=0
for file in *; do
    printf 'BEGIN %s %s\n' "$id" "$file"
    if [ ! -s "$file" ] || [ ! -s "$work/parallel/result/$file" ]; then
        printf 'missing or empty result\n'
        status=1
    elif cmp -s "$file" "$work/parallel/result/$file"; then
        printf 'byte-identical\n'
        case "$file" in *.txt) cat "$file" ;; esac
    else
        printf 'different\n'
        status=1
    fi
    printf 'END %s %s\n' "$id" "$file"
done
for file in "$work/parallel/result/"*; do
    if [ ! -f "${file##*/}" ]; then
        printf 'BEGIN %s %s\nmissing serial result\nEND %s %s\n' "$id" "${file##*/}" "$id" "${file##*/}"
        status=1
    fi
done
exit "$status"
