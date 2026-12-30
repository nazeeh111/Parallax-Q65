/* Symbol-wise information-set decoding for the Q65 radio link.
 * Alternate implementation of error correction for sparse or weak frames.
 * No bits, including the two punctured CRC symbols, are assumed known.
 * GPL-3.0-or-later. */
#include <stdint.h>
#include <string.h>
#include <math.h>
#define K 15
#define N 63
#define Q 64
#define MAX_RADIX 5

/* A trial determines all fifteen GF(64) symbols, including both CRCs.
 * The syndrome of each substitution can be precomputed by linearity. */
static unsigned residual(const uint8_t *x){
    unsigned r=0;
    for(int i=0;i<13;i++){
        for(int j=0;j<6;j++){
            unsigned b=(x[i]>>j)^r;
            r=(r>>1)^((b&1)?0xf01:0);
        }
    }
    return (r ^ x[13] ^ (x[14]<<6)) | ((x[12]&1)<<12);
}

typedef struct {
    uint8_t delta[K][MAX_RADIX][K];
    unsigned syndrome[K][MAX_RADIX];
    uint8_t *out;
    int accepted, limit, tried, radix;
} search;

static void visit(search *s,int start,int depth,unsigned check,uint8_t *x){
    s->tried++;
    if(check==0 && s->accepted<s->limit){
        memcpy(s->out+K*s->accepted,x,K);
        s->accepted++;
    }
    if(depth==0)return;
    for(int i=start;i<K;i++){
        for(int alt=1;alt<s->radix;alt++){
            uint8_t *d=s->delta[i][alt];
            uint8_t next[K];
            for(int k=0;k<K;k++)next[k]=x[k]^d[k];
            visit(s,i+1,depth-1,check^s->syndrome[i][alt],next);
        }
    }
}

/* Order observations by likelihood margin, retain an independent basis, and
 * enumerate unreliable hard decisions up to the registered substitution order. */
int candidates(const float *scores,const uint8_t *generator,const uint8_t *mul,
               int order,int radix,uint8_t *out,int capacity,int *attempts){
    if(radix<2||radix>MAX_RADIX||order<0||order>4||capacity<=0)return -1;
    int index[N],best[N][MAX_RADIX];
    float reliability[N];
    int n=0;
    for(int i=0;i<N;i++){
        const float *p=scores+Q*i;
        float vals[MAX_RADIX];
        for(int z=0;z<radix;z++)vals[z]=-INFINITY;
        for(int j=0;j<Q;j++) {
            if(!isfinite(p[j]))return -2;
            if(p[j]<=vals[radix-1])continue;
            int k=radix-1;
            while(k>0 && p[j]>vals[k-1]){
                vals[k]=vals[k-1];
                best[i][k]=best[i][k-1];
                k--;
            }
            vals[k]=p[j];best[i][k]=j;
        }
        if(vals[0]-vals[1]<1.e-6f)continue; /* never select an erased dwell */
        reliability[i]=vals[0]-vals[1]+.12f*(vals[1]-vals[radix-1]);
        int k=n++;
        while(k>0 && reliability[i]>reliability[index[k-1]]){
            index[k]=index[k-1];k--;
        }
        index[k]=i;
    }

    /* Perform Gauss-Jordan on selected measurement equations, augmenting
     * by their coordinates in observation space. Rows are keyed by pivot. */
    uint8_t r[K][2*K]={{0}};
    int used[K]={0},chosen[K],rank=0;
    for(int j=0;j<n && rank<K;j++){
        int row=index[j];
        uint8_t cur[2*K]={0};
        memcpy(cur,generator+row*K,K);
        cur[K+rank]=1;
        for(int i=0;i<K;i++)if(used[i] && cur[i]){
            const uint8_t *m=mul+Q*cur[i];
            for(int t=0;t<2*K;t++)cur[t]^=m[r[i][t]];
        }
        int pivot=0;
        while(pivot<K && !cur[pivot])pivot++;
        if(pivot==K)continue;
        int inv=1;
        while(inv<Q && mul[Q*cur[pivot]+inv]!=1)inv++;
        if(inv==Q)return -3;
        for(int t=0;t<2*K;t++)r[pivot][t]=mul[Q*inv+cur[t]];
        for(int i=0;i<K;i++)if(used[i] && r[i][pivot]){
            const uint8_t *m=mul+Q*r[i][pivot];
            for(int t=0;t<2*K;t++)r[i][t]^=m[r[pivot][t]];
        }
        used[pivot]=1;
        chosen[rank++]=row;
    }
    if(rank<K){*attempts=0;return 0;}
    search s={0};
    s.out=out; s.radix=radix; s.limit=capacity;
    uint8_t x[K]={0};
    for(int i=0;i<K;i++){
        const int *v=best[chosen[i]];
        for(int j=0;j<K;j++){
            int a=r[j][K+i];
            x[j]^=mul[Q*a+v[0]];
            for(int alt=1;alt<radix;alt++)
                s.delta[i][alt][j]=mul[Q*a+(v[alt]^v[0])];
        }
        for(int alt=1;alt<radix;alt++)
            s.syndrome[i][alt]=residual(s.delta[i][alt]);
    }
    visit(&s,0,order,residual(x),x);
    *attempts=s.tried;
    return s.accepted;
}
