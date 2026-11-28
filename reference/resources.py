"""Translate 2D Metal textures and texture arrays to typed AIR intrinsics."""

import re

SAMPLER = "%struct._sampler_t addrspace(2)*"
TEXELS = {
    "float": ("float", "v4f32"),
    "half": ("half", "v4f16"),
    "int": ("i32", "s.v4i32"),
    "uint": ("i32", "u.v4i32"),
}
ACCESS = ("sample", "read", "write", "read_write")
COLOR = {"texture2d": "texture_2d", "texture2d_array": "texture_2d_array"}
MULTISAMPLE = {"texture2d_ms": "texture_2d_ms", "texture2d_ms_array": "texture_2d_ms_array"}
DEPTH = {"depth2d": "depth_2d", "depth2d_array": "depth_2d_array"}
KINDS = {**COLOR, **DEPTH, **MULTISAMPLE}


def array_element(name):
    match = re.fullmatch(r"(?:metal::)?array\s*<(.+),\s*(\d+)[uU]?\s*>", name)
    if not match:
        return name, None
    count = int(match[2])
    if not count:
        raise ValueError("resource arrays must have a positive element count")
    return match[1].strip(), count


def texture_type(name):
    match = re.fullmatch(r"(\w+)\s*<\s*(\w+)\s*(?:,\s*access::(\w+)\s*)?>", name)
    if (
        not match
        or match[1] not in KINDS
        or match[2] not in TEXELS
        or (match[3] or "sample") not in ACCESS
    ):
        raise ValueError(f"unsupported Metal texture type '{name}'")
    kind, scalar = match[1], match[2]
    access = match[3] or ("read" if kind in MULTISAMPLE else "sample")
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


def declarations(kind, air_type):
    layered = kind == "texture2d_array"
    handle = "sp_" + kind
    slice_param = "uint slice, " if layered else ""
    slice_arg = "slice, " if layered else ""
    slice_type = "uint, " if layered else ""
    lines = [
        f"struct _{air_type}_t;",
        f"using {handle} = _{air_type}_t __attribute__((address_space(1))) *;",
        f"namespace metal {{template<class T, access A = access::sample> struct {kind};}}",
    ]
    queries = [("width", True), ("height", True), ("num_mip_levels", False)]
    if layered:
        queries.append(("array_size", False))
    for query, lod in queries:
        lines.append(
            f'uint sp_{query}({handle}{", uint" if lod else ""}) asm("air.get_{query}_{air_type}") __attribute__((pure));'
        )
    for scalar, (_, suffix) in TEXELS.items():
        vec = scalar + "4"
        key = f"{kind}_{scalar}"
        methods = []
        if scalar in ("int", "uint"):
            atomic_decls, methods = texture_atomics(kind, air_type, scalar)
            lines += ["#if __METAL_VERSION__ >= 310", *atomic_decls, "#endif"]
        lines += [
            f'extern "C" {vec} sp_sample_{key}({handle}, sp_sampler, float2, {slice_type}int2, bool, float);',
            f'extern "C" {vec} sp_read_{key}({handle}, uint2, {slice_type}uint, uint);',
            f'void sp_write_{key}({handle},uint2,{slice_type}{vec},uint,uint) asm("air.write_{air_type}.{suffix}");',
        ]
        for code, access in enumerate(ACCESS):
            lines += [
                f"namespace metal {{ template<> struct {kind}<{scalar}, access::{access}> {{",
                f"{handle} handle;",
            ]
            for query, lod in queries:
                lines.append(
                    f"uint get_{query}({'uint lod=0' if lod else ''}) const {{ return sp_{query}(handle{',lod' if lod else ''}); }}"
                )
            if access == "sample":
                for arg, flag, value in [
                    ("", "false", "0"),
                    ("level l, ", "true", "l.value"),
                    ("bias b, ", "false", "b.value"),
                ]:
                    lines.append(
                        f"{vec} sample(sampler s, float2 uv, {slice_param}{arg}int2 offset={{}}) const {{ "
                        f"return sp_sample_{key}(handle,s.handle,uv,{slice_arg}offset,{flag},{value}); }}"
                    )
            if access != "write":
                lines.append(
                    f"{vec} read(uint2 p, {slice_param}uint lod=0) const {{ return sp_read_{key}(handle,p,{slice_arg}lod,{code}); }}"
                )
            if access in ("write", "read_write"):
                lines.append(
                    f"void write({vec} v, uint2 p, {slice_param}uint lod=0) const {{ sp_write_{key}(handle,p,{slice_arg}v,lod,{code}); }}"
                )
            if access == "read_write" and methods:
                lines += ["#if __METAL_VERSION__ >= 310", *methods, "#endif"]
            lines.append("}; }")
    return "\n".join(lines) + "\n"


def depth_sampling(kind, native):
    handle = "sp_" + kind
    tex = f"%struct._{native}_t addrspace(1)*"
    layered = kind.endswith("_array")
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
            coord = [("float2", "<2 x float>", "uv")]
            if layered:
                coord += [("uint", "i32", "slice")]
            if op != "sample":
                coord += [("float", "float", "reference")]
            # C++ wrapper parameters and the extra AIR operands for each overload.
            offset = ("int2", "<2 x i32>", "offset")
            options = [offset]
            if grad:
                options = [("float2", "<2 x float>", n) for n in ("dx", "dy")] + options
            elif not gather:
                options += [("bool", "i1", "explicit_lod"), ("float", "float", "lod")]
            params = [(handle, tex, "texture"), ("sp_sampler", SAMPLER, "s")] + coord + options
            cpp.append(f'extern "C" {cpp_result} {symbol}({", ".join(p[0] for p in params)});')
            coord_args = ", ".join(p[2] for p in coord)
            method_args = ", ".join(f"{p[0]} {p[2]}" for p in coord)
            variants = [("", "offset")]
            if grad:
                variants = [("gradient2d g, ", "g.dx, g.dy, offset")]
            elif not gather:
                variants = [
                    ("", "offset, false, 0"),
                    ("level l, ", "offset, true, l.value"),
                    ("bias b, ", "offset, false, b.value"),
                ]
            for extra, args in variants:
                methods.append(
                    f"{cpp_result} {op}(sampler s, {method_args}, {extra}int2 offset={{}}) const {{"
                    f"return {symbol}(handle, s.handle, {coord_args}, {args}); }}"
                )
            args = [(tex, "%texture"), (SAMPLER, "%s"), ("i32", "1")] + [
                (t, "%" + n) for _, t, n in coord
            ]
            if grad:
                args += [("<2 x float>", "%dx"), ("<2 x float>", "%dy"), ("float", "0.0")]
            args += [("i1", "true"), ("<2 x i32>", "%offset")]
            if not gather and not grad:
                args += [("i1", "%explicit_lod"), ("float", "%lod"), ("float", "0.0")]
            args += [("i32", "0")]
            intrinsic = f"air.{op}_{native}{suffix}.f32"
            aggregate = "{ " + result_type + ", i8 }"
            wrappers[symbol] = (
                f"declare {aggregate} @{intrinsic}({', '.join(t for t, _ in args)}) argmemonly convergent nounwind readonly\n"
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
        lines += [f'extern "C" {scalar}4 {symbol}({handle}, uint2, {layer}uint);',
                  f"namespace metal {{template<> struct {kind}<{scalar}, access::read> {{ {handle} handle;"]
        lines.extend(f"uint get_{query}() const {{return sp_ms_{query}(handle);}}" for query in queries)
        lines += [f"{scalar}4 read(uint2 xy, {layer}uint sample) const {{ return {symbol}(handle, xy, "
                  + ("slice, " if layered else "") + "sample); }", "}; }"]
    return "\n".join(lines) + "\n"


TEXTURE_TYPES = """
struct _sampler_t;
using sp_sampler = _sampler_t __attribute__((address_space(2))) *;
namespace metal {
enum class access { sample, read, write, read_write };
struct sampler { sp_sampler handle; };
struct level { float value; explicit level(float v) : value(v) {} };
struct bias { float value; explicit bias(float v) : value(v) {} };
struct gradient2d { float2 dx, dy; gradient2d(float2 x, float2 y) : dx(x), dy(y) {} };
template<class T, access A=access::sample> struct texturecube;
template<class T, access A=access::sample> struct texturecube_array;
template<class T, access A=access::sample> struct depthcube;
template<class T, access A=access::sample> struct depthcube_array;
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
        else:
            header = declarations(kind, native)
        headers.append(header)
    return "\n".join(headers), wrappers


def texel_wrapper(operation, symbol, kind, scalar):
    # AIR returns a texel and a residency byte, while the MSL methods return the texel alone.
    element, suffix = TEXELS[scalar]
    vec = f"<4 x {element}>"
    result = f"{{ {vec}, i8 }}"
    air_type = KINDS[kind]
    tex = f"%struct._{air_type}_t addrspace(1)*"
    layer = ["i32 %slice"] if kind.endswith("_array") else []
    uv_type = "<2 x float>" if operation == "sample" else "<2 x i32>"
    coords = [uv_type + " %xy", *layer]
    setup = ""
    if operation == "sample":
        signature = [
            tex + " %t",
            SAMPLER + " %s",
            *coords,
            "<2 x i32> %off",
            "i1 %explicit",
            "float %lod",
        ]
        operands = [
            *coords,
            "i1 true",
            "<2 x i32> %off",
            "i1 %explicit",
            "float %lod",
            "float 0.0",
            "i32 0",
        ]
    elif kind in MULTISAMPLE:
        signature = [tex + " %t", *coords, "i32 %sample"]
        setup = f"%s = call {SAMPLER} @air.get_read_sampler()"
        operands = [*coords, "i32 %sample", "i32 1"]
    else:
        signature = [tex + " %t", *coords, "i32 %lod", "i32 %access"]
        setup = f"%s = call {SAMPLER} @air.get_read_sampler()"
        operands = [*coords, "<2 x i32> zeroinitializer", "i32 %lod", "i32 %access"]
    params = [
        tex + " nocapture readonly",
        SAMPLER + " nocapture readonly",
        *(s.rsplit(" ", 1)[0] for s in operands),
    ]
    intrinsic = f"@air.{operation}_{air_type}.{suffix}"
    args = ", ".join([tex + " %t", SAMPLER + " %s", *operands])
    return f"""
declare {result} {intrinsic}({", ".join(params)}) argmemonly convergent nounwind readonly willreturn
define internal {vec} {symbol}({", ".join(signature)}) alwaysinline {{
  {setup}
  %r = call {result} {intrinsic}({args})
  %v = extractvalue {result} %r, 0
  ret {vec} %v
}}
"""


def texture_intrinsics(ir, depth_wrappers):
    pattern = (
        r"^declare [^\n@]*(@sp_(sample|read)_(texture2d(?:_ms)?(?:_array)?)_(float|half|int|uint))\([^\n]*$"
    )
    need_read_sampler = "@sp_read_" in ir
    ir = re.sub(pattern, lambda m: texel_wrapper(m[2], m[1], m[3], m[4]), ir, flags=re.M)
    ir = re.sub(
        r"^declare [^\n@]*@(sp_(?:sample|sample_compare|gather_compare)_depth_2d(?:_array)?(?:_grad)?)\([^\n]*$",
        lambda m: depth_wrappers[m[1]],
        ir,
        flags=re.M,
    )
    if need_read_sampler:
        if not re.search(r"^%struct\._sampler_t = type ", ir, re.M):
            ir += "\n%struct._sampler_t = type opaque\n"
        ir += f"\ndeclare {SAMPLER} @air.get_read_sampler() nounwind readnone\n"
    return ir
