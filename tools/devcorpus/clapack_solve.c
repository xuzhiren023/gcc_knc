#include <stdio.h>
#include "f2c.h"
#include "clapack.h"

int main(void)
{
    enum { order = 128 };
    doublereal matrix[order * order], rhs[order];
    integer pivots[order], n = order, one = 1, info;
    for (int col = 0; col < order; ++col) {
        rhs[col] = 1 + col % 19;
        for (int row = 0; row < order; ++row)
            matrix[col * order + row] = row == col ? 4.0 : ((row + col * 7) % 19 - 9) / 512.0;
    }
    dgesv_(&n, &one, matrix, &n, pivots, rhs, &n, &info);
    if (info != 0) {
        fprintf(stderr, "DGESV failed at %ld\n", (long)info);
        return 1;
    }
    return fwrite(rhs, sizeof(rhs), 1, stdout) != 1 || fflush(stdout) != 0;
}
