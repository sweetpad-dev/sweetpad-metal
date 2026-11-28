#include <metal_stdlib>
using namespace metal;

static uint comparisonBits(bool4 b) {
    return uint(b.x) | (uint(b.y) << 1) | (uint(b.z) << 2) | (uint(b.w) << 3);
}

kernel void relations(const device uint *bits [[buffer(0)]], device uint *out [[buffer(1)]]) {
    float4 a = as_type<float4>(uint4(bits[0], bits[1], bits[2], bits[3]));
    float4 b = as_type<float4>(uint4(bits[4], bits[5], bits[6], bits[7]));
    half4 h = as_type<half4>(ushort4(bits[8], bits[9], bits[10], bits[11]));
    half4 k = as_type<half4>(ushort4(bits[12], bits[13], bits[14], bits[15]));
    out[0] = comparisonBits(isordered(a,b));
    out[1] = comparisonBits(isunordered(a,b));
    out[2] = comparisonBits(isordered(h,k));
    out[3] = comparisonBits(isunordered(h,k));
    out[4] = uint(isordered(a.x,b.x)) + 2u * uint(isunordered(h.z,k.z));
    bool2 p = isordered(a.xy,b.xy);
    bool3 q = isunordered(h.xyz,k.xyz);
    out[5] = uint(p.x) + 2u*uint(p.y) + 4u*uint(q.x) + 8u*uint(q.y) + 16u*uint(q.z);
    float4 x = float4(float(bits[16]), float(bits[17]), -2.0f, 3.0f), y = float4(1,2,0,3);
    bool4 equal = x == y;
    out[6] = comparisonBits(equal);
    out[7] = comparisonBits(isordered(x,y) && x < y);
    out[8] = comparisonBits(isunordered(x,y) || x >= y);
    const float4 asNumbers = float4(x != y);
    out[9] = uint(dot(asNumbers, float4(1,2,4,8)));
}
