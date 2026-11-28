#include <metal_stdlib>
using namespace metal;

enum { secondarySource = 1 };
struct RasterOutputs {
    float4 primary [[color(0)]];
    float4 secondary [[color(0), index(secondarySource)]];
    ushort reference [[stencil]];
};

fragment RasterOutputs rasterOutputs(constant float4 &source [[buffer(3)]]) {
    RasterOutputs out;
    out.primary = source;
    out.secondary = float4(0.5f, 0.25f, 2.0f, 0.75f);
    out.reference = ushort(source.x * 84.0f);
    return out;
}
