#include <metal_stdlib>
using namespace metal;

template <typename T> struct Cell {
    T value;
    uint score() const thread { return value + 1; }
    uint score() const device { return value + 2; }
    uint score() const constant { return value + 4; }
    uint score() const threadgroup { return value + 8; }
    device T &element() device { return value; }
};
constant Cell<uint> seed = {5};
kernel void increment(device Cell<uint> *cells [[buffer(0)]],
                      uint index [[thread_position_in_grid]]) {
    Cell<uint> local = {index};
    cells[index].element() = cells[index].score() + local.score() + seed.score();
}
