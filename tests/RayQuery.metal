#include <metal_stdlib>
#include <metal_raytracing>
using namespace metal;
using namespace metal::raytracing;

kernel void traceInstances(instance_acceleration_structure scene [[buffer(0)]],
                           device float *results [[buffer(1)]], uint lane [[thread_position_in_grid]]) {
    float x = lane == 1 ? 3.5f : lane == 2 ? 8.0f : 2.25f;
    intersection_params params;
    params.force_opacity(forced_opacity::non_opaque);
    intersection_query<instancing, triangle_data> query;
    query.reset(ray(float3(x, 0.25f, 1), float3(0, 0, -1), 0.125f, 2),
                scene, lane == 3 ? 0u : 255u, params);
    device float *out = results + lane * 22;
    out[0] = query.get_ray_min_distance();
    out[1] = query.get_world_space_ray_origin().x;
    out[2] = query.get_world_space_ray_direction().z;
    while (query.next()) {
        intersection_type type = query.get_candidate_intersection_type();
        out[3] = uint(type);
        out[4] = query.get_candidate_instance_id();
        out[5] = query.get_candidate_geometry_id();
        out[6] = query.get_candidate_user_instance_id();
        out[7] = query.get_candidate_ray_direction().z;
        out[8] = query.get_candidate_object_to_world_transform()[3].x;
        out[9] = query.get_candidate_world_to_object_transform()[3].x;
        if (type == intersection_type::triangle) {
            out[10] = query.get_candidate_triangle_distance();
            float2 uv = query.get_candidate_triangle_barycentric_coord();
            out[11] = uv.x;
            out[12] = uv.y;
            query.commit_triangle_intersection();
        } else if (type == intersection_type::bounding_box) {
            out[10] = query.is_candidate_non_opaque_bounding_box();
            query.commit_bounding_box_intersection(0.875f);
        }
        if (lane == 4) { query.abort(); break; }
    }
    intersection_type type = query.get_committed_intersection_type();
    out[13] = uint(type);
    if (type != intersection_type::none) {
        out[14] = query.get_committed_distance();
        out[15] = query.get_committed_primitive_id();
        out[16] = query.get_committed_user_instance_id();
        out[17] = query.get_committed_ray_origin().x;
        out[18] = query.get_committed_object_to_world_transform()[3].x;
        out[19] = query.get_committed_world_to_object_transform()[3].x;
        if (type == intersection_type::triangle) out[20] = query.is_committed_triangle_front_facing();
    }
}
