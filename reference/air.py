"""Finish target-specific address spaces and public vertex reflection after optimization."""

import re
from msl import split


def specialize_memory_copies(ir):
    """Recover the concrete address spaces of Clang's inlined aggregate copies."""
    calls = re.compile(
        r"@(llvm\.(?:memcpy|memmove)\.p(\d+)i8\.p(\d+)i8\.i(?:32|64))\(([^,\n]+), ([^,\n]+),"
    )
    declarations = {}

    def function(match):
        body = match[0]
        casts = {
            result: (space or "0", source)
            for result, space, source in re.findall(
                r"^  (%[\w.$-]+) = addrspacecast i8(?: addrspace\((\d+)\))?\* (%[\w.$-]+) to i8 addrspace\(4\)\*$",
                body,
                re.M,
            )
        }

        def narrow(call):
            symbol, dest, src, first, second = call.groups()
            if "4" not in (dest, src):
                return call[0]
            spaces, args = [dest, src], [first, second]
            for i, arg in enumerate(args):
                if spaces[i] != "4":
                    continue
                value = re.search(r"%[\w.$-]+$", arg)
                if not value or value[0] not in casts:
                    return call[0]
                space, pointer = casts[value[0]]
                typ = f"i8 addrspace({space})*" if space != "0" else "i8*"
                args[i] = arg[: value.start()].replace("i8 addrspace(4)*", typ, 1) + pointer
                spaces[i] = space
            new = symbol.replace(f".p{dest}i8.p{src}i8.", f".p{spaces[0]}i8.p{spaces[1]}i8.")
            if (
                not re.search(r"^declare void @" + re.escape(new) + r"\(", ir, re.M)
                and new not in declarations
            ):
                decl = re.search(
                    r"^declare void @" + re.escape(symbol) + r"\(([^,]+), ([^,]+), (.*)$", ir, re.M
                )
                if not decl:
                    raise ValueError(f"missing declaration for {symbol}")
                formals = []
                for param, space in zip(decl.groups()[:2], spaces):
                    typ = f"i8 addrspace({space})*" if space != "0" else "i8*"
                    formals.append(re.sub(r"^i8(?: addrspace\(\d+\))?\*", lambda _: typ, param))
                declarations[new] = f"declare void @{new}({formals[0]}, {formals[1]}, {decl[3]}"
            return f"@{new}({args[0]}, {args[1]},"

        return calls.sub(narrow, body) if casts else body

    ir = re.sub(r"^define [^\n]*\{\n.*?^\}", function, ir, flags=re.M | re.S)
    return ir + ("\n" + "\n".join(declarations.values()) + "\n" if declarations else "")


def constant_tables(ir):
    """Move Clang's synthesized constant pools from the default to the AIR constant address space."""
    # Clang may synthesize a lookup table from an automatic array initializer or a switch.
    # Match the outer LLVM type, which may itself be an array of vectors or aggregates.
    pattern = r"^@([\w.$]+) = ((?:private|internal) (?:unnamed_addr )?)constant (.+)$"
    for m in list(re.finditer(pattern, ir, re.M)):
        symbol, attrs, tail = m.groups()
        end = 0
        if tail[0] in "[<{":
            depth = 0
            for end, c in enumerate(tail, 1):
                depth += int(c in "[<{") - int(c in "]>}")
                if not depth:
                    break
        else:
            end = tail.find(" ")
        typ = tail[:end]
        ir = ir.replace(m[0], f"@{symbol} = {attrs}addrspace(2) constant {tail}")
        pointer = f"{typ}* @{symbol}"
        cast = f"{typ}* addrspacecast ({typ} addrspace(2)* @{symbol} to {typ}*)"
        ir = re.sub(re.escape(pointer) + r"(?![\w.$])", lambda _: cast, ir)
    return ir


def validate_derivatives(ir, entries):
    operations = ("air.dfdx.", "air.dfdy.", "air.fwidth.")
    if not any("@" + op in ir for op in operations):
        return
    # The restriction follows optimized calls, including non-inlined helpers.
    # Visible and stitchable functions may be used from a fragment.
    calls = {}
    for name, body in re.findall(r"^define [^\n]*?@([\w.$]+)\([^\n]*\{\n(.*?)^\}", ir, re.M | re.S):
        calls[name] = set(re.findall(r"\bcall [^\n@]*@([\w.$]+)\(", body))
    for entry in entries:
        if entry.kind in ("visible", "stitchable", "fragment"):
            continue
        pending, seen = [entry.name], set()
        while pending:
            symbol = pending.pop()
            if symbol.startswith(operations):
                raise ValueError(f"{entry.kind} function '{entry.name}' uses unsupported derivative {symbol.split('.')[1]}")
            if symbol not in seen:
                seen.add(symbol)
                pending.extend(calls.get(symbol, ()))


def argument_activity(ir):
    """Mark inactive vertex attributes and resource bindings after optimization."""
    nodes = dict(re.findall(r"^!(\d+) = !\{(.*)\}$", ir, re.M))
    appended = []
    next_id = max(map(int, re.findall(r"^!(\d+) = ", ir, re.M)), default=-1) + 1

    def node(value):
        index = next_id + len(appended)
        appended.append(f"!{index} = !{{{value}}}")
        return f"!{index}"

    def stage(group):
        entries = []
        for n in re.findall(r"!(\d+)", group[2]):
            entry = nodes[n]
            m = re.search(r"@([\w.$]+), !\d+, !(\d+)", entry)
            if not m:
                raise ValueError(f"invalid {group[1]} entry registration")
            body = re.search(r"^define [^@\n]*@" + re.escape(m[1]) +
                             r"\(([^\n]*)\)[^\n{]*\{\n(.*?)^\}", ir, re.M | re.S)
            if not body:
                raise ValueError(f"missing body of {group[1]} function {m[1]}")
            # LLVM can rename a parameter if a local already owns its requested
            # name. AIR registration indices always refer to signature order.
            references = set(re.findall(r"%[-\w.$]+", body[2]))
            used = {str(i) for i, param in enumerate(split(body[1]))
                    if (name := re.search(r"%[-\w.$]+$", param)) and name[0] in references}
            inputs = []
            changed = False
            # Native raster wrappers name the flattened arguments by AIR slot.
            native_raster = "!sweetpad.metal.graphics" in body[0].split("\n", 1)[0]
            kinds = ("vertex_input|stage_in|buffer|indirect_buffer|texture|sampler"
                     + ("|position|fragment_input|vertex_id" if native_raster else ""))

            for param in re.findall(r"!(\d+)", nodes[m[2]]):
                value = nodes[param]
                slot = re.match(r'i32 (\d+), !"air\.(?:' + kinds + r')"', value)
                if slot and slot[1] not in used and '!"air.arg_unused"' not in value:
                    inputs.append(node(value + ', !"air.arg_unused"'))
                    changed = True
                else:
                    inputs.append("!" + param)
            if changed:
                args = node(", ".join(inputs))
                entries.append(node(entry[:m.start(2) - 1] + args + entry[m.end(2):]))
            else:
                entries.append("!" + n)
        return f"!air.{group[1]} = !{{{', '.join(entries)}}}"

    result = re.sub(r"^!air\.(vertex|fragment|kernel|object|mesh|visible|intersection) = !\{(.*)\}$", stage, ir, flags=re.M)
    return result + "\n" + "\n".join(appended)
