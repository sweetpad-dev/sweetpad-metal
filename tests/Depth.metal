#include <metal_stdlib>
using namespace metal;

fragment float4 shadow(depth2d<float> depth [[texture(0)]],
                       depth2d_array<float> layers [[texture(1)]],
                       sampler comparison [[sampler(0)]],
                       sampler nearest [[sampler(1)]]) {
    float2 uv(0.5);
    gradient2d gradient(float2(0.1, 0), float2(0, 0.1));
    return float4(depth.sample(nearest, uv, gradient),
                  depth.sample_compare(comparison, uv, 0.5, level(0)),
                  layers.sample_compare(comparison, uv, 0, 0.5, gradient),
                  layers.gather_compare(comparison, uv, 1, 0.5).y);
}
