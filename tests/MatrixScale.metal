#include <metal_stdlib>
using namespace metal;
struct Inputs { float2x3 f; half3x2 h; float scale; };
kernel void scaleMatrices(constant Inputs &v [[buffer(0)]], device uint *out [[buffer(1)]]) {
    float2x3 f = v.f * v.scale;
    half3x2 h = half(v.scale + 1) * v.h;
    for (uint c=0; c<2; ++c) for (uint r=0; r<3; ++r) out[3*c+r] = uint(f[c][r]);
    for (uint c=0; c<3; ++c) for (uint r=0; r<2; ++r) out[6+2*c+r] = uint(h[c][r]);
}
