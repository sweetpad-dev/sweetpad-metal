"""MSL function constants and Metal's per-function specialization table."""

import re
import struct

from msl import primitive

DATA_TYPES = {
    "float": 3,
    "half": 16,
    "int": 29,
    "uint": 33,
    "short": 37,
    "ushort": 41,
    "char": 45,
    "uchar": 49,
    "bool": 53,
    "long": 81,
    "ulong": 85,
}
DATA_TYPES.update({name + str(n): tag + n - 1 for name, tag in DATA_TYPES.items()
                   if name != "bool" for n in (2, 3, 4)})
DECL = re.compile(r"\bconstant\s+((?:(?:unsigned|signed)\s+)?\w+)\s+(\w+)\s*\[\[\s*function_constant\(\s*(\d+)\s*\)\s*\]\]\s*;")


def lower(source):
    constants = {}
    ids = set()

    def replace(m):
        typ, name, slot = m[1], m[2], int(m[3])
        typ = re.sub(r"^unsigned\s+", "u", re.sub(r"^signed\s+", "", typ))
        if typ not in DATA_TYPES:
            raise ValueError(f"unsupported function constant type {typ}")
        if slot > 65535:
            raise ValueError(f"function constant index {slot} exceeds 65535")
        if slot in ids or name in constants:
            raise ValueError(f"duplicate function constant {name} at index {slot}")
        ids.add(slot)
        symbol = f"_Z{len(name)}{name}.MTL_FC_INIT_{slot}_{primitive(typ)[2]}"
        constants[name] = (typ, slot, symbol)
        return f'extern constant {typ} {name} asm("{symbol}");'

    source = DECL.sub(replace, source)
    if constants:
        source = (
            'bool sp_fc_defined(constant void*) asm("air.is_function_constant_defined") __attribute__((const));\n'
            "#define is_function_constant_defined(value) sp_fc_defined(&(value))\n" + source
        )
    return source, constants


def initializers(ir, constants, md):
    # Clang 14 emits an AS0 invariant.start on dynamically initialized AS2
    # globals. Their lifetime is the entire library. Drop the unused hint so
    # LLVM can discard dead initializers before deriving the public interface.
    # Keeping the result slot preserves LLVM's numbering of anonymous values.
    marker = (
        r"^(  %[-\w.]+ = )(?:tail )?call \{\}\* @llvm\.invariant\.start\.p0i8\(i64 \d+, "
        r"i8\* bitcast \([^\n()]+ addrspace\(2\)\* @[\w.$]+ to i8\*\)\)(?: #\d+)?$"
    )
    if "@llvm.invariant.end." not in ir:
        ir = re.sub(marker, r"\1bitcast i8* null to {}*", ir, flags=re.M)
    for name, (typ, slot, symbol) in constants.items():
        scalar, size, _ = primitive(typ)
        scalar = "i8" if typ == "bool" else scalar
        pattern = "^@" + re.escape(symbol) + r" = external [^\n]+$"
        if not re.search(pattern, ir, re.M):
            continue
        data = (
            f"@{symbol} = linkonce_odr hidden addrspace(2) externally_initialized constant {scalar} undef, "
            f'section "air.fc_initializer", align {size}'
        )
        ir = re.sub(pattern, lambda _: data, ir, flags=re.M)
        md.add(
            "function_constants",
            f"{scalar} addrspace(2)* @{symbol}",
            f'!"{typ}"',
            f'!"{name}"',
            f"i32 {slot}",
        )
    return ir


DESCRIPTOR = re.compile(r'[^@]+@([\w.$]+), !"(\w+)", !"(\w+)", i32 (\d+)(?:, i1 (true|false))?')


def active_uses(ir, symbol):
    active = re.compile(r"@" + re.escape(symbol) + r"(?![\w.$])")
    return [line for line in ir.splitlines() if line.startswith("  ") and active.search(line)]


def public_table(ir, descriptors):
    table = []
    for data in descriptors:
        constant = DESCRIPTOR.fullmatch(data)
        if not constant:
            if re.match(r".*?\* null,", data):
                continue
            raise ValueError("unsupported AIR function constant descriptor")
        symbol, typ, name, slot, flag = constant.groups()
        if typ not in DATA_TYPES:
            raise ValueError(f"unsupported reflected function constant type {typ}")
        uses = active_uses(ir, symbol)
        if uses:
            required = (
                flag == "true"
                if flag
                else not any("@air.is_function_constant_defined(" in line for line in uses)
            )
            table.append(
                name.encode() + b"\0" + struct.pack("<BHB", DATA_TYPES[typ], int(slot), required)
            )
    return struct.pack("<H", len(table)) + b"".join(table) if table else b""


def prune(ir):
    dead = set(re.findall(r'^!(\d+) = (?:distinct )?!\{null, !"\w+", !"\w+", i32 \d+\}$', ir, re.M))

    def keep(m):
        refs = [r for r in re.findall(r"!(\d+)", m[1]) if r not in dead]
        return "!air.function_constants = !{" + ", ".join("!" + r for r in refs) + "}" if refs else ""

    return re.sub(r"^!air\.function_constants = !\{([^}]*)\}$", keep, ir, flags=re.M) if dead else ir


def linked_descriptors(ir):
    ir = prune(ir)
    group = re.search(r"^!air\.function_constants = !\{(.*)\}$", ir, re.M)
    if not group:
        return ir
    live = []
    for n in re.findall(r"!(\d+)", group[1]):
        node = re.search("^!" + n + r" = !\{(.*)\}$", ir, re.M)
        value = DESCRIPTOR.fullmatch(node[1])
        if not value:
            raise ValueError("unsupported linked function constant")
        uses = active_uses(ir, value[1])
        if uses:
            live.append("!" + n)
            if not value[5] and not any("@air.is_function_constant_defined(" in use for use in uses):
                ir = ir.replace(node[0], node[0][:-1] + ", i1 true}")
    return ir.replace(group[0], "!air.function_constants = !{" + ", ".join(live) + "}" if live else "")
