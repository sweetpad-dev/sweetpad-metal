#include <metal_stdlib>
using namespace metal;

constant signed long offset [[function_constant(9)]];
constant unsigned long mask [[function_constant(23)]];
constant uint2 lanes [[function_constant(31)]];
struct Settings { long offset; ulong mask; };
constant Settings settings = Settings{
    is_function_constant_defined(offset) ? offset : -3l,
    is_function_constant_defined(mask) ? mask : 0x10000000aul
};

kernel void readSettings(device ulong *out [[buffer(0)]]) {
    Settings local = settings;
    out[0] = ulong(local.offset + 17l);
    out[1] = local.mask;
    uint2 vector = is_function_constant_defined(lanes) ? lanes : uint2(13, 7);
    out[2] = vector.x;
    out[3] = vector.y;
}
