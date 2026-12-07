// S15-85 card measurement: microseconds per call of std::for_each / std::reduce, seq against par, on small
// ranges. usage: pstl_small T1,T2,... N1,N2,... (OpenMP threads; element counts). Best of 3 batches of
// 200 calls per line; "S15-85 DONE" at the end. A result mismatch against seq prints match=0 and exits 1.
#include <algorithm>
#include <chrono>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <execution>
#include <numeric>
#include <vector>
#include <omp.h>

namespace {
template <class F>
double us_per_call(F f)
{
    const int reps = 200;
    double t = 1e30;
    for (int b = 0; b < 3; ++b) {
        auto start = std::chrono::steady_clock::now();
        for (int r = 0; r < reps; ++r)
            f();
        t = std::min(t, std::chrono::duration<double>(std::chrono::steady_clock::now() - start).count());
    }
    return t / reps * 1e6;
}

std::vector<long> list(const char *s)
{
    std::vector<long> v;
    for (char *e; s && *s; s = *e == ',' ? e + 1 : e) {
        v.push_back(std::max(1L, std::strtol(s, &e, 10)));
        if (e == s)
            break;
    }
    return v;
}
} // namespace

int main(int argc, char **argv)
{
    if (argc != 3)
        return std::fprintf(stderr, "usage: %s T1,T2,... N1,N2,...\n", argv[0]), 2;
    int bad = 0;
    for (long t : list(argv[1])) {
        omp_set_num_threads(static_cast<int>(t));
        for (long n : list(argv[2])) {
            std::vector<std::uint32_t> v(n, 1);
            volatile std::uint64_t sink = 0;
            auto inc = [](std::uint32_t &x) { x += 1; };
            double fs = us_per_call([&] { std::for_each(std::execution::seq, v.begin(), v.end(), inc); });
            double fp = us_per_call([&] { std::for_each(std::execution::par, v.begin(), v.end(), inc); });
            std::uint64_t rs = 0, rp = 0;
            double ss = us_per_call([&] { rs = std::reduce(std::execution::seq, v.begin(), v.end(), std::uint64_t(0)); sink = rs; });
            double sp = us_per_call([&] { rp = std::reduce(std::execution::par, v.begin(), v.end(), std::uint64_t(0)); sink = rp; });
            bool ok = rs == rp;
            bad += !ok;
            std::printf("S15-85 threads=%ld n=%ld for_each seq_us=%.2f par_us=%.2f reduce seq_us=%.2f par_us=%.2f match=%d\n",
                        t, n, fs, fp, ss, sp, ok);
        }
    }
    std::puts("S15-85 DONE");
    return bad;
}
