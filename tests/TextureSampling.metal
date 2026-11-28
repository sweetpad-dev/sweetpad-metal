#include <metal_stdlib>
using namespace metal;
kernel void sampleChannels(texture2d<float> source [[texture(0)]], sampler s [[sampler(0)]],
                           texture2d<float, access::read_write> state [[texture(1)]], device uint *out [[buffer(0)]]) {
    const float2 uv(0.5);
    float4 red = source.gather(s, uv);
    float4 alpha = source.gather(s, uv, int2(0), component::w);
    for (uint i=0; i<4; ++i) { out[i]=uint(red[i]); out[4+i]=uint(alpha[i]); }
    state.write(float4(3,5,7,11),uint2(1,0));
    state.fence();
    float4 after=state.read(uint2(1,0));
    out[8]=uint(after.x+after.y+after.z+after.w);
    out[9]=uint(source.gather(s, uv, int2(0), component::y).x);
    out[10]=uint(source.gather(s, uv, int2(0), component::z).x);
}
