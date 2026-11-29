#include <metal_stdlib>
using namespace metal;

// The texture-atomics observer initializes the two R32Uint texels to 17 and 5
// and reads back the entire output buffer and the neighboring textures.
#ifndef TEXEL
kernel void updateTexels(texture2d<uint, access::read_write> t [[texture(2)]],
                         device uint *words [[buffer(4)]]) {
    uint4 a = t.read(uint2(0));
    uint4 b = t.read(ushort2(1, 0));
    t.write(uint4(a.x * 3u + b.x), ushort2(1, 0));
    t.fence();
    uint4 changed = t.read(uint2(1, 0));
    words[0] = a.x;
    words[1] = b.x;
    words[2] = changed.x;
    words[3] = a.w;
}
#else
kernel void channels(texture2d<TEXEL> sampleImage [[texture(0)]], sampler nearest [[sampler(0)]],
                     texture2d<TEXEL, access::read_write> state [[texture(1)]],
                     device vec<TEXEL, 4> *out [[buffer(0)]], uint2 i [[thread_position_in_grid]]) {
    const float2 uv = (float2(i) + 0.5f) * 0.25f;
    out[0] = sampleImage.sample(nearest, uv);
    out[1] = sampleImage.sample(nearest, uv, gradient2d(float2(0.25f, 0), float2(0, 0.25f)));
    out[2] = sampleImage.gather(nearest, uv, int2(0), component::z);
    out[3] = state.read(i);
    out[4] = state.read(ushort2(i));
    state.write(out[0], i);
    state.write(out[1], ushort2(i));
}
#endif
