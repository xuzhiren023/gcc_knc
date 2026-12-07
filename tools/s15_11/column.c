/* S15-11 column kernel: the strided matrix-build loop shape of the PolyBench cholesky/ludcmp initialisation
   (development units), written here from the loop's description: for each t, r, s, b[r][s] += a[r][t]*a[s][t].
   The a[s][t] access walks one 4 KiB row per iteration, so every iteration touches a new 4 KiB page.
   Compiled twice by stage.py: with the -O2 -march=knc defaults (prefetch on) as COLFN=column_pf, and with
   -fno-prefetch-loop-arrays as COLFN=column_nopf, to see whether software prefetches add page walks. */
#define COLN 512
void COLFN(int n, int t0, int t1, double (*restrict a)[COLN], double (*restrict b)[COLN]);
void COLFN(int n, int t0, int t1, double (*restrict a)[COLN], double (*restrict b)[COLN])
{
    for (int t = t0; t < t1; t++)
        for (int r = 0; r < n; r++)
            for (int s = 0; s < n; s++)
                b[r][s] += a[r][t] * a[s][t];
}
