#include <metal_stdlib>
using namespace metal;

kernel void votes(constant uint *input [[buffer(0)]], device uint *result [[buffer(1)]],
                  uint lane [[thread_index_in_simdgroup]], uint width [[threads_per_simdgroup]]) {
    uint x = input[lane];
    uint flags = uint(simd_all(x != 0)) | (uint(simd_any(x != 0)) << 1) |
                 (uint(quad_all(x != 0)) << 2) | (uint(quad_any(x != 0)) << 3);
    simd_vote mask = simd_ballot(x != 0);
    result[6*lane] = flags;
    result[6*lane+1] = uint((simd_vote::vote_t)mask);
    result[6*lane+2] = simd_shuffle(x, ushort(lane ^ 1u));
    result[6*lane+3] = simd_broadcast_first(x) + simd_broadcast(x, 2);
    result[6*lane+4] = popcount(extract_bits(x, 0, min(lane, 32u)));
    result[6*lane+5] = width;
}
