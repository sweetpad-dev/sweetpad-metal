#include <metal_stdlib>
using namespace metal;

constant bool enable [[function_constant(7)]];
constant int delta [[function_constant(301)]];
constant float unused [[function_constant(0)]];
constant int choice = is_function_constant_defined(delta) ? delta : -4;

kernel void required(device int *value [[buffer(0)]]) {
    if (enable) *value += choice;
}

kernel void optional(device int *value [[buffer(0)]]) {
    *value += choice;
}
