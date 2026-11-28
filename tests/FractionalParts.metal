#include <metal_stdlib>
using namespace metal;

kernel void parts(constant float4 &x [[buffer(0)]], device uint *out [[buffer(1)]]) {
    float4 whole;
    float4 fraction = modf(x, whole);
    for (uint i = 0; i < 4; ++i) {
        out[i] = as_type<uint>(fraction[i]);
        out[4 + i] = as_type<uint>(whole[i]);
    }
    half2 halfWhole;
    half2 halfFraction = modf(half2(x.xy), halfWhole);
    out[8] = as_type<ushort>(halfFraction.x);
    out[9] = as_type<ushort>(halfWhole.y);
    float scalarWhole;
    out[10] = as_type<uint>(modf(x.y, scalarWhole));
    out[11] = as_type<uint>(scalarWhole);
}
