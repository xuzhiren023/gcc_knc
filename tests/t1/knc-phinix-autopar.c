/* S16-238: PHINIX's adaptive default and explicit worker overrides.  */
#ifdef SERIAL_ONLY
unsigned
serial_loop (unsigned seed, unsigned n)
{
  for (unsigned i = 0; i < n; ++i)
    seed = seed * seed + i;
  return seed;
}
#else
void
parallel_loop (unsigned *out, unsigned n, unsigned seed)
{
  for (unsigned i = 0; i < n; ++i)
    out[i] = seed ^ (3u * i);
}
#endif
