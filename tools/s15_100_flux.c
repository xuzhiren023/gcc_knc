// Finite-volume flux divergence on an equally spaced strip of cells.
// faces has n+1 entries. Both the gradient and the next state are observable.
void flux_update(unsigned n, double dx, double dt,
                 const double *restrict faces, const double *restrict old,
                 double *restrict gradient, double *restrict next)
{
    for (unsigned i = 0; i < n; ++i) {
        double jump = faces[i + 1] - faces[i];
        double slope = jump / dx;
        gradient[i] = slope;
        next[i] = old[i] - dt * slope;
    }
}
