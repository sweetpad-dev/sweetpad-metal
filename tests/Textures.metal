#include <metal_stdlib>
using namespace metal;

kernel void transfer(texture2d<uint, access::read> src [[texture(2)]],
                     texture2d<uint, access::write> dst [[texture(4)]],
                     texture2d<uint, access::read_write> counters [[texture(1)]],
                     texture2d_array<float> layers [[texture(5)]],
                     texture2d_array<uint, access::write> result [[texture(6)]],
                     sampler nearest [[sampler(3)]],
                     uint2 p [[thread_position_in_grid]]) {
    uint4 dimensions = uint4(src.get_width(1), src.get_height(), src.get_num_mip_levels(), src.get_height(1));
    uint4 value = src.read(p, 1) + dimensions;
    dst.write(value, p);
    counters.write(counters.read(p) + value.x, p);
    float sampled = layers.sample(nearest, float2(0.5f), p.x, level(1)).r;
    float other = layers.read(uint2(0), 1u - p.x).r;
    result.write(uint4(uint(sampled + other) + layers.get_array_size()), uint2(0), p.x);
}
