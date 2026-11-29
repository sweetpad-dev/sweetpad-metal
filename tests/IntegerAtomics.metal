#include <metal_stdlib>
using namespace metal;

// Use the existing two-buffer atomic observer. Ten words hold the results
// and the observer checks the untouched eleventh word after GPU execution.
kernel void floatAtomics(device atomic_int *state [[buffer(0)]], device uint *out [[buffer(1)]]) {
    volatile device atomic_int *p = state;
    atomic_store_explicit(p, -5, memory_order_relaxed);
    out[0] = uint(atomic_fetch_min_explicit(p, -9, memory_order_relaxed));
    out[1] = uint(atomic_fetch_max_explicit(p, 3, memory_order_relaxed));
    int expected = 17;
    out[2] = atomic_compare_exchange_weak_explicit(p, &expected, 11, memory_order_relaxed, memory_order_relaxed);
    out[3] = uint(expected);
    while (!atomic_compare_exchange_weak_explicit(p, &expected, 11, memory_order_relaxed, memory_order_relaxed)) {}
    out[4] = uint(atomic_fetch_xor_explicit(p, 12, memory_order_relaxed));
    threadgroup atomic_uint shared;
    atomic_store_explicit(&shared, 0x80000003u, memory_order_relaxed);
    threadgroup_barrier(mem_flags::mem_threadgroup);
    out[5] = atomic_fetch_min_explicit(&shared, 10u, memory_order_relaxed);
    out[6] = atomic_fetch_or_explicit(&shared, 17u, memory_order_relaxed);
    out[7] = atomic_fetch_and_explicit(&shared, 15u, memory_order_relaxed);
    out[8] = atomic_exchange_explicit(&shared, 22u, memory_order_relaxed);
    out[9] = uint(atomic_load_explicit(p, memory_order_relaxed)) + atomic_load_explicit(&shared, memory_order_relaxed);
}
