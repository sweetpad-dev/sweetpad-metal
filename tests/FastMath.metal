#include <metal_stdlib>
using namespace metal;

kernel void fastFunctions(const device float *input [[buffer(0)]], device uint *out [[buffer(1)]]) {
    float3 n = fast::normalize(float3(input[0], input[1], input[2]));
    float3 c = fast::clamp(n * 10.0f, 1.0f, 7.0f);
    out[0] = uint(n.x * 100.0f + 0.5f);
    out[1] = uint(n.y * 100.0f + 0.5f);
    out[2] = uint(c.x + 0.5f);
    out[3] = uint(c.y + c.z + 0.5f);
    float x = input[3];
    out[4] = uint(fast::atan2(x, x) * 100.0f + 0.5f);
    out[5] = uint(fast::sinh(x) * 100.0f + 0.5f);
    out[6] = uint(fast::cosh(x) * 100.0f + 0.5f);
    out[7] = uint(fast::tanh(x) * 100.0f + 0.5f);
}
