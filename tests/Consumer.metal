#include <metal_stdlib>
#include <metal_raytracing>
using namespace metal;

fragment float4 clipColor() { return float4(1, 0, 0, 1); }
fragment float4 sampleColor(uint sample [[sample_id]], constant uint &base [[buffer(0)]]) {
    return float4(float(base + sample + 1) / 255.0f, 0, 0, 1);
}
using namespace metal::raytracing;

struct KhronosVertex {
    float4 position [[position]];
    float4 accum [[user(locn0)]];
};
vertex KhronosVertex khronosVertices(uint i [[vertex_id]]) {
    const float2 p[] = {float2(-1, -1), float2(3, -1), float2(-1, 3)};
    return {float4(p[i], 0, 1), float4(0.25, 0.5, 0.75, 1)};
}
struct CopiedVertex { float4 color [[user(locn1)]]; };
struct ComparisonVertex {
    float4 position [[position]];
    float a [[user(locn0)]], b [[user(locn1)]];
    float4 va [[user(locn2)]], vb [[user(locn3)]];
};
vertex ComparisonVertex comparisonVertices(uint i [[vertex_id]]) {
    const float2 p[] = {float2(-1,-1), float2(3,-1), float2(-1,3)};
    return {float4(p[i],0,1), 2, 1, float4(0,-2,3,4), float4(0,5,3,1)};
}
struct WideComparisonVertex {
    float4 position [[position]];
    float2 a [[user(locn2)]], b [[user(locn3)]];
    float3 c [[user(locn4)]], d [[user(locn5)]];
    float4 e [[user(locn6)]], f [[user(locn7)]];
};
vertex WideComparisonVertex wideComparisonVertices(uint i [[vertex_id]]) {
    const float2 p[] = {float2(-1,-1), float2(3,-1), float2(-1,3)};
    return {float4(p[i],0,1), float2(1), float2(2), float3(3), float3(4), float4(5), float4(6)};
}
fragment float4 addressColor(KhronosVertex in [[stage_in]]) { return in.accum; }
struct ScalarVertex { float value [[user(locn0)]]; };
struct InverseOutput {
    float3 normal [[user(locn0)]], degrees [[user(locn1)]], radians [[user(locn2)]];
    int2 lsb [[user(locn3), flat]], msb [[user(locn4), flat]];
};
fragment uint4 inverseVaryings(InverseOutput in [[stage_in]]) {
    return uint4(round(in.normal.z*8), round(in.degrees.x), round(in.radians.y*100),
                 8*in.lsb.x + in.msb.y);
}
fragment float4 addressScalarColor(ScalarVertex in [[stage_in]]) { return float4(in.value, 0, 0, 1); }
struct ArrayIndexVertex { float4 position [[position]]; int index [[user(locn0), flat]]; };
static ArrayIndexVertex selectedArrayIndex(uint i, int index) {
    const float2 p[] = {float2(-1,-1), float2(3,-1), float2(-1,3)};
    return {float4(p[i], 0, 1), index};
}
vertex ArrayIndexVertex arrayIndexVertex(uint i [[vertex_id]]) {
    return selectedArrayIndex(i, 0);
}
vertex ArrayIndexVertex bufferIndexVertex(uint i [[vertex_id]], constant int &index [[buffer(0)]]) {
    return selectedArrayIndex(i, index);
}
struct GatherVertex { float4 position [[position]]; float2 uv [[user(locn0)]]; float2 reference [[user(locn1)]]; };
vertex GatherVertex gatherVertex(uint i [[vertex_id]], constant float &reference [[buffer(0)]]) {
    const float2 p[] = {float2(-1,-1), float2(3,-1), float2(-1,3)};
    return {float4(p[i], 0, 1), float2(0.5), float2(reference, 0)};
}
struct ArrayGatherVertex { float4 position [[position]]; float3 uvLayer [[user(locn0)]]; };
vertex ArrayGatherVertex arrayGatherVertex(uint i [[vertex_id]]) {
    const float2 p[] = {float2(-1,-1), float2(3,-1), float2(-1,3)};
    return {float4(p[i],0,1), float3(0.5,0.5,1)};
}
struct NumericVertex { float4 position [[position]]; float4 value [[user(locn0)]]; };
vertex NumericVertex rayVertex(uint i [[vertex_id]], constant float4 &v [[buffer(0)]]) {
    const float2 p[] = {float2(-1,-1), float2(3,-1), float2(-1,3)};
    return {float4(p[i],0,1),v};
}
struct RayDescriptorVertex { float4 position [[position]]; uint index [[user(locn0), flat]]; };
vertex RayDescriptorVertex rayDescriptorVertex(uint i [[vertex_id]]) {
    const float2 p[] = {float2(-1,-1), float2(3,-1), float2(-1,3)};
    return {float4(p[i],0,1),0};
}
vertex NumericVertex derivativeVertex(uint i [[vertex_id]], constant float &base [[buffer(0)]]) {
    const float2 p[] = {float2(-1,-1), float2(3,-1), float2(-1,3)};
    float2 v=p[i];
    return {float4(v,0,1), float4(v.x*0.25f+0.5f,base+v.y*0.5f,v.x-v.y,v.x+2*v.y)};
}
struct HalfVertex { float4 p [[position]]; half a [[user(locn0)]], b [[user(locn1)]]; half3 v [[user(locn2)]]; };
vertex HalfVertex halfMathVertex(uint i [[vertex_id]]) {
    const float2 p[] = {float2(-1,-1), float2(3,-1), float2(-1,3)};
    return {float4(p[i],0,1),half(1),half(2),half3(1)};
}
struct SignVaryings {
    float4 f4 [[user(locn0)]]; float3 f3 [[user(locn1)]]; float2 f2 [[user(locn2)]]; float f [[user(locn3)]];
    int4 i4 [[user(locn4),flat]]; int3 i3 [[user(locn5),flat]]; int2 i2 [[user(locn6),flat]]; int i [[user(locn7),flat]];
};
static uint trits(int4 a) { return uint(dot(float4(a+1),float4(27,9,3,1))); }
fragment uint4 signVaryings(SignVaryings v [[stage_in]]) {
    return uint4(trits(int4(v.f4)), 9*trits(int4(float4(v.f3,v.f)))+uint(3*int(v.f2.x+1)+int(v.f2.y+1)),
                 trits(v.i4), 9*trits(int4(v.i3,v.i))+uint(3*(v.i2.x+1)+v.i2.y+1));
}
fragment float4 copiedColor(CopiedVertex in [[stage_in]]) { return in.color; }

struct InterpolationVertex {
    float4 p [[position]];
    float2 v0 [[user(locn0)]];
    float2 v1 [[user(locn1)]];
    float3 v2 [[user(locn2)]];
    float4 v3 [[user(locn3)]];
    float v4 [[user(locn4)]];
    float v5 [[user(locn5)]];
    float v6 [[user(locn6)]];
};
static float4 interpolationPosition(uint i) {
    const float2 xy[] = {float2(-1,-1), float2(2,-1), float2(-1,2)};
    const float w[] = {1,2,4};
    return float4(xy[i] * w[i], 0, w[i]);
}
vertex InterpolationVertex interpolationVertices(uint i [[vertex_id]]) {
    const float varying[] = {0,1,0.25};
    float t = varying[i];
    return {interpolationPosition(i), float2(t * 0.25,0), float2(0,t * 0.5),
            float3(t,t * 0.5,0), float4(0,0,0,0.25 + t * 0.25), t * 0.25, t * 0.125, 0.0625};
}
struct PullVertex { float4 p [[position]]; float4 first [[user(locn0)]]; float4 second [[user(locn1)]]; };
vertex PullVertex pullVertices(uint i [[vertex_id]]) {
    const float4 data[] = {float4(0,1,0,0.5),float4(1,0,0.25,0),float4(0,0.5,1,0.25)};
    return {interpolationPosition(i), data[i] * 0.375, data[i].wzyx * 0.25};
}

// Callbacks are supplied by the library under test. Only these consumers use Xcode.
using Transform = uint(uint);
kernel void apply(visible_function_table<Transform> table [[buffer(0)]],
                  device uint *values [[buffer(1)]], uint i [[thread_position_in_grid]]) {
    values[i] = table[0](values[i]);
}

kernel void trace(primitive_acceleration_structure scene [[buffer(0)]],
                  intersection_function_table<triangle_data> callbacks [[buffer(1)]],
                  device uint *hits [[buffer(2)]], uint i [[thread_position_in_grid]]) {
    ray r;
    r.origin = float3(i ? 0.8f : 0.2f, 0.1f, 1.0f);
    r.direction = float3(0, 0, -1);
    r.min_distance = 0;
    r.max_distance = 2;
    intersector<triangle_data> query;
    auto hit = query.intersect(r, scene, callbacks);
    hits[i] = hit.type == intersection_type::triangle;
}

struct TileValue { half value [[raster_order_group(0)]]; };
kernel void readTile(imageblock<TileValue, imageblock_layout_explicit> tile,
                     device float *values [[buffer(0)]], ushort2 p [[thread_position_in_threadgroup]]) {
    values[p.y * 16 + p.x] = tile.data(p)->value;
}
