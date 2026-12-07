// S15-85 card probe: why does one par call cost ms? Per call, in microseconds, for p = 16, 60, 240:
// region = empty "omp parallel num_threads(p)"; foreach = par for_each over 65536 elements with
// omp_set_num_threads(p) (same size as the previous call); alt = the same for_each but each timed call
// follows a region of the other size (240, or 16 when p is 240). Best of 3 batches of 100 calls.
// The environment (OMP_PROC_BIND, OMP_PLACES, GOMP_SPINCOUNT) comes from run.sh; it is echoed first.
#include <algorithm>
#include <chrono>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <execution>
#include <vector>
#include <omp.h>

namespace {
template <class F, class Pre>
double us(F f, Pre pre)
{
    const int reps = 100;
    double best = 1e30;
    for (int b = 0; b < 3; ++b) {
        double t = 0;
        for (int r = 0; r < reps; ++r) {
            pre();
            auto s = std::chrono::steady_clock::now();
            f();
            t += std::chrono::duration<double>(std::chrono::steady_clock::now() - s).count();
        }
        best = std::min(best, t / reps * 1e6);
    }
    return best;
}
void region(int p)
{
#pragma omp parallel num_threads(p)
    {
        asm volatile("" ::: "memory");
    }
}
const char *env(const char *n) { const char *v = std::getenv(n); return v ? v : "unset"; }
} // namespace

int main()
{
    std::printf("S15-85 env bind=%s places=%s spin=%s\n", env("OMP_PROC_BIND"), env("OMP_PLACES"),
                env("GOMP_SPINCOUNT"));
    std::vector<std::uint32_t> v(65536, 1);
    auto inc = [](std::uint32_t &x) { x += 1; };
    auto nop = [] {};
    for (int p : {16, 60, 240}) {
        double r = us([&] { region(p); }, nop);
        omp_set_num_threads(p);
        double f = us([&] { std::for_each(std::execution::par, v.begin(), v.end(), inc); }, nop);
        int other = p == 240 ? 16 : 240;
        double a = us([&] { std::for_each(std::execution::par, v.begin(), v.end(), inc); },
                      [&] { region(other); });
        std::printf("S15-85 p=%d region_us=%.1f foreach_us=%.1f alt_after_%d_us=%.1f\n", p, r, f, other, a);
    }
    std::puts("S15-85 PROBE DONE");
    return 0;
}
