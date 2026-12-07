// S16-43: a reciprocal multiply shortens the dependent chains for these
// unsigned 32-bit quotients and remainders on the project card.
// options: -O3 -march=knc -mknc-per-thread-integer-costs
// scan-asm-not: ^[ \t]+(?:i?div)[bwlq]?[ \t]
// scan-asm-func quot3: ^[ \t]+imulq[ \t]
// scan-asm-func quot7: ^[ \t]+imulq[ \t]
// scan-asm-func quot10: ^[ \t]+imulq[ \t]
// scan-asm-func rem3: ^[ \t]+imulq[ \t]
// scan-asm-func rem7: ^[ \t]+imulq[ \t]
// scan-asm-func rem10: ^[ \t]+imulq[ \t]

#define CASE(D)                            \
  unsigned int                             \
  quot##D (unsigned int x) { return x / D; } \
                                          \
  unsigned int                             \
  rem##D (unsigned int x) { return x % D; }

CASE (3)
CASE (7)
CASE (10)
