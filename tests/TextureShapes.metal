#include <metal_stdlib>
using namespace metal;

static uint byteValue(float4 sample) { return uint(sample.r * 255.0f + 0.5f); }

kernel void textureShapes(texture1d<float> line [[texture(0)]], texture3d<float> volume [[texture(1)]],
                          texturecube<float> cube [[texture(2)]], texturecube_array<float> cubes [[texture(3)]],
                          sampler nearest [[sampler(0)]], device uint *out [[buffer(0)]]) {
    out[0] = line.get_width();
    out[1] = byteValue(line.read(ushort(1), ushort(0)));
    out[2] = byteValue(line.sample(nearest, 0.625f));
    out[3] = volume.get_depth(1);
    out[4] = byteValue(volume.read(uint3(1,2,3)));
    out[5] = byteValue(volume.sample(nearest, float3(0.75f,0.25f,0.75f), level(1)));
    out[6] = byteValue(volume.sample(nearest, float3(0.375f), gradient3d(float3(0),float3(0)), int3(1,0,0)));
    out[7] = cube.get_width(1);
    out[8] = byteValue(cube.sample(nearest, float3(-1,0,0), level(1)));
    out[9] = byteValue(cube.sample(nearest, float3(0,1,0), gradientcube(float3(0),float3(0))));
    out[10] = cubes.get_array_size();
    out[11] = byteValue(cubes.read(uint2(0), 2, 1, 1));
    out[12] = byteValue(cubes.sample(nearest, float3(0,0,-1), 1, level(0)));
}
