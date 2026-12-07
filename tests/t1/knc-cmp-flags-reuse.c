// S14-17: "if (x != y) return x > y;" must reuse the flags of the not-equal
// compare.  Expansion swaps the operands of an unsigned greater-than compare
// (to reach the carry flag), so the second compare reads the registers in the
// other order, CSE cannot match it with the first, and both loaded values
// stay live in registers: two extra instructions per step (a load that
// cannot fold into its compare, and a recomputed compare).  Synthetic
// byte-compare loop written for this test; model and numbers in
// docs/research/s14-17-cmp-flags.md (knc-twin: 32.0 -> 24.0 cycles per
// four-byte iteration, one context, unvalidated estimate).
// The carry-flag form of "x + (a > b)" must stay, and a compare of other
// operands than the not-equal test keeps the swap (setb).
// options: -O2 -march=knc
// scan-asm-func cmp_bytes: \bcmpb\s+%[a-z0-9]+,\s*-?\d*\(%r[a-z0-9]+,%r[a-z0-9]+\)\s*\n\s*jne
// scan-asm-func cmp_bytes: \bseta\b
// scan-asm-func first_diff: \bseta\b
// scan-asm-func bump: \badc[a-z]?\b
// scan-asm-func other_operands: \bsetb\b
// scan-asm-func sbb_form: \bsbb[a-z]?\b

typedef unsigned char u8;

int
cmp_bytes (const u8 *a, const u8 *b, int n, int *budget)
{
  int i = 0;
  do
    {
      u8 c1 = a[i], c2 = b[i];
      if (c1 != c2)
        return c1 > c2;
      u8 d1 = a[i + 1], d2 = b[i + 1];
      if (d1 != d2)
        return d1 > d2;
      u8 e1 = a[i + 2], e2 = b[i + 2];
      if (e1 != e2)
        return e1 > e2;
      u8 f1 = a[i + 3], f2 = b[i + 3];
      if (f1 != f2)
        return f1 > f2;
      i += 4;
      (*budget)--;
    }
  while (i < n);
  return 0;
}

int
first_diff (const unsigned short *a, const unsigned short *b)
{
  if (*a != *b)
    return *a > *b;
  return 2;
}

unsigned
bump (unsigned a, unsigned b, unsigned x)
{
  return x + (a > b);
}

int
other_operands (const unsigned short *a, const unsigned short *b,
                const unsigned short *c)
{
  if (*a != *b)
    return *a > *c;
  return 2;
}

unsigned
sbb_form (unsigned a, unsigned b, unsigned x)
{
  return x - (a > b);
}
