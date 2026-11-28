#include <metal_stdlib>
using namespace metal;
kernel void finiteMath(const device half *input [[buffer(0)]],device uint *out [[buffer(1)]]) {
    half a=input[0], b=input[1];
    out[0]=as_type<ushort>(tan(a)); out[1]=as_type<ushort>(asin(a)); out[2]=as_type<ushort>(acos(a));
    out[3]=as_type<ushort>(atan(a)); out[4]=as_type<ushort>(asinh(a)); out[5]=as_type<ushort>(acosh(b));
    out[6]=as_type<ushort>(atanh(a)); out[7]=as_type<ushort>(powr(b,a));
    half3 p=half3(a,b,-b), q=half3(b,-a,a);
    half3 n=cross(p,q);
    out[8]=as_type<ushort>(n.x); out[9]=as_type<ushort>(n.y); out[10]=as_type<ushort>(n.z);
    float x=float(a), y=float(b);
    out[11]=as_type<uint>(min3(y,-x,x)); out[12]=as_type<uint>(max3(y,-x,x));
    out[13]=as_type<uint>(median3(y,-x,x));
}
