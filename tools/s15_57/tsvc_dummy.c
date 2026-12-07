/* S15-57: replaces TSVC-2's dummy.c in the build copy only. Like upstream it is a separate translation unit
   that makes every loop's results look used; it also keeps the last scalar each loop passes (for reductions
   such as s311 that is the computed result, which upstream's checksum never reads), printed in hex. */
#include "common.h"

volatile real_t s15_dummy_s;

int dummy(real_t a[LEN_1D], real_t b[LEN_1D], real_t c[LEN_1D], real_t d[LEN_1D], real_t e[LEN_1D],
          real_t aa[LEN_2D][LEN_2D], real_t bb[LEN_2D][LEN_2D], real_t cc[LEN_2D][LEN_2D], real_t s)
{
  (void)a; (void)b; (void)c; (void)d; (void)e; (void)aa; (void)bb; (void)cc;
  s15_dummy_s = s;
  return 0;
}
