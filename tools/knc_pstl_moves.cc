// S15-89 check: the OpenMP PSTL backend sorts and merges records whose move resets the source (a move-only
// record, a std::string key). usage: pstl_moves N REPS T1,T2,... Prints one "bad=<runs>" line per case, then
// "S15-89 PASS" (exit 0) or "S15-89 FAIL" (exit 1). Calls the backend header directly (tag types declared here).
#include <algorithm>
#include <cstdio>
#include <cstdlib>
#include <iterator>
#include <string>
#include <vector>
namespace __pstl { namespace __internal { struct __openmp_backend_tag {}; struct __serial_backend_tag {}; } }
#include "parallel_backend_omp.h"
using namespace __pstl::__omp_backend;
struct Pol {};

// Move-only record; a move leaves key -1 behind.
struct Rec {
    long key = -1, ord = -1;
    Rec() = default;
    Rec(long k, long o) : key(k), ord(o) {}
    Rec(const Rec &) = delete;
    Rec &operator=(const Rec &) = delete;
    Rec(Rec &&r) noexcept : key(r.key), ord(r.ord) { r.key = -1; }
    Rec &operator=(Rec &&r) noexcept { key = r.key, ord = r.ord, r.key = -1; return *this; }
    bool has(long k) const { return key == k; }
};
// A heap-held string key (longer than the small-string buffer); a move leaves it empty.
std::string text(long k) { char s[40]; std::snprintf(s, sizeof s, "key-%030ld", k); return s; }
struct Str {
    std::string key;
    long ord = -1;
    Str() = default;
    Str(long k, long o) : key(text(k)), ord(o) {}
    bool has(long k) const { return key == text(k); }
};
struct Less { template <class T> bool operator()(const T &a, const T &b) const { return a.key < b.key; } };

// 0 = sort, 1 = stable_sort, 2 = inplace_merge (merge of two sorted halves, leaf moves like libstdc++'s).
template <class T> bool run(const std::vector<long> &keys, const std::vector<long> &order, int what)
{
    const long n = keys.size(), m = n / 2;
    std::vector<T> v, out(what == 2 ? n : 0);
    for (long i = 0; i < n; ++i)
        v.emplace_back(keys[i], i);
    Pol pol;
    if (what < 2) {
        __parallel_stable_sort(__omp_tag{}, pol, v.begin(), v.end(), Less{}, [what](auto f, auto l, Less c) {
            what ? std::stable_sort(f, l, c) : std::sort(f, l, c);
        });
    } else {
        std::stable_sort(v.begin(), v.begin() + m, Less{});
        std::stable_sort(v.begin() + m, v.end(), Less{});
        __parallel_merge(__omp_tag{}, pol, v.begin(), v.begin() + m, v.begin() + m, v.end(), out.begin(), Less{},
                         [](auto f1, auto l1, auto f2, auto l2, auto f3, Less c) {
                             return std::merge(std::make_move_iterator(f1), std::make_move_iterator(l1),
                                               std::make_move_iterator(f2), std::make_move_iterator(l2), f3, c);
                         });
        v.swap(out);
    }
    // Each original record exactly once with its own key, keys ascending; stable ones in serial stable order.
    std::vector<char> seen(n);
    for (long i = 0; i < n; ++i) {
        const long o = v[i].ord;
        if (o < 0 || o >= n || seen[o]++ || !v[i].has(keys[o]) || (i && keys[v[i - 1].ord] > keys[o]))
            return false;
        if (what && o != order[i])
            return false;
    }
    return true;
}

int main(int argc, char **argv)
{
    const long n = argc == 4 ? std::atol(argv[1]) : 0, reps = argc == 4 ? std::atol(argv[2]) : 0;
    std::vector<int> threads;
    for (char *s = argc == 4 ? argv[3] : nullptr; s && *s && threads.size() < 16; s += *s == ',')
        threads.push_back(std::max(1L, std::strtol(s, &s, 10)));
    if (n < 10 || reps < 1 || threads.empty()) {
        std::fprintf(stderr, "usage: %s N REPS T1,T2,...\n", argv[0]);
        return 2;
    }
    const char *algo[] = {"sort", "stable_sort", "inplace_merge"};
    long failures = 0;
    for (int pattern = 0; pattern < 2; ++pattern) {
        // random keys in [0, 64), or five ascending runs over the same 64 keys (interleaved when merged)
        std::vector<long> keys(n), order(n);
        unsigned long long x = 88172645463325252ull;
        for (long i = 0; i < n; ++i) {
            x ^= x << 13, x ^= x >> 7, x ^= x << 17;
            keys[i] = pattern ? (i % (n / 5)) * 64 / (n / 5) : long(x >> 58);
            order[i] = i;
        }
        std::stable_sort(order.begin(), order.end(), [&](long a, long b) { return keys[a] < keys[b]; });
        for (int what = 0; what < 3; ++what)
            for (int t : threads) {
                omp_set_num_threads(t);
                long bad_rec = 0, bad_str = 0;
                for (long r = 0; r < reps; ++r) {
                    bad_rec += !run<Rec>(keys, order, what);
                    bad_str += !run<Str>(keys, order, what);
                }
                std::printf("rec %s %s threads=%d bad=%ld\n", pattern ? "runs" : "random", algo[what], t, bad_rec);
                std::printf("str %s %s threads=%d bad=%ld\n", pattern ? "runs" : "random", algo[what], t, bad_str);
                std::fflush(stdout);
                failures += bad_rec + bad_str;
            }
    }
    std::puts(failures ? "S15-89 FAIL" : "S15-89 PASS");
    return failures != 0;
}
