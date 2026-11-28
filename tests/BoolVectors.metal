#include <metal_stdlib>
using namespace metal;

struct Flags { bool2 xy; bool3 xyz; bool4 xyzw; };

kernel void booleanLanes(device Flags &stored [[buffer(0)]], device uint *out [[buffer(1)]],
                         constant int4 &source [[buffer(2)]]) {
    const bool2 two = bool2(source.xy);
    const bool3 three = bool3(source.xyz);
    const bool4 four = bool4(source);
    stored.xy = two;
    stored.xyz = three;
    stored.xyzw = four;
    stored.xyzw.y = !four.w;
    out[0] = sizeof(bool2);
    out[1] = sizeof(bool3);
    out[2] = sizeof(bool4);
    out[3] = alignof(bool4);
    out[4] = all(two);
    out[5] = any(!four);
    const short4 bits = short4(four);
    out[6] = 8 * bits.x + 4 * bits.y + 2 * bits.z + bits.w;
    const uint4 selected = select(uint4(2,3,5,7), uint4(11,13,17,19), four);
    out[7] = selected.x + selected.y + selected.z + selected.w;
}
