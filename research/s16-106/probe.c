#define _GNU_SOURCE
#include <pthread.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#ifndef __CYGWIN__
#include <sched.h>
#include <gnu/libc-version.h>
#include <sys/utsname.h>
#endif

/* Stable bucket scatter and a single random linked cycle of polynomial inputs.
   Host mode checks the algorithms only. All times on the card are monotonic ns. */
enum { KEYS = 1<<23, NODES = 1<<17, BUCKETS = 1024, DEPTH = 8, MAX_BATCH = 32 };
enum mode { PLAIN, INLINE, WAITING, HELPER, WALK, AHEAD, LOCAL, PIPE,
            DISCOVER, EVALUATE, QUEUE, DISPATCH };
static const char *names[] = {"plain","inline16","waiting","helper","walk",
    "lookahead","local32","pipeline","discover","evaluate","queue","dispatch"};
struct trial { enum mode mode; int placement, batch, degree, depth, offset; };
struct node { unsigned next, value, pad[14]; };
static struct node nodes[NODES] __attribute__((aligned(64)));
static const int degrees[]={1,32,96,768};
static unsigned perm[NODES], input[NODES], result[NODES], indices[NODES], coeff[769];
static unsigned values[4][NODES];
static unsigned keys[KEYS], output[KEYS], reference[KEYS], starts[BUCKETS], cursor[BUCKETS];
static unsigned state = 106, nk = KEYS, nn = NODES;
struct line { unsigned n; char pad[60]; } __attribute__((aligned(64)));
static struct line position, controls[8];
struct slot { unsigned v[MAX_BATCH]; } __attribute__((aligned(64)));
static struct slot slots[DEPTH];
#define LOAD(p) __atomic_load_n((p), __ATOMIC_ACQUIRE)
#define STORE(p,v) __atomic_store_n((p),(v),__ATOMIC_RELEASE)
#define HOT __attribute__((noinline,noclone))
static unsigned hints;
static int cpus[3];

static void require(int ok, const char *what)
{
    if (!ok) { fprintf(stderr,"FAIL %s\n",what); exit(1); }
}
static unsigned random_word(void)
{
    state ^= state << 13; state ^= state >> 17; state ^= state << 5;
    return state;
}
static uint64_t now(void)
{
    struct timespec t;
    require(!clock_gettime(CLOCK_MONOTONIC,&t),"clock");
    return (uint64_t)t.tv_sec * 1000000000 + t.tv_nsec;
}
static void setup(void)
{
    unsigned counts[BUCKETS] = {0}, sum = 0;
    for (unsigned i=0;i<nk;i++) {
        unsigned s=0;
        for (int j=0;j<4;j++) s += random_word() >> 13;
        keys[i]=s/4;
        counts[keys[i]>>9]++;
    }
    for (int b=0;b<BUCKETS;b++) { starts[b]=sum; sum+=counts[b]; }
    memcpy(cursor,starts,sizeof cursor);
    for (unsigned i=0;i<nk;i++) reference[cursor[keys[i]>>9]++]=keys[i];
    for (unsigned i=0;i<nn;i++) perm[i]=i;
    for (unsigned i=nn-1;i;i--) {
        unsigned j=random_word()%(i+1), t=perm[i]; perm[i]=perm[j]; perm[j]=t;
    }
    for (unsigned i=0;i<nn;i++) {
        nodes[perm[i]].next=perm[(i+1)%nn];
        nodes[perm[i]].value=input[i]=random_word();
    }
    for (unsigned i=0;i<sizeof coeff/sizeof coeff[0];i++) coeff[i]=random_word();
    for (unsigned i=0;i<nn;i++) {
        unsigned y=0, power=1;
        indices[i]=i;
        for (unsigned d=0,k=0;d<=768;d++) {
            y+=coeff[d]*power; power*=input[i];
            if (d==(unsigned)degrees[k]) values[k++][i]=y;
        }
    }
}
#ifndef __CYGWIN__
static int core(int c)
{
    char path[128]; int id;
    snprintf(path,sizeof path,"/sys/devices/system/cpu/cpu%d/topology/core_id",c);
    FILE *f=fopen(path,"r");
    require(f && fscanf(f,"%d",&id)==1,"sysfs core_id");
    fclose(f); return id;
}
static void pin(int c)
{
    cpu_set_t mask;
    CPU_ZERO(&mask); CPU_SET(c,&mask);
    require(!pthread_setaffinity_np(pthread_self(),sizeof mask,&mask),"pin");
    require(sched_getcpu()==c,"placement");
}
static void topology(void)
{
    cpu_set_t mask; int first=-1;
    struct utsname u;
    require(!uname(&u) && !sched_getaffinity(0,sizeof mask,&mask),"environment");
    cpus[1]=cpus[2]=-1;
    for (int c=0;c<CPU_SETSIZE;c++) if (CPU_ISSET(c,&mask)) {
        if (first<0) { first=core(c); cpus[0]=c; }
        else if (core(c)==first && cpus[1]<0) cpus[1]=c;
        else if (core(c)!=first && cpus[2]<0) cpus[2]=c;
    }
    require(cpus[1]>=0 && cpus[2]>=0,"two allowed cores including siblings");
    printf("ENV kernel=%s libc=%s gcc=%s CPUs=%d,%d,%d cores=%d,%d,%d\n",
        u.release,gnu_get_libc_version(),__VERSION__,cpus[0],cpus[1],cpus[2],
        first,core(cpus[1]),core(cpus[2]));
    pin(cpus[0]);
}
#else
static void pin(int c) { (void)c; }
static void topology(void) {}
#endif

static HOT void scatter(enum mode m)
{
    unsigned i=0;
    if (m==INLINE) for (;i+16<nk;i++) {
        __builtin_prefetch(output+cursor[keys[i+16]>>9],1,3);
        unsigned k=keys[i]; output[cursor[k>>9]++]=k;
    }
    if (m==HELPER || m==WAITING) {
        for (;i<nk;i+=16) {
            STORE(&position.n,i);
            for (unsigned j=i;j<i+16;j++) {
                unsigned k=keys[j], *p=cursor+(k>>9);
                unsigned at=__atomic_load_n(p,__ATOMIC_RELAXED);
                __atomic_store_n(p,at+1,__ATOMIC_RELAXED);
                output[at]=k;
            }
        }
        STORE(&position.n,nk);
    }
    for (;i<nk;i++) { unsigned k=keys[i]; output[cursor[k>>9]++]=k; }
}
static void help(void)
{
    unsigned h=0, covered=0;
    while (h<nk) {
        unsigned p=LOAD(&position.n);
        if (p>h) h=p;
        unsigned end=p+32<nk?p+32:nk;
        if (end>h) covered+=end-h;
        for (;h<end;h++) {
            unsigned at=__atomic_load_n(cursor+(keys[h]>>9),__ATOMIC_RELAXED);
            __builtin_prefetch(output+at,1,3);
        }
    }
    hints=covered;
}
static inline unsigned polynomial(unsigned x,int d)
{
    unsigned y=coeff[d];
    while (d) y=y*x+coeff[--d];
    return y;
}
/* Move the coefficient loop outside the independent evaluations in a batch.
   The packed serial control and the consumer get the same opportunity. */
static inline void evaluate_batch(unsigned *restrict dest,
                                 const unsigned *restrict x,int degree)
{
    typedef unsigned lanes __attribute__((vector_size(64)));
    lanes a,b,zero={0}, left=zero+coeff[degree], right=left;
    memcpy(&a,x,sizeof a); memcpy(&b,x+16,sizeof b);
    while (degree) {
        unsigned c=coeff[--degree];
        left=left*a+c; right=right*b+c;
    }
    memcpy(dest,&left,sizeof left); memcpy(dest+16,&right,sizeof right);
}
static HOT void produce(struct trial t)
{
    unsigned id=perm[0], b=t.batch;
    struct line *head=controls+t.offset, *tail=head+2;
    for (unsigned i=0,seq=0;i<nn;i+=b,seq++) {
        while (seq-LOAD(&tail->n)>=(unsigned)t.depth) {}
        unsigned *v=slots[seq%DEPTH].v;
        for (unsigned j=0;j<b;j++) {
            if (t.mode==QUEUE) v[j]=i+j;
            else { v[j]=nodes[id].value; id=nodes[id].next; }
        }
        STORE(&head->n,seq+1);
    }
}
static pthread_mutex_t mutex=PTHREAD_MUTEX_INITIALIZER;
static pthread_cond_t cond=PTHREAD_COND_INITIALIZER;
static struct trial work;
static int cmd,ready;
static void *worker(void *arg)
{
    pin(*(int*)arg);
    pthread_mutex_lock(&mutex);
    ready=1; pthread_cond_signal(&cond);
    for (;;) {
        while (!cmd) pthread_cond_wait(&cond,&mutex);
        if (cmd<0) break;
        struct trial t=work;
        pthread_mutex_unlock(&mutex);
        if (t.mode==HELPER) help();
        if (t.mode==PIPE || t.mode==QUEUE) produce(t);
        pthread_mutex_lock(&mutex);
        cmd=0; pthread_cond_signal(&cond);
    }
    pthread_mutex_unlock(&mutex); return NULL;
}
static void send_cmd(int v)
{
    pthread_mutex_lock(&mutex); cmd=v; pthread_cond_signal(&cond); pthread_mutex_unlock(&mutex);
}
static void wait_done(void)
{
    pthread_mutex_lock(&mutex);
    while (cmd) pthread_cond_wait(&cond,&mutex);
    pthread_mutex_unlock(&mutex);
}

/* Take two interior timestamps on batch boundaries to exclude fill and drain. */
static inline __attribute__((always_inline)) uint64_t consume(struct trial t,int timed)
{
    struct line *head=controls+t.offset, *tail=head+2;
    uint64_t middle=0;
    unsigned id=perm[0], b=t.batch, local[MAX_BATCH];
    for (unsigned i=0,seq=0;i<nn;i+=b,seq++) {
        if (timed && i==nn/4) middle=now();
        if (timed && i==3*nn/4) middle=now()-middle;
        if (t.mode==PIPE || t.mode==QUEUE) {
            while (LOAD(&head->n)<=seq) {}
            unsigned *v=slots[seq%DEPTH].v;
            if (t.mode==PIPE && b==MAX_BATCH) evaluate_batch(result+i,v,t.degree);
            else for (unsigned j=0;j<b;j++)
                result[i+j]=t.mode==QUEUE?v[j]:polynomial(v[j],t.degree);
            STORE(&tail->n,seq+1);
        } else if (t.mode==LOCAL) {
            for (unsigned j=0;j<b;j++) { local[j]=nodes[id].value; id=nodes[id].next; }
            __builtin_prefetch(nodes+id);
            evaluate_batch(result+i,local,t.degree);
        } else if (t.mode==EVALUATE && b==MAX_BATCH) {
            evaluate_batch(result+i,input+i,t.degree);
        } else for (unsigned j=0;j<b;j++) {
            unsigned x;
            if (t.mode==EVALUATE) x=input[i+j];
            else {
                x=nodes[id].value; id=nodes[id].next;
                if (t.mode==AHEAD) __builtin_prefetch(nodes+id);
            }
            result[i+j]=t.mode==DISCOVER?x:polynomial(x,t.degree);
        }
    }
    return middle;
}
static void run(struct trial t,int rep)
{
    int timed=rep>=0, active=t.mode==HELPER || t.mode==PIPE ||
                             t.mode==QUEUE || t.mode==DISPATCH;
    uint64_t start=0, cold=0, mid=0, end=0;
    pthread_t thread;
    unsigned *expected=NULL;
    work=t; hints=0; ready=0; cmd=0;
    memset(controls,0,sizeof controls); position.n=0;
    if (t.mode<=HELPER) {
        memcpy(cursor,starts,sizeof cursor); memset(output,255,nk*sizeof *output);
    } else if (t.mode!=DISPATCH) {
        if (t.mode==QUEUE) expected=indices;
        else if (t.mode==DISCOVER) expected=input;
        else for (unsigned k=0;k<sizeof degrees/sizeof degrees[0];k++)
            if (degrees[k]==t.degree) expected=values[k];
        require(expected!=NULL,"reference degree");
        for (unsigned i=0;i<nn;i++) result[i]=~expected[i];
    }
    if (timed) cold=now();
    if (t.placement) {
        require(!pthread_create(&thread,NULL,worker,cpus+t.placement),"create");
        pthread_mutex_lock(&mutex);
        while (!ready) pthread_cond_wait(&cond,&mutex);
        pthread_mutex_unlock(&mutex);
    }
    if (t.mode==DISPATCH) { send_cmd(1); wait_done(); }
    if (timed) start=now();
    if (active) send_cmd(1);
    if (t.mode<=HELPER) scatter(t.mode);
    else switch (t.mode) {
#define CONSUME(m,b) case m: t.mode=m; t.batch=b; mid=consume(t,timed); break
        CONSUME(WALK,1); CONSUME(AHEAD,1); CONSUME(LOCAL,32);
        case EVALUATE: mid=consume(t,timed); break;
        CONSUME(DISCOVER,32);
        case PIPE: case QUEUE: mid=consume(t,timed); break;
        default: break;
    }
    if (active) wait_done();
    if (timed) end=now();
    if (t.placement) { send_cmd(-1); require(!pthread_join(thread,NULL),"join"); }
    uint64_t total=timed?now()-cold:0;
    if (t.mode<=HELPER) require(!memcmp(output,reference,nk*sizeof *output),"stable scatter");
    else if (t.mode!=DISPATCH) require(!memcmp(result,expected,nn*sizeof *result),"ordered output");
    if (timed) printf("ROW %d %s %d %d %d %d %d %llu %llu %llu %u\n",rep,names[t.mode],
        t.placement,t.batch,t.degree,t.depth,t.offset,(unsigned long long)(end-start),
        (unsigned long long)mid,(unsigned long long)total,hints);
}

int main(int argc,char **argv)
{
    int host=argc==2 && strcmp(argv[1],"check")==0;
    if (host) { nk=1<<15; nn=1<<12; }
    setvbuf(stdout,NULL,_IOLBF,0); topology(); setup();
    struct trial trials[80]; int n=0;
#define ADD(m,p,b,d,q,o) trials[n++]=(struct trial){m,p,b,d,q,o}
    ADD(PLAIN,0,1,0,0,0); ADD(INLINE,0,1,0,0,0); ADD(WAITING,1,1,0,0,0);
    ADD(PLAIN,1,1,0,0,0); ADD(WAITING,0,1,0,0,0);
    ADD(HELPER,1,1,0,0,0); ADD(HELPER,2,1,0,0,0);
    for (unsigned k=0;k<sizeof degrees/sizeof degrees[0];k++) {
        int d=degrees[k];
        ADD(WALK,0,1,d,0,0); ADD(AHEAD,0,1,d,0,0); ADD(LOCAL,0,32,d,0,0);
        ADD(EVALUATE,0,1,d,0,0); ADD(EVALUATE,0,32,d,0,0);
        for (int p=1;p<=2;p++) {
            ADD(PIPE,p,1,d,DEPTH,0); ADD(PIPE,p,32,d,DEPTH,0);
        }
    }
    ADD(DISCOVER,0,32,0,0,0);
    for (int p=1;p<=2;p++) {
        ADD(DISPATCH,p,1,0,0,0);
        for (int o=0;o<=3;o+=3) {
            ADD(QUEUE,p,1,0,1,o); ADD(QUEUE,p,1,0,DEPTH,o); ADD(QUEUE,p,32,0,DEPTH,o);
        }
    }
    for (int i=0;i<n;i++) run(trials[i],-1);
    printf("EXACT trials=%d keys=%u nodes=%u\n",n,nk,nn);
    if (!host) {
        puts("BEGIN measurements\nrep mode placement batch degree depth line_offset region_ns middle_half_ns cold_ns hints");
        for (int r=0;r<7;r++)
            for (int j=0;j<n;j++) {
                int k=(r*11+(r%2?n-1-j:j))%n;
                run(trials[k],r);
            }
        puts("END measurements");
    }
    return 0;
}
