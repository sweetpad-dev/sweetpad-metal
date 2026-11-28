#include <metal_stdlib>
using namespace metal;

struct PackedRow {
    packed_float3 xyz;
    float last;
};
struct PackedTable {
    PackedRow rows[2];
};

kernel void readPackedRows(const device PackedTable &a [[buffer(0)]],
                           constant PackedTable &b [[buffer(1)]],
                           device uint *out [[buffer(2)]], uint i [[thread_position_in_grid]]) {
    float3 sum = float3(a.rows[i].xyz) + float3(b.rows[1u - i].xyz);
    out[4u * i] = uint(sum.x);
    out[4u * i + 1u] = uint(sum.y);
    out[4u * i + 2u] = uint(sum.z);
    out[4u * i + 3u] = uint(a.rows[i].last + b.rows[1u - i].last);
}
