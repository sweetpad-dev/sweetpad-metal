"""Adapt stock Clang's scalar calls to AIR's four-column ray-query transform results."""
import re


def transform_columns(ir):
    if "__sp_ray_get_" not in ir:
        return ir
    vector = "<3 x float>"
    matrix = "{ " + ", ".join([vector] * 4) + " }"
    pattern = (r"^declare [^\n]*?<3 x float> @__sp_ray_(get_(?:candidate|committed)_(?:object_to_world|world_to_object)_transform)_([0-3])"
               r"\(%struct\._intersection_query_t\*[^)\n]*\)[^\n]*$")
    declarations = set()

    def lower(match):
        name, column = match.groups()
        operation = "air." + name + "_intersection_query.instancing.triangle_data"
        handle = "%struct._intersection_query_t*"
        declarations.add(f"declare {matrix} @{operation}({handle} nocapture readonly) nounwind readonly argmemonly")
        return (f"define internal {vector} @__sp_ray_{name}_{column}({handle} %query) alwaysinline {{\n"
                f"  %m = call {matrix} @{operation}({handle} %query)\n"
                f"  %v = extractvalue {matrix} %m, {column}\n  ret {vector} %v\n}}")

    ir = re.sub(pattern, lower, ir, flags=re.M)
    return ir + "\n" + "\n".join(sorted(declarations)) + "\n"
