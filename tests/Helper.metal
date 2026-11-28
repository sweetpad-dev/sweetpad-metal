#include <metal_stdlib>
using namespace metal;

fragment float4 helper(float4 position [[position]], texture2d<float> dead [[texture(1)]],
                       sampler state [[sampler(2)]]) {
    float4 color = dead.sample(state, position.xy);
    if (position.x < 8.0f) discard_fragment();
    color = simd_is_helper_thread() ? float4(0, 0, 1, 1) : float4(1, 0, 0, 1);
    return color;
}
