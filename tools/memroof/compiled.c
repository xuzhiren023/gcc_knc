#include "roof.h"

/* Compile this translation unit separately for scalar truth, explicit teams
   and GCC's fixed-team autopar. Index values are signed element offsets. */
#ifdef EXPLICIT
#define FOR _Pragma("omp parallel for schedule(static)")
#define REDUCE _Pragma("omp parallel for schedule(static) reduction(+:sum)")
#else
#define FOR
#define REDUCE
#endif

word ENTRY(enum access op, data d)
{
  word *restrict y = d.y;
  const word *restrict x = d.x, *restrict b = d.b;
  const int *restrict idx = d.idx;
  const int n = d.n, shard = d.shard, arg = d.arg;
  word sum = 0;
  switch (op) {
  case READ: REDUCE for (int i = 0; i < n; i++) sum += x[i]; break;
  case WRITE: FOR for (int i = 0; i < n; i++) y[i] = VALUE; break;
  case COPY: FOR for (int i = 0; i < n; i++) y[i] = x[i]; break;
  case TRIAD: FOR for (int i = 0; i < n; i++)
    ((float *)y)[i] = ((const float *)x)[i] + 2.0f * ((const float *)b)[i]; break;
  case RMW: FOR for (int i = 0; i < n; i++) y[i] += x[i]; break;
  case STRIDE: REDUCE for (int i = 0; i < n; i++) sum += x[i*arg]; break;
  case RANDOM: case CLUSTER:
    REDUCE for (int i = 0; i < n; i++) sum += x[idx[i]];
    break;
  case DOUBLE_GATHER:
    REDUCE for (int i = 0; i < n; i++) {
      int j = 2*idx[i];
      sum += x[j] + x[j+1];
    }
    break;
  case SCATTER: case HIST:
    /* Keys from different shards have disjoint destination ranges. Keys
       within a shard can repeat, including within a single vector. */
    FOR for (int base = 0; base < n; base += shard) {
      if (op == HIST)
        for (int i = base; i < base+shard; i++) y[idx[i]]++;
      else
        for (int i = base; i < base+shard; i++) y[idx[i]] = VALUE;
    }
    break;
  case STENCIL3: FOR for (int i = 0; i < n; i++) y[i] = x[i-1]+x[i]+x[i+1]; break;
  case STENCIL5: FOR for (int i = 0; i < n; i++)
    y[i] = x[i-2]+x[i-1]+x[i]+x[i+1]+x[i+2]; break;
  case COLUMN:
    FOR for (int base = 0; base < n; base += shard)
      for (int col = 0; col < WIDTH; col++)
        for (int row = 0; row < shard/WIDTH; row++)
          y[base+col*(shard/WIDTH)+row] = x[base+row*WIDTH+col];
    break;
  }
  return sum;
}
