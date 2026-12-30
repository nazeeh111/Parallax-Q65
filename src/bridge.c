/* Parallax. A no-hints interface to the unmodified WSJT-X QRA library.
 * Allocate a private graph for every invocation. Use process parallelism since
 * the upstream code writes the diagnostic q65_llh global. GPL-3.0-or-later. */
#include "q65.h"
#include "qra15_65_64_irr_e23.h"

int reference_encode(const int *x, int *y) {
    q65_codec_ds c = {0};
    if (q65_init(&c,&qra15_65_64_irr_e23)<0) return -99;
    int status=q65_encode(&c,y,x);
    q65_free(&c);
    return status;
}

int decode(const float *p, int iterations, int *u, int *y, float *ext) {
    q65_codec_ds c = {0};
    if (q65_init(&c,&qra15_65_64_irr_e23)<0) return -99;
    if (ext) { /* independent raw extrinsics, before destructive MAP */
        memcpy(c.ix,p,sizeof(float)*13*64);
        for (int i=13*64;i<15*64;i++) c.ix[i]=1.0f/64;
        memcpy(c.ix+15*64,p+13*64,sizeof(float)*50*64);
        qra_extrinsic(c.pQraCode,c.ex,c.ix,iterations,c.qra_v2cmsg,c.qra_c2vmsg);
        memcpy(ext,c.ex,sizeof(float)*13*64);
        memcpy(ext+13*64,c.ex+15*64,sizeof(float)*50*64);
        q65_free(&c);
        return -98;
    }
    int status=q65_decode(&c,y,u,p,NULL,NULL,iterations);
    /* x contains the MAP estimates, including both hidden CRC symbols.
       Preserve them so the caller can verify them independently. */
    if (status>=0) memcpy(u,c.x,sizeof(int)*15);
    q65_free(&c);
    return status;
}
