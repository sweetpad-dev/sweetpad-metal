"""Read instantiated C++ storage layouts from the same Clang that compiles the shader."""
import math
import re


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
