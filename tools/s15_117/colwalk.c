/* A column walk with roundoff-sensitive inputs and an exact aliasing case. */
#include "s92_main.h"
#include <string.h>

#define ROWS 19
typedef double row[N];
static row u[ROWS], v[N], c[ROWS];

/* C -= U V^T with the step loop outside: the s loop walks column t of v. */
__attribute__ ((noipa)) void
schur (row *c, const row *u, const row *v, int m)
{
  for (int t = 0; t < N; t++)
    for (int r = 0; r < m; r++)
      for (int s = 0; s < N; s++)
        c[r][s] -= u[r][t] * v[s][t];
}

static double
random_sample (void)
{
  static unsigned long long z = 88172645463325252ULL;
  z ^= z << 13;
  z ^= z >> 7;
  z ^= z << 17;
  return (double) (z >> 11) / 4503599627370496.0 - 1.0;
}

int
main (void)
{
  s92_mark (0);
  for (int r = 0; r < N; r++)
    for (int s = 0; s < N; s++)
      v[r][s] = random_sample ();
  for (int r = 0; r < ROWS; r++)
    for (int s = 0; s < N; s++)
      {
        u[r][s] = random_sample ();
        c[r][s] = random_sample ();
      }
  s92_mark (1);
  s92_mark (2);
  schur (c, u, v, ROWS);
  s92_mark (3);
  s92_dump (c, sizeof c);

  /* Step 0 lowers v[0][32] to 1. Step 32 reads it when updating v[0][0].
     A 256-byte tile would compute v[0][0] before the lowering and get -2. */
  memset (v, 0, sizeof v);
  memset (u, 0, sizeof u);
  u[0][0] = u[0][32] = v[32][0] = 1;
  v[0][32] = 2;
  schur (v, u, v, 1);
  if (v[0][0] != -1.0)
    {
      fprintf (stderr, "overlap produced %a, expected -1\n", v[0][0]);
      return 1;
    }
  s92_fallback = 1;
  s92_dump (v, sizeof v[0]);
  s92_report ("colwalk");
  return 0;
}
