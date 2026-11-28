#include <metal_stdlib>
using namespace metal;

kernel void inactive(device uint *out [[buffer(0)]], constant uint *unused [[buffer(2)]],
                     texture2d<float> image [[texture(3)]], sampler unusedSampler [[sampler(4)]],
                     texture2d<uint> deadWidth [[texture(5)]]) {
    out[0] = image.get_width() + 0u * deadWidth.get_width();
}
