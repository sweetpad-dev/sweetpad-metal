#include <metal_stdlib>
using namespace metal;

static uint fold(initializer_list<uint> values) {
    uint sum = 0;
    for (auto lane = values.begin(); lane != values.end(); ++lane)
        sum = 2 * sum + *lane;
    return sum + 10 * values.size();
}

kernel void listValues(constant uint4 &source [[buffer(0)]], device uint *out [[buffer(1)]]) {
    out[0] = fold({});
    out[1] = fold({source.y});
    out[2] = fold({source.x, source.y, source.z, source.w});
}
