#include <metal_stdlib>
using namespace metal;

kernel void neighbors(device uint *output [[buffer(1)]], uint gid [[thread_position_in_grid]],
                      uint lane [[thread_index_in_threadgroup]]) {
    threadgroup uint values[4];
    values[lane] = 3u * gid + 2u;
    threadgroup_barrier(mem_flags::mem_threadgroup);
    output[gid] = values[(lane + 1u) % 4u];
}
