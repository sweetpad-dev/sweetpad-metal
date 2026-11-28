#include <metal_stdlib>
using namespace metal;

template<class T> [[clang::optnone]] static T upper(T x, T y) {
    return mulhi(x, y);
}
kernel void highMultiply(const device uint *input [[buffer(0)]], device uint *out [[buffer(1)]]) {
    uint x = input[0], y = input[1];
    out[0] = upper(x, y);
    out[1] = uint(upper(int(x), int(y)));
    uint2 pair = upper(uint2(x, 0x80000000u), uint2(y, 4));
    out[2] = pair.x;
    out[3] = pair.y;
    out[4] = uint(upper(ulong(long(int(x))), ulong(y)));
    out[5] = uint(upper(long(int(x)), long(y)));
}
