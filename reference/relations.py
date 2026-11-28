"""Convert LLVM 14's comparison vectors to Metal's byte-per-lane Boolean vectors."""

import json
import re
import subprocess


OPS = {"<", "<=", ">", ">=", "==", "!="}
BEGIN = "#pragma sweetpad_comparison_body_begin"
END = "#pragma sweetpad_comparison_body_end"
VECTOR = r"(?:float|half|u?int|u?short|u?long|u?char)[234]"
CONSTRUCTOR = re.compile(r"\b" + VECTOR + r"\s*\(")
OPERATORS = re.compile(r"<<|>>|->|==|!=|<=|>=|[<>()]")


def needed(source):
    if re.search(r"\bis(?:un)?ordered\s*\(", source):
        return True
    if not re.search(r"==|!=|[<>]", source):
        return False
    if re.search(r"\bbool[234]\b|\bvec\s*<\s*bool|\bauto\s+\w+\s*=", source):
        return True
    # A comparison in a sibling argument does not convert a vector mask.
    # Track nested calls so a scalar predicate following float3(...) leaves
    # an otherwise native kernel on the direct Clang path.
    for constructor in CONSTRUCTOR.finditer(source):
        depth = 1
        for token in OPERATORS.finditer(source, constructor.end()):
            if token[0] in OPS:
                return True
            if token[0] == "(":
                depth += 1
            elif token[0] == ")":
                depth -= 1
                if depth == 0:
                    following = source[token.end():].lstrip()
                    comparison = OPERATORS.match(following)
                    if comparison and comparison[0] in OPS:
                        return True
                    break
    return False


def add_scope(scopes, head, body):
    if not re.search(r"==|!=|[<>]", body):
        return
    if "__sp_body_" in head:
        scopes.add("__sp_body_")
        return
    record = re.search(r"\b(?:struct|class)\s+(\w+)\s*$", head)
    # Ordinary records only contain fields. Methods and helper functions may
    # produce masks too. An unrecognized declaration requests an unfiltered AST.
    if record and "{" not in body[1:-1]:
        return
    name = record or re.search(r"\b(\w+)\s*\([^()]*\)\s*(?:const\s*)?$", head)
    scopes.add(name[1] if name else "")


def lower(path, compiler, scopes, run):
    if not scopes:
        return
    # Expand constructor macros once so every AST offset is a byte offset in
    # the same file, including comparisons nested inside a vector constructor.
    expanded = run([*compiler, "-E", "-P", path])
    lo, hi = expanded.index(BEGIN.encode()), expanded.index(END.encode())
    path.write_bytes(expanded)
    spans = set()

    def visit(n):
        if n.get("kind") == "BinaryOperator" and n.get("opcode") in OPS:
            typ = n["type"]
            if "ext_vector_type" in typ.get("desugaredQualType", typ["qualType"]):
                extent = n["range"]
                first, last = extent["begin"], extent["end"]
                if lo < first.get("offset", -1) <= last.get("offset", -1) < hi:
                    spans.add((first["offset"], last["offset"] + last["tokLen"]))
        for child in n.get("inner", []):
            visit(child)

    for name in sorted(scopes if "" not in scopes else {""}):
        select = ["-Xclang", "-ast-dump-filter", "-Xclang", name] if name else []
        # Clang retains typed subexpressions in its recovery AST, including
        # comparisons that cannot yet initialize a Metal Boolean vector.
        ast = subprocess.run([*compiler, "-Xclang", "-ast-dump=json", *select, "-fsyntax-only",
                              "-ferror-limit=0", path], capture_output=True)
        stream = ast.stdout.decode()
        decoder, pos = json.JSONDecoder(), 0
        while pos < len(stream):
            node, pos = decoder.raw_decode(stream, pos)
            visit(node)
            while pos < len(stream) and stream[pos].isspace():
                pos += 1
    edits = {}
    for first, end in spans:
        edits.setdefault(first, [0, 0])[1] += 1
        edits.setdefault(end, [0, 0])[0] += 1
    result, last = [], 0
    for pos, (close, open_) in sorted(edits.items()):
        result.extend((expanded[last:pos], b")" * close, b"__sp_mask_value(" * open_))
        last = pos
    path.write_bytes(b"".join([*result, expanded[last:]]))
