#include <metal_stdlib>
using namespace metal;

kernel void dispatchRegion(device uint *out [[buffer(0)]],
                           uint3 start [[grid_origin]], uint3 extent [[grid_size]]) {
    out[0] = start.x;
    out[1] = start.y;
    out[2] = start.z;
    out[3] = extent.x;
    out[4] = extent.y;
    out[5] = extent.z;
}
