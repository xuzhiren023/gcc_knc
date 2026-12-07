#define _GNU_SOURCE
#include <pthread.h>
#include <sched.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#ifndef HOST
#include <gnu/libc-version.h>
#endif

typedef void (*micro)(void *,const void *,const void *,int);
struct entry { const char *arm; int size,width; micro run; };
#include "entries.h"
enum { arms=sizeof(entries)/sizeof(entries[0]), rows=512 };
typedef union __attribute__((aligned(64))) {
    float f[32]; double d[16]; unsigned u[32]; unsigned char bytes[128];
} block;
void matrix(void),serial(double *),resident(double *),source_format(double *);
void scalar_clamp(unsigned *,const unsigned *),packed_clamp(unsigned *,const unsigned *);
static void (*const sweeps[])(double *)={serial,resident,source_format};
static int sweep_ok[3]={1,1,1};
void spmv_serial(const double *,double *),spmv_four(const double *,double *);
static double spmv_x[2][rows];
static int spmv_ok[2];

static void put(block *b,int size,int i,double v)
{
    if (size==8) b->d[i]=v; else b->f[i]=(float)v;
}

#ifndef HOST
static unsigned mx(void) { unsigned n; asm volatile("stmxcsr %0":"=m"(n)); return n; }
static unsigned short cw(void) { unsigned short n; asm volatile("fnstcw %0":"=m"(n)); return n; }
static void controls(unsigned m,unsigned short c)
{
    asm volatile("fnclex; fldcw %0; ldmxcsr %1"::"m"(c),"m"(m):"memory");
}
static int special(void)
{
    unsigned m=mx(); unsigned short c=cw();
    int bad=0;
    for (int i=0;i<arms;i++) {
        const struct entry *e=entries+i;
        if (e->width!=1) continue;
        for (int rc=0;rc<4;rc++) {
            double base=e->size==8 ? 0x1p53 : 0x1p24;
            double tiny=e->size==8 ? 0x1p-1074 : 0x1p-149;
            const double input[]={-0.,tiny,__builtin_inf(),__builtin_nan(""),base};
            const double delta[]={-0.,0.,1.,1.,1.};
            for (int k=0;k<5;k++) {
                block a={0},b={0},out={0},expect={0};
                for(int l=0;l<16;l++) put(&a,e->size,l,input[k]);
                put(&b,e->size,0,delta[k]);
                controls((m&~0xe07fu)|(rc<<13),(c&~0xc00u)|(rc<<10));
                e->run(&out,&a,&b,k==4 ? 3 : 1);
                unsigned status=mx(); unsigned short sw;
                asm volatile("fnstsw %0":"=am"(sw));
                controls(m,c);
                int x87=!strcmp(e->arm,"gcc") || !strcmp(e->arm,"auto") || !strcmp(e->arm,"scheduled");
                double v=k==4 ? base+(rc==2 ? 6. : 0.) : input[k];
                put(&expect,e->size,0,v);
                if(k==4 && x87 && ((c>>8&3)==3 || ((c>>8&3)==2 && e->size==4)))
                    put(&expect,e->size,0,base+((rc==1 || rc==3) ? 2. : 4.));
                int ok=!memcmp(&out,&expect,e->size);
                if(k==4 || !ok || (status&63) || (sw&63))
                    printf("FP %s %d rc=%d case=%d output=%a mx=%x sw=%x ok=%d\n",
                           e->arm,e->size,rc,k,e->size==8?out.d[0]:out.f[0],status,sw,ok);
                bad+=!ok;
            }
        }
    }
    return bad;
}
#endif

static int check(void)
{
    int bad=0;
    for(int i=0;i<arms;i++) {
        const struct entry *e=entries+i;
        for(int r=1;r<=65;r+=64) {
            block a={0},b={0},out,expect={0};
            memset(&out,0xa5,sizeof(out));
            put(&b,e->size,0,0.25);
            for(int l=0;l<e->width;l++) {
                put(&a,e->size,l,l-7.5);
                put(&expect,e->size,l,l-7.5+0.25*r);
            }
            e->run(&out,&a,&b,r);
            if(memcmp(&out,&expect,e->width*e->size)) {
                printf("FAIL micro %s %d %d %d\n",e->arm,e->size,e->width,r);
                bad++;
            }
            if(!strcmp(e->arm,"compact") || !strcmp(e->arm,"mask") || !strcmp(e->arm,"extract"))
                for(int j=e->width*e->size;j<sizeof(out);j++) bad+=out.bytes[j]!=0xa5;
        }
    }
    block a={0},b={0},c={0};
    for(int j=0;j<16;j++) a.u[j]=j==15 ? ~0u : j*19;
    scalar_clamp(b.u,a.u); packed_clamp(c.u,a.u);
    for(int j=0;j<16;j++) bad+=b.u[j]!=(a.u[j]<37 ? 37 : a.u[j]>211 ? 211 : a.u[j]);
    bad+=memcmp(b.u,c.u,64)!=0;
    double x[3][rows]={{0}};
    for(int j=0;j<3;j++) sweeps[j](x[j]);
    for(int k=0;k<2;k++) {
        int i=0; while(i<rows && !memcmp(x[k]+i,x[2]+i,8)) i++;
        printf("sweep arm=%d vs source compared=%d",k,i);
        if(i<rows) printf(" first=%a expected=%a",x[k][i],x[2][i]);
        puts("");
        if(k==1 && i<rows) sweep_ok[1]=0;
    }
    printf("default_resident_exact=%d\n",memcmp(x[0],x[1],sizeof(x[0]))==0);
    for(int i=0;i<rows;i++) spmv_x[0][i]=((i*23)%101-50)*0.125;
    memcpy(spmv_x[1],x[0],sizeof(x[0]));
    for(int input=0;input<2;input++) {
        spmv_serial(spmv_x[input],x[0]); spmv_four(spmv_x[input],x[1]);
        int i=0;
        while(i<rows && !memcmp(x[0]+i,x[1]+i,8)) i++;
        spmv_ok[input]=i==rows;
        printf("spmv input=%d compared=%d",input,i);
        if(i<rows) printf(" first_serial=%a first_four=%a",x[0][i],x[1][i]);
        puts("");
        if(input==0 && !spmv_ok[input]) bad++;
    }
    /* Default and source-format reference are different contracts. Time each
       as its own baseline only when its corresponding candidate is eligible. */
#ifndef HOST
    bad+=special();
#endif
    printf("exact micro_arms=%d failures=%d resident_source_eligible=%d\n",arms,bad,sweep_ok[1]);
    return bad!=0;
}

#ifndef HOST
static unsigned long long ticks(void)
{
    unsigned lo,hi;
    asm volatile("xorl %%eax,%%eax; cpuid; rdtsc":"=a"(lo),"=d"(hi)::"rbx","rcx","memory");
    return ((unsigned long long)hi<<32)|lo;
}
static int cpus[2],workers;
static pthread_barrier_t barrier;
static void *work(void *arg)
{
    int id=(int)(intptr_t)arg;
    cpu_set_t set; CPU_ZERO(&set); CPU_SET(cpus[id],&set);
    if(sched_setaffinity(0,sizeof(set),&set)) exit(3);
    block a={0},d={0},out={0};
    double x[rows];
    for(int rep=0;rep<7;rep++) {
        int cases=arms*2+9;
        for(int pos=0;pos<cases;pos++) {
            int k=(rep&1 ? cases-1-pos : pos);
            k=(k+17*rep)%cases;
            int n,r=1,w=1,size=8;
            const struct entry *e=NULL;
            const char *arm;
            if(k<arms*2) {
                e=entries+k/2;
                r=k%2 ? 65 : 1; w=e->width; size=e->size;
                n=k%2 ? 256 : 1024;
                arm=e->arm;
                for(int l=0;l<16;l++) put(&a,size,l,l-7.5);
                put(&d,size,0,0.25);
            } else if(k<arms*2+3) {
                int s=k-arms*2;
                if(!sweep_ok[s]) continue;
                n=12; w=rows*2;
                arm=((const char *[]){"symgs_default","symgs_resident","symgs_source"})[s];
            } else if(k<arms*2+7) {
                int s=k-arms*2-3;
                if((s&1) && !spmv_ok[s/2]) continue;
                n=24; w=rows;
                arm=((const char *[]){"spmv_dyadic_serial","spmv_dyadic_four",
                                      "spmv_solver_serial","spmv_solver_four"})[s];
            } else {
                n=2048; w=16; size=4; arm=k==cases-1?"clamp_pack":"clamp_scalar";
                for(int l=0;l<16;l++) a.u[l]=l*19;
            }
            pthread_barrier_wait(&barrier);
            unsigned long long t=ticks();
            if(e) for(int j=0;j<n;j++) e->run(&out,&a,&d,r);
            else if(k<arms*2+3) for(int j=0;j<n;j++) {
                memset(x,0,sizeof(x)); sweeps[k-arms*2](x);
            } else if(k<arms*2+7) {
                int s=k-arms*2-3;
                for(int j=0;j<n;j++)
                    ((s&1)?spmv_four:spmv_serial)(spmv_x[s/2],x);
            } else {
                void (*fn)(unsigned *,const unsigned *)=k==cases-1?packed_clamp:scalar_clamp;
                for(int j=0;j<n;j++) fn(out.u,a.u);
            }
            t=ticks()-t;
            pthread_barrier_wait(&barrier);
            printf("T %d %d %d %s %d %d %d %d %llu\n",rep,id,cpus[id],arm,size,w,r,n,t);
        }
    }
    return NULL;
}
static int core(int cpu)
{
    char p[120]; int n=-1;
    snprintf(p,sizeof(p),"/sys/devices/system/cpu/cpu%d/topology/core_id",cpu);
    FILE *f=fopen(p,"r"); if(f) { if(fscanf(f,"%d",&n)!=1) n=-1; fclose(f); }
    return n;
}
static void setting(const char *p)
{
    char value[160];
    FILE *f=fopen(p,"r");
    if(f && fgets(value,sizeof(value),f)) printf("config %s %s",p,value);
    else printf("config %s unavailable\n",p);
    if(f) fclose(f);
}
#endif

int main(int argc,char **argv)
{
    matrix();
    if(check()) return 1;
    if(argc==2 && !strcmp(argv[1],"check")) return 0;
#ifndef HOST
    workers=argc==2 ? atoi(argv[1]) : 0;
    if(workers<1 || workers>2) return 2;
    cpu_set_t set;
    if(sched_getaffinity(0,sizeof(set),&set)) return 3;
    int count=0,physical=-1;
    for(int i=0;i<CPU_SETSIZE && count<workers;i++) if(CPU_ISSET(i,&set)) {
        int c=core(i);
        if(c>=0 && (!count || c==physical)) { physical=c; cpus[count++]=i; }
    }
    if(count!=workers) {puts("missing sibling topology");return 3;}
    char path[160];
    snprintf(path,sizeof(path),"/sys/devices/system/cpu/cpu%d/cpufreq/scaling_cur_freq",cpus[0]);
    setting(path);
    setting("/sys/devices/system/cpu/cpufreq/boost");
    setting("/sys/class/micras/ecc");
    struct timespec begin,end,delay={0,50000000};
    clock_gettime(CLOCK_MONOTONIC,&begin);
    unsigned long long t=ticks(); nanosleep(&delay,NULL); t=ticks()-t;
    clock_gettime(CLOCK_MONOTONIC,&end);
    printf("calibration ticks=%llu elapsed_ns=%lld\n",t,
           (long long)(end.tv_sec-begin.tv_sec)*1000000000+end.tv_nsec-begin.tv_nsec);
    printf("config workers=%d core=%d glibc=%s cw=%x mxcsr=%x\n",
           workers,physical,gnu_get_libc_version(),cw(),mx());
    if(pthread_barrier_init(&barrier,NULL,workers)) return 3;
    pthread_t thread;
    if(workers==2 && pthread_create(&thread,NULL,work,(void *)(intptr_t)1)) return 3;
    work(NULL);
    if(workers==2) pthread_join(thread,NULL);
    return 0;
#else
    return 2;
#endif
}

