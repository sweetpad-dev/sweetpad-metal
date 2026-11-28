#include <metal_stdlib>
using namespace metal;

kernel void depthFaces(depthcube<float> cube [[texture(0)]], depthcube_array<float> cubes [[texture(1)]],
                       sampler nearest [[sampler(0)]], sampler compare [[sampler(1)]],
                       device uint *out [[buffer(0)]]) {
    const float3 nx = float3(-1, 0, 0), pz = float3(0, 0, 1);
    const gradientcube grad = gradientcube(float3(0), float3(0));
    out[0] = uint(cube.sample(nearest, nx, level(0)) * 16);
    out[1] = uint(cubes.sample(nearest, pz, 1, grad) * 16);
    out[2] = uint(cubes.sample_compare(compare, pz, 0, 0.5f, level(0)));
    out[3] = uint(cubes.sample_compare(compare, pz, 1, 0.5f, grad));
    const float4 gathered = cube.gather_compare(compare, nx, 0.0625f);
    out[4] = uint(dot(gathered, float4(1, 2, 4, 8)));
}
