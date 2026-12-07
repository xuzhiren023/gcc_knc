#include <stdint.h>

enum access { READ, WRITE, COPY, TRIAD, RMW, STRIDE, RANDOM, CLUSTER, DOUBLE_GATHER,
              SCATTER, HIST, STENCIL3, STENCIL5, COLUMN };
typedef uint32_t word;
typedef struct {
  word *x, *b, *y;
  int *idx;
  int n, shard, arg; /* Logical iterations per job and per worker. */
} data;
typedef word compiled_fn(enum access, data);
extern compiled_fn reference, plain, fast, indexed, fastindexed, auto60, auto120, auto240;
typedef void body(const word *, const word *, word *, const int *, long, word *);
struct recipe { enum access op; int arg; const char *name; int parent; body *run; };
#define WIDTH 64
#define VALUE 0x471abcdeu
