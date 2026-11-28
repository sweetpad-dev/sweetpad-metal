#include <metal_texture>
using namespace metal;
#if __has_cpp_attribute(buffer) != 2 || __has_cpp_attribute(texture) != 2 || __has_cpp_attribute(sampler) != 2
#error Metal resource binding attributes must advertise the Xcode feature-test revision
#endif

#if defined(CHECK_ACCESS)
kernel void accessProbe(texture2d<float, access::MODE> t [[texture(1)]],
                        sampler s [[sampler(2)]], device float4 *out [[buffer(3)]]) {
#if defined(SAMPLE)
    *out = t.sample(s, float2(0.5f));
#elif defined(READ)
    *out = t.read(uint2(1));
#else
    t.write(float4(1), uint2(1));
#endif
}
#else
kernel void nativeReads(texture2d<float> t [[texture(1)]], texture2d_ms<float> ms [[texture(2)]],
                        texture2d_ms_array<float> layers [[texture(3)]], sampler s [[sampler(4)]],
                        device float4 *out [[buffer(5)]], constant uint &i [[buffer(6)]]) {
    out[0] = t.read(uint2(i)) + t.read(ushort2(i));
    out[1] = ms.read(ushort2(i), ushort(i));
    out[2] = layers.read(ushort2(i), ushort(1), ushort(i));
#ifdef ADDRESSED
    out[3] = ms.read(s, int2(-1, 0), i);
    out[4] = layers.read(s, int2(0, -1), 1, i);
#endif
}
#endif
