#include <metal_new>
#include <metal_stdlib>
using namespace metal;

struct Number {
    uint value;
    Number(uint x) : value(x + 1u) {}
#if __METAL_VERSION__ >= 410
    Number(uint x) device : value(x + 2u) {}
#endif
};

kernel void language(device uint *words [[buffer(0)]], uint i [[thread_position_in_grid]]) {
    uint input = words[i];
    device Number *slot = reinterpret_cast<device Number *>(words + i);
    new (slot) Number(input);
    uint first = words[i];
    device Number *second = new (slot) device Number(input);
    uint pair[2];
    new (pair) uint[2]{first, second->value};
    words[i] = pair[0] + 2u * pair[1];
}
