// S16-43: the long shift/add chain for this unsigned factor is slower
// than IMUL on the project card at one worker per core.
// options: -O3 -march=knc -mknc-per-thread-integer-costs
// scan-asm-func multiply_awkward: ^[ \t]+imull[ \t]+\$613566757,

unsigned int
multiply_awkward (unsigned int x)
{
  return x * 613566757U;
}
