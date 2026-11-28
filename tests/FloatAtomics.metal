#include <metal_stdlib>
using namespace metal;

kernel void floatAtomics(device atomic_float *state [[buffer(0)]], device uint *out [[buffer(1)]]) {
    volatile device atomic_float *p = state;
    atomic_store_explicit(p, 0.0f, memory_order_relaxed);
    float expected = __builtin_bit_cast(float, 0x80000000u);
    out[0] = atomic_compare_exchange_weak_explicit(p, &expected, 9.0f, memory_order_relaxed, memory_order_relaxed);
    out[1] = __builtin_bit_cast(uint, expected);
    atomic_store_explicit(p, 2.5f, memory_order_relaxed);
    out[2] = uint(4 * atomic_fetch_add_explicit(p, 1.5f, memory_order_relaxed));
    out[3] = uint(4 * atomic_fetch_sub_explicit(p, 0.75f, memory_order_relaxed));
    expected = 3.25f;
    while (!atomic_compare_exchange_weak_explicit(p, &expected, 7.5f, memory_order_relaxed, memory_order_relaxed)) {}
    out[4] = uint(4 * atomic_exchange_explicit(p, 5.5f, memory_order_relaxed));
    out[5] = uint(4 * atomic_load_explicit(p, memory_order_relaxed));
#if __METAL_VERSION__ >= 410
    threadgroup atomic_float groupValue;
    atomic_store_explicit(&groupValue, 1.5f, memory_order_relaxed);
    out[6] = uint(4 * atomic_fetch_add_explicit(&groupValue, 0.75f, memory_order_relaxed));
    out[7] = uint(4 * atomic_fetch_sub_explicit(&groupValue, 0.25f, memory_order_relaxed));
    expected = 2.0f;
    while (!atomic_compare_exchange_weak_explicit(&groupValue, &expected, 3.5f, memory_order_relaxed, memory_order_relaxed)) {}
    out[8] = uint(4 * atomic_exchange_explicit(&groupValue, 6.0f, memory_order_relaxed));
    out[9] = uint(4 * atomic_load_explicit(&groupValue, memory_order_relaxed));
#endif
}
