#include <metal_stdlib>
using namespace metal;

kernel void increment(device uint *words [[buffer(0)]], uint i [[thread_position_in_grid]]) {
    vec<float, 2> pair = float2(float(words[i]) + 0.5f, -float(words[i]) - 0.25f);
    uint2 bits = as_type<uint2>(pair);
    words[i] = select(bits.x, bits.y, (i & 1u) != 0u);
}
