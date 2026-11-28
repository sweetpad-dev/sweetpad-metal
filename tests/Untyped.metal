#include <metal_stdlib>
using namespace metal;

kernel void copy_word(constant void *input [[buffer(2)]],
                      device void *output [[buffer(4)]],
                      const device void *offsets [[buffer(7)]],
                      uint tid [[thread_position_in_grid]]) {
    reinterpret_cast<device uint *>(output)[tid + 1] =
        reinterpret_cast<constant uint *>(input)[tid] + reinterpret_cast<const device uint *>(offsets)[tid] + 7u;
}
