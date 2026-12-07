// S15-84 card check: std::execution::par against seq. usage: pstl_check N T1,T2,... (OpenMP threads)
// Best of 3 per line, then "S15-84 PASS" or "S15-84 FAIL" (exit 1). sort, transform, for_each and the u64
// reduce must equal seq exactly; the f64 reduce may reorder (C++17 [algorithms.parallel.exec]) and passes
// when |par - seq| <= n * 2^-52 * seq, twice the worst-case bound of either order. -DPLANT must FAIL.
#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <execution>
#include <numeric>
#include <vector>
#ifdef _OPENMP
#include <omp.h>
#else
static void omp_set_num_threads(int) {}
#endif
#ifdef PLANT
#define PLANTED(x) x
#else
#define PLANTED(x)
#endif

namespace {
int failures;

template <class Reset, class Run>
double best(Reset reset, Run run)
{
    double t = 1e30;
    for (int r = 0; r < 3; ++r) {
        reset();
        auto start = std::chrono::steady_clock::now();
        run();
        t = std::min(t, std::chrono::duration<double>(std::chrono::steady_clock::now() - start).count());
    }
    return t;
}

void report(const char *what, long n, int threads, double s, double p, bool ok)
{
    std::printf("S15-84 %-8s n=%ld threads=%d seq_s=%.4f par_s=%.4f speedup=%.2f match=%d\n", what, n,
                threads, s, p, s / p, ok);
    failures += !ok;
}
} // namespace

int main(int argc, char **argv)
{
    long n = argc == 3 ? std::atol(argv[1]) : 0;
    std::vector<int> threads;
    for (char *s = argc == 3 ? argv[2] : nullptr; s && *s && threads.size() < 16; s += *s == ',')
        threads.push_back(std::max(1L, std::strtol(s, &s, 10)));
    if (n < 2 || threads.empty()) {
        std::fprintf(stderr, "usage: %s N T1,T2,...\n", argv[0]);
        return 2;
    }
    std::vector<std::uint32_t> keys(n), a(n), b(n);
    std::uint64_t x = 88172645463325252ull;
    for (auto &k : keys) {
        x ^= x << 13, x ^= x >> 7, x ^= x << 17;
        k = std::uint32_t(x >> 32);
    }
    std::vector<double> v(n), y(n), z(n);
    for (long i = 0; i < n; ++i)
        v[i] = keys[i] * 0x1p-32;
    auto reset_a = [&] { a = keys; };
    auto reset_b = [&] { b = keys; };
    auto none = [] {};
    auto twist = [](std::uint32_t &k) { k = k * 2654435761u + 1; };
    auto affine = [](double d) { return d * 3.0 + 0.5; };
    std::uint64_t isum_s = 0, isum_p = 0;
    double dsum_s = 0, dsum_p = 0;

    double sort_s = best(reset_a, [&] { std::sort(std::execution::seq, a.begin(), a.end()); });
    std::vector<std::uint32_t> sorted(a);
    double each_s = best(reset_a, [&] { std::for_each(std::execution::seq, a.begin(), a.end(), twist); });
    std::vector<std::uint32_t> twisted(a);
    double tran_s = best(none, [&] { std::transform(std::execution::seq, v.begin(), v.end(), y.begin(), affine); });
    double ired_s = best(none, [&] { isum_s = std::reduce(std::execution::seq, keys.begin(), keys.end(), std::uint64_t(0)); });
    double dred_s = best(none, [&] { dsum_s = std::reduce(std::execution::seq, v.begin(), v.end(), 0.0); });

    for (int t : threads) {
        omp_set_num_threads(t);
        double p = best(reset_b, [&] { std::sort(std::execution::par, b.begin(), b.end()); });
        PLANTED(std::swap(b[0], b[n - 1]));
        report("sort", n, t, sort_s, p, b == sorted);
        p = best(reset_b, [&] { std::for_each(std::execution::par, b.begin(), b.end(), twist); });
        PLANTED(b[n / 2] ^= 1);
        report("for_each", n, t, each_s, p, b == twisted);
        p = best(none, [&] { std::transform(std::execution::par, v.begin(), v.end(), z.begin(), affine); });
        PLANTED(z[n / 2] += 1);
        report("transform", n, t, tran_s, p, z == y);
        p = best(none, [&] { isum_p = std::reduce(std::execution::par, keys.begin(), keys.end(), std::uint64_t(0)); });
        PLANTED(isum_p += 1);
        report("reduce_u64", n, t, ired_s, p, isum_p == isum_s);
        p = best(none, [&] { dsum_p = std::reduce(std::execution::par, v.begin(), v.end(), 0.0); });
        PLANTED(dsum_p *= 1.01);
        report("reduce_f64", n, t, dred_s, p, std::fabs(dsum_p - dsum_s) <= n * 0x1p-52 * dsum_s);
    }
    std::puts(failures ? "S15-84 FAIL" : "S15-84 PASS");
    return failures != 0;
}
