#include <metal_stdlib>
using namespace metal;

constant float2x3 basis = float2x3(float3(1, 2, 3), float3(4, 5, 6));

kernel void increment(device uint *words [[buffer(0)]], uint i [[thread_position_in_grid]]) {
    float3x2 other = transpose(basis);
    float3 v = basis * float2(float(words[i]), 2);
    float2x2 product = other * basis;
    words[i] = uint((v * basis).y + product[0].x);
}
