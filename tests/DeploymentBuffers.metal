#include <metal_stdlib>
using namespace metal;
struct Inputs {
    device const float *values [[id(0)]];
    texture2d<float, access::read> image [[id(1)]];
};
kernel void direct_buf(constant float &bias [[buffer(0)]],
                       device float *out [[buffer(1)]],
                       device const float *src [[buffer(2)]],
                       uint i [[thread_position_in_grid]]) {
    out[i] = bias + src[i];
}
kernel void indirect_buf(constant Inputs &args [[buffer(3)]],
                         device float *out [[buffer(1)]],
                         uint i [[thread_position_in_grid]]) {
    out[i] = args.values[i] + args.image.read(uint2(i, 0)).x;
}
