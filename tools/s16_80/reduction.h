#ifndef S16_80_REDUCTION_H
#define S16_80_REDUCTION_H

#include <stddef.h>

/* Adjacent pairs at every level. Carry the final odd node without adding 0. */
static inline double s16_80_pairwise(double *values, size_t count)
{
    if (count == 0)
        return 0.0;
    while (count > 1) {
        size_t pairs = count / 2;
        for (size_t i = 0; i < pairs; ++i)
            values[i] = values[2 * i] + values[2 * i + 1];
        if (count % 2)
            values[pairs] = values[count - 1];
        count = pairs + count % 2;
    }
    return values[0];
}

#endif
