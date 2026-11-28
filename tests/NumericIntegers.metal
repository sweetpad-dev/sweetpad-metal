#include <metal_stdlib>
using namespace metal;
kernel void integerOps(const device int *v [[buffer(0)]], device uint *out [[buffer(1)]]) {
    int a=v[0], b=v[1], c=v[2];
    out[0]=absdiff(a,b);
    out[1]=uint(addsat(b,c));
    out[2]=uint(subsat(a,c));
    out[3]=uint(hadd(a,b));
    out[4]=uint(rhadd(a,b));
    out[5]=uint(min3(a,b,c));
    out[6]=uint(max3(a,b,c));
    out[7]=uint(median3(a,b,c));
    int4 order=median3(int4(a,b,c,a),int4(b,a,a,c),int4(c,c,b,a));
    out[8]=uint(order.x); out[9]=uint(order.y); out[10]=uint(order.z); out[11]=uint(order.w);
    out[12]=addsat(uint(a),uint(b));
    out[13]=subsat(uint(c),uint(b));
}
