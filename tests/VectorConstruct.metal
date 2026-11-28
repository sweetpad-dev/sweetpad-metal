#include <metal_stdlib>
using namespace metal;

template<class T, class S> T convertLanes(S value) { return T(value); }
template<class T> vec<T, 4> join(vec<T, 2> a, vec<T, 2> b) { return vec<T, 4>(a, b.yx); }
template<class T> vec<T, 4> fill(vec<T, 2> a, T b) { return vec<T, 4>(a, b); }

kernel void convertVectors(const device float *in [[buffer(0)]], device uint *out [[buffer(1)]]) {
    float3 v = float3(in[0], in[1], in[2]);
    half3 narrowed = convertLanes<half3>(v);
    float3 widened = convertLanes<float3>(narrowed);
    uint3 integers = convertLanes<uint3>(float3(v.x * 3, -v.y * 2, v.z / 1000));
    out[0] = as_type<ushort>(narrowed.x);
    out[1] = as_type<ushort>(narrowed.y);
    out[2] = as_type<ushort>(narrowed.z);
    out[3] = as_type<uint>(widened.x);
    out[4] = as_type<uint>(widened.y);
    out[5] = integers.x;
    out[6] = integers.y;
    out[7] = integers.z;
    uint4 combined = join(integers.xy, integers.yz);
    uint4 padded = fill(integers.xy, integers.z);
    for (uint i = 0; i < 4; ++i) {
        out[8+i] = combined[i];
        out[12+i] = padded[i];
    }
}
