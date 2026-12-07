/* S15-13 census fixture: three loops whose vectorizer verdicts the census must classify.
 *   rec7   four doubles of a 56-byte record (stride 7): rejected for its grouped access at -O2 -march=knc
 *   vec3   three doubles of a 24-byte record (stride 3): vectorized with permutes, so not a rejection
 *   flat   contiguous: no strided access at all */
#include <stddef.h>
typedef struct { double x[3], w, f[3]; } rec7_t;
typedef struct { double x, y, z; } vec3_t;

void rec7(double* restrict out, const rec7_t* restrict r, size_t n)
{
    for (size_t i = 0; i < n; ++i)
        out[i] = (0.5 * r[i].f[0] + 0.75 * r[i].f[1] + 0.5 * r[i].f[2]) * r[i].w;
}

void vec3(double* restrict out, const vec3_t* restrict v, size_t n)
{
    for (size_t i = 0; i < n; ++i)
        out[i] = v[i].x * v[i].x + v[i].y * v[i].y + v[i].z * v[i].z;
}

void flat(double* restrict out, const double* restrict a, size_t n)
{
    for (size_t i = 0; i < n; ++i)
        out[i] = 2.0 * a[i];
}
