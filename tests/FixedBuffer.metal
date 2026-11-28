#include <metal_stdlib>
using namespace metal;

template<class Element, size_t Count> struct Slots {
    Element contents[Count ? Count : 1];
    device Element &operator[](uint i) device { return contents[i]; }
};
struct Block { uint sequence; Slots<float,2> weights; Slots<Slots<uint,2>,3> grid; };

kernel void fixed(device Block *out [[buffer(28)]], uint i [[thread_position_in_grid]]) {
    out[i].weights[1] = float(out[i].sequence);
    out[i].grid[2][1] = 17;
}
