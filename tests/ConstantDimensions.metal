#include <metal_stdlib>
using namespace metal;

constant uint rows = 2;
constant uint columns = rows + 1;
struct Grid {
    uint samples[rows][columns];
    uint bias;
};

kernel void gridAt(constant Grid &grid [[buffer(0)]], device uint *out [[buffer(1)]],
                   uint row [[thread_position_in_grid]]) {
    out[row] = grid.samples[row][columns - 1] + grid.bias;
}
