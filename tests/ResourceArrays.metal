#include <metal_stdlib>
using namespace metal;

struct Resources {
    array<texture2d<float>, 2> images [[id(1)]];
    array<sampler, 2> samplers [[id(3)]];
    constant uint *offsets [[id(6)]][2];
};

kernel void readArrays(array<texture2d<float, access::read>, 2> direct [[texture(2)]],
                       constant Resources &table [[buffer(3)]],
                       device uint *out [[buffer(1)]], uint index [[thread_position_in_grid]]) {
    uint pixel = uint(direct[index].read(uint2(0)).x * 255.0f + 0.5f);
    uint sampled = uint(table.images[index].sample(table.samplers[1-index], float2(0.5f), level(0)).x * 255.0f + 0.5f);
    out[index] = pixel + sampled + table.offsets[index][0];
}
