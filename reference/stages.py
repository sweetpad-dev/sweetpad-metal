"""Lower Metal stage interfaces to AIR. Clang compiles the shader bodies."""

import math
import re
from functools import cache

from msl import Field, primitive, split
from resources import KINDS as TEXTURE_KINDS, array_element, texture_type


LAYOUT = (
    "e-p:64:64:64-i1:8:8-i8:8:8-i16:16:16-i32:32:32-i64:64:64-f32:32:32-f64:64:64-"
    "v16:16:16-v24:32:32-v32:32:32-v48:64:64-v64:64:64-v96:128:128-v128:128:128-"
    "v192:256:256-v256:256:256-v512:512:512-v1024:1024:1024-n8:16:32"
)
GPU_TYPES = r"""
struct _mesh_grid_properties_t;
struct _mesh_t;
using sp_grid = _mesh_grid_properties_t __attribute__((address_space(3))) *;
using sp_mesh = _mesh_t __attribute__((address_space(7))) *;
extern "C" void sp_set_grid(sp_grid, uint3) asm("air.set_threadgroups_per_grid_mesh_properties");
extern "C" void sp_set_position(sp_mesh, uint, float4) asm("air.set_position_mesh");
extern "C" void sp_set_index(sp_mesh, uint, uchar) asm("air.set_index_mesh");
extern "C" void sp_set_count(sp_mesh, uint) asm("air.set_primitive_count_mesh");
using sp_pixel = uchar __attribute__((address_space(4))) *;
extern "C" sp_pixel sp_pixel_data(ushort2, uint, ushort) asm("air.imageblock_data");
namespace metal {
struct mesh_grid_properties {
    sp_grid handle;
    void set_threadgroups_per_grid(uint3 n) const { sp_set_grid(handle, n); }
};
enum class topology { triangle };
template<class V, class P, uint NV, uint NP, topology T> struct mesh {
    sp_mesh handle;
    void set_vertex(uint i, V v) const { sp_write_vertex(handle, i, v); }
    void set_index(uint i, uint value) const { sp_set_index(handle, i, (uchar)value); }
    void set_primitive_count(uint n) const { sp_set_count(handle, n); }
};
enum imageblock_layout { imageblock_layout_explicit };
template<class T, imageblock_layout L> struct imageblock {
    T __attribute__((address_space(4))) *data(ushort2 xy) const {
        return reinterpret_cast<T __attribute__((address_space(4))) *>(sp_pixel_data(xy, 0, 0));
    }
};
}
"""


class Metadata:
    FIRST_NODE = 100000

    def __init__(self):
        self.nodes, self.groups = [], {}

    def node(self, *values):
        ref = f"!{self.FIRST_NODE + len(self.nodes)}"
        self.nodes.append("")
        self.define(ref, *values)
        return ref

    def define(self, ref, *values):
        self.nodes[int(ref[1:]) - self.FIRST_NODE] = f"{ref} = !{{{', '.join(values)}}}"

    def add(self, group, *values):
        self.groups.setdefault(group, []).append(self.node(*values))

    def emit(self):
        return "\n".join(
            [f"!air.{k} = !{{{', '.join(v)}}}" for k, v in self.groups.items()] + self.nodes
        )


def string(value):
    return '!"' + value + '"'


def integer(value):
    return f"i32 {int(value)}"


def raster_order(attrs):
    if "raster_order_group" not in attrs:
        return []
    value = int(attrs["raster_order_group"])
    if not 0 <= value <= 0xffffffff:
        raise ValueError("raster_order_group must be an unsigned 32-bit integer")
    return [string("air.raster_order_group"), integer(value)]


def label(type_name, field=None):
    parts = [string("air.arg_type_name"), string(type_name)]
    if field:
        parts.extend([string("air.arg_name"), string(field)])
    return parts


def exact(attrs, allowed):
    extra = attrs.keys() - allowed
    if extra:
        raise ValueError("unsupported Metal attribute " + ", ".join(sorted(extra)))


def varying(field, element=None):
    annotation = field.attrs.get("user")
    return string(
        "user(" + annotation + ")"
        if annotation
        else f"generated({len(field.name)}{field.name}{primitive(element or field.type)[2]})"
    )


INTERPOLATION = {
    site + "_" + mode: ("air." + site, "air." + mode)
    for site in ("center", "centroid", "sample")
    for mode in ("perspective", "no_perspective")
}
INTERPOLATION["flat"] = ("air.flat",)
PULL = re.compile(r"(?:metal::)?interpolant\s*<\s*((?:half|float)[234]?)\s*,\s*"
                  r"(?:metal::)?interpolation::(perspective|no_perspective)\s*>")


def interpolants(source):
    pairs = sorted(set(PULL.findall(source)))
    if not pairs:
        return ""
    lines = ["struct _interpolant_t;",
             "using sp_interpolant = _interpolant_t __attribute__((address_space(1))) *;",
             "namespace metal { enum class interpolation { perspective, no_perspective };",
             "template<class T, interpolation I> struct interpolant;"]
    for typ, mode in pairs:
        width = typ[-1] if typ[-1].isdigit() else ""
        suffix = ("v" + width if width else "") + ("f16" if typ.startswith("half") else "f32")
        methods = []
        for site, arg in (("center", ""), ("centroid", ""), ("sample", "uint"), ("offset", "float2")):
            name = f"sp_interp_{site}_{mode}_{typ}"
            lines.append(f'{typ} {name}(sp_interpolant{", " + arg if arg else ""}) '
                         f'asm("air.interpolate_{site}_{mode}.{suffix}") __attribute__((pure));')
            methods.append(f'{typ} interpolate_at_{site}({arg + " v" if arg else ""}) const '
                           f'{{ return {name}(handle{", v" if arg else ""}); }}')
        lines.append(f"template<> struct interpolant<{typ}, interpolation::{mode}> {{ "
                     f"sp_interpolant handle; {' '.join(methods)} }};")
    return "\n".join([*lines, "}"]) + "\n"


def interpolation(field):
    qualifiers = field.attrs.keys() & INTERPOLATION.keys()
    if len(qualifiers) > 1:
        raise ValueError("incompatible Metal interpolation qualifiers")
    integer_type = re.fullmatch(r"(?:bool|u?(?:char|short|int|long))[234]?", field.type)
    qualifier = next(iter(qualifiers), "flat" if integer_type else "center_perspective")
    if integer_type and qualifier != "flat":
        raise ValueError(f"type '{field.type}' requires flat interpolation")
    if "barycentric_coord" in field.attrs and qualifier == "flat":
        raise ValueError("barycentric_coord is incompatible with flat interpolation")
    return [string(tag) for tag in INTERPOLATION[qualifier]]


BUILTINS = {
    "vertex_id",
    "instance_id",
    "base_vertex",
    "base_instance",
    "primitive_id",
    "thread_position_in_grid",
    "thread_position_in_threadgroup",
    "thread_index_in_threadgroup",
    "thread_index_in_simdgroup",
    "threads_per_simdgroup",
    "threadgroup_position_in_grid",
    "threads_per_threadgroup",
    "threadgroups_per_grid",
    "barycentric_coord",
    "front_facing",
    "sample_id",
    "sample_mask",
    "render_target_array_index",
    "point_coord",
    "grid_size",
    "grid_origin",
}
VERTEX_IDS = {"vertex_id", "instance_id", "base_vertex", "base_instance"}
THREAD_IDS = {tag for tag in BUILTINS if tag.startswith("thread")}
SIMDGROUP_IDS = {"thread_index_in_simdgroup", "threads_per_simdgroup"}


class Stage:
    def __init__(self, entry, structs, aliases, md, storage_record):
        self.e, self.structs, self.aliases, self.md = entry, structs, aliases, md
        self.storage_record = storage_record
        self.indirect_metadata = {}
        self.inputs, self.outputs, self.extra = [], [], []
        self.parameters, self.cpp_params, self.call, self.body_params = [], [], [], []
        self.output_types, self.values = [], []
        self.parameter_attrs, self.prologue = {}, []
        self.grid_inputs = {}
        self.simdgroup_inputs = set()
        self.special, self.helpers, self.forwards = [], [], []
        exact(entry.attrs, {entry.kind, "max_total_threads_per_threadgroup", "early_fragment_tests"})
        if "early_fragment_tests" in entry.attrs:
            if entry.kind != "fragment":
                raise ValueError("early_fragment_tests requires a fragment function")
            self.extra.append(string("early_fragment_tests"))
        for p in entry.params:
            self.body_params.append(self.parameter(p))
        self.result()
        if entry.kind == "intersection":
            tags = split(entry.attrs["intersection"])
            if tags != ["triangle", "triangle_data"]:
                raise ValueError("only triangle intersections with triangle_data are implemented")
            self.extra.extend(string("air." + t) for t in tags)
        if "max_total_threads_per_threadgroup" in entry.attrs:
            if entry.kind not in {"object", "mesh", "kernel"}:
                raise ValueError("max_total_threads_per_threadgroup requires a threadgroup stage")
            if int(entry.attrs["max_total_threads_per_threadgroup"]) <= 0:
                raise ValueError("max_total_threads_per_threadgroup must be positive")
            self.extra.append(
                md.node(
                    string("air.max_work_group_size"),
                    integer(entry.attrs["max_total_threads_per_threadgroup"]),
                )
            )
        if entry.kind == "stitchable":
            self.stitch()

    def fields(self, name):
        if name not in self.structs:
            raise ValueError(f"unknown Metal structure '{name}'")
        fields = [Field.parse(s, lambda field: self.storage_record(name, field))
                  for s in split(self.structs[name], ";")]
        for f in fields:
            alias = self.aliases.get(f.type, "")
            if "[" in alias:
                base, dims = alias.split("[", 1)
                f.type = base.strip()
                f.dimensions += tuple(map(int, re.findall(r"\d+", dims)))
        return fields

    def concrete_layout(self, shape):
        size, align, fields = shape
        info = []
        for offset, spelling, count, name, nested in fields:
            element_size, _, members = self.concrete_layout(nested) if nested else self.layout(spelling)
            if nested:
                info.extend([string("air.struct_type_info"), self.md.node(*members)])
            info.extend([integer(offset), integer(element_size), integer(count), string(spelling), string(name)])
        return size, align, info

    def layout(self, name):
        if "<" in name:
            return self.concrete_layout(self.storage_record(name))
        if name not in self.structs:
            if name in ("atomic_int", "atomic_uint", "atomic_float"):
                return 4, 4, [integer(0), integer(4), integer(0), string(name[7:]), string("__s")]
            matrix = re.fullmatch(r"(float|half)([234])x([234])", name)
            if matrix:
                column = primitive(matrix[1] + matrix[3])[1]
                return int(matrix[2]) * column, column, []
            packed = re.fullmatch(r"packed_([a-z]+)([234])", name)
            if packed:
                scalar = primitive(packed[1])[1]
                return scalar * int(packed[2]), scalar, []
            size = primitive(name)[1]
            return size, size, []
        offset, alignment, info = 0, 1, []
        for field in self.fields(name):
            exact(field.attrs, {"raster_order_group", "position", "user"})
            if field.attrs.get("raster_order_group", "0") != "0":
                raise ValueError("only raster order group zero is implemented")
            size, align, nested = self.layout(field.type)
            offset = (offset + align - 1) // align * align
            if nested or field.type in self.structs:
                info.extend([string("air.struct_type_info"), self.md.node(*nested)])
            info.extend(
                [
                    integer(offset),
                    integer(size),
                    integer(math.prod(field.dimensions) if field.dimensions else 0),
                    string(
                        "metal::_atomic" if field.type in {"atomic_uint", "atomic_int", "atomic_float"} else
                        field.type.partition("<")[0] if nested else field.type
                    ),
                    string(field.name),
                ]
            )
            offset += size * math.prod(field.dimensions)
            alignment = max(alignment, align)
        return max(1, (offset + alignment - 1) // alignment * alignment), alignment, info

    @cache
    def argument_fields(self, name):
        if name in self.structs:
            return self.fields(name)
        fields = []
        for _, typ, count, field, _ in self.storage_record(name)[2]:
            typ = typ.replace("enum ", "")
            typ = re.sub(r"\b(?:__global|__constant)\b", lambda m: "device" if m[0] == "__global" else "constant", typ)
            fields.append(Field(typ.removeprefix("metal::"), field, {}, (count,) if count else ()))
        return fields

    def value_record(self, typ):
        return typ in self.structs or "<" in typ and typ.partition("<")[0] not in TEXTURE_KINDS

    @cache
    def is_indirect(self, name):
        for field in self.argument_fields(name):
            typ, _ = array_element(field.type.removeprefix("metal::"))
            if ("id" in field.attrs or typ.endswith("*") or typ == "sampler"
                    or typ.partition("<")[0] in TEXTURE_KINDS or self.value_record(typ) and self.is_indirect(typ)):
                return True
        return False

    @cache
    def argument_shape(self, name):
        # Resource IDs and physical byte offsets are separate. A C array spans
        # several IDs, and a by-value record occupies its nested range of IDs.
        entries, intervals = [], []
        offset, alignment, next_id = 0, 1, 0
        for field in self.argument_fields(name):
            exact(field.attrs, {"id", "raster_order_group"})
            typ, count = array_element(field.type.removeprefix("metal::"))
            span = 1
            if typ.endswith("*") or typ == "sampler" or typ.partition("<")[0] in TEXTURE_KINDS:
                size = align = 8
            elif self.value_record(typ):
                size, align, span, _ = self.argument_shape(typ)
            else:
                size, align, _ = self.layout(typ)
            size *= count or 1
            repeat = math.prod(field.dimensions)
            index = int(field.attrs.get("id", next_id))
            next_id = index + span * (count or 1) * repeat
            if index < 0 or any(index < end and start < next_id for start, end in intervals):
                raise ValueError("overlapping or negative argument-buffer resource IDs")
            intervals.append((index, next_id))
            alignment = max(alignment, align)
            offset = (offset + align - 1) // align * align
            entries.append((field, typ, count, offset, size, index))
            offset += size * repeat
        return max(1, (offset + alignment - 1) // alignment * alignment), alignment, max((end for _, end in intervals), default=1), entries

    def argument_metadata(self, name):
        if name in self.indirect_metadata:
            return self.indirect_metadata[name]
        # A pointer can refer back to its own record, directly or through
        # another pointer. Reserve its metadata node before describing fields.
        ref = self.indirect_metadata[name] = self.md.node()
        info = []
        for i, (f, typ, count, offset, size, index) in enumerate(self.argument_shape(name)[3]):
            loc = [string("air.location_index"), integer(index), integer(count or 1)]
            reflected = typ
            nested = None
            if typ.partition("<")[0] in TEXTURE_KINDS:
                kind, scalar, access = texture_type(typ)
                reflected = f"{kind}<{scalar}, {access}>"
                tags = [string("air.texture"), *loc, string("air." + access), *raster_order(f.attrs)]
            elif typ == "sampler":
                exact(f.attrs, {"id"})
                tags = [string("air.sampler"), *loc]
            elif typ.endswith("*"):
                pointer = re.fullmatch(r"((?:(?:const|volatile|constant|device|__sp_device_coherent)\s+)+)([\w:]+)\s*\*", typ)
                if not pointer or not {"device", "constant", "__sp_device_coherent"}.intersection(pointer[1].split()):
                    raise ValueError(f"unsupported argument-buffer pointer '{typ}'")
                qualifiers, reflected = pointer.groups()
                space = 2 if "constant" in qualifiers.split() else 1
                indirect = reflected in self.structs and self.is_indirect(reflected)
                if indirect:
                    data_size, align, _, _ = self.argument_shape(reflected)
                    layout = self.argument_metadata(reflected)
                else:
                    data_size, align, members = self.layout(reflected)
                    layout = self.md.node(*members) if members else None
                tags = [string("air.indirect_buffer" if indirect else "air.buffer"), *loc,
                        string("air.read" if space == 2 or "const" in qualifiers.split() else "air.read_write"),
                        string("air.address_space"), integer(space)]
                if layout:
                    tags.extend([string("air.struct_type_info"), layout])
                tags.extend([*raster_order(f.attrs), string("air.arg_type_size"), integer(data_size),
                             string("air.arg_type_align_size"), integer(align)])
                if reflected in {"atomic_uint", "atomic_int", "atomic_float"}:
                    reflected = "metal::_atomic"
            elif self.value_record(typ):
                nested = self.argument_metadata(typ)
                reflected = typ.partition("<")[0]
                tags = []
            else:
                tags = [string("air.indirect_constant"), *loc, *raster_order(f.attrs)]
            if count:
                reflected = f"array<{reflected}, {count}>"
            if nested:
                info.extend([string("air.struct_type_info"), nested])
            member = integer(index) if nested else self.md.node(integer(i), *tags, *label(reflected, f.name))
            info.extend([integer(offset), integer(size), integer(math.prod(f.dimensions) if f.dimensions else 0),
                         string(reflected), string(f.name), string("air.indirect_argument"), member])
        self.md.define(ref, *info)
        return ref

    def input(self, ir, cpp, tags):
        i = len(self.inputs)
        self.inputs.append(self.md.node(integer(i), *tags))
        name = f"a{i}"
        self.parameters.append((ir, name))
        if cpp:
            self.cpp_params.append(f"{cpp} {name}")
            self.call.append(f"{ir} %{name}")
        return name

    def scalar_field(self, f):
        if f.dimensions:
            raise ValueError("array-valued stage inputs are not implemented")
        pull = PULL.fullmatch(f.type)
        if pull and self.e.kind == "fragment":
            exact(f.attrs, {"user"})
            typ, mode = pull.groups()
            tags = [string("air.fragment_input"), varying(f, typ), string("air.interpolation_function"),
                    string("air." + mode), *label(typ, f.name)]
            arg = self.input("%struct._interpolant_t addrspace(1)*", "sp_interpolant", tags)
            return f"{f.type}{{{arg}}}"
        ir = primitive(f.type)[0]
        if self.e.kind == "fragment":
            if "position" in f.attrs:
                exact(f.attrs, {"position", "center_no_perspective", "invariant"})
                if f.type != "float4":
                    raise ValueError("fragment position requires float4")
                tags = [string("air.position"), string("air.center"), string("air.no_perspective")]
            elif "barycentric_coord" in f.attrs:
                exact(f.attrs, {"barycentric_coord", *INTERPOLATION})
                if f.type not in {"float", "float2", "float3"}:
                    raise ValueError("fragment barycentric_coord requires float, float2 or float3")
                tags = [string("air.barycentric_coord"), *interpolation(f)]
            elif "sample_mask" in f.attrs:
                exact(f.attrs, {"sample_mask", "post_depth_coverage"})
                if f.type != "uint":
                    raise ValueError("fragment sample_mask requires uint")
                tags = [string("air.sample_mask_in")]
                if "post_depth_coverage" in f.attrs:
                    if "early_fragment_tests" not in self.e.attrs:
                        raise ValueError("post_depth_coverage requires early_fragment_tests")
                    tags.append(string("air.post_depth_coverage"))
            else:
                exact(f.attrs, {"user", *INTERPOLATION})
                tags = [string("air.fragment_input"), varying(f), *interpolation(f)]
        elif self.e.kind in {"vertex", "kernel"} and "attribute" in f.attrs:
            exact(f.attrs, {"attribute"})
            slot = int(f.attrs["attribute"])
            if not 0 <= slot < 31:
                raise ValueError("vertex attribute index must be between 0 and 30")
            kind = "air.vertex_input" if self.e.kind == "vertex" else "air.stage_in"
            tags = [string(kind), string("air.location_index"), integer(slot), integer(1)]
        else:
            raise ValueError(f"unsupported {self.e.kind} stage input '{f.name}'")
        return self.input(ir, f.type, tags + label(f.type, f.name))

    def parameter(self, p):
        typ = self.aliases.get(p.type, p.type)
        if "raster_order_group" in p.attrs and self.e.kind != "fragment":
            raise ValueError(f"invalid raster_order_group on a {self.e.kind} parameter")
        resources = p.attrs.keys() & {"texture", "sampler"}
        if resources:
            exact(p.attrs, resources | ({"raster_order_group"} if "texture" in resources else set()))
            if len(resources) != 1:
                raise ValueError("conflicting Metal resource attributes")
            binding = next(iter(resources))
            name = re.sub(r"\bconst\b\s*|\bmetal::", "", typ).strip()
            name, count = array_element(name)
            tags = [
                string("air." + binding),
                string("air.location_index"),
                integer(p.attrs[binding]),
                integer(count or 1),
            ]
            if binding == "sampler" and name == "sampler":
                ir, cpp, reflected = "%struct._sampler_t addrspace(2)*", "sp_sampler", "sampler"
            elif binding == "texture":
                kind, scalar, mode = texture_type(name)
                ir, cpp = f"%struct._{TEXTURE_KINDS[kind]}_t addrspace(1)*", "sp_" + kind
                reflected = f"{kind}<{scalar}, {mode}>"
                tags.extend([string("air." + mode), *raster_order(p.attrs)])
            else:
                raise ValueError(f"unsupported Metal {binding} type '{typ}'")
            if count:
                array = f"[{count} x {ir}]"
                reflected = f"array<{reflected}, {count}>"
                arg = self.input(array + "*", None, tags + label(reflected, p.name))
                self.parameter_attrs[arg] = f" byval({array})"
                self.cpp_params.append(f"{cpp} const thread *{arg}")
                self.prologue.append(f"%first_{arg} = getelementptr {array}, {array}* %{arg}, i32 0, i32 0")
                self.call.append(f"{ir}* %first_{arg}")
                return f"*reinterpret_cast<const thread metal::array<{name}, {count}>*>({arg})"
            arg = self.input(ir, cpp, tags + label(reflected, p.name))
            return name + "{" + arg + "}"
        if "stage_in" in p.attrs:
            exact(p.attrs, {"stage_in"})
            value_type = re.sub(r"\bconst\b", "", typ).strip()
            return (
                value_type + "{" + ", ".join(self.scalar_field(f) for f in self.fields(value_type)) + "}"
            )
        if self.e.kind == "fragment" and p.attrs.keys() & {"position", "barycentric_coord", "sample_mask"}:
            if "invariant" in p.attrs or "flat" in p.attrs:
                raise ValueError("flat and invariant require stage structure fields")
            return self.scalar_field(p)
        if "buffer" in p.attrs or "payload" in p.attrs:
            payload = "payload" in p.attrs
            exact(p.attrs, {"payload"} if payload else {"buffer", "raster_order_group"})
            ray_type = re.sub(r"\b(?:metal|raytracing)::|\bconst\s+|\s+", "", typ)
            if not payload and ray_type in ("acceleration_structure<instancing>", "instance_acceleration_structure"):
                exact(p.attrs, {"buffer"})
                tags = [string("air.instance_acceleration_structure"), string("air.location_index"),
                        integer(p.attrs["buffer"]), integer(1), string("air.read"),
                        *label("acceleration_structure<instancing>", p.name)]
                arg = self.input("%struct._instance_acceleration_structure_t addrspace(1)*",
                                 "_instance_acceleration_structure_t device *", tags)
                return "metal::raytracing::instance_acceleration_structure{" + arg + "}"
            m = re.fullmatch(r"((?:(?:const|volatile|device|object_data|constant|__sp_device_coherent)\s+)+)(\w+)\s*([*&])(?:\s*__restrict(?:__)?)?", typ)
            if not m:
                raise ValueError(f"unsupported Metal address-space parameter '{typ}'")
            quals, name, ptr = m.groups()
            space = 6 if payload else 2 if "constant" in quals else 1 if "device" in quals else 0
            if not space or (payload and "object_data" not in quals):
                raise ValueError("invalid buffer or payload address space")
            if name == "void":
                if payload or ptr != "*":
                    raise ValueError("untyped buffer bindings require a device or constant void pointer")
                tags = [string("air.buffer"), string("air.location_index"), integer(p.attrs["buffer"]),
                        integer(1), string("air.read" if space == 2 else "air.read_write"),
                        string("air.address_space"), integer(space)]
                return self.input(f"i8 addrspace({space})*", f"{quals}void *", tags + raster_order(p.attrs) + label("void", p.name))
            indirect = name in self.structs and self.is_indirect(name)
            if indirect:
                if payload:
                    raise ValueError("indirect resources in a Metal payload are not implemented")
                size, align, _, _ = self.argument_shape(name)
                type_info = self.argument_metadata(name)
            else:
                size, align, members = self.layout(name)
                type_info = self.md.node(*members) if members else None
            atomic_buffer = name in {"atomic_uint", "atomic_int", "atomic_float"}
            scalar = name[7:] if atomic_buffer else name
            ir = "%struct." + name if name in self.structs else primitive(scalar)[0]
            if scalar == "bool":
                ir = "i8"
            tags = (
                [string("air.payload")]
                if payload
                else [
                    string("air.indirect_buffer" if indirect else "air.buffer"),
                    string("air.location_index"),
                    integer(p.attrs["buffer"]),
                    integer(1),
                    string("air.read" if "const" in quals or space == 2 else "air.read_write"),
                    string("air.address_space"),
                    integer(space),
                ]
            )
            if type_info:
                tags.extend([string("air.struct_type_info"), type_info])
            tags.extend(raster_order(p.attrs))
            if not payload and ptr == "&":
                tags[1:1] = [string("air.buffer_size"), integer(size)]
            tags += [
                string("air.arg_type_size"),
                integer(size),
                string("air.arg_type_align_size"),
                integer(align),
            ]
            reflected = "metal::_atomic" if atomic_buffer else name
            arg = self.input(
                f"{ir} addrspace({space})*", f"{quals}{scalar} *", tags + label(reflected, p.name)
            )
            if atomic_buffer:
                arg = f"reinterpret_cast<{quals}{name}*>({arg})"
            return ("*" if ptr == "&" else "") + arg
        if typ == "mesh_grid_properties" and self.e.kind == "object":
            exact(p.attrs, set())
            arg = self.input(
                "%struct._mesh_grid_properties_t addrspace(3)*",
                "sp_grid",
                [string("air.mesh_grid_properties")] + label(typ, p.name),
            )
            return typ + "{" + arg + "}"
        if "mesh<" in typ and self.e.kind == "mesh":
            return self.mesh(p, typ)
        if typ.startswith("imageblock<"):
            exact(p.attrs, set())
            sub = split(typ[typ.index("<") + 1 : -1])
            if len(sub) != 2 or sub[1] != "imageblock_layout_explicit":
                raise ValueError("only explicit imageblocks are implemented")
            size, align, members = self.layout(sub[0])
            self.input(
                '%"struct.metal::_imageblock_base"',
                None,
                [
                    string("air.imageblock"),
                    string("explicit"),
                    string("air.imageblock_data_size"),
                    integer(size),
                    string("air.struct_type_info"),
                    self.md.node(*members),
                    string("air.arg_type_align_size"),
                    integer(align),
                ]
                + label(f"imageblock<{sub[0]}, layout_explicit>", p.name),
            )
            return typ + "{}"
        semantics = p.attrs.keys() & BUILTINS
        if len(semantics) == 1:
            exact(p.attrs, semantics)
            tag = next(iter(semantics))
            allowed = {
                "vertex": VERTEX_IDS,
                "fragment": {
                    "primitive_id",
                    "front_facing",
                    "sample_id",
                    "sample_mask",
                    "render_target_array_index",
                    "point_coord",
                } | SIMDGROUP_IDS,
                "intersection": {"barycentric_coord", "primitive_id"},
                "object": THREAD_IDS,
                "mesh": THREAD_IDS,
                "kernel": THREAD_IDS | {"grid_origin", "grid_size"},
            }
            if tag not in allowed.get(self.e.kind, set()):
                raise ValueError(f"unsupported {self.e.kind} input attribute '{tag}'")
            if tag in SIMDGROUP_IDS:
                if typ not in {"uint", "ushort"}:
                    raise ValueError(f"type '{typ}' is invalid for '{tag}'")
                if tag in self.simdgroup_inputs:
                    raise ValueError(f"duplicate '{tag}' input")
                self.simdgroup_inputs.add(tag)
            if tag in {"grid_origin", "grid_size"}:
                if not re.fullmatch(r"(?:uint|ushort)[23]?", typ):
                    raise ValueError(f"type '{typ}' is invalid for '{tag}'")
                if tag in self.grid_inputs:
                    raise ValueError(f"duplicate '{tag}' input")
                if self.grid_inputs and typ not in self.grid_inputs.values():
                    raise ValueError("grid_origin and grid_size require matching types")
                self.grid_inputs[tag] = typ
        elif self.e.kind in {"visible", "stitchable"} and not p.attrs:
            tag = "visible_input"
        else:
            raise ValueError(f"unsupported {self.e.kind} input '{p.name}' ({', '.join(p.attrs)})")
        air_tag = {"grid_origin": "stage_in_grid_origin", "grid_size": "stage_in_grid_size",
                   "sample_mask": "sample_mask_in"}.get(tag, tag)
        return self.input(primitive(typ)[0], typ, [string("air." + air_tag)] + label(typ, p.name))

    def mesh(self, p, typ):
        exact(p.attrs, set())
        sub = split(typ[typ.index("<") + 1 : -1])
        if len(sub) != 5 or sub[1] != "void" or sub[4] != "topology::triangle" or int(sub[2]) > 256:
            raise ValueError("unsupported mesh topology, primitive attributes, or index width")
        vertex = sub[0]
        fields, writes, slot = [], [], 0
        for f in self.fields(vertex):
            exact(f.attrs, {"position", "user"})
            if "position" in f.attrs:
                if f.type != "float4":
                    raise ValueError("mesh position requires float4")
                tag = [string("air.position")]
                writes.append(f"sp_set_position(h, i, v.{f.name});")
            else:
                if f.type != "float":
                    raise ValueError("only scalar float mesh varyings are implemented")
                tag = [string("air.mesh_vertex_data"), integer(slot), varying(f)]
                writes.append(f"sp_vertex_f32(h, {slot}, i, v.{f.name});")
                slot += 1
            fields.append(self.md.node(*(tag + label(f.type, f.name))))
        signature = f"inline void sp_write_vertex(sp_mesh h, uint i, const {vertex}& v)"
        self.forwards += [f"struct {vertex};", signature + ";"]
        self.helpers += [
            'extern "C" void sp_vertex_f32(sp_mesh, uint, uint, float) asm("air.set_vertex_data_mesh.f32");',
            signature + " { " + " ".join(writes) + " }",
        ]
        descriptor = self.md.node(
            string("air.mesh_type_info"),
            self.md.node(*fields),
            self.md.node(),
            integer(sub[2]),
            integer(sub[3]),
            string("air.triangle"),
        )
        arg = self.input(
            "%struct._mesh_t addrspace(7)*",
            "sp_mesh",
            [string("air.mesh"), descriptor]
            + label("mesh<" + ", ".join(sub[:4] + ["triangle"]) + ">", p.name),
        )
        return p.type + "{" + arg + "}"

    def result(self):
        e = self.e
        if e.result == "void":
            return
        ret = self.fields(e.result) if e.result in self.structs else [Field(e.result, "", {})]
        color_outputs = {}
        has_stencil = False
        for f in ret:
            if f.dimensions:
                if (
                    e.kind != "vertex"
                    or f.attrs != {"clip_distance": ""}
                    or f.type != "float"
                    or len(f.dimensions) != 1
                    or not 1 <= f.dimensions[0] <= 8
                ):
                    raise ValueError("unsupported array-valued stage result")
                count = f.dimensions[0]
                ir = f"[{count} x float]"
                self.outputs.append(
                    self.md.node(
                        string("air.clip_distance"),
                        string("air.clip_distance_array_size"),
                        integer(count),
                        *label(f.type, f.name),
                    )
                )
                n = len(self.values)
                self.cpp_params.append(f"thread float (*o{n})[{count}]")
                self.call.append(f"{ir}* %o{n}")
                self.output_types.append(ir)
                self.values.append(f"for (int i=0; i<{count}; ++i) (*o{n})[i] = result.{f.name}[i];")
                continue
            ir = primitive(f.type)[0]
            if e.kind == "vertex":
                builtin = f.attrs.keys() & {
                    "point_size",
                    "render_target_array_index",
                    "viewport_array_index",
                }
                if builtin:
                    (name,) = builtin
                    exact(f.attrs, {name})
                    required = "float" if name == "point_size" else "uint"
                    if f.type != required:
                        raise ValueError(f"{name} requires {required}")
                    tag = [string("air." + name)]
                else:
                    exact(f.attrs, {"position", "user", "invariant"})
                    tag = (
                        [string("air.position")]
                        if "position" in f.attrs or not f.name
                        else [string("air.vertex_output"), varying(f)]
                    )
                    if "invariant" in f.attrs:
                        if "position" not in f.attrs or f.type != "float4":
                            raise ValueError("invariant requires a float4 position")
                        tag.append(string("air.invariant"))
            elif e.kind == "fragment":
                if "depth" in f.attrs:
                    exact(f.attrs, {"depth"})
                    qualifier = f.attrs["depth"]
                    if f.type != "float" or qualifier not in {"any", "greater", "less"}:
                        raise ValueError(
                            "fragment depth requires float with depth(any), depth(greater) or depth(less)"
                        )
                    tag = [
                        string("air.depth"),
                        string("air.depth_qualifier"),
                        string("air." + qualifier),
                    ]
                elif "sample_mask" in f.attrs:
                    exact(f.attrs, {"sample_mask"})
                    if f.type != "uint":
                        raise ValueError("sample_mask requires uint")
                    tag = [string("air.sample_mask")]
                elif "stencil" in f.attrs:
                    exact(f.attrs, {"stencil"})
                    if f.attrs["stencil"] or f.type not in {"ushort", "uint"}:
                        raise ValueError("stencil requires an unparameterized attribute on ushort or uint")
                    if has_stencil:
                        raise ValueError("duplicate stencil output")
                    has_stencil = True
                    tag = [string("air.stencil")]
                else:
                    exact(f.attrs, {"color", "index"})
                    if f.name and "color" not in f.attrs:
                        raise ValueError("a fragment color field requires a color attachment")
                    if f.name and not re.fullmatch(r"(?:half|float|short|ushort|int|uint)[234]?", f.type):
                        raise ValueError(f"type '{f.type}' is not valid for attribute 'color'")
                    color = int(f.attrs.get("color", 0))
                    index = int(f.attrs.get("index", 0))
                    if not 0 <= color < 8:
                        raise ValueError("color attachment must be in [0, 7]")
                    if "index" in f.attrs and "color" not in f.attrs:
                        raise ValueError("index requires a color attribute")
                    if index not in (0, 1) or (index == 1 and color != 0):
                        raise ValueError("index must be 0, or 1 on color attachment 0")
                    if (color, index) in color_outputs:
                        raise ValueError(f"duplicate color({color}), index({index}) output")
                    other = color_outputs.get((color, 1 - index))
                    if other is not None and other != f.type:
                        raise ValueError("both sources of a color attachment must have the same type")
                    color_outputs[color, index] = f.type
                    tag = [string("air.render_target"), integer(color), integer(index)]
            elif e.kind == "intersection" and f.type == "bool":
                tag = [string("air.accept_intersection")]
            elif e.kind in {"visible", "stitchable"}:
                tag = [string("air.visible_output")]
            else:
                raise ValueError(f"unsupported {e.kind} result '{e.result}'")
            self.outputs.append(self.md.node(*(tag + label(f.type, f.name))))
            n = len(self.values)
            mem = "i8" if ir == "i1" else ir
            self.cpp_params.append(f"thread {f.type} *o{n}")
            self.call.append(f"{mem}* %o{n}")
            self.output_types.append(ir)
            self.values.append(f"*o{n} = result" + ("." + f.name if f.name else "") + ";")

    def stitch(self):
        e = self.e
        if e.result not in {"uint", "int", "float"} or any(p.type != e.result for p in e.params):
            raise ValueError("stitching currently supports homogeneous 32-bit scalars")
        ir, size, _ = primitive(e.result)
        # AIR stores the conversion functions by pointer. Their names are private to the module.
        name = "__sp_stitch_" + e.name
        definitions = [
            (
                ir,
                "load",
                "i8* %p",
                f"%v = bitcast i8* %p to {ir}*\n%x = load {ir}, {ir}* %v\nret {ir} %x",
            ),
            (
                "void",
                "store",
                f"i8* %p, {ir} %x",
                f"%v = bitcast i8* %p to {ir}*\nstore {ir} %x, {ir}* %v\nret void",
            ),
            ("void", "destroy", "i8* %p", "ret void"),
            (
                "void",
                "copy",
                "i8* %p, i8 addrspace(2)* %c",
                f"%v = bitcast i8* %p to {ir}*\n%k = bitcast i8 addrspace(2)* %c to {ir} addrspace(2)*\n"
                f"%x = load {ir}, {ir} addrspace(2)* %k\nstore {ir} %x, {ir}* %v\nret void",
            ),
        ]
        fnrefs = []
        for ret, op, args, body in definitions:
            symbol = f"@{name}_{op}"
            # LLVM's global DCE does not treat named metadata as a live reference.
            # Keep these entry-specific definitions available to Metal's stitching graph.
            self.special.append(f"define hidden {ret} {symbol}({args}) alwaysinline {{\n{body}\n}}")
            argtypes = re.sub(r" %\w+", "", args)
            fnrefs.append(f"{ret} ({argtypes})* {symbol}")
        dtype = self.md.node(string("air." + e.result + "_type"), integer(size), integer(size), "null")
        traits = self.md.node(string("air.stitching_type"), dtype, *fnrefs)
        args = [self.md.node(string("air.stitching_argument"), traits, string(p.name)) for p in e.params]
        self.extra.append(self.md.node(string("air.stitching_info"), traits, *args))

    def cpp(self):
        e = self.e
        body = f"__sp_body_{e.name}({', '.join(self.body_params)});"
        if self.values:
            body = "auto result = " + body + "\n" + "\n".join(self.values)
        return (
            'extern "C" void __sp_impl_'
            + e.name
            + "("
            + ", ".join(self.cpp_params)
            + ") {\n"
            + body
            + "\n}"
        )

    def llvm(self):
        types = self.output_types
        aggregate = self.e.result in self.structs
        ret = "<{ " + ", ".join(types) + " }>" if aggregate else next(iter(types), "void")
        args = ", ".join(f"{t}{self.parameter_attrs.get(p, '')} %{p}" for t, p in self.parameters)
        body = [f"define {ret} @{self.e.name}({args}) {{"]
        body.extend(self.prologue)
        mem = ["i8" if t == "i1" else t for t in types]
        body += [f"%o{i} = alloca {m}" for i, m in enumerate(mem)]
        body.append(f"call void @__sp_impl_{self.e.name}({', '.join(self.call)})")
        value = ""
        for i, (t, m) in enumerate(zip(types, mem)):
            body.append(f"%v{i} = load {m}, {m}* %o{i}")
            v = f"%v{i}"
            if m != t:
                body.append(f"%b{i} = trunc {m} {v} to {t}")
                v = f"%b{i}"
            if aggregate:
                body.append(f"%s{i} = insertvalue {ret} {value or 'undef'}, {t} {v}, {i}")
                v = f"%s{i}"
            value = v
        body += [f"ret {ret} {value}", "}"]
        function = f"{ret} ({', '.join(t for t, p in self.parameters)})* @{self.e.name}"
        kind = "visible" if self.e.kind == "stitchable" else self.e.kind
        self.md.add(kind, function, self.md.node(*self.outputs), self.md.node(*self.inputs), *self.extra)
        return "\n".join(body + self.special)
