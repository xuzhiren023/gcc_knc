/* S15-71 card probe: the two dispatch-head forms of the same reduced interpreter loop (dispatch.c).
   run_k is GCC-KNC's -O2 output; run_g is the same assembly with only the head rewritten to GCC 5.1.1's
   form (stage.py). One process, one thread; the two forms alternate, REPS times each, per program.
   Output: S71P prog=<p> form=<k|g> rep=<i> dispatches=<n> tpd=<TSC ticks per dispatch>. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "dispatch.h"

struct VM vm;
static unsigned char code[256];
static long slots[4] = {1, 2, 3, 4};

static unsigned long long rdtsc(void)
{
  unsigned lo, hi;
  __asm__ volatile("rdtsc" : "=a"(lo), "=d"(hi));
  return ((unsigned long long)hi << 32) | lo;
}

/* Body ops repeated `reps` times, then op 9 (count down, jump back to 0). Returns dispatches per pass. */
static long build(const unsigned char *body, int len, int reps)
{
  int n = 0;
  for (int r = 0; r < reps; r++)
    for (int i = 0; i < len; i++)
      code[n++] = body[i];
  code[n] = 9;
  code[n + 1] = (unsigned char)(n + 1);
  long d = 0;
  for (int i = 0; i < n; i += (code[i] == 0 ? 2 : 1))
    d++;
  return d + 1;
}

static double once(long (*fn)(void), long iters, long per)
{
  vm.count = 1;
  vm.frames[0].ip = code;
  vm.frames[0].slots = slots;
  vm.top = vm.stack;
  vm.n = iters;
  unsigned long long t0 = rdtsc();
  fn();
  unsigned long long t1 = rdtsc();
  return (double)(t1 - t0) / ((double)iters * per);
}

int main(int argc, char **argv)
{
  long iters = argc > 1 ? atol(argv[1]) : 1000000;
  int reps = argc > 2 ? atoi(argv[2]) : 7;
  /* eq: clox equality-like mix (push, push, equal, pop); pp: push/pop only; cp: constant (operand byte)/pop. */
  static const unsigned char eq[] = {1, 2, 5, 4};
  static const unsigned char pp[] = {1, 4};
  static const unsigned char cp[] = {0, 1, 4};
  struct { const char *name; const unsigned char *b; int len, r; } progs[] = {
    {"eq", eq, 4, 19}, {"pp", pp, 2, 38}, {"cp", cp, 3, 38}};
  for (unsigned p = 0; p < sizeof progs / sizeof progs[0]; p++) {
    long per = build(progs[p].b, progs[p].len, progs[p].r);
    once(run_k, iters / 10, per);
    once(run_g, iters / 10, per);
    for (int r = 0; r < reps; r++)
      for (int k = 0; k < 2; k++) {
        int g = (r & 1) ? !k : k;
        double t = once(g ? run_g : run_k, iters, per);
        printf("S71P prog=%s form=%s rep=%d dispatches=%ld tpd=%.3f\n", progs[p].name, g ? "g" : "k", r,
               iters * per, t);
      }
  }
  return 0;
}
