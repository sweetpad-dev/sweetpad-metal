#include <metal_stdlib>
using namespace metal;

#if defined(MULTISAMPLE)
kernel void inspect(texture2d_ms<float, access::read> tex [[texture(0)]],
                    sampler edge [[sampler(0)]], device float4 *out [[buffer(0)]]) {
    out[0] = tex.read(edge, int2(0), 0u);
}
#else
kernel void inspect(texture2d<float, access::TEX_ACCESS> tex [[texture(0)]],
                    sampler filter [[sampler(0)]], device float4 *out [[buffer(0)]]) {
#if defined(OP_SAMPLE)
    out[0] = tex.sample(filter, float2(0.5f));
#elif defined(OP_READ)
    out[0] = tex.read(uint2(0));
#elif defined(OP_WRITE)
    tex.write(float4(1), uint2(0));
#else
#error Select a texture operation
#endif
}
#endif
