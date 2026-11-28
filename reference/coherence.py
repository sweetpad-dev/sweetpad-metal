"""Preserve device-coherent memory accesses until they can be emitted as AIR calls."""
import re


def qualifiers(source, language):
    if not re.search(r"\b(?:coherent|memory_coherence_(?:threadgroup|device))\b", source):
        return source
    if language < (3, 2):
        raise ValueError("device coherence requires MSL 3.2 or later")
    qualifier = r"coherent(?:\s*\(\s*device\s*\))?"
    source = re.sub(r"\b(?:" + qualifier + r"\s+device\b|device\s+" + qualifier + r"(?!\w))",
                    "__sp_device_coherent", source)
    if re.search(r"\bcoherent\b", source):
        raise ValueError("coherent requires a device address space")
    return source


def memory_operations(ir):
    # Volatile on this private address space keeps Clang's early optimizer
    # from folding observable accesses. Real AIR uses ordinary device pointers.
    marker = "addrspace(201)"
    if marker not in ir:
        return ir
    scalar = r"(?:i(?:8|16|32|64)|float|half)"
    value_type = rf"(?:{scalar}|<[234] x {scalar}>)"
    pointer = rf"(?P<type>{value_type}) addrspace\(201\)\* (?P<ptr>.+)"
    load = re.compile(rf"(?P<lhs> +%[^ ]+ = )load volatile {value_type}, {pointer}, align \d+.*")
    store = re.compile(rf"(?P<lhs> +)store volatile {value_type} (?P<value>.+), {pointer}, align \d+.*")
    declarations = set()
    lines = []
    for line in ir.splitlines():
        match = load.fullmatch(line) or store.fullmatch(line)
        if not match:
            lines.append(line)
            continue
        typ, ptr = match["type"], match["ptr"]
        token = typ.replace("float", "f32").replace("half", "f16")
        token = re.sub(r"<(\d+) x (\w+)>", r"v\1\2", token)
        operation = "store" if match.re is store else "load"
        symbol = f"@air.{operation}.device_coherent.{token}.p1{token}"
        pointer_type = typ + " addrspace(1)*"
        result = "void" if operation == "store" else typ
        params = ([typ] if operation == "store" else []) + [pointer_type]
        values = ([typ + " " + match["value"]] if operation == "store" else []) + [pointer_type + " " + ptr]
        declarations.add(f"declare {result} {symbol}({', '.join(params)}) nounwind")
        lines.append(f"{match['lhs']}call {result} {symbol}({', '.join(values)})")
    return ("\n".join([*lines, *sorted(declarations)]) + "\n").replace(marker, "addrspace(1)")
