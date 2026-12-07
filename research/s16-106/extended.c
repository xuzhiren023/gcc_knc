/* Build separately so the original timing binary remains reproducible.
   Reuse its exact input generator, independent oracle, affinity and packed evaluator. */
#define main first_batch_main
#include "probe.c"
#undef main

struct channel {
    struct line published, retired;
    struct slot buffer[DEPTH];
    int index, workers, degree;
};
static struct channel channels[2];
static pthread_barrier_t event;

static void evaluate_stream(struct channel *c)
{
    unsigned s=0;
    for (unsigned i=c->index*32;i<nn;i+=32*c->workers,s++) {
        while (LOAD(&c->published.n)<=s) {}
        evaluate_batch(result+i,c->buffer[s%DEPTH].v,c->degree);
        STORE(&c->retired.n,s+1);
    }
}
static void *consumer(void *arg)
{
    struct channel *c=arg;
    pin(cpus[c->index+1]);
    for (int invocation=0;invocation<2;invocation++) {
        pthread_barrier_wait(&event);
        evaluate_stream(c);
        pthread_barrier_wait(&event);
    }
    return NULL;
}
static void discover_batches(int workers)
{
    unsigned id=perm[0], s=0;
    for (unsigned i=0;i<nn;) {
        for (int w=0;w<workers;w++,i+=32) {
            struct channel *c=channels+w;
            while (s-LOAD(&c->retired.n)>=DEPTH) {}
            unsigned *dest=c->buffer[s%DEPTH].v;
            for (int j=0;j<32;j++) { dest[j]=nodes[id].value; id=nodes[id].next; }
            STORE(&c->published.n,s+1);
        }
        s++;
    }
}

/* During the wait for each prefetched node, consume part of the previous batch.
   All discovery follows one cycle and every output retains its visit index. */
static HOT void interleaved(int degree)
{
    typedef unsigned lanes __attribute__((vector_size(64)));
    unsigned prev[32] __attribute__((aligned(64))), id=perm[0];
    for (int j=0;j<32;j++) { prev[j]=nodes[id].value; id=nodes[id].next; }
    for (unsigned i=0;i+32<nn;i+=32) {
        lanes a,b,zero={0},left=zero+coeff[degree],right=left;
        memcpy(&a,prev,64); memcpy(&b,prev+16,64);
        int d=degree;
        for (int j=0;j<32;j++) {
            prev[j]=nodes[id].value; id=nodes[id].next;
            __builtin_prefetch(nodes+id);
            int count=degree/32+(j<degree%32);
            for (int k=0;k<count;k++) {
                unsigned c=coeff[--d]; left=left*a+c; right=right*b+c;
            }
        }
        memcpy(result+i,&left,64); memcpy(result+i+16,&right,64);
    }
    evaluate_batch(result+nn-32,prev,degree);
}
static void sample(int workers,int k,int rep)
{
    pthread_t threads[2];
    int degree=degrees[k];
    uint64_t begin=0,elapsed[2]={0,0};
    for (int invocation=0;invocation<2;invocation++) {
        for (unsigned i=0;i<nn;i++) result[i]=~values[k][i];
        for (int w=0;w<workers;w++) {
            channels[w].published.n=0; channels[w].retired.n=0;
        }
        if (rep>=0) begin=now();
        if (workers) {
            if (!invocation) {
                require(!pthread_barrier_init(&event,NULL,1+workers),"barrier");
                for (int w=0;w<workers;w++) {
                    channels[w].index=w; channels[w].workers=workers; channels[w].degree=degree;
                    require(!pthread_create(threads+w,NULL,consumer,channels+w),"consumer");
                }
            }
            pthread_barrier_wait(&event);
            discover_batches(workers);
            pthread_barrier_wait(&event);
        } else interleaved(degree);
        if (rep>=0) elapsed[invocation]=now()-begin;
        require(!memcmp(result,values[k],nn*sizeof *result),"ordered polynomial");
    }
    for (int w=0;w<workers;w++) require(!pthread_join(threads[w],NULL),"join");
    if (workers) pthread_barrier_destroy(&event);
    if (rep>=0) printf("EXT %d %d %d %llu %llu\n",rep,degree,workers,
        (unsigned long long)elapsed[0],(unsigned long long)elapsed[1]);
}
int main(int argc,char **argv)
{
    int host=argc==2 && !strcmp(argv[1],"check");
    if (host) { nn=4096; nk=32768; }
    setvbuf(stdout,NULL,_IOLBF,0); topology(); setup();
    const struct trial finalists[]={
        {INLINE,0,1,0,0,0},{HELPER,1,1,0,0,0},
        {LOCAL,0,32,768,0,0},{PIPE,1,32,768,DEPTH,0}
    };
    for (int r=-1;r<(host?0:7);r++) {
        for (int j=0;j<10;j++) {
            int arm=r<0?j:(r+(r%2?9-j:j))%10;
            if (arm<6) sample(arm<4?0:arm-3,arm<4?arm:3,r);
            else run(finalists[arm-6],r);
        }
        if (r<0) printf("EXACT extended=6 invocations=12 finalists=4 nodes=%u\n",nn);
        if (r<0 && !host) puts("BEGIN extended\nrep degree consumers cold_through_drain_ns reused_through_drain_ns");
    }
    if (!host) puts("END extended");
    return 0;
}
