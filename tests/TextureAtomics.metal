#include <metal_stdlib>
using namespace metal;

kernel void updateTexels(texture2d<uint, access::read_write> tex [[texture(2)]],
                         texture2d_array<int, access::read_write> layers [[texture(3)]],
                         volatile device uint *output [[buffer(4)]]) {
    uint2 p = uint2(1, 0);
#if __METAL_VERSION__ >= 310
    output[0] = tex.atomic_fetch_add(p, 4u).x;
    output[1] = tex.atomic_fetch_or(p, 2u).x;
    uint4 expected = uint4(100u);
    output[2] = tex.atomic_compare_exchange_weak(p, &expected, 99u);
    output[3] = expected.x;
    while (!tex.atomic_compare_exchange_weak(p, &expected, 42u)) {}
    output[4] = tex.atomic_fetch_max(p, 1u).x;
    output[5] = uint(layers.atomic_fetch_min(p, 1u, -7).x);
    output[6] = uint(layers.atomic_fetch_add(p, 1u, 19).x);
#else
    // The pre-3.1 path only uses ordinary texture operations.
    output[0] = tex.read(p).x;
    output[1] = uint(layers.read(p, 1).x);
#endif
}
