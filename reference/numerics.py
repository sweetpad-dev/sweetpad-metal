"""C++ value semantics for MSL numerical types. Clang lowers their arithmetic to LLVM."""

import re


MATRIX_MEMBERS = r"""
    matrix() SP_MATRIX_THREAD = default;
    matrix(const SP_MATRIX_THREAD matrix&) SP_MATRIX_THREAD = default;
    matrix(constant matrix& m) SP_MATRIX_THREAD { for (int j=0;j<C;++j) columns[j]=m.columns[j]; }
    matrix(const device matrix& m) SP_MATRIX_THREAD { for (int j=0;j<C;++j) columns[j]=m.columns[j]; }
    explicit matrix(T diagonal) SP_MATRIX_THREAD : columns{} { for(int j=0;j<C && j<R;++j) columns[j][j]=diagonal; }
    template<class... V, typename sp_enable_if<sizeof...(V)==C,int>::type = 0>
    matrix(V... v) SP_MATRIX_THREAD : columns{column(v)...} {}
    SP_MATRIX_THREAD column& operator[](int j) SP_MATRIX_THREAD { return columns[j]; }
    const SP_MATRIX_THREAD column& operator[](int j) const SP_MATRIX_THREAD { return columns[j]; }
"""

MATRIX = r"""
namespace metal {
template<class T, int N> using sp_vec = T __attribute__((ext_vector_type(N)));
template<class T, int C, int R> struct matrix {
    using scalar = T;
    using column = sp_vec<T,R>;
    using row = sp_vec<T,C>;
    column columns[C];
    SP_MATRIX_MEMBERS
};
}
"""

MATRIX_VECTOR = r"""
template<class T,int C,int R>
SP_INLINE matrix<T,C,R> operator*(SP_OPERAND m, typename matrix<T,C,R>::scalar scale) {
    matrix<T,C,R> result;
    for(int c=0;c<C;++c) result.columns[c]=m.columns[c]*scale;
    return result;
}
template<class T,int C,int R>
SP_INLINE matrix<T,C,R> operator*(typename matrix<T,C,R>::scalar scale, SP_OPERAND m) {
    return m*scale;
}
template<class T,int C,int R>
SP_INLINE typename matrix<T,C,R>::row operator*(typename matrix<T,C,R>::column v, SP_OPERAND m) {
    typename matrix<T,C,R>::row result{};
    for(int c=0;c<C;++c) for(int r=0;r<R;++r) result[c]+=v[r]*m.columns[c][r];
    return result;
}
template<class T,int C,int R>
SP_INLINE typename matrix<T,C,R>::column operator*(SP_OPERAND m, typename matrix<T,C,R>::row v) {
    typename matrix<T,C,R>::column result{};
    for(int c=0;c<C;++c) result+=m.columns[c]*v[c];
    return result;
}
template<class T,int C,int R> SP_INLINE matrix<T,R,C> transpose(SP_OPERAND m) {
    matrix<T,R,C> out; for(int c=0;c<C;++c) for(int r=0;r<R;++r) out.columns[r][c]=m.columns[c][r]; return out;
}
"""

MATRIX_PRODUCT = r"""
template<class T,int C,int R,int K>
SP_INLINE matrix<T,K,R> operator*(SP_LEFT a, SP_RIGHT b) {
    matrix<T,K,R> out; for(int k=0;k<K;++k) out.columns[k]=a*b.columns[k]; return out;
}
"""


def storage_operators(typ, body, *, template=True):
    prefix = f"template<class __sp_storage_type = {typ}> " if template else ""
    return " ".join(
        f"{prefix}{dest} {typ}& operator=(const {src} {typ}& from) {dest} {{ {body} return *this; }}"
        for dest in ("__private", "__global", "__local")
        for src in ("__private", "__global", "__local", "__constant")
    )


def aggregates(source, storage_copies=False):
    lines = []
    if re.search(r"\b(?:float|half)[234]x[234]\b|\bmatrix\s*<", source):
        members = MATRIX_MEMBERS.replace("SP_MATRIX_THREAD", "")
        members += """
#ifdef __OPENCL_CPP_VERSION__
    const __constant column& operator[](int j) const __constant { return columns[j]; }
    const __global column& operator[](int j) const __global { return columns[j]; }
    __global column& operator[](int j) __global { return columns[j]; }
    const __local column& operator[](int j) const __local { return columns[j]; }
    __local column& operator[](int j) __local { return columns[j]; }
#endif
"""
        if storage_copies:
            members += MATRIX_MEMBERS.replace("SP_MATRIX_THREAD", "__private")
            members += "matrix& operator=(const matrix&) = default;"
            members += storage_operators(
                "matrix", "for(int j=0;j<C;++j) columns[j]=from.columns[j];", template=False
            )
        lines.extend(
            [
                "template<bool, class T> struct sp_enable_if {};",
                "template<class T> struct sp_enable_if<true,T> { using type=T; };",
                MATRIX.replace("SP_MATRIX_MEMBERS", members),
            ]
        )
        spaces = ("__private", "__global", "__local", "__constant") if storage_copies else ("",)

        def operand(typ, space):
            return f"const {space} {typ}&" if space else typ

        lines.append("namespace metal {")
        for space in spaces:
            lines.append(MATRIX_VECTOR.replace("SP_OPERAND", operand("matrix<T,C,R>", space)))
        for left in spaces:
            for right in spaces:
                lines.append(
                    MATRIX_PRODUCT.replace("SP_LEFT", operand("matrix<T,C,R>", left)).replace(
                        "SP_RIGHT", operand("matrix<T,K,C>", right)
                    )
                )
        lines.append("}")
        for base in ("float", "half"):
            for c in (2, 3, 4):
                for r in (2, 3, 4):
                    lines.append(f"namespace metal {{ using {base}{c}x{r} = matrix<{base},{c},{r}>; }}")
    for base, n in sorted(
        set(re.findall(r"\bpacked_(float|half|int|uint|short|ushort|char|uchar)([234])\b", source))
    ):
        vec, name = base + n, "packed_" + base + n
        fields = list("xyzw"[: int(n)])
        values = ", ".join("p." + f for f in fields)
        lines.append(f"struct {name} {{ using unpacked = {vec}; {base} {', '.join(fields)};")
        for space in ("__private", "__global", "__local", "__constant") if storage_copies else ("",):
            lines.append(f"operator unpacked() const {space} {{ return {{{', '.join(fields)}}}; }}")
            if space != "__constant":
                writes = " ".join(f"{f}=v.{f};" for f in fields)
                lines.append(
                    f"{space} {name}& operator=(unpacked v) {space} {{ {writes} return *this; }}"
                )
        lines.append("};")
        for qualifiers in ("SP_READONLY_CONSTANT", "const device", "const threadgroup", "const"):
            lines.append(
                f"SP_INLINE {vec} __sp_value({qualifiers} {name}& p) {{ return {{{values}}}; }}"
            )
            # A packed value occupies N scalars, including when selected from
            # an array or a nested structure in a different address space.
            lines.append(f"SP_INLINE {vec} __sp_make_{vec}({qualifiers} {name}& p) "
                         f"{{ return __sp_value(p); }}")
    return "\n".join(lines) + "\n"


def load_constant_fields(head, body, structs):
    # A packed three-vector occupies three scalars in storage; an ordinary
    # three-vector occupies four. Read its lanes from the original address space.
    for typ, ref, var in re.findall(r"\bconstant\s+(?:const\s+)?(\w+)\s*([*&])\s*(\w+)", head):
        if typ not in structs:
            continue
        access = re.escape(var) + (r"\s*\.\s*" if ref == "&" else r"\s*->\s*")
        for packed, field in re.findall(
            r"\b(packed_\w+|(?:float|half)[234]x[234])\s+(\w+)\s*;", structs[typ]
        ):
            target = r"\b" + access + re.escape(field) + r"\b"
            if packed.startswith("packed_"):
                if re.search(r"&\s*" + target, body):
                    raise ValueError(
                        "address-taking of packed constant-buffer members is not implemented"
                    )
                body = re.sub(target, lambda m: "__sp_value(" + m[0] + ")", body)
            else:
                body = re.sub(target + r"(?=\s*\[)", lambda m: m[0] + ".columns", body)
    return body


def explicit_fast(source):
    names = set(re.findall(r"\bfast\s*::\s*(\w+)", source))
    if not names:
        return ""
    lines = ["namespace fast {"]
    if "normalize" in names:
        lines.append('float sp_fast_rsqrt(float) asm("air.fast_rsqrt.f32") __attribute__((const));')
    for n in (1, 2, 3, 4):
        typ = "float" if n == 1 else "float" + str(n)
        suffix = "f32" if n == 1 else f"v{n}f32"
        for name, arity in (("clamp", 3), ("sinh", 1), ("cosh", 1), ("tanh", 1), ("atan2", 2)):
            if name in names:
                lines.append(f'{typ} {name}({", ".join([typ] * arity)}) asm("air.fast_{name}.{suffix}") __attribute__((const));')
        if n > 1:
            if "normalize" in names:
                lines.append(f"SP_INLINE {typ} normalize({typ} x) {{return x * sp_fast_rsqrt(metal::dot(x,x));}}")
            if "clamp" in names:
                lines.append(f"SP_INLINE {typ} clamp({typ} x, float lo, float hi) "
                             f"{{return fast::clamp(x, ({typ})lo, ({typ})hi);}}")
    return "\n".join([*lines, "}"])


def float_bits(t, base, n, words):
    unsigned, sign, exponent, fraction = (
        ("uint", "0x80000000u", "0x7f800000u", "0x7fffffu") if base == "float"
        else ("ushort", "0x8000u", "0x7c00u", "0x03ffu"))
    bits = unsigned + (str(n) if n > 1 else "")
    lines = []
    for name, op, combine in (("isordered", "<=", "&"), ("isunordered", ">", "|")):
        if name in words:
            # Comparing magnitudes as unsigned bits preserves NaNs under fast math.
            result = f"bool{n}" if n > 1 else "bool"
            magnitude = "0x7fffffffu" if base == "float" else "0x7fffu"
            lines.append(f"SP_INLINE {result} {name}({t} x, {t} y) {{ "
                         f"{bits} a=__builtin_bit_cast({bits},x), b=__builtin_bit_cast({bits},y); "
                         f"{bits} mask=({bits}){magnitude}, infinity=({bits}){exponent}; "
                         f"return {result}(((a & mask) {op} infinity) {combine} ((b & mask) {op} infinity)); }}")
    if "copysign" in words:
        lines.append(f"SP_INLINE {t} copysign({t} x, {t} y) {{ {bits} mask=({bits}){sign}; "
                     f"{bits} v=(__builtin_bit_cast({bits}, x) & ~mask) | (__builtin_bit_cast({bits}, y) & mask); "
                     f"return __builtin_bit_cast({t}, v); }}")
    for name, condition in (("isnormal", "(e != 0) & (e != expmask)"),
                            ("isinf", "(e == expmask) & (f == 0)"),
                            ("isnan", "(e == expmask) & (f != 0)"), ("isfinite", "e != expmask")):
        if name in words:
            mask_type = ("int" if base == "float" else "short") + str(n) if n > 1 else "bool"
            body = (f"{bits} v=__builtin_bit_cast({bits},x); "
                    f"{bits} expmask=({bits}){exponent}, e=v & expmask, f=v & ({bits}){fraction};")
            if n > 1:
                lines.extend(["#ifdef __SWEETPAD_METAL_BOOL_VECTORS__",
                              f"SP_INLINE __sp_native_bool{n} {name}({t} x) {{ {body} return {condition}; }}", "#else"])
                condition = f"({condition}) ? ({mask_type})(-1) : ({mask_type})0"
            lines.append(f"SP_INLINE {mask_type} {name}({t} x) {{ {body} return {condition}; }}")
            if n > 1:
                lines.append("#endif")
    return lines


def functions(source, fast=False):
    lines = [
        "namespace metal {",
        "template<class To,class From> SP_INLINE To as_type(From x) { "
        'static_assert(sizeof(To)==sizeof(From), "bitcast size"); return __builtin_bit_cast(To,x); }',
    ]
    lines.append("#ifdef __SWEETPAD_METAL_BOOL_VECTORS__")
    for n in (2, 3, 4):
        lines.append(f"using __sp_native_bool{n} = bool __attribute__((ext_vector_type({n})));")
    lines.append("#endif")
    words = set(re.findall(r"\b\w+(?=\s*\()", source))
    if "mulhi" in words:
        for scalar, bits, sign in (("int", 32, "s"), ("uint", 32, "u"), ("long", 64, "s"), ("ulong", 64, "u")):
            for n in (1, 2, 3, 4):
                typ = scalar if n == 1 else scalar + str(n)
                suffix = ("" if n == 1 else f"v{n}") + f"i{bits}"
                lines.append(f'{typ} mulhi({typ},{typ}) asm("air.mul_hi.{sign}.{suffix}") __attribute__((const));')
    for scalar in ("int", "uint", "short", "ushort", "char", "uchar", "long", "ulong"):
        for n in (1, 2, 3, 4):
            t = scalar if n == 1 else scalar + str(n)
            for name, op in (("min", "<"), ("max", ">")):
                if name in words:
                    lines.extend(["#ifndef SWEETPAD_METAL_INTEGER",
                                  f"SP_INLINE {t} {name}({t} x, {t} y) {{ return x {op} y ? x : y; }}", "#endif"])
                    if n > 1:
                        lines.append(f"SP_INLINE {t} {name}({t} x, {scalar} y) {{ return {name}(x,({t})y); }}")
    for n in (2, 3, 4):
        masks = [f"{base}{n}" for base in ("char", "short", "int", "long")]
        for mask in [*masks, f"__sp_native_bool{n}"]:
            native_mask = mask.startswith("__sp_native_bool")
            if native_mask:
                lines.append("#ifdef __SWEETPAD_METAL_BOOL_VECTORS__")
            if "any" in words or "all" in words:
                for name, operator in (("any", "||"), ("all", "&&")):
                    terms = f" {operator} ".join(f"m[{i}] != 0" for i in range(n))
                    lines.append(f"SP_INLINE bool {name}({mask} m) {{ return {terms}; }}")
            if "select" in words:
                values = ",".join(f"m[{i}] ? b[{i}] : a[{i}]" for i in range(n))
                lines.append(
                    f"template<class T> SP_INLINE T select(T a,T b,{mask} m) {{return T{{{values}}};}}"
                )
            if native_mask:
                lines.append("#endif")
    if "select" in words:
        lines.append("template<class T> SP_INLINE T select(T a, T b, bool m) { return m ? b : a; }")
    if "get_sample_position" in words:
        lines.extend(
            [
                'float2 sp_sample_position(uint,uint) asm("air.get_sample_position.v2f32");',
                "SP_INLINE float2 get_sample_position(uint id) {return sp_sample_position(id,0);}",
            ]
        )
    # Emit overloads used by these operations. AIR's floating-point library
    # takes the same vector width in each operand.
    needed = words | ({"dot", "sqrt"} if words & {"length", "normalize", "distance", "reflect", "refract"} else set())
    needed |= {"min", "max", "clamp"} if words & {"smoothstep", "clamp"} else set()
    if "modf" in words:
        needed.update(("trunc", "copysign", "isinf"))
    for base in ("float", "half"):
        for n in (1, 2, 3, 4):
            t = base + (str(n) if n > 1 else "")
            lines.extend(float_bits(t, base, n, needed))
            suffix = ("v" + str(n) if n > 1 else "") + ("f32" if base == "float" else "f16")

            def intrinsic(name, air, count, ret=None):
                if fast and base == "float" and air not in {"dot", "fma", "sign", "dfdx", "dfdy", "fwidth"}:
                    air = "fast_" + air
                attrs = "const, convergent" if name in ("dfdx", "dfdy", "fwidth") else "const"
                lines.append(
                    f'{ret or t} {name}({",".join([t] * count)}) asm("air.{air}.{suffix}") __attribute__(({attrs}));'
                )

            for name, air in (
                ("abs", "fabs"),
                ("fabs", "fabs"),
                ("sqrt", "sqrt"),
                ("rsqrt", "rsqrt"),
                ("round", "round"),
                ("rint", "rint"),
                ("floor", "floor"),
                ("ceil", "ceil"),
                ("sin", "sin"),
                ("cos", "cos"),
                ("tan", "tan"), ("asin", "asin"), ("acos", "acos"), ("atan", "atan"),
                ("sinh", "sinh"), ("cosh", "cosh"), ("tanh", "tanh"),
                ("asinh", "asinh"), ("acosh", "acosh"), ("atanh", "atanh"),
                ("sign", "sign"), ("dfdx", "dfdx"), ("dfdy", "dfdy"), ("fwidth", "fwidth"),
                ("fract", "fract"),
                ("trunc", "trunc"),
                ("log2", "log2"),
                ("exp2", "exp2"),
                ("exp", "exp"),
                ("log", "log"),
            ):
                if name in needed:
                    intrinsic(name, air, 1)
            if "modf" in words:
                lines.append(f"SP_INLINE {t} modf({t} x, thread {t} &integral) {{ "
                             f"integral = trunc(x); {t} fraction = isinf(x) ? ({t})0 : x - integral; "
                             "return copysign(fraction, x); }")
            for name, air in (
                ("min", "fmin"),
                ("max", "fmax"),
                ("atan2", "atan2"),
                ("pow", "pow"),
                ("powr", "powr"),
                ("fmod", "fmod"),
            ):
                if name in needed:
                    intrinsic(name, air, 2)
                    if n > 1:
                        lines.append(
                            f"SP_INLINE {t} {name}({t} x,{base} y) {{ return {name}(x,({t})y); }}"
                        )
            if "clamp" in needed:
                intrinsic("clamp", "clamp", 3)
                if n > 1:
                    lines.append(
                        f"SP_INLINE {t} clamp({t} x,{base} a,{base} b) {{return clamp(x,({t})a,({t})b);}}"
                    )
            for name in ("min3", "max3", "median3"):
                if name in needed:
                    intrinsic(name, "f" + name, 3)
            if n == 3 and "cross" in words:
                lines.append(f"SP_INLINE {t} cross({t} a, {t} b) {{ return a.yzx*b.zxy - a.zxy*b.yzx; }}")
            if "dot" in needed and n > 1:
                intrinsic("dot", "dot", 2, base)
            product = "dot(normal,incident)" if n > 1 else "normal*incident"
            if "reflect" in words:
                lines.append(f"SP_INLINE {t} reflect({t} incident, {t} normal) "
                             f"{{ return incident - ({base})2 * {product} * normal; }}")
            if "refract" in words:
                lines.append(f"SP_INLINE {t} refract({t} incident, {t} normal, {base} eta) "
                             f"{{ {base} d={product}, k=({base})1-eta*eta*(({base})1-d*d); "
                             f"if (k<0) return ({t})0; return eta*incident-(eta*d+sqrt(k))*normal; }}")
            if "length" in needed or "normalize" in needed or "distance" in needed:
                if n > 1:
                    lines.append(f"SP_INLINE {base} length({t} x) {{return sqrt(dot(x,x));}}")
                    lines.append(f"SP_INLINE {t} normalize({t} x) {{return x/length(x);}}")
                    lines.append(f"SP_INLINE {base} distance({t} x,{t} y) {{return length(x-y);}}")
            if "step" in needed:
                lines.append(f"SP_INLINE {t} step({t} a,{t} x) {{ return x<a ? ({t})0 : ({t})1; }}")
                if n > 1:
                    lines.append(f"SP_INLINE {t} step({base} a,{t} x) {{return step(({t})a,x);}}")
            if "smoothstep" in needed:
                lines.append(
                    f"SP_INLINE {t} smoothstep({t} a,{t} b,{t} x) {{ {t} q=clamp((x-a)/(b-a),({t})0,({t})1);return q*q*(3-2*q);}}"
                )
                if n > 1:
                    lines.append(
                        f"SP_INLINE {t} smoothstep({base} a,{base} b,{t} x) {{return smoothstep(({t})a,({t})b,x);}}"
                    )
            if "sincos" in needed:
                op = "fast_sincos" if fast and base == "float" else "sincos"
                lines.append(f'{t} sincos({t}, {t}&) asm("air.{op}.{suffix}");')
            if "fma" in needed:
                intrinsic("fma", "fma", 3)
    lines.append(explicit_fast(source))
    lines.append("""
#ifdef __SWEETPAD_METAL__
SP_INLINE void discard_fragment() { __builtin_metal_discard_fragment(); }
SP_INLINE bool simd_is_helper_thread() { return __builtin_metal_simd_is_helper_thread(); }
#else
void discard_fragment() asm("air.discard_fragment");
bool simd_is_helper_thread() asm("air.simd_is_helper_thread") __attribute__((convergent));
#endif
}
""")
    return "\n".join(lines) + "\n"
