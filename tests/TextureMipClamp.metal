#include <metal_stdlib>
using namespace metal;

struct Coordinates { float2 uv [[user(locn0)]]; };
fragment float4 sampleClamped(Coordinates in [[stage_in]], texture2d<float> src [[texture(0)]],
                              sampler s [[sampler(0)]], constant uint &choice [[buffer(0)]]) {
    switch (choice) {
        case 0: return src.sample(s, in.uv, min_lod_clamp(2.0f));
        case 1: return src.sample(s, in.uv, bias(0.0f), min_lod_clamp(1.0f));
        default: return src.sample(s, in.uv, gradient2d(float2(0),float2(0)), min_lod_clamp(3.0f));
    }
}
