#include <stdint.h>
#include <string.h>

enum { side=8, rows=side*side*side };
static int cols[rows][27], count[rows];
static double val[rows][27], rhs[rows];

/* HPCG 3.1 ComputeSYMGS_ref.cpp:67-99, fixed single-rank GenerateProblem stencil.
   Build the sparse arrays outside the sweep, in original z/y/x order. */
void matrix(void)
{
    for (int i=0; i<rows; i++) {
        int x=i%side, y=i/side%side, z=i/(side*side), n=0;
        for (int k=-1; k<=1; k++)
            for (int j=-1; j<=1; j++)
                for (int h=-1; h<=1; h++) {
                    if ((unsigned)(x+h)>=side || (unsigned)(y+j)>=side ||
                        (unsigned)(z+k)>=side) continue;
                    int c=i+h+j*side+k*side*side;
                    cols[i][n]=c;
                    val[i][n++]=c==i ? 26 : -1;
                }
        count[i]=n;
        rhs[i]=27-n;
    }
}

#define INLINE __attribute__((always_inline)) inline
typedef double pack __attribute__((vector_size(64)));
static INLINE double row(int i,const double *x)
{
#ifndef HOST
    pack v __attribute__((aligned(64)));
    long j=0,index;
    asm("vbroadcastsd %[rhs],%%zmm0\n1:\n"
        "movslq (%[cols],%[j],4),%[index]\n"
        "vbroadcastsd (%[x],%[index],8),%%zmm1\n"
        "vbroadcastsd (%[val],%[j],8),%%zmm2\n"
        "vmulpd %%zmm2,%%zmm1,%%zmm1\n"
        "vsubpd %%zmm1,%%zmm0,%%zmm0\n"
        "inc %[j]\n cmp %[n],%[j]\n jne 1b\n"
        "vmovapd %%zmm0,%[v]"
        : [j]"+&r"(j),[index]"=&r"(index),[v]"=m"(v)
        : [cols]"r"(cols[i]),[x]"r"(x),[val]"r"(val[i]),[n]"r"((long)count[i]),
          [rhs]"m"(rhs[i]) : "cc","memory","zmm0","zmm1","zmm2");
    return v[0];
#else
    double s=rhs[i];
    for(int j=0;j<count[i];j++) s-=val[i][j]*x[cols[i][j]];
    return s;
#endif
}

static INLINE void sweep(double *x, int packed)
{
    for (int pass=0; pass<2; pass++)
        for (int r=0; r<rows; r++) {
            int i=pass ? rows-1-r : r;
            double sum=rhs[i];
            if (packed==2) {
                for (int j=0; j<count[i]; j++) {
                    volatile double product=val[i][j]*x[cols[i][j]];
                    volatile double rounded=sum-product;
                    sum=rounded;
                }
            } else if (packed) {
                sum=row(i,x);
            } else {
                for (int j=0; j<count[i]; j++)
                    sum-=val[i][j]*x[cols[i][j]];
            }
            x[i]=(sum+x[i]*26.0)/26.0;
        }
}
void serial(double *x) { sweep(x,0); }
void resident(double *x) { sweep(x,1); }
void source_format(double *x) { sweep(x,2); }

/* Independent HPCG ComputeSPMV_ref.cpp rows. Only batch equal-length rows
   so no arithmetic or memory access is added to the end of a shorter row. */
static INLINE double dot(int i,const double *x)
{
    double sum=0;
    for(int j=0;j<count[i];j++) sum+=val[i][j]*x[cols[i][j]];
    return sum;
}
void spmv_serial(const double *x,double *y)
{
    for(int i=0;i<rows;i++) y[i]=dot(i,x);
}
void spmv_four(const double *x,double *y)
{
    extern void dot_four(double *,const double *,const double *,const int *,int);
    int i=0;
    while(i<rows) {
        if(i+4>rows || count[i]!=count[i+1] || count[i]!=count[i+2] || count[i]!=count[i+3]) {
            y[i]=dot(i,x);
            i++;
            continue;
        }
#ifdef HOST
        pack sum={0};
        for(int j=0;j<count[i];j++) {
            pack v={0}, a={0};
            for(int l=0;l<4;l++) {
                v[l]=val[i+l][j];
                a[l]=x[cols[i+l][j]];
            }
            sum+=v*a;
        }
        memcpy(y+i,&sum,4*sizeof(double));
#else
        dot_four(y+i,x,val[i],cols[i],count[i]);
#endif
        i+=4;
    }
}

/* Limited integer screen: a pair of unsigned clamps on 16 independent pixels. */
__attribute__((optimize("no-tree-vectorize")))
void scalar_clamp(unsigned *out, const unsigned *in)
{
    for (int i=0;i<16;i++) {
        unsigned v=in[i];
        out[i]=v<37 ? 37 : v>211 ? 211 : v;
    }
}
void packed_clamp(unsigned *out, const unsigned *in)
{
    out=__builtin_assume_aligned(out,64);
    in=__builtin_assume_aligned(in,64);
    for (int i=0;i<16;i++) {
        unsigned v=in[i];
        out[i]=v<37 ? 37 : v>211 ? 211 : v;
    }
}

