// -*- C++ -*-
// GCC-KNC (S15-84): an OpenMP backend for libstdc++'s PSTL (std::execution::par on libgomp threads under
// -fopenmp), our own code against parallel_backend_serial.h's interface; tools/knc_pstl.py installs it.
// A call splits its range into at most omp_get_max_threads() pieces of >= __grain elements in one parallel
// region and combines partial results in piece order; nested or small calls take the serial backend. Sorts sort the
// pieces, then merge pairs of runs split by co-ranking over all threads; partial_sort stays serial.
#ifndef _PSTL_PARALLEL_BACKEND_OMP_H
#define _PSTL_PARALLEL_BACKEND_OMP_H

#ifndef _OPENMP
#    error "the OpenMP parallel backend needs -fopenmp"
#endif

#include <omp.h>
#include <algorithm>
#include <cstddef>
#include <iterator>
#include <memory>
#include <utility>
#include <vector>
#include <pstl/parallel_backend_serial.h>

namespace __pstl
{
namespace __omp_backend
{
using __serial_backend::__buffer;
using __serial_backend::__cancel_execution;
typedef __pstl::__internal::__openmp_backend_tag __omp_tag;
typedef __pstl::__internal::__serial_backend_tag __serial_tag;

// One partial result per piece (a struct, so that bool does not become a packed vector<bool>).
template <typename _Tp>
struct __slot { _Tp __v; };

// Elements per piece for for/reduce/scan (S15-85): one more thread costs ~1.3 us to fork/join on the card
// (S15-85 probe, default env) and a trivial element ~0.5 ns, so a piece must hold thousands to pay off.
const long __grain = 4096;

// Pieces for __n elements of at least __grain each; below 2, run serially.
template <typename _Size>
long __pieces(_Size __n, long __grain = __omp_backend::__grain)
{
    if (omp_in_parallel() || __n < _Size(2))
        return 1;
    long __p = omp_get_max_threads(), __m = static_cast<long>(__n) / __grain;
    return __p < __m ? __p : __m;
}

// Start of piece __k of __p over __n elements from __first.
template <typename _Index, typename _Size>
_Index __at(_Index __first, _Size __n, long __k, long __p)
{
    return __first + static_cast<_Size>(static_cast<long long>(__n) * __k / __p);
}

template <class _ExecutionPolicy, class _Index, class _Fp>
void __parallel_for(__omp_tag, _ExecutionPolicy&& __exec, _Index __first, _Index __last, _Fp __f)
{
    const auto __n = __last - __first;
    const long __p = __omp_backend::__pieces(__n);
    if (__p < 2)
        return __serial_backend::__parallel_for(__serial_tag{}, __exec, __first, __last, __f);
#pragma omp parallel for schedule(static) num_threads(__p)
    for (long __k = 0; __k < __p; ++__k)
        __f(__omp_backend::__at(__first, __n, __k, __p), __omp_backend::__at(__first, __n, __k + 1, __p));
}

template <class _ExecutionPolicy, class _Value, class _Index, typename _RealBody, typename _Reduction>
_Value __parallel_reduce(__omp_tag, _ExecutionPolicy&& __exec, _Index __first, _Index __last,
                         const _Value& __identity, const _RealBody& __real_body, const _Reduction& __reduction)
{
    const auto __n = __last - __first;
    const long __p = __omp_backend::__pieces(__n);
    if (__p < 2)
        return __serial_backend::__parallel_reduce(__serial_tag{}, __exec, __first, __last, __identity, __real_body,
                                                   __reduction);
    std::vector<__slot<_Value>> __part(__p, __slot<_Value>{__identity});
#pragma omp parallel for schedule(static) num_threads(__p)
    for (long __k = 0; __k < __p; ++__k)
        __part[__k].__v = __real_body(__omp_backend::__at(__first, __n, __k, __p),
                                      __omp_backend::__at(__first, __n, __k + 1, __p), __identity);
    _Value __sum = __part[0].__v;
    for (long __k = 1; __k < __p; ++__k)
        __sum = __reduction(__sum, __part[__k].__v);
    return __sum;
}

template <class _ExecutionPolicy, class _Index, class _Up, class _Tp, class _Cp, class _Rp>
_Tp __parallel_transform_reduce(__omp_tag, _ExecutionPolicy&&, _Index __first, _Index __last, _Up __u, _Tp __init,
                                _Cp __combine, _Rp __brick_reduce)
{
    const auto __n = __last - __first;
    const long __p = __omp_backend::__pieces(__n);
    if (__p < 2)
        return __brick_reduce(__first, __last, __init);
    std::vector<__slot<_Tp>> __part(__p, __slot<_Tp>{__init});
#pragma omp parallel for schedule(static) num_threads(__p)
    for (long __k = 0; __k < __p; ++__k) {
        _Index __i = __omp_backend::__at(__first, __n, __k, __p);
        __part[__k].__v = __brick_reduce(__i + 1, __omp_backend::__at(__first, __n, __k + 1, __p), _Tp(_Up(__u)(__i)));
    }
    for (long __k = 0; __k < __p; ++__k)
        __init = __combine(__init, __part[__k].__v);
    return __init;
}

// __reduce(start, length) and __scan(start, length, prefix) over [0, __n).
template <class _ExecutionPolicy, typename _Index, typename _Tp, typename _Rp, typename _Cp, typename _Sp, typename _Ap>
void __parallel_strict_scan(__omp_tag, _ExecutionPolicy&& __exec, _Index __n, _Tp __initial, _Rp __reduce,
                            _Cp __combine, _Sp __scan, _Ap __apex)
{
    const long __p = __omp_backend::__pieces(__n);
    if (__p < 2)
        return __serial_backend::__parallel_strict_scan(__serial_tag{}, __exec, __n, __initial, __reduce, __combine,
                                                        __scan, __apex);
    std::vector<__slot<_Tp>> __sum(__p + 1, __slot<_Tp>{__initial});
#pragma omp parallel for schedule(static) num_threads(__p)
    for (long __k = 0; __k < __p; ++__k) {
        _Index __i = __omp_backend::__at(_Index(0), __n, __k, __p);
        __sum[__k + 1].__v = __reduce(__i, __omp_backend::__at(_Index(0), __n, __k + 1, __p) - __i);
    }
    for (long __k = 0; __k < __p; ++__k)
        __sum[__k + 1].__v = __combine(__sum[__k].__v, __sum[__k + 1].__v);
    __apex(__sum[__p].__v);
#pragma omp parallel for schedule(static) num_threads(__p)
    for (long __k = 0; __k < __p; ++__k) {
        _Index __i = __omp_backend::__at(_Index(0), __n, __k, __p);
        __scan(__i, __omp_backend::__at(_Index(0), __n, __k + 1, __p) - __i, __sum[__k].__v);
    }
}

template <class _ExecutionPolicy, class _Index, class _Up, class _Tp, class _Cp, class _Rp, class _Sp>
_Tp __parallel_transform_scan(__omp_tag, _ExecutionPolicy&&, _Index __n, _Up __u, _Tp __init, _Cp __combine,
                              _Rp __brick_reduce, _Sp __scan)
{
    const long __p = __omp_backend::__pieces(__n);
    if (__p < 2)
        return __scan(_Index(0), __n, __init);
    std::vector<__slot<_Tp>> __sum(__p + 1, __slot<_Tp>{__init});
#pragma omp parallel for schedule(static) num_threads(__p)
    for (long __k = 0; __k < __p; ++__k) {
        _Index __i = __omp_backend::__at(_Index(0), __n, __k, __p);
        __sum[__k + 1].__v =
            __brick_reduce(__i + 1, __omp_backend::__at(_Index(0), __n, __k + 1, __p), _Tp(_Up(__u)(__i)));
    }
    for (long __k = 0; __k < __p; ++__k)
        __sum[__k + 1].__v = __combine(__sum[__k].__v, __sum[__k + 1].__v);
#pragma omp parallel for schedule(static) num_threads(__p)
    for (long __k = 0; __k < __p; ++__k)
        __scan(__omp_backend::__at(_Index(0), __n, __k, __p), __omp_backend::__at(_Index(0), __n, __k + 1, __p),
               __sum[__k].__v);
    return __sum[__p].__v;
}

// Elements of __a taken among the first __d outputs of a stable merge of __a and __b.
template <typename _It1, typename _It2, typename _Size, typename _Compare>
_Size __corank(_It1 __a, _Size __na, _It2 __b, _Size __nb, _Size __d, _Compare __comp)
{
    _Size __lo = __d > __nb ? __d - __nb : 0, __hi = __d < __na ? __d : __na;
    while (__lo < __hi) {
        _Size __i = __lo + (__hi - __lo) / 2;
        if (!__comp(__b[__d - __i - 1], __a[__i]))
            __lo = __i + 1;
        else
            __hi = __i;
    }
    return __lo;
}

const long __merge_grain = 512;

// One merge round of a sort: pairs of adjacent runs of __src (bounds __b) merged into __dst. Every job's split
// points are found before any job moves out of the runs it shares with others (S15-89: a move may change the source).
template <typename _Src, typename _Dst, typename _Size, typename _Compare>
void __merge_round(_Src __src, _Dst __dst, const std::vector<_Size>& __b, long __p, _Compare __comp)
{
    struct __job { _Size __off, __na, __nb, __d0, __d1, __i0, __i1; };
    std::vector<__job> __jobs;
    for (std::size_t __r = 0; __r + 1 < __b.size(); __r += 2) {
        const _Size __na = __b[__r + 1] - __b[__r], __nb = __r + 2 < __b.size() ? __b[__r + 2] - __b[__r + 1] : 0;
        const long __q = std::max(1L, static_cast<long>(static_cast<long long>(__p) * (__na + __nb) / __b.back()));
        for (long __k = 0; __k < __q; ++__k)
            __jobs.push_back({__b[__r], __na, __nb, _Size(static_cast<long long>(__na + __nb) * __k / __q),
                              _Size(static_cast<long long>(__na + __nb) * (__k + 1) / __q), 0, 0});
    }
#pragma omp parallel num_threads(__p)
    {
#pragma omp for schedule(dynamic, 1)
        for (std::size_t __j = 0; __j < __jobs.size(); ++__j) {
            __job& __o = __jobs[__j];
            const _Src __a = __src + __o.__off;
            __o.__i0 = __omp_backend::__corank(__a, __o.__na, __a + __o.__na, __o.__nb, __o.__d0, __comp);
            __o.__i1 = __omp_backend::__corank(__a, __o.__na, __a + __o.__na, __o.__nb, __o.__d1, __comp);
        }
#pragma omp for schedule(dynamic, 1)
        for (std::size_t __j = 0; __j < __jobs.size(); ++__j) {
            const __job& __o = __jobs[__j];
            const _Src __a = __src + __o.__off, __bb = __a + __o.__na;
            std::merge(std::make_move_iterator(__a + __o.__i0), std::make_move_iterator(__a + __o.__i1),
                       std::make_move_iterator(__bb + (__o.__d0 - __o.__i0)),
                       std::make_move_iterator(__bb + (__o.__d1 - __o.__i1)), __dst + __o.__off + __o.__d0, __comp);
        }
    }
}

template <class _ExecutionPolicy, typename _RandomAccessIterator, typename _Compare, typename _LeafSort>
void __parallel_stable_sort(__omp_tag, _ExecutionPolicy&&, _RandomAccessIterator __xs, _RandomAccessIterator __xe,
                            _Compare __comp, _LeafSort __leaf_sort, std::size_t __nsort = 0)
{
    typedef typename std::iterator_traits<_RandomAccessIterator>::value_type _Tp;
    typedef typename std::iterator_traits<_RandomAccessIterator>::difference_type _Size;
    const _Size __n = __xe - __xs;
    const long __p = __omp_backend::__pieces(__n, __merge_grain);
    if (__p < 2 || (__nsort != 0 && _Size(__nsort) != __n))
        return (void)__leaf_sort(__xs, __xe, __comp);
    std::vector<_Size> __b(__p + 1);
    for (long __k = 0; __k <= __p; ++__k)
        __b[__k] = _Size(static_cast<long long>(__n) * __k / __p);
    __buffer<_Tp> __buf(__n);
    _Tp* __z = __buf.get();
    // The sorted pieces move into (and construct) the buffer; rounds then alternate direction.
#pragma omp parallel for schedule(static) num_threads(__p)
    for (long __k = 0; __k < __p; ++__k) {
        __leaf_sort(__xs + __b[__k], __xs + __b[__k + 1], __comp);
        std::uninitialized_move(__xs + __b[__k], __xs + __b[__k + 1], __z + __b[__k]);
    }
    bool __in_buffer = true;
    for (std::vector<_Size> __next; __b.size() > 2; __b.swap(__next), __in_buffer = !__in_buffer) {
        if (__in_buffer)
            __omp_backend::__merge_round(__z, __xs, __b, __p, __comp);
        else
            __omp_backend::__merge_round(__xs, __z, __b, __p, __comp);
        __next.clear();
        for (std::size_t __r = 0; __r < __b.size(); __r += 2)
            __next.push_back(__b[__r]);
        if (__next.back() != __n)
            __next.push_back(__n);
    }
#pragma omp parallel for schedule(static) num_threads(__p)
    for (long __k = 0; __k < __p; ++__k) {
        _Tp *__i = __omp_backend::__at(__z, __n, __k, __p), *__j = __omp_backend::__at(__z, __n, __k + 1, __p);
        if (__in_buffer)
            std::move(__i, __j, __xs + (__i - __z));
        std::destroy(__i, __j);
    }
}

template <class _ExecutionPolicy, typename _RandomAccessIterator1, typename _RandomAccessIterator2,
          typename _RandomAccessIterator3, typename _Compare, typename _LeafMerge>
void __parallel_merge(__omp_tag, _ExecutionPolicy&&, _RandomAccessIterator1 __xs, _RandomAccessIterator1 __xe,
                      _RandomAccessIterator2 __ys, _RandomAccessIterator2 __ye, _RandomAccessIterator3 __zs,
                      _Compare __comp, _LeafMerge __leaf_merge)
{
    const long long __na = __xe - __xs, __nb = __ye - __ys, __n = __na + __nb;
    const long __p = __omp_backend::__pieces(__n, __merge_grain);
    if (__p < 2)
        return (void)__leaf_merge(__xs, __xe, __ys, __ye, __zs, __comp);
    // Split points first: the leaf of inplace_merge(par) moves out of the inputs (S15-89).
    std::vector<long long> __i(__p + 1);
#pragma omp parallel num_threads(__p)
    {
#pragma omp for schedule(static)
        for (long __k = 0; __k <= __p; ++__k)
            __i[__k] = __omp_backend::__corank(__xs, __na, __ys, __nb, __n * __k / __p, __comp);
#pragma omp for schedule(static)
        for (long __k = 0; __k < __p; ++__k) {
            const long long __d0 = __n * __k / __p, __d1 = __n * (__k + 1) / __p;
            __leaf_merge(__xs + __i[__k], __xs + __i[__k + 1], __ys + (__d0 - __i[__k]), __ys + (__d1 - __i[__k + 1]),
                         __zs + __d0, __comp);
        }
    }
}

// Both run one after the other, each with the whole team for its own parallel calls.
template <class _ExecutionPolicy, typename _F1, typename _F2>
void __parallel_invoke(__omp_tag, _ExecutionPolicy&& __exec, _F1&& __f1, _F2&& __f2)
{
    __serial_backend::__parallel_invoke(__serial_tag{}, __exec, std::forward<_F1>(__f1), std::forward<_F2>(__f2));
}

} // namespace __omp_backend
} // namespace __pstl

#endif /* _PSTL_PARALLEL_BACKEND_OMP_H */
