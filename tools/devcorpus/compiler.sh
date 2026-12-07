# CMake projects can append their own optimization flags after CMAKE_*_FLAGS.
if [[ -n ${KNC_REACH_REPORTS:-} ]]; then
    for flag do
        case "$flag" in
            -O|-O[0-9szg]|-Ofast)
                exec "$@" ${CMAKE_FLAGS#-* } ;;
        esac
    done
fi
exec "$@" $CMAKE_FLAGS
