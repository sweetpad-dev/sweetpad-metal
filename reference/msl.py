"""MSL entry point declarations and the subset of the Metal standard library we lower."""

import itertools
import re
import layouts
import relations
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


def boolean_vectors(scalars):
    # Metal stores each lane as a byte. LLVM 14 disallows bool as an
    # ext_vector_type element and represents comparison masks as signed lanes.
    lines = ["#define SWEETPAD_BOOL_VECTOR_RECORD 1", "template<unsigned N> struct __sp_bool_vector;"]
    lines.append("template<class T> SP_INLINE T __sp_mask_value(T v) { return v; }")
    for n in (2, 3, 4):
        name, fields = "bool" + str(n), "xyzw"[:n]
        parameters = ", ".join("bool " + c + "_" for c in fields)
        splat = ", ".join(c + "(v)" for c in fields)
        members = ", ".join(c + "(" + c + "_)" for c in fields)
        pick = "".join(f"i == {i} ? {c} : " for i, c in enumerate(fields[:-1])) + fields[-1]
        cls = "__sp_bool_vector"
        lines += [f"using {name} = {cls}<{n}>;",
                  f"template<> struct alignas({2 if n == 2 else 4}) {cls}<{n}> {{",
                  "bool " + ", ".join(fields) + ";", f"{cls}() = default;",
                  f"constexpr {cls}(bool v) : {splat} {{}}",
                  f"constexpr {cls}({parameters}) : {members} {{}}",
                  f"bool &operator[](uint i) {{ return {pick}; }}",
                  f"const bool &operator[](uint i) const {{ return {pick}; }}"]
        members_from_vector = ", ".join(f"{c}(v[{i}])" for i, c in enumerate(fields))
        lines += ["#ifdef __SWEETPAD_METAL_BOOL_VECTORS__",
                  f"using native_mask = bool __attribute__((ext_vector_type({n})));",
                  f"{cls}(native_mask v) : {members_from_vector} {{}}", "#endif"]
        for base in scalars:
            values = ", ".join(f"{c}(bool(v[{i}]))" for i, c in enumerate(fields))
            lanes = ", ".join(base + "(" + c + ")" for c in fields)
            lines.append(f"explicit {cls}({base}{n} v) : {values} {{}}")
            lines.append(f"explicit operator {base}{n}() const {{ return {{{lanes}}}; }}")
        lines.append("};")
        lines += ["#ifdef __SWEETPAD_METAL_BOOL_VECTORS__",
                  f"SP_INLINE {name} __sp_mask_value({name}::native_mask v) {{ return {name}(v); }}",
                  "#endif"]
        for base in ("char", "short", "int", "long"):
            lines.append(f"SP_INLINE {name} __sp_mask_value({base}{n} v) {{ return {name}(v); }}")
        for op in ("==", "!=", "&", "|", "^", "&&", "||"):
            values = ", ".join(f"bool(a.{c} {op} b.{c})" for c in fields)
            lines.append(f"SP_INLINE {name} operator{op}({name} a, {name} b) {{ return {{{values}}}; }}")
        lines.append(f"SP_INLINE {name} operator!({name} a) {{ return {name}(" + ", ".join("!a." + c for c in fields) + "); }")
        lines.append("namespace metal {")
        for fun, op in (("all", " && "), ("any", " || ")):
            lines.append(f"SP_INLINE bool {fun}({name} a) {{ return " + op.join("a." + c for c in fields) + "; }")
        values = ", ".join(f"m.{c} ? b[{i}] : a[{i}]" for i, c in enumerate(fields))
        lines += [f"template<class T> SP_INLINE T select(T a,T b,{name} m) {{return T{{{values}}};}}", "}"]
        for base in scalars:
            values = ", ".join(base + "(a." + c + ")" for c in fields)
            for qualifiers in ("const thread", "const device", "SP_READONLY_CONSTANT"):
                lines.append(f"SP_INLINE {base}{n} __sp_make_{base}{n}({qualifiers} {name} &a) {{ return {{{values}}}; }}")
            # Stock CLC++ leaves a returned record prvalue in the default space.
            lines.append(f"SP_INLINE {base}{n} __sp_make_{base}{n}(const {name} &&a) {{ return {{{values}}}; }}")
    return "\n".join(lines)


def stdlib(language, qualified_methods=False, storage_copies=False, *, constant_copies=False,
           math_available=True, bool_vectors=False):
    lines = [
        """
typedef unsigned char uchar;
typedef unsigned short ushort;
typedef unsigned int uint;
typedef unsigned long ulong;
typedef __SIZE_TYPE__ size_t;
#define object_data __attribute__((address_space(6)))
#define SP_INLINE static inline __attribute__((always_inline))
#define __sp_device_coherent volatile __attribute__((address_space(201)))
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
    members = storage_operators("T", copy_body) if storage_copies else ""
    if constant_copies:
        # OpenCL's generic address space excludes constant storage. A defaulted
        # overload lets Clang copy each member, including arrays of records,
        # and retains aggregate initialization and deleted-member diagnostics.
        members += (" T() = default; T(const T&) = default; T(T&&) = default;"
                    " T& operator=(const T&) = default; T& operator=(T&&) = default;"
                    " T(const __constant T&) = default;")
    lines.append("#define SP_COPY(T) " + members)
    if qualified_methods:
        lines.append("""
#pragma OPENCL EXTENSION cl_khr_fp16 : enable
#define read_write sp_access_read_write
#define local __sp_msl_local
#define device __global
#define constant __constant
#define SP_READONLY_CONSTANT const __constant
#define threadgroup __local
#define thread __private
""")
    else:
        lines.append("""
typedef _Float16 half;
#define device __attribute__((address_space(1)))
#define constant const __attribute__((address_space(2)))
#define SP_READONLY_CONSTANT constant
#define threadgroup __attribute__((address_space(3)))
#define thread
""")
    lines.append("""
template<class T> using __sp_thread_value = thread T;
template<class T, bool = __is_class(T)> struct __sp_call_result { using type = T; };
template<class T> struct __sp_call_result<T, true> { using type = thread T; };
#define __sp_thread_call(F, ...) static_cast<typename __sp_call_result<decltype(F(__VA_ARGS__))>::type>(F(__VA_ARGS__))
namespace std {
template<class T> class initializer_list {
    const thread T *first;
    size_t count;
public:
    using value_type = T;
    using size_type = size_t;
    using reference = const thread T &;
    using const_reference = reference;
    using iterator = const thread T *;
    using const_iterator = iterator;
    constexpr initializer_list() : first(nullptr), count(0) {}
    constexpr size_t size() const { return count; }
    constexpr const_iterator begin() const { return first; }
    constexpr const_iterator end() const { return first + count; }
};
}
namespace metal { using std::initializer_list; }
""")
    vectors = [base for base in SCALARS if base != "bool"]
    for base in vectors:
        for n in (2, 3, 4):
            lines.append(f"typedef {base} {base}{n} __attribute__((ext_vector_type({n})));")
    if bool_vectors:
        lines.append(boolean_vectors(vectors))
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
        lines.extend([
            "#ifndef SWEETPAD_METAL_NEW",
            "inline void *operator new(__SIZE_TYPE__, void *storage) noexcept { return storage; }",
            "#endif",
        ])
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
    def parse(cls, text, dimensions_for=None):
        attrs = attributes(text)
        if "id" in attrs and any("id" in attributes(group[0]) and re.search(r"(?<!\])\]\s*$", text[:group.start()])
                                 for group in ATTR.finditer(text)):
            raise ValueError("id applies to the argument-buffer field before its array bounds")
        decl = ATTR.sub("", text).strip()
        shape = re.search(r"\b(" + NAME + r")\s*(\[.*\])$", decl, re.S)
        dimensions = ()
        if shape:
            if re.fullmatch(r"(?:\[\s*\d+\s*\]\s*)+", shape[2]):
                dimensions = tuple(map(int, re.findall(r"\d+", shape[2])))
            elif dimensions_for:
                dimensions = dimensions_for(shape[1])
            else:
                raise ValueError(f"unsupported Metal array bound in '{decl}'")
            if not all(dimensions):
                raise ValueError("zero-length Metal arrays are not implemented")
            decl = decl[:shape.end(1)]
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


def dependent_constructors(head, body, template_aliases):
    """Supply stock Clang's missing Metal functional cast after template substitution."""
    # Keep the type expression intact so Clang resolves the vector element and
    # count at the point of instantiation. Ordinary declarations stay untouched.
    body = re.sub(r"(?<![\w:])((?:metal\s*::\s*)?vec\s*<[^<>{};()]+>)\s*\(",
                  r"__sp_vector_parts<\1>::make(", body)
    if template_aliases:
        aliases = "|".join(sorted(template_aliases))
        body = re.sub(r"(?<![\w.:>])((?:" + aliases + r")\s*<[^<>{};()]+>)\s*\(",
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
    parts = ["""template<class D> struct __sp_vector_parts {
        template<class... A> static inline D make(A&&... a) { return D(static_cast<A&&>(a)...); }
    };"""]
    for base in sorted(SCALARS.keys() - {"bool"}):
        for lanes in (2, 3, 4):
            vec = f"{base}{lanes}"
            parts.append(f"template<> struct __sp_vector_parts<{vec}> {{ "
                         f"template<class A> static inline {vec} make(A a) {{ return __sp_construct<{vec}>(a); }} "
                         f"template<class A, class B, class... R> static inline {vec} make(A a, B b, R... r) "
                         f"{{ return __sp_make_{vec}(a,b,r...); }} }};")
    return "\n".join(parts) + "\n"


def materialize_conditional_records(path, diagnostic):
    """Give an unqualified record prvalue the thread space of the other arm."""
    pos = r"\{(\d+):(\d+)-(\d+):(\d+)\}"
    message = (r"^" + re.escape(str(path)) + r":\d+:\d+:" + pos + pos
               + r": error: incompatible operand types \('([^']+)' and '([^']+)'\)")
    source = path.read_bytes()
    starts = [0, *(m.end() for m in re.finditer(b"\n", source))]
    edits = set()
    for error in re.finditer(message, diagnostic, re.M):
        left, right = error.group(9, 10)
        if right == "__private " + left:
            extent = error.group(1, 2, 3, 4)
        elif left == "__private " + right:
            extent = error.group(5, 6, 7, 8)
        else:
            continue
        a, b, c, d = map(int, extent)
        start, end = starts[a-1]+b-1, starts[c-1]+d-1
        edits.add((start, end))
    for start, end in sorted(edits, reverse=True):
        value = source[start:end]
        cast = b"static_cast<typename __sp_call_result<decltype((" + value + b"))>::type>(" + value + b")"
        source = source[:start] + cast + source[end:]
    if edits:
        path.write_bytes(source)
    return bool(edits)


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


def parse(source, language, *, native_vectors=False, comparison_scopes=None):
    # Inspect only declaration boundaries. Leave expressions and function bodies to Clang.
    structs, aliases, entries, chunks = {}, {}, [], []
    type_declarations = []
    # LLVM 14 rejects bool as an ext_vector_type element even in an
    # uninstantiated template. Preserve N for overload deduction.
    source = re.sub(r"\b(?:metal::)?vec\s*<\s*bool\s*,", "__sp_bool_vector<", source)
    # A parenthesized pointer or reference declarator can follow a vector
    # type. Keep it out of the function-like vector constructor macros.
    declarator = r"\b(?:metal::)?(float|half|u?int|u?short|u?char|u?long)([234])(?=\s*\(\s*[*&]+\s*\w*\s*\)\s*[\[(])"
    source = re.sub(declarator, r"metal::vec<\1,\2>", source)
    thread_constructors = set(re.findall(r"\bbool[234]\b", source)) if not native_vectors else set()
    record_functions = set()
    template_aliases = set(re.findall(r"\btemplate\s*<[^;{}]+?>\s*using\s+(" + NAME + r")\s*=", source))
    record_types = set(re.findall(r"\b(?:struct|class)\s+(" + NAME + r")\s*\{", source))
    record_result = r"\b((?:depth|texture)\w*|" + "|".join(sorted(record_types) or ["(?!)"]) + r")"
    record_result += r"(?:\s*<[^{}();]+>)?\s+(" + NAME + r")\s*\("
    source = re.sub(r"^\s*#pragma[^\n]*", "", source, flags=re.M)
    start, i = 0, 0
    while i < len(source):
        if source[i] == ";":
            decl = source[start : i + 1]
            if (re.match(r"\s*(?:using\b|typedef\b|(?:template\s*<[^;{}]+?>\s*)?(?:struct\s+\w+\s*;|using\b))", decl)
                    or layouts.LAYOUT_CONSTANT.match(decl)):
                type_declarations.append(decl)
            if "(" in decl and "=" not in decl.partition("(")[0]:
                decl = value_parameter_spaces(decl, language)
            alias = re.fullmatch(r"\s*using\s+(" + NAME + r")\s*=\s*(.*?)\s*;", decl, re.S)
            if alias:
                aliases[alias[1]] = " ".join(alias[2].split())
            array_alias = re.fullmatch(r"\s*typedef\s+(.+?)\s+(" + NAME + r")\s*((?:\[\s*\d+\s*\]\s*)+)\s*;", decl, re.S)
            if array_alias:
                aliases[array_alias[2]] = array_alias[1].strip() + array_alias[3]
            if thread_constructors:
                typedef = re.fullmatch(r"\s*typedef\s+(.+?)\s+(" + NAME + r")\s*;", decl, re.S)
                if alias or typedef:
                    rhs, name = (alias[2], alias[1]) if alias else typedef.groups()
                    if rhs.split("<", 1)[0].strip() in thread_constructors:
                        thread_constructors.add(name)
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
                body = dependent_constructors(head, body, template_aliases)
                if record_functions and head.rstrip().endswith(")"):
                    # A Metal record returned by value lives in thread storage.
                    # Keep references intact when a helper has other overloads.
                    calls = r"(?<![\w.:>])(" + "|".join(sorted(record_functions)) + r")\s*\("
                    body = re.sub(calls, r"__sp_thread_call(\1, ", body)
                if head.rstrip().endswith(")") and (returned := re.search(record_result, head)):
                    record_functions.add(returned[2])
                if thread_constructors and head.rstrip().endswith(")"):
                    # Stock CLC++ gives an unqualified temporary a different
                    # address space from a named local. Preserve overload selection.
                    names = "|".join(sorted(thread_constructors))
                    construct = r"(?<![\w.:>])((?:" + names + r")(?:\s*<[^;{}()<>]+>)?)\s*\("
                    body = re.sub(construct, r"__sp_thread_value<\1>(", body)
            if re.fullmatch(r"\s*typedef\s+struct\s*", head):
                alias = re.match(r"\s*(" + NAME + r")\s*;", source[end:])
                if not alias:
                    raise ValueError("unsupported anonymous struct typedef")
                structs[alias[1]] = body[1:-1]
                type_declarations.append(f"struct {alias[1]} {body};")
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
            if comparison_scopes is not None:
                relations.add_scope(comparison_scopes, head, body)
            # Offer storage-qualified assignment for trivial aggregates. Template
            # overloads leave the implicit C++ special members and triviality intact.
            aggregate = re.fullmatch(
                r"\s*(?:template\s*<[^{};]+>\s*)?struct\s+(" + NAME + r")\s*", head, re.S
            )
            specialization = re.match(r"\s*template\s*<[^{};]*>\s*struct\s+\w+\s*<", head)
            if aggregate or specialization or re.match(r"\s*enum\b", head):
                type_declarations.append(head + body + ";")
            if aggregate and not native_vectors and re.search(
                r"\b" + aggregate[1] + r"\s*\([^;{}]*\)\s*thread\b", body
            ):
                thread_constructors.add(aggregate[1])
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
    return structs, aliases, entries, translated, type_declarations
