"""Lower Metal texture operations to typed AIR intrinsics."""

import re

SAMPLER = "%struct._sampler_t addrspace(2)*"
TEXELS = {
    "float": ("float", "v4f32"),
    "half": ("half", "v4f16"),
    "int": ("i32", "s.v4i32"),
    "uint": ("i32", "u.v4i32"),
}
ACCESS = ("sample", "read", "write", "read_write")
COLOR = {kind: kind.replace("texture", "texture_") for kind in (
    "texture1d", "texture1d_array", "texture2d", "texture2d_array", "texture3d",
    "texturecube", "texturecube_array")}
MULTISAMPLE = {"texture2d_ms": "texture_2d_ms", "texture2d_ms_array": "texture_2d_ms_array"}
DEPTH = {kind: kind.replace("depth", "depth_") for kind in (
    "depth2d", "depth2d_array", "depthcube", "depthcube_array")}
KINDS = {**COLOR, **DEPTH, **MULTISAMPLE, "texture_buffer": "texture_buffer_1d"}


def array_element(name):
    match = re.fullmatch(r"(?:metal::)?array\s*<(.+),\s*(\d+)[uU]?\s*>", name)
    if not match:
        return name, None
    count = int(match[2])
    if not count:
        raise ValueError("resource arrays must have a positive element count")
    return match[1].strip(), count


def texture_type(name):
    match = re.fullmatch(r"(\w+)\s*<\s*(\w+)\s*(?:,\s*access::(\w+)\s*"
                         r"(?:,\s*(?:metal::)?memory_coherence_(threadgroup|device)\s*)?)?>", name)
    if (
        not match
        or match[1] not in KINDS
        or match[2] not in TEXELS
        or (match[3] or "sample") not in ACCESS
    ):
        raise ValueError(f"unsupported Metal texture type '{name}'")
    kind, scalar = match[1], match[2]
    access = match[3] or ("read" if kind in MULTISAMPLE or kind == "texture_buffer" else "sample")
    if kind == "texture_buffer" and access == "sample":
        raise ValueError("texture_buffer does not permit access::sample")
    if kind in MULTISAMPLE and access != "read":
        raise ValueError(f"{kind} only supports access::read on this target")
    if kind in DEPTH and (scalar, access) != ("float", "sample"):
        raise ValueError(f"unsupported Metal depth texture type '{name}'")
    return kind, scalar, access


def texture_atomics(kind, air_type, scalar):
    handle = "sp_" + kind
    vec = scalar + "4"
    suffix = TEXELS[scalar][1]
    layered = kind.endswith("_array")
    coordinates = "uint2 p, uint slice" if layered else "uint2 p"
    arguments = "handle, p, slice, int2{}" if layered else "handle, p, int2{}"
    types = f"{handle}, uint2, " + ("uint, " if layered else "") + "int2"
    declarations, methods = [], []
    for operation in ("fetch_add", "fetch_sub", "fetch_min", "fetch_max", "fetch_and", "fetch_or", "fetch_xor",
                      "compare_exchange_weak"):
        name = "atomic_" + operation
        helper = f"sp_{kind}_{scalar}_{name}"
        symbol = f"air.{name}_explicit_{air_type}.{suffix}"
        compare = operation == "compare_exchange_weak"
        result = "bool" if compare else vec
        expected = f"thread {vec} *expected, " if compare else ""
        args = "expected, value, 0, 0, 3" if compare else "value, 0, 3"
        tail = f"thread {vec} *, {vec}, uint, uint, uint" if compare else f"{vec}, uint, uint"
        declarations.append(f'{result} {helper}({types}, {tail}) asm("{symbol}");')
        methods.append(f"{result} {name}({coordinates}, {expected}{vec} value) const "
                       f"{{ return {helper}({arguments}, {args}); }}")
    return declarations, methods


def declarations(kind, air_type, coherence=False):
    layered = kind.endswith("_array")
    cube = kind.startswith("texturecube")
    one_d = kind.startswith("texture1d")
    dim = "" if one_d else "3" if cube or kind == "texture3d" else "2"
    uv, coord = "float" + dim, "uint" + ("2" if cube else dim)
    offset = "int" + dim
    has_offset = not (one_d or cube)
    handle = "sp_" + kind
    slice_arg = "slice, " if layered else ""
    slice_type = "uint, " if layered else ""
    # Cube sampling selects a face from the direction. Integer texel I/O
    # supplies the face explicitly before the array slice.
    indices = [name for name, enabled in (("face", cube), ("slice", layered)) if enabled]
    io_args = ", ".join(["p", *indices])
    lod_check = (' __attribute__((diagnose_if(!__builtin_constant_p(lod) || lod != 0, '
                 '"1D texture LOD must be a constant zero", "error")))' if one_d else "")
    coherence_param = ", memory_coherence C = memory_coherence_threadgroup" if coherence else ""
    lines = [
        f"struct _{air_type}_t;",
        f"using {handle} = _{air_type}_t __attribute__((address_space(1))) *;",
        f'void sp_fence({handle}) asm("air.fence_{air_type}");',
        f"namespace metal {{template<class T, access A = access::sample{coherence_param}> struct {kind};}}",
    ]
    dims = ["width"] + ([] if one_d else ["height"]) + (["depth"] if kind == "texture3d" else [])
    queries = [(name, True) for name in dims] + [("num_mip_levels", False)]
    if layered:
        queries.append(("array_size", False))
    for query, takes_lod in queries:
        lines.append(
            f'uint sp_{query}({handle}{", uint" if takes_lod else ""}) asm("air.get_{query}_{air_type}") __attribute__((pure));'
        )
    if not one_d:
        for clamp in ("clamped", "unclamped"):
            name = f"calculate_{clamp}_lod"
            lines.append(f'float sp_{name}({handle}, sp_sampler, {uv}, uint) '
                         f'asm("air.{name}_{air_type}") __attribute__((pure));')
    for scalar, (_, suffix) in TEXELS.items():
        vec = scalar + "4"
        key = f"{kind}_{scalar}"
        methods = []
        if scalar in ("int", "uint") and kind in {"texture2d", "texture2d_array"}:
            atomic_decls, methods = texture_atomics(kind, air_type, scalar)
            lines += ["#if __METAL_VERSION__ >= 310", *atomic_decls, "#endif"]
        lines += [
            f'extern "C" {vec} sp_sample_{key}({handle}, sp_sampler, {uv}, {slice_type}'
            f'{offset + ", " if has_offset else ""}bool, float, float);',
        ]
        gather = kind.startswith(("texture2d", "texturecube"))
        if gather:
            lines.append(f'extern "C" {vec} sp_gather_{key}({handle}, sp_sampler, {uv}, {slice_type}'
                         f'{offset + ", " if has_offset else ""}uint);')
        for index, tag, abi in (("uint", "", ""), ("ushort", "_short", ".i16")):
            pixel = coord.replace("uint", index)
            io_types = ", ".join([pixel, *(index for _ in indices)])
            read_offset = (", " + pixel.replace(index, "int" if index == "uint" else "short")) if has_offset else ""
            lines += [
                f'extern "C" {vec} sp_read{tag}_{key}({handle}, sp_sampler, {io_types}{read_offset}, {index}, uint);',
                f'void sp_write{tag}_{key}({handle}, {io_types}, {vec}, {index}, uint) '
                f'asm("air.write_{air_type}{abi}.{suffix}");',
            ]
            if coherence:
                lines += [
                    f'extern "C" {vec} sp_read{tag}_coherent_{key}({handle}, sp_sampler, {io_types}{read_offset}, {index}, uint);',
                    f'void sp_write{tag}_coherent_{key}({handle}, {io_types}, {vec}, {index}, uint) '
                    f'asm("air.write_{air_type}.device_coherent{abi}.{suffix}");',
                ]
        if not one_d:
            lines.append(f'extern "C" {vec} sp_sample_grad_{key}({handle}, sp_sampler, {uv}, {slice_type}'
                         f'{uv}, {uv}{", " + offset if has_offset else ""}, float);')
        variants = [(code, access, coherent) for code, access in enumerate(ACCESS)
                    for coherent in ((False, True) if coherence else (False,))]
        for code, access, coherent in variants:
            qualifier = ", memory_coherence_device" if coherent else ""
            io_key = "coherent_" + key if coherent else key
            lines += [
                f"namespace metal {{ template<> struct {kind}<{scalar}, access::{access}{qualifier}> {{",
                f"{handle} handle;",
                "void fence() const { sp_fence(handle); }",
            ]
            for query, takes_lod in queries:
                param = "uint lod=0" if takes_lod else ""
                arg = ",lod" if takes_lod else ""
                lines.append(
                    f"uint get_{query}({param}) const{lod_check if takes_lod else ''} {{ return sp_{query}(handle{arg}); }}"
                )
            if access == "sample" and not coherent:
                params = f"sampler s, {uv} uv" + (", uint slice" if layered else "")
                prefix = f"handle, s.handle, uv, {slice_arg}"
                offset_param = f", {offset} offset={{}}" if has_offset else ""
                offset_arg = "offset, " if has_offset else ""
                variants = [("", "false", "0", "0")]
                if not one_d:
                    variants.extend([(", level l", "true", "l.value", "0"), (", bias b", "false", "b.value", "0"),
                                     (", min_lod_clamp m", "false", "0", "m.value"),
                                     (", bias b, min_lod_clamp m", "false", "b.value", "m.value")])
                for option, flag, value, minimum in variants:
                    lines.append(
                        f"{vec} sample({params}{option}{offset_param}) const {{ "
                        f"return sp_sample_{key}({prefix}{offset_arg}{flag},{value},{minimum}); }}"
                    )
                if gather:
                    lines.append(f"{vec} gather({params}{offset_param}, component c=component::x) const "
                                 f"METAL_CONST_ARG(c) {{ return sp_gather_{key}({prefix}{offset_arg}uint(c)); }}")
                if not one_d:
                    gradient = "gradientcube" if cube else "gradient" + dim + "d"
                    for option, minimum in (("", "0"), (", min_lod_clamp m", "m.value")):
                        lines.append(f"{vec} sample({params}, {gradient} g{option}{offset_param}) const {{ "
                                     f"return sp_sample_grad_{key}({prefix}g.dx,g.dy{',offset' if has_offset else ''},{minimum}); }}")
                    for clamp in ("clamped", "unclamped"):
                        name = f"calculate_{clamp}_lod"
                        lines.append(f"float {name}(sampler s, {uv} uv) const {{ "
                                     f"return sp_{name}(handle,s.handle,uv,0); }}")
            for index, tag in (("uint", ""), ("ushort", "_short")):
                pixel = coord.replace("uint", index)
                params = ", ".join([pixel + " p", *(index + " " + i for i in indices), index + " lod=0"])
                zero = ",{}" if has_offset else ""
                if access != "write":
                    lines.append(f"{vec} read({params}) const{lod_check} {{ "
                                 f"return sp_read{tag}_{io_key}(handle,sp_get_read_sampler(),{io_args}{zero},lod,{code}); }}")
                if access in ("write", "read_write"):
                    lines.append(f"void write({vec} v, {params}) const{lod_check} {{ "
                                 f"sp_write{tag}_{io_key}(handle,{io_args},v,lod,{code}); }}")
            if access != "write":
                signed = coord.replace("uint", "int")
                params = [signed + " p", *("uint " + i for i in indices)]
                if has_offset:
                    params.append(signed + " offset={}")
                args = ", ".join([f"({coord})p", *indices, *(["offset"] if has_offset else [])])
                lines += ["#if __METAL_VERSION__ >= 410",
                          f"{vec} read(sampler s, {', '.join(params)}, uint lod=0) const{lod_check} {{ "
                          f"return sp_read_{io_key}(handle,s.handle,{args},lod,{code}); }}",
                          "#endif"]
            if access == "read_write" and methods and not coherent:
                lines += ["#if __METAL_VERSION__ >= 310", *methods, "#endif"]
            lines.append("}; }")
    return "\n".join(lines) + "\n"


def depth_sampling(kind, native):
    handle = "sp_" + kind
    tex = f"%struct._{native}_t addrspace(1)*"
    layered = kind.endswith("_array")
    cube = kind.startswith("depthcube")
    uv, uv_ir = ("float3", "<3 x float>") if cube else ("float2", "<2 x float>")
    cpp = [
        f"struct _{native}_t; using {handle} = _{native}_t __attribute__((address_space(1))) *;",
        f"namespace metal {{ template<class T, access A = access::sample> struct {kind}; }}",
    ]
    wrappers = {}
    methods = []
    for op in ("sample", "sample_compare", "gather_compare"):
        gather = op == "gather_compare"
        for grad in [False] if gather else [False, True]:
            suffix = "_grad" if grad else ""
            symbol = f"sp_{op}_{native}{suffix}"
            result_type = "<4 x float>" if gather else "float"
            cpp_result = "float4" if gather else "float"
            coord = [(uv, uv_ir, "uv")]
            if layered:
                coord += [("uint", "i32", "slice")]
            if op != "sample":
                coord += [("float", "float", "reference")]
            # C++ wrapper parameters and the extra AIR operands for each overload.
            offset = ("int2", "<2 x i32>", "offset")
            options = [] if cube else [offset]
            if grad:
                options = [(uv, uv_ir, n) for n in ("dx", "dy")] + options
            elif not gather:
                options += [("bool", "i1", "explicit_lod"), ("float", "float", "lod")]
            params = [(handle, tex, "texture"), ("sp_sampler", SAMPLER, "s")] + coord + options
            cpp.append(f'extern "C" {cpp_result} {symbol}({", ".join(p[0] for p in params)});')
            coord_args = ", ".join(p[2] for p in coord)
            method_args = ", ".join(f"{p[0]} {p[2]}" for p in coord)
            offsets = [] if cube else ["offset"]
            variants = [([], offsets)]
            if grad:
                variants = [(["gradientcube g" if cube else "gradient2d g"], ["g.dx", "g.dy", *offsets])]
            elif not gather:
                variants = [
                    ([], [*offsets, "false", "0"]),
                    (["level l"], [*offsets, "true", "l.value"]),
                    (["bias b"], [*offsets, "false", "b.value"]),
                ]
            for extra, args in variants:
                method_params = ", ".join(["sampler s", method_args, *extra, *([] if cube else ["int2 offset={}"])])
                operands = ", ".join(["handle", "s.handle", coord_args, *args])
                methods.append(
                    f"{cpp_result} {op}({method_params}) const {{ return {symbol}({operands}); }}"
                )
            args = [(tex, "%texture"), (SAMPLER, "%s"), ("i32", "1")] + [
                (t, "%" + n) for _, t, n in coord
            ]
            if grad:
                args += [(uv_ir, "%dx"), (uv_ir, "%dy"), ("float", "0.0")]
            if not cube:
                args += [("i1", "true"), ("<2 x i32>", "%offset")]
            if not gather and not grad:
                args += [("i1", "%explicit_lod"), ("float", "%lod"), ("float", "0.0")]
            args += [("i32", "0")]
            intrinsic = f"air.{op}_{native}{suffix}.f32"
            aggregate = "{ " + result_type + ", i8 }"
            wrappers[symbol] = (
                f"declare {aggregate} @{intrinsic}({', '.join(t for t, _ in args)}) argmemonly convergent nounwind readonly willreturn\n"
                f"define internal {result_type} @{symbol}({', '.join(t + ' %' + n for _, t, n in params)}) alwaysinline {{\n"
                f"  %r = call {aggregate} @{intrinsic}({', '.join(t + ' ' + v for t, v in args)})\n"
                f"  %value = extractvalue {aggregate} %r, 0\n  ret {result_type} %value\n}}\n"
            )
    cpp += [
        f"namespace metal {{ template<> struct {kind}<float, access::sample> {{ {handle} handle;",
        *methods,
        "}; }",
    ]
    return "\n".join(cpp) + "\n", wrappers


def multisample_declarations(kind, native):
    handle = "sp_" + kind
    layered = kind.endswith("_array")
    layer = "uint slice, " if layered else ""
    queries = ["width", "height", "num_samples"] + (["array_size"] if layered else [])
    lines = [f"struct _{native}_t;",
             f"using {handle} = _{native}_t __attribute__((address_space(1))) *;",
             f"namespace metal {{template<class T, access A=access::read> struct {kind};}}"]
    for query in queries:
        lines.append(f'uint sp_ms_{query}({handle}) asm("air.get_{query}_{native}") __attribute__((pure));')
    for scalar in TEXELS:
        symbol = f"sp_read_{kind}_{scalar}"
        short_symbol = f"sp_read_short_{kind}_{scalar}"
        lines += [f'extern "C" {scalar}4 {symbol}({handle}, sp_sampler, uint2, {layer}uint);',
                  f'extern "C" {scalar}4 {short_symbol}({handle}, sp_sampler, ushort2, {layer.replace("uint","ushort")}ushort);',
                  f"namespace metal {{template<> struct {kind}<{scalar}, access::read> {{ {handle} handle;"]
        lines.extend(f"uint get_{query}() const {{return sp_ms_{query}(handle);}}" for query in queries)
        args = ("slice, " if layered else "") + "sample"
        for index, helper in (("uint", symbol), ("ushort", short_symbol)):
            lines.append(f"{scalar}4 read({index}2 xy, {layer.replace('uint', index)}{index} sample) const {{ "
                         f"return {helper}(handle, sp_get_read_sampler(), xy, {args}); }}")
        lines += ["#if __METAL_VERSION__ >= 410",
                  f"{scalar}4 read(sampler s, int2 xy, {layer}uint sample) const {{ "
                  f"return {symbol}(handle, s.handle, (uint2)xy, {args}); }}", "#endif", "}; }"]
    return "\n".join(lines) + "\n"


def buffer_declarations():
    handle = "sp_texture_buffer"
    lines = ["struct _texture_buffer_1d_t;",
             f"using {handle} = _texture_buffer_1d_t __attribute__((address_space(1))) *;",
             "namespace metal {template<class T, access A=access::read> struct texture_buffer;}",
             f'uint sp_buffer_width({handle}) asm("air.get_width_texture_buffer_1d") __attribute__((pure));',
             f'void sp_fence({handle}) asm("air.fence_texture_buffer_1d");']
    for scalar, (_, suffix) in TEXELS.items():
        vec = scalar + "4"
        read = f"sp_read_texture_buffer_{scalar}"
        write = f"sp_write_texture_buffer_{scalar}"
        lines += [f'extern "C" {vec} {read}({handle}, sp_sampler, uint, uint);',
                  f'void {write}({handle}, uint, {vec}, uint) asm("air.write_texture_buffer_1d.{suffix}");']
        for access in ("read", "write", "read_write"):
            code = ACCESS.index(access)
            lines += [f"namespace metal {{template<> struct texture_buffer<{scalar}, access::{access}> {{ {handle} handle;",
                      "uint get_width() const {return sp_buffer_width(handle);}",
                      "void fence() const {sp_fence(handle);}"]
            if access != "write":
                lines += [f"{vec} read(uint p) const {{return {read}(handle,sp_get_read_sampler(),p,{code});}}",
                          "#if __METAL_VERSION__ >= 410",
                          f"{vec} read(sampler s, int p) const {{return {read}(handle,s.handle,p,{code});}}", "#endif"]
            if access != "read":
                lines.append(f"void write({vec} v,uint p) const {{{write}(handle,p,v,{code});}}")
            lines.append("};}")
    return "\n".join(lines) + "\n"


CONST_ARG = '#define METAL_CONST_ARG(c) __attribute__((enable_if(__builtin_constant_p(c), "argument must be known at compile time")))\n'

TEXTURE_TYPES = CONST_ARG + """
#ifdef __OPENCL_CPP_VERSION__
#define SP_RESOURCE_CTORS(T,H) T() = default; T(H raw) : handle(raw) {} T(const T&) = default; T(const __constant T&) = default;
#else
#define SP_RESOURCE_CTORS(T,H)
#endif
struct _sampler_t;
using sp_sampler = _sampler_t __attribute__((address_space(2))) *;
sp_sampler sp_get_read_sampler() asm("air.get_read_sampler") __attribute__((const));
namespace metal {
enum class access { sample, read, write, read_write };
#if __METAL_VERSION__ >= 320
enum memory_coherence { memory_coherence_threadgroup = 0, memory_coherence_device = 1 };
#endif
enum class component { x, y, z, w };
struct sampler { sp_sampler handle; SP_RESOURCE_CTORS(sampler,sp_sampler) };
struct level { float value; explicit level(float v) : value(v) {} };
struct bias { float value; explicit bias(float v) : value(v) {} };
struct min_lod_clamp { float value; explicit min_lod_clamp(float v) : value(v) {} };
struct gradient2d { float2 dx, dy; gradient2d(float2 x, float2 y) : dx(x), dy(y) {} };
struct gradient3d { float3 dx, dy; gradient3d(float3 x, float3 y) : dx(x), dy(y) {} };
struct gradientcube { float3 dx, dy; gradientcube(float3 x, float3 y) : dx(x), dy(y) {} };
}
"""

RESOURCE_ARRAY = """
namespace metal {
template<class T, uint N> struct array {
    T elements[N];
#ifdef __OPENCL_CPP_VERSION__
    T &operator[](uint i) __private { return elements[i]; }
    T const &operator[](uint i) const __private { return elements[i]; }
    T operator[](uint i) const __constant { return T{elements[i].handle}; }
    T operator[](uint i) const __global { return T{elements[i].handle}; }
#else
    T &operator[](uint i) { return elements[i]; }
    T const &operator[](uint i) const { return elements[i]; }
#endif
    static constexpr uint size() { return N; }
};
}
"""

def texture_library(source):
    # The source has already been preprocessed, so includes and token-pasting
    # have been expanded before selecting the needed standard-library types.
    used = set(re.findall(r"\b(?:texture|depth)\w+\b", source))
    headers = [TEXTURE_TYPES, RESOURCE_ARRAY]
    wrappers = {}
    for kind, native in KINDS.items():
        if kind not in used:
            continue
        if kind in DEPTH:
            header, intrinsic = depth_sampling(kind, native)
            wrappers.update(intrinsic)
        elif kind in MULTISAMPLE:
            header = multisample_declarations(kind, native)
        elif kind == "texture_buffer":
            header = buffer_declarations()
        else:
            header = declarations(kind, native, "memory_coherence_" in source)
        header = header.replace(f"sp_{kind} handle;", f"sp_{kind} handle; SP_RESOURCE_CTORS({kind},sp_{kind})")
        # OpenCL's generic address space excludes constant memory. A handle
        # stored in a constant argument buffer supports the same operations.
        if re.search(r"\b(?:__)?constant\b", source):
            def with_constant_overload(match):
                method = match[0]
                return (method + "\n#ifdef __OPENCL_CPP_VERSION__\n" +
                        method.replace(") const", ") const __constant", 1) + "\n#endif")
            header = re.sub(r"^[^#\n]+\) const[^\n]*\{[^\n]+\}$", with_constant_overload, header, flags=re.M)
        headers.append(header)
    return "\n".join(headers), wrappers


def texel_wrapper(operation, symbol, kind, scalar, coherent=False):
    # AIR returns a texel and a residency byte, while the MSL methods return the texel alone.
    element, suffix = TEXELS[scalar]
    vec = f"<4 x {element}>"
    result = f"{{ {vec}, i8 }}"
    air_type = KINDS[kind]
    tex = f"%struct._{air_type}_t addrspace(1)*"
    short = operation == "read_short"
    index = "i16" if short else "i32"
    layer = [index + " %slice"] if kind.endswith("_array") else []
    cube, one_d = kind.startswith("texturecube"), kind.startswith("texture1d")
    dim = 3 if cube or kind == "texture3d" else 2
    sample_coord = "float" if one_d else f"<{dim} x float>"
    pixel_coord = index if one_d or kind == "texture_buffer" else f"<{2 if cube else dim} x {index}>"
    sampled = operation in {"sample", "sample_grad", "gather"}
    coords = [(sample_coord if sampled else pixel_coord) + " %xy"]
    if cube and not sampled:
        coords.append(index + " %face")
    coords.extend(layer)
    offset = [] if one_d or cube else [pixel_coord + " %off"]
    base = [tex + " %t", SAMPLER + " %s"]
    if sampled:
        address_offset = (["i1 true", *offset] if offset else ["i1 false", "i32 0"] if one_d else [])
        signature = [*base, *coords]
        if operation == "sample_grad":
            gradient = [sample_coord + " %dx", sample_coord + " %dy"]
            signature += [*gradient, *offset, "float %minimum"]
            operands = [*coords, *gradient, "float %minimum", *address_offset, "i32 0"]
        elif operation == "gather":
            signature += [*offset, "i32 %component"]
            operands = [*coords, *address_offset, "i32 %component", "i32 0"]
        else:
            signature += [*offset, "i1 %explicit", "float %lod", "float %minimum"]
            operands = [*coords, *address_offset, "i1 %explicit", "float %lod", "float %minimum", "i32 0"]
    elif kind in MULTISAMPLE:
        signature = [*base, *coords, index + " %sample"]
        operands = [*coords, index + " %sample", "i32 1"]
    elif kind == "texture_buffer":
        operands = [*coords, "i32 %access"]
        signature = [*base, *operands]
    else:
        operands = [*coords, *offset, index + " %lod", "i32 %access"]
        signature = [*base, *operands]
    params = [
        tex + " nocapture readonly",
        SAMPLER + " nocapture readonly",
        *(s.rsplit(" ", 1)[0] for s in operands),
    ]
    if operation in ("read", "read_short"):
        qualifier = ".device_coherent" if coherent else ""
        intrinsic = f"@air.read_{air_type}{qualifier}{'.i16' if short else ''}.{suffix}"
    elif operation == "sample_grad":
        intrinsic = f"@air.sample_{air_type}_grad.{suffix}"
    else:
        intrinsic = f"@air.{operation}_{air_type}.{suffix}"
    args = ", ".join([tex + " %t", SAMPLER + " %s", *operands])
    return f"""
declare {result} {intrinsic}({", ".join(params)}) argmemonly convergent nounwind readonly willreturn
define internal {vec} {symbol}({", ".join(signature)}) alwaysinline {{
  %r = call {result} {intrinsic}({args})
  %v = extractvalue {result} %r, 0
  ret {vec} %v
}}
"""


def texture_intrinsics(ir, depth_wrappers):
    pattern = (
        r"^declare [^\n@]*(@sp_(sample_grad|sample|gather|read_short|read)_(coherent_)?(texture(?:_buffer|(?:1d|2d|3d|cube)(?:_ms)?(?:_array)?))_(float|half|int|uint))\([^\n]*$"
    )
    ir = re.sub(pattern, lambda m: texel_wrapper(m[2], m[1], m[4], m[5], bool(m[3])), ir, flags=re.M)
    ir = re.sub(
        r"^declare [^\n@]*@(sp_(?:sample|sample_compare|gather_compare)_depth_(?:2d|cube)(?:_array)?(?:_grad)?)\([^\n]*$",
        lambda m: depth_wrappers[m[1]],
        ir,
        flags=re.M,
    )
    return ir
