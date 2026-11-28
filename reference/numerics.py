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
    using column = sp_vec<T,R>;
    using row = sp_vec<T,C>;
    column columns[C];
    SP_MATRIX_MEMBERS
};
}
"""

MATRIX_VECTOR = r"""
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
        for space in ("constant", "device", ""):
            lines.append(
                f"SP_INLINE {vec} __sp_value(const {space} {name}& p) {{ return {{{values}}}; }}"
            )
    return "\n".join(lines) + "\n"


def load_constant_fields(head, body, structs):
    # A packed three-vector occupies three scalars in storage; an ordinary
    # three-vector occupies four. Read its lanes from the original address space.
    for typ, ref, var in re.findall(r"\bconstant\s+(?:const\s+)?(\w+)\s*([*&])\s*(\w+)", head):
        if typ not in structs:
            continue
        access = re.escape(var) + (r"\s*\.\s*" if ref == "&" else r"\s*->\s*")
        for resource, field in re.findall(
            r"\b((?:metal::)?(?:texture2d(?:_array)?\s*<[^>]+>|sampler))\s+(\w+)\s*\[\[", structs[typ]
        ):
            target = r"\b" + access + re.escape(field) + r"\b"
            if re.search(r"&\s*" + target, body):
                raise ValueError(
                    "address-taking of constant argument-buffer resource fields is not implemented"
                )
            body = re.sub(target, lambda m: resource + "{" + m[0] + ".handle}", body)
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


def functions(source, fast=False):
    lines = [
        "namespace metal {",
        "template<class To,class From> SP_INLINE To as_type(From x) { "
        'static_assert(sizeof(To)==sizeof(From), "bitcast size"); return __builtin_bit_cast(To,x); }',
    ]
    words = set(re.findall(r"\b\w+(?=\s*\()", source))
    for n in (2, 3, 4):
        for base in ("char", "short", "int", "long"):
            mask = f"{base}{n}"
            if "any" in words or "all" in words:
                for name, operator in (("any", "||"), ("all", "&&")):
                    terms = f" {operator} ".join(f"m[{i}] != 0" for i in range(n))
                    lines.append(f"SP_INLINE bool {name}({mask} m) {{ return {terms}; }}")
            if "select" in words:
                values = ",".join(f"m[{i}] ? b[{i}] : a[{i}]" for i in range(n))
                lines.append(
                    f"template<class T> SP_INLINE T select(T a,T b,{mask} m) {{return T{{{values}}};}}"
                )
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
    needed = words | ({"dot", "sqrt"} if words & {"length", "normalize", "distance"} else set())
    needed |= {"min", "max", "clamp"} if words & {"smoothstep", "clamp"} else set()
    for base in ("float", "half"):
        for n in (1, 2, 3, 4):
            t = base + (str(n) if n > 1 else "")
            suffix = ("v" + str(n) if n > 1 else "") + ("f32" if base == "float" else "f16")

            def intrinsic(name, air, count, ret=None):
                if fast and base == "float" and air not in {"dot", "fma", "fmod"}:
                    air = "fast_" + air
                lines.append(
                    f'{ret or t} {name}({",".join([t] * count)}) asm("air.{air}.{suffix}") __attribute__((const));'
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
                ("fract", "fract"),
                ("trunc", "trunc"),
                ("log2", "log2"),
                ("exp2", "exp2"),
                ("exp", "exp"),
                ("log", "log"),
            ):
                if name in needed:
                    intrinsic(name, air, 1)
            for name, air in (
                ("min", "fmin"),
                ("max", "fmax"),
                ("atan2", "atan2"),
                ("pow", "pow"),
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
            if "dot" in needed and n > 1:
                intrinsic("dot", "dot", 2, base)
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
    lines.extend(['void discard_fragment() asm("air.discard_fragment");', "}"])
    return "\n".join(lines) + "\n"
