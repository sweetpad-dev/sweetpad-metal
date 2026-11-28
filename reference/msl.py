"""MSL entry point declarations and the subset of the Metal standard library we lower."""

import itertools
import re
import threadgroup
from dataclasses import dataclass
from numerics import load_constant_fields, storage_operators


SCALARS = {
    "bool": ("i1", 1, "b"),
    "char": ("i8", 1, "c"),
    "uchar": ("i8", 1, "h"),
    "short": ("i16", 2, "s"),
    "ushort": ("i16", 2, "t"),
    "half": ("half", 2, "Dh"),
    "int": ("i32", 4, "i"),
    "uint": ("i32", 4, "j"),
    "long": ("i64", 8, "l"),
    "ulong": ("i64", 8, "m"),
    "float": ("float", 4, "f"),
}
STAGES = {"vertex", "fragment", "kernel", "visible", "stitchable", "intersection", "object", "mesh"}
ATTR = re.compile(r"\[\[(.*?)\]\]", re.S)
NAME = r"[A-Za-z_]\w*"


def split(text, separator=","):
    parts, start, depth = [], 0, 0
    for i, c in enumerate(text):
        if c in "(<[{":
            depth += 1
        elif c in ")>]}":
            depth -= 1
        elif c == separator and depth == 0:
            parts.append(text[start:i].strip())
            start = i + 1
    if text[start:].strip():
        parts.append(text[start:].strip())
    return parts


def primitive(name):
    m = re.fullmatch(r"([a-z]+)([234]?)", name)
    if not m or m[1] not in SCALARS:
        raise ValueError(f"unsupported Metal value type '{name}'")
    ir, size, mangled = SCALARS[m[1]]
    n = int(m[2] or 1)
    return (
        ir if n == 1 else f"<{n} x {ir}>",
        size * (4 if n == 3 else n),
        mangled if n == 1 else f"Dv{n}_{mangled}",
    )


def stdlib(language, qualified_methods=False, storage_copies=False, *, math_available=True):
    lines = [
        """
typedef unsigned char uchar;
typedef unsigned short ushort;
typedef unsigned int uint;
typedef unsigned long ulong;
typedef __SIZE_TYPE__ size_t;
#define object_data __attribute__((address_space(6)))
#define SP_INLINE static inline __attribute__((always_inline))
namespace metal {
    namespace raytracing {}
    template<class T, int N> using vec = T __attribute__((ext_vector_type(N)));
    template<class T> T&& __sp_declval(int);
    template<class T> T __sp_declval(long);
    template<class T> auto declval() noexcept -> decltype(__sp_declval<T>(0));
}
"""
    ]
    copy_body = (
        "static_assert(__is_same(__sp_storage_type,T) && __is_trivially_copyable(__sp_storage_type) && "
        '__is_trivially_assignable(__sp_storage_type&, const __sp_storage_type&), "nontrivial Metal storage copy"); '
        "__builtin_memmove(this, &from, sizeof(T));"
    )
    lines.append("#define SP_COPY(T) " + (storage_operators("T", copy_body) if storage_copies else ""))
    if qualified_methods:
        lines.append("""
#pragma OPENCL EXTENSION cl_khr_fp16 : enable
#define read_write sp_access_read_write
#define device __global
#define constant __constant
#define threadgroup __local
#define thread __private
""")
    else:
        lines.append("""
typedef _Float16 half;
#define device __attribute__((address_space(1)))
#define constant const __attribute__((address_space(2)))
#define threadgroup __attribute__((address_space(3)))
#define thread
""")
    vectors = [base for base in SCALARS if base != "bool"]
    for base in vectors:
        for n in (2, 3, 4):
            lines.append(f"typedef {base} {base}{n} __attribute__((ext_vector_type({n})));")
    for base in vectors:
        for n in (2, 3, 4):
            vec = f"{base}{n}"
            fun = f"__sp_make_{vec}"
            lines.append(f"SP_INLINE constexpr {vec} {fun}({base} v) {{ return ({vec})v; }}")
            for other in vectors:
                lines.append(
                    f"SP_INLINE {vec} {fun}({other}{n} v) "
                    f"{{ return __builtin_convertvector(v, {vec}); }}"
                )
            for arity in range(2, n + 1):
                for sizes in itertools.product(range(1, n), repeat=arity):
                    if sum(sizes) != n:
                        continue
                    args, values = [], []
                    for i, k in enumerate(sizes):
                        args.append(f"{base}{k if k > 1 else ''} a{i}")
                        values.extend([f"a{i}[{j}]" for j in range(k)] if k > 1 else [f"a{i}"])
                    const = "constexpr " if all(k == 1 for k in sizes) else ""
                    lines.append(
                        f"SP_INLINE {const}{vec} {fun}({', '.join(args)}) {{ return {{{', '.join(values)}}}; }}"
                    )
            lines.append(f"#define {vec}(...) {fun}(__VA_ARGS__)")
    for n in range(1, 5) if math_available else ():
        typ = "float" + (str(n) if n > 1 else "")
        suffix = ("v" + str(n) if n > 1 else "") + "f32"
        lines.append(f'namespace metal {{ {typ} mix({typ}, {typ}, {typ}) asm("air.mix.{suffix}"); }}')
        if n > 1:
            lines.append(
                f"namespace metal {{ SP_INLINE {typ} mix({typ} a, {typ} b, float t) "
                f"{{ return mix(a,b,({typ})t); }} }}"
            )
    if language >= (4, 1):
        lines.append(
            "inline void *operator new(__SIZE_TYPE__, void *storage) noexcept { return storage; }"
        )
    return "\n".join(lines) + "\n"


def attributes(text):
    attrs = {}
    for group in ATTR.findall(text):
        for item in split(group):
            m = re.fullmatch(r"(?:(?:metal|clang)::)?(" + NAME + r")(?:\((.*)\))?", item, re.S)
            if not m or m[1] in attrs:
                raise ValueError(f"unsupported or duplicate Metal attribute '{item}'")
            attrs[m[1]] = (m[2] or "").strip()
    return attrs


@dataclass
class Field:
    type: str
    name: str
    attrs: dict
    dimensions: tuple = ()

    @classmethod
    def parse(cls, text):
        attrs = attributes(text)
        decl = ATTR.sub("", text).strip()
        shape = re.search(r"(?:\s*\[\s*\d+\s*\])+\s*$", decl)
        dimensions = ()
        if shape:
            dimensions = tuple(map(int, re.findall(r"\d+", shape[0])))
            if not all(dimensions):
                raise ValueError("zero-length Metal arrays are not implemented")
            decl = decl[: shape.start()].rstrip()
        m = re.fullmatch(r"(.+?)([A-Za-z_]\w*)", decl, re.S)
        if not m or not m[1].strip() or decl[-1] == "]":
            raise ValueError(f"unsupported Metal declaration '{decl}'")
        return cls(" ".join(m[1].split()), m[2], attrs, dimensions)


@dataclass
class Entry:
    kind: str
    result: str
    name: str
    params: list
    attrs: dict


def dependent_constructors(head, body):
    """Supply stock Clang's missing Metal functional cast after template substitution."""
    # Keep the type expression intact so Clang resolves the vector element and
    # count at the point of instantiation. Ordinary declarations stay untouched.
    body = re.sub(r"(?<![\w:])((?:metal\s*::\s*)?vec\s*<[^<>{};()]+>)\s*\(",
                  r"__sp_vector_parts<\1>::make(", body)
    template = re.match(r"\s*template\s*<", head)
    if not template or not head.rstrip().endswith(")"):
        return body
    depth = 1
    for end in range(template.end(), len(head)):
        depth += (head[end] == "<") - (head[end] == ">")
        if not depth:
            break
    else:
        return body
    params = [m[1] for param in split(head[template.end():end])
              if (m := re.match(r"(?:class|typename)\s+(" + NAME + r")\b", param))]
    if not params:
        return body
    uses = r"(?<![\w.:>])(" + "|".join(params) + r")\s*\("
    return re.sub(uses, lambda m: "__sp_construct<" + m[1] + ">(", body)


DEPENDENT_CASTS = """
template<class D, class S, class = decltype(__builtin_convertvector(*static_cast<S*>(nullptr), D))>
static inline D __sp_construct_impl(int, S v) { return __builtin_convertvector(v, D); }
template<class D, class... A>
static inline auto __sp_construct_impl(long, A&&... a) -> decltype(D(static_cast<A&&>(a)...)) {
    return D(static_cast<A&&>(a)...);
}
template<class D, class... A>
static inline auto __sp_construct(A&&... a) -> decltype(__sp_construct_impl<D>(0, static_cast<A&&>(a)...)) {
    return __sp_construct_impl<D>(0, static_cast<A&&>(a)...);
}
"""


def vector_components():
    parts = ["template<class D> struct __sp_vector_parts;"]
    for base in sorted(SCALARS.keys() - {"bool"}):
        for lanes in (2, 3, 4):
            vec = f"{base}{lanes}"
            parts.append(f"template<> struct __sp_vector_parts<{vec}> {{ "
                         f"template<class A> static inline {vec} make(A a) {{ return __sp_construct<{vec}>(a); }} "
                         f"template<class A, class B, class... R> static inline {vec} make(A a, B b, R... r) "
                         f"{{ return __sp_make_{vec}(a,b,r...); }} }};")
    return "\n".join(parts) + "\n"


def value_parameter_spaces(head, language):
    # Through MSL 4.0, explicit thread on a by-value helper parameter
    # denotes the normal local copy. References and pointees keep their space.
    if "(" not in head:
        return head
    param = r"([(,]\s*(?:(?:const|volatile)\s+)*)(thread|device|threadgroup|constant)\s+"
    param += r"((?:\w+::)*\w+(?:\s+\w+)*)(?=\s*(?:[,)]|\[\[))"
    def lower(m):
        if m[2] != "thread" or language >= (4, 1):
            raise ValueError("a by-value parameter may not be qualified with an address space")
        return m[1] + m[3]
    return re.sub(param, lower, head)


def parse(source, language, *, native_vectors=False):
    # Inspect only declaration boundaries. Leave expressions and function bodies to Clang.
    structs, aliases, entries, chunks = {}, {}, [], []
    source = re.sub(r"^\s*#pragma[^\n]*", "", source, flags=re.M)
    start, i = 0, 0
    while i < len(source):
        if source[i] == ";":
            decl = source[start : i + 1]
            if "(" in decl and "=" not in decl.partition("(")[0]:
                decl = value_parameter_spaces(decl, language)
            alias = re.fullmatch(r"\s*using\s+(" + NAME + r")\s*=\s*(.*?)\s*;", decl, re.S)
            if alias:
                aliases[alias[1]] = " ".join(alias[2].split())
            chunks.append(decl)
            start = i + 1
        elif source[i] == "{":
            pattern = re.search(r"[{}]", source[i + 1 :])
            depth, end = 1, i + 1
            while depth and pattern:
                end += pattern.end()
                depth += 1 if source[end - 1] == "{" else -1
                if depth:
                    pattern = re.search(r"[{}]", source[end:])
            if depth:
                raise ValueError("unbalanced Metal source")
            head, body = source[start:i], source[i:end]
            head = value_parameter_spaces(head, language)
            body = load_constant_fields(head, body, structs)
            if not native_vectors:
                body = dependent_constructors(head, body)
            if re.fullmatch(r"\s*typedef\s+struct\s*", head):
                alias = re.match(r"\s*(" + NAME + r")\s*;", source[end:])
                if not alias:
                    raise ValueError("unsupported anonymous struct typedef")
                structs[alias[1]] = body[1:-1]
                chunks.append(f"struct {alias[1]} {body[:-1]} SP_COPY({alias[1]}) }};")
                start = i = end + alias.end()
                continue
            struct = re.fullmatch(r"\s*struct\s+(" + NAME + r")\s*", head)
            entry_words = re.findall(r"\b(" + "|".join(sorted(STAGES)) + r")\b", head)
            if struct:
                structs[struct[1]] = body[1:-1]
            elif entry_words:
                prefix = re.match(r"\s*((?:\[\[.*?\]\]\s*)*)", head, re.S)
                attrs = attributes(prefix[1])
                m = re.fullmatch(
                    r"\s*(?:\[\[.*?\]\]\s*)*(?:(vertex|fragment|kernel)\s+)?"
                    r"(" + NAME + r")\s+(" + NAME + r")\s*\((.*)\)\s*",
                    head,
                    re.S,
                )
                if not m:
                    raise ValueError("unsupported Metal entry declaration: " + head.strip()[:140])
                stage = m[1] or next((k for k in attrs if k in STAGES), None)
                if stage is None:
                    raise ValueError("missing Metal function kind")
                if stage in {"mesh", "object"} and language < (3, 0):
                    raise ValueError(f"{stage} functions require MSL 3.0 or later")
                params = [Field.parse(p) for p in split(m[4]) if p != "void"]
                entries.append(Entry(stage, m[2], m[3], params, attrs))
                declarations, body = threadgroup.storage(stage, m[3], body)
                chunks.append(declarations)
                head = "SP_INLINE " + m[2] + " __sp_body_" + m[3] + "(" + m[4] + ")"
            # Offer storage-qualified assignment for trivial aggregates. Template
            # overloads leave the implicit C++ special members and triviality intact.
            aggregate = re.fullmatch(
                r"\s*(?:template\s*<[^{};]+>\s*)?struct\s+(" + NAME + r")\s*", head, re.S
            )
            if aggregate and not re.search(
                r"\boperator\s*=|\b" + re.escape(aggregate[1]) + r"\s*\(", body
            ):
                body = body[:-1] + f" SP_COPY({aggregate[1]}) }}"
            chunks.append(head + body)
            start = end
            i = end - 1
        i += 1
    chunks.append(source[start:])
    if len({e.name for e in entries}) != len(entries):
        raise ValueError("duplicate or overloaded Metal entry point")
    translated = "".join(chunks)
    if not native_vectors and "__sp_vector_parts<" in translated:
        translated = vector_components() + translated
    if not native_vectors and "__sp_construct<" in translated:
        translated = DEPENDENT_CASTS + translated
    return structs, aliases, entries, translated
