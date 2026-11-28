#include <metal_stdlib>
using namespace metal;

struct Word { uint value; };
struct Pair { uint first; uint second; };
struct Bindings {
    texture2d<float, access::read> image [[id(0)]];
    const device Word *records [[id(1)]][2];
};

kernel void readViews(constant Bindings &bindings [[buffer(0)]],
                      device uint *out [[buffer(1)]], constant uint &view [[buffer(2)]]) {
    constant auto &alternate = reinterpret_cast<constant texture2d<uint, access::read> &>(bindings.image);
    constant auto &pairs = reinterpret_cast<constant Pair *constant (&)[2]>(bindings.records);
    if (view == 0)
        out[0] = uint(4 * bindings.image.read(uint2(0)).x);
    else
        out[0] = alternate.read(uint2(0)).y;
    out[1] = bindings.records[view]->value;
    out[2] = pairs[view]->second;
}
