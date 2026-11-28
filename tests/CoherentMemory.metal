#include <metal_stdlib>
using namespace metal;

kernel void coherentTransfer(device uint *out [[buffer(0)]],
                             coherent device float3 *vectors [[buffer(2)]],
                             device coherent(device) bool *flag [[buffer(3)]],
                             texture2d<float, access::read_write, memory_coherence_device> image [[texture(1)]]) {
    float3 before = vectors[0];
    vectors[1] = before + float3(1, 2, 3);
    float4 texel = image.read(ushort2(0));
    image.write(float4(vectors[1], texel.x), ushort2(1, 0));
    out[0] = *flag;
    *flag = !*flag;
}
