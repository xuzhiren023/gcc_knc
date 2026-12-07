/* The end of a matrix tile depends on the remaining columns.  */
void
clipped (float *dst, const float *src, float scale, long first, long columns)
{
  long last = first + 89;
  if (columns - 1 < last)
    last = columns - 1;
  for (long i = first; i <= last; ++i)
    dst[i] += scale * src[i];
}

/* Above the floor: this tile must still get a worker.  */
void
clipped_big (float *dst, const float *src, float scale, long first, long columns)
{
  long last = first + 65535;
  if (columns - 1 < last)
    last = columns - 1;
  for (long i = first; i <= last; ++i)
    dst[i] += scale * src[i];
}

/* Two loops over n that carry a dependence: autopar must leave them alone.  */
void
dependent (float *a, float *b, long n)
{
  for (long i = 1; i < n; ++i)
    a[i] = a[i - 1] * 0.5f + b[i];
  for (long i = 1; i < n; ++i)
    b[i] = b[i - 1] * 0.25f + a[i];
}
