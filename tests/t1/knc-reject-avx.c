/* The x64 build-line cases apply their target options to this loop.  */
void probe (float *restrict a, const float *restrict b)
{
  for (int i = 0; i < 256; ++i)
    a[i] += b[i];
}
