#include <metal_stdlib>
using namespace metal;

kernel void classify(const device uint *bits [[buffer(0)]], device uint *out [[buffer(1)]]) {
    float4 v = as_type<float4>(uint4(bits[0], bits[1], bits[2], bits[3]));
    float4 s = copysign(float4(1.25f), v);
    out[0] = as_type<uint>(s.x);
    out[1] = as_type<uint>(s.y);
    out[2] = (isnormal(v).x ? 1u : 0u) | (isnormal(v).y ? 2u : 0u) |
             (isinf(v).z ? 4u : 0u) | (isnan(v).w ? 8u : 0u);
    half4 h = as_type<half4>(ushort4(ushort(bits[4]), ushort(bits[5]), ushort(bits[6]), ushort(bits[7])));
    out[3] = as_type<ushort>(copysign(half(0.0f), h.y));
    out[4] = (isnormal(h).x ? 1u : 0u) | (isnormal(h).y ? 2u : 0u) |
             (isinf(h).z ? 4u : 0u) | (isnan(h).w ? 8u : 0u);
    float2 ray = float2(0.6f, -0.8f) * abs(v.x);
    float2 normal = float2(0, 1);
    out[5] = uint(reflect(ray, normal).y * 100.0f + 0.5f);
    out[6] = uint(abs(refract(ray, normal, 1.0f).y) * 100.0f + 0.5f);
    out[7] = uint(abs(refract(ray, normal, 2.0f).x));
    out[8] = uint(max(int(bits[1]), -4));
}
