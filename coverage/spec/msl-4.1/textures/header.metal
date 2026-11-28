#include <metal_texture>
using namespace metal;

kernel void inspect(texture2d<float, access::read> tex [[texture(0)]],
                    device float4 *out [[buffer(0)]]) {
    out[0] = tex.read(uint2(0));
}
