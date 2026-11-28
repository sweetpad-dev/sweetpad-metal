"""Read the declarations in §6.13 of the pinned MSL 4.1 PDF (Poppler layout text)."""
import csv
import hashlib
import io
import re
import subprocess
from collections import Counter

PDF_SHA256 = "41538b30d2f1140a5b2a0c84ce0a9f7b67bf0c707e224cfea0bfe5a44aa26cf5"
RECEIVERS = ("", "texture1d", "texture1d_array", "texture2d", "texture2d_array",
             "texture3d", "texturecube", "texturecube_array", "texture2d_ms",
             "texture2d_ms_array", "depth2d", "depth2d_array", "depth2d_ms",
             "depth2d_ms_array", "depthcube", "depthcube_array", "texture_buffer",
             "read_write texture", "free function")
FETCH_OPS = ("add", "and", "max", "min", "or", "sub", "xor")
CONSTRUCTORS = ("bias", "level", "gradient2d", "gradient3d", "gradientcube", "min_lod_clamp")
HEAD = re.compile(r"(?:(?P<result>Tv|T|uint|float|bool|void|sparse_color-Tv?|(?:sparse_)?block_color<[^>]+>|"
                  r"constexpr (?:bool|T const|T))\s+(?P<method>[a-z]\w*)|"
                  r"(?P<ctor>(?:constexpr )?sparse_color|bias|level|gradient2d|gradient3d|gradientcube|min_lod_clamp))\s*\(")
HEADER = re.compile(r"6\.13\.(\d+)\s+[A-Z0-9]")
TYPES = {"Tv": "vec4<T>", "sparse_color-T": "sparse<T>", "sparse_color-Tv": "sparse<vec4<T>>",
         "constexpr bool": "bool", "constexpr T": "T", "constexpr T const": "const T"}


def section_lines(text):
    inside = False
    for page, body in enumerate(text.split("\f"), 1):
        for line in body.splitlines():
            line = line.strip()
            if line == "6.13 Texture Functions" and page > 10:
                inside = True
            if inside and line == "6.14 Imageblock Functions":
                return
            if inside and line and not re.match(r"^(?:2026-06-04|Page \d+ of 383$)", line):
                yield page, line
    raise ValueError("could not find both section boundaries")


def parameters(raw):
    if not raw.strip():
        return []
    # The printed null-test overloads use unnamed template arguments.
    if re.fullmatch(r"\w+<T,\s*access>", raw):
        return [("texture", raw.replace(" ", ""), "")]
    # Some sparse prototypes omit a comma before a gradient. Recognize the
    # two parameter declarations and retain their published type and order.
    raw = re.sub(r"(\b(?:coord|array|face))\s+(gradient(?:2d|3d|cube)\s|float compare_value|ushort lod)", r"\1, \2", raw)
    result = []
    for part in raw.split(","):
        part = part.strip()
        match = re.fullmatch(r"(thread\s+Tv\s*\*|\w+\s+)\s*(\w+)\s*(?:=\s*(.+))?", part)
        if not match:
            raise ValueError(f"unrecognized parameter {part!r} in {raw!r}")
        typ, name, default = match.groups()
        typ = typ.strip()
        typ = typ.replace(" ", "") if "*" in typ else typ
        typ = {"threadTv*": "thread:vec4<T>*", "Tv": "vec4<T>"}.get(typ, typ)
        if default and re.fullmatch(r"int[23]\(0\)", default):
            default = "0"
        result.append((name, typ, default or ""))
    return result


def availability(section, name, args, opt=None):
    types = [typ for _, typ, _ in args]
    names = [role for role, _, _ in args]
    if name in {"sparse_block_read", "block_read"} or ("sampler" in types and name in {"sparse_read", "read"}):
        return "4.1"
    if name.startswith("atomic_"):
        if "offset" in names:
            return "4.1"
        return "4.0" if section in (6, 7) else "3.1"
    if name == "fence":
        return "1.2"
    if name == "is_null_texture":
        if types[0].startswith("depth2d_ms_array"):
            return "macOS 2.0 (see null-depth-ms-array-platform)"
        if types[0].startswith("texture2d_ms_array"):
            return "macOS 2.0 / iOS 2.3"
        return "1.2"
    if name.startswith("sparse_") and section in (1, 2):
        return "macOS 2.3 / iOS 2.2 (sparse 1D unavailable on Apple silicon)"
    if name.startswith("sparse_") and section in (9, 13):
        return "macOS 2.3 / iOS 2.3 (receiver floor)"
    if name.startswith("sparse_") or section == 0 and name in {"resident", "value"}:
        return "macOS 2.3 / iOS 2.2"
    if name.startswith("calculate_"):
        return "macOS 2.2 / iOS 2.3"
    if opt == "min_lod_clamp" or "min_lod_clamp" in types or name == "min_lod_clamp":
        return "2.2"
    if section in (9, 13):
        return "macOS 2.0 / iOS 2.3"
    if section == 16:
        return "2.1"
    if any(t.startswith("ushort") for t in types) and name in {"write", "read"}:
        return "1.2"
    return "base"


def read_catalog(text):
    lines = list(section_lines(text))
    section = 0
    owner = None
    catalog = {}
    printed = Counter()
    i = 0
    while i < len(lines):
        page, line = lines[i]
        i += 1
        heading = HEADER.match(line)
        if heading:
            section = int(heading[1])
        if section == 0 and (m := re.match(r"struct (sparse_block_color|block_color|sparse_color)\s*\{", line)):
            owner = m[1]
        header = HEAD.match(line)
        if not header:
            continue
        if section == 0 and not line.startswith("constexpr "):
            continue
        expr = line.split("//", 1)[0]
        while expr.count("(") > expr.count(")"):
            expr += " " + lines[i][1].split("//", 1)[0]
            i += 1
        tail = expr[header.end():]
        close = tail.rfind(")")
        if close < 0:
            raise ValueError(f"unclosed declaration on page {page}")
        name = header["method"] or header["ctor"].removeprefix("constexpr ")
        receiver = RECEIVERS[section] if section else owner
        if name in CONSTRUCTORS:
            receiver = "sampling option"
        qualifiers = tail[close + 1:].strip().rstrip(";")
        if i < len(lines) and lines[i][1] in ("const", "const;"):
            qualifiers = "const"
        if qualifiers not in ("", "const", "thread", "const thread"):
            raise ValueError(f"unparsed declaration qualifiers {qualifiers!r} on page {page}")
        if line.startswith("constexpr "):
            qualifiers = ("constexpr " + qualifiers).strip()
        if name in ("block_read", "sparse_block_read"):
            qualifiers = "<int W, int H> " + qualifiers
        if receiver in ("block_color", "sparse_block_color"):
            qualifiers = "<int X, int Y> " + qualifiers
        ret = header["result"] or name
        result = TYPES.get(ret, ret.replace("Tv", "vec4<T>").replace(", ", ","))
        args = parameters(tail[:close])
        printed[section] += 1
        choices = [None]
        if any(t == "lod_options" for _, t, _ in args):
            grad = "gradientcube" if "cube" in receiver else "gradient3d" if receiver == "texture3d" else "gradient2d"
            choices = ["bias", "level", grad, "min_lod_clamp"]
        for option in choices:
            params = [(r, option if t == "lod_options" else t, d) for r, t, d in args]
            names = ["atomic_fetch_" + op for op in FETCH_OPS] if name == "atomic_fetch_op" else [name]
            for method in names:
                arg_types = ",".join(t for _, t, _ in params)
                rule_id = f"{receiver}.{method}({arg_types})"
                since = availability(section, method, params, option)
                if receiver in ("block_color", "sparse_block_color"):
                    since = "4.1"
                if receiver == "sparse_color":
                    since = "macOS 2.3 / iOS 2.2"
                row = catalog.setdefault(rule_id, dict(receiver=receiver, method=method,
                    params=params, returns=result, pages=[], sections=[], since=since, qualifiers=qualifiers.strip()))
                if (row["params"], row["returns"], row["qualifiers"]) != (params, result, qualifiers.strip()):
                    raise ValueError(f"conflicting overloads: {rule_id} on page {page}")
                if page not in row["pages"]:
                    row["pages"].append(page)
                if section not in row["sections"]:
                    row["sections"].append(section)
    return catalog, printed


def as_tsv(catalog):
    out = io.StringIO()
    writer = csv.writer(out, delimiter="\t", lineterminator="\n")
    writer.writerow(["id", "sections", "pages", "result", "parameters", "qualifiers", "availability"])
    for key, row in catalog.items():
        params = ", ".join(f"{role}:{typ}" + ("=" + default if default else "") for role, typ, default in row["params"])
        sections = ",".join(f"6.13.{s}" if s else "6.13" for s in row["sections"])
        pages = ",".join(map(str, row["pages"]))
        writer.writerow([key, sections, pages, row["returns"], params, row["qualifiers"], row["since"]])
    return out.getvalue()


def from_pdf(path):
    with path.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != PDF_SHA256:
            raise ValueError("PDF differs from the pinned 2026-06-04 MSL 4.1 specification")
    text = subprocess.check_output(["pdftotext", "-layout", str(path), "-"], text=True)
    return read_catalog(text)
