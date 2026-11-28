"""Read instantiated C++ storage layouts from the same Clang that compiles the shader."""
import math
import re


LAYOUT_CONSTANT = re.compile(
    r"\s*(?:(?:static|extern)\s+)?(?:constant|constexpr|const)\s+(?:const\s+)?"
    r"(?:unsigned\s+|signed\s+)?(?:bool|u?char|u?short|u?int|u?long|size_t|float|half)\s+(\w+)\s*(?:=|asm\b)")


def layout_declarations(declarations):
    # Compile only the global initializers the type declarations reference.
    # Other globals may depend on function specialization or a shader helper.
    needed = set()
    retained = []
    for decl in reversed(declarations):
        match = LAYOUT_CONSTANT.match(decl)
        if match and match[1] not in needed:
            continue
        retained.append(decl)
        needed.update(re.findall(r"\b[A-Za-z_]\w*\b", decl))
    return "\n".join(reversed(retained))


def array_dimensions(dump, record_name, field):
    for block in dump.split("*** Dumping AST Record Layout"):
        if not re.match(r"\s*0 \| (?:struct|class) " + re.escape(record_name) + r"\n", block):
            continue
        match = re.search(r"^ *\d+ \|   \S[^\n]*?((?:\[\d+\])+)"
                          r" " + re.escape(field) + r"$", block, re.M)
        if match:
            return tuple(map(int, re.findall(r"\d+", match[1])))
    raise ValueError(f"Clang omitted the array dimensions of {record_name}.{field}")


def instantiated(dump, declarations):
    records = {}
    for block in dump.split("*** Dumping AST Record Layout"):
        match = re.search(r"^\s*0 \| (?:struct|class) (.+)\n", block, re.M)
        if match:
            records[match[1]] = block[match.end():]
    dependent = {}
    for declaration in declarations:
        head = re.match(r"\s*template\s*<(.*?)>\s*struct\s+(\w+)\s*\{", declaration, re.S)
        if not head:
            continue
        parameters = re.findall(r"\b(?:class|typename)\s+(\w+)", head[1])
        body = declaration[head.end():declaration.rfind("}")]
        while re.search(r"\{[^{}]*\}", body):
            body = re.sub(r"\{[^{}]*\}", " ", body)
        if parameters:
            dependent[head[2]] = set(re.findall(r"\b(?:" + "|".join(parameters) + r")\s+(\w+)\s*(?:\[|;)", body))

    def record(name):
        block = records[name]
        size = re.search(r"\[sizeof=(\d+), dsize=\d+, align=(\d+),", block)
        if not size:
            raise ValueError(f"missing Clang storage size for {name}")
        fields = []
        for offset, decl in re.findall(r"^ *([^ |]+) \|   (\S[^\n]*)$", block, re.M):
            member = re.fullmatch(r"(.*?)((?:\[\d+\])*) (\w+)", decl)
            if not member or not offset.isdecimal():
                raise ValueError(f"unsupported Clang storage field {decl}")
            typ, dims, field = member.groups()
            count = math.prod(map(int, re.findall(r"\d+", dims))) if dims else 0
            key = re.sub(r"^(struct|class) ", "", typ)
            packed = re.fullmatch(r"packed_(?:float|half|u?int|u?short|u?char)[234]", key)
            nested = record(key) if key in records and not packed else None
            # A source-level type parameter retains its substituted type spelling.
            # An explicitly named specialization reflects the primary record name.
            spelling = re.sub(r"\b(?:struct|class) ", "", key)
            if nested and field not in dependent.get(name.partition("<")[0], ()):
                spelling = spelling.partition("<")[0]
            spelling = {"unsigned int": "uint", "unsigned short": "ushort", "unsigned char": "uchar",
                        "unsigned long": "ulong", "signed char": "char"}.get(spelling, spelling)
            fields.append((int(offset), spelling, count, field, nested))
        return int(size[1]), int(size[2]), fields

    if "__sp_layout_probe" not in records:
        raise ValueError("Clang omitted the requested Metal storage layout")
    holder = record("__sp_layout_probe")
    if len(holder[2]) != 1 or holder[2][0][4] is None:
        raise ValueError("expected a complete record in the Metal layout probe")
    return holder[2][0][4]
