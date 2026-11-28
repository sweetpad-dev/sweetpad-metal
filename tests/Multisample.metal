#include <metal_stdlib>
using namespace metal;

kernel void samples(texture2d_ms<float> image [[texture(1)]],
                    texture2d_ms_array<float, access::read> layers [[texture(3)]],
                    device uint *values [[buffer(2)]], uint sample [[thread_position_in_grid]]) {
    if (sample == 0) {
        values[0] = image.get_width();
        values[1] = image.get_height();
        values[2] = layers.get_array_size();
        values[3] = layers.get_num_samples();
    }
    values[4 + sample] = uint(image.read(uint2(1, 0), sample).x * 255.0f + 0.5f);
    values[8 + sample] = uint(layers.read(uint2(0, 1), 1, sample).x * 255.0f + 0.5f);
}
