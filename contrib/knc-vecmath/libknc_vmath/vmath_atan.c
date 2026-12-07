/* libknc_vmath: atanf and atan2f on 16 lanes and atan2 on 8: the copied pointer-form cores (the compensated revision, atan_e_v2.c) and their by-value entry points (ADR-0011, ADR-0014 point 3). The copy has no 8-lane atan: atan on 8 doubles (S15-122) is atan2 (x, 1), whose division by 1 is exact. */
#include "knc_vmath.h"
#define phi_host_atanf_e16 __knc_vmath_core_atanf_16
#define phi_host_atan2f_e16 __knc_vmath_core_atan2f_16
#define phi_host_atan2_e8 __knc_vmath_core_atan2_8
#include "../native/translation/math_algorithms/atan_e/atan_e_v2.c"
#include "vmath_entry.h"
KNC_VMATH_ENTRIES1(atanf, 16, __knc_vmath_v16sf, uint32_t)
KNC_VMATH_ENTRIES2(atan2f, 16, __knc_vmath_v16sf, uint32_t)
KNC_VMATH_ENTRIES2(atan2, 8, __knc_vmath_v8df, uint64_t)
static int __knc_vmath_core_atan_8(const uint64_t in[8], unsigned active, const uint64_t merge[8], uint64_t out[8])
{
  static const uint64_t one[8] = { 0x3ff0000000000000ULL, 0x3ff0000000000000ULL, 0x3ff0000000000000ULL,
    0x3ff0000000000000ULL, 0x3ff0000000000000ULL, 0x3ff0000000000000ULL, 0x3ff0000000000000ULL,
    0x3ff0000000000000ULL };
  return __knc_vmath_core_atan2_8(in, one, active, merge, out);
}
KNC_VMATH_ENTRIES1(atan, 8, __knc_vmath_v8df, uint64_t)
