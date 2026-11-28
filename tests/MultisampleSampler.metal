#include <metal_texture>
using namespace metal;

kernel void readAddressedSamples(texture2d_ms<float> image [[texture(1)]],
                                 texture2d_ms_array<float> layers [[texture(3)]],
                                 sampler edge [[sampler(0)]], sampler zero [[sampler(1)]],
                                 device uint *out [[buffer(2)]], uint sample [[thread_position_in_grid]]) {
    out[sample] = uint(image.read(edge, int2(-3, 0), sample).r * 255.0f + 0.5f);
    out[4 + sample] = uint(image.read(zero, int2(-3, 0), sample).r * 255.0f + 0.5f);
    out[8 + sample] = uint(layers.read(edge, int2(0, 5), 1, sample).r * 255.0f + 0.5f);
}
