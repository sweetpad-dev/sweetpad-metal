"""Compare AIR resource registrations in linked Xcode and candidate libraries."""
import argparse
import collections
import concurrent.futures
import hashlib
import json
from pathlib import Path
import re
import subprocess
import struct

import comaps
from verify import exports, record_tags, build_evidence

TOKENS = re.compile(r'!"((?:[^"\\]|\\.)*)"|!(\d+)|i\d+ (-?\d+)')
STAGES = "vertex|fragment|kernel|visible|mesh|object|intersection"
RESOURCE = {"air.buffer", "air.indirect_buffer", "air.texture", "air.sampler", "air.threadgroup",
            "air.threadgroup_memory", "air.acceleration_structure", "air.visible_function_table",
            "air.intersection_function_table", "air.imageblock", "air.imageblock_data"}


def metadata_operands(text):
    """Split an LLVM tuple while preserving nested types and quoted strings."""
    depth = start = 0
    quoted = escaped = False
    for index, char in enumerate(text):
        if quoted:
            if char == '"' and not escaped:
                quoted = False
            escaped = char == '\\' and not escaped
        elif char == '"':
            quoted = True
            escaped = False
        elif char in '([{<':
            depth += 1
        elif char in ')]}>':
            depth -= 1
        elif char == ',' and depth == 0:
            yield text[start:index].strip()
            start = index + 1
    if text[start:].strip():
        yield text[start:].strip()


def stage_properties(ir, nodes, operands):
    def value(operand, ancestors):
        if match := re.fullmatch(r'!(\d+)', operand):
            key = match[1]
            if key in ancestors:
                return {"recursiveAncestor": len(ancestors) - ancestors.index(key)}
            return [value(part, (*ancestors, key)) for part in metadata_operands(nodes[key])]
        if match := re.fullmatch(r'(.+?) @([\w.$-]+)', operand):
            # Stitching helpers are private. Compare the callable ABI, including
            # whether the library contains the definition the GPU will invoke.
            name = re.escape(match[2])
            return {"functionType": match[1],
                    "defined": bool(re.search(r'^define [^\n]*?@' + name + r'\(', ir, re.M))}
        if operand.startswith('!"') and operand.endswith('"'):
            return operand[2:-1]
        return operand

    return [value(operand, ()) for operand in operands]


def registration(ir, function, *, full=False):
    nodes = dict(re.findall(r"^!(\d+) = !\{(.*)\}$", ir, re.M))
    groups = re.findall(r"^!air\.(" + STAGES + r") = !\{([^}]*)\}", ir, re.M)
    for stage, refs in groups:
        for entry in re.findall(r"!(\d+)", refs):
            match = re.search(r'@' + re.escape(function) + r', !(\d+), !(\d+)', nodes[entry])
            if match:
                break
        else:
            continue
        break
    else:
        raise ValueError(f"missing AIR stage registration for {function}")

    def expand(key, ancestors=()):
        if key in ancestors:
            return {"recursiveAncestor": len(ancestors) - ancestors.index(key)}
        elements = []
        for text, ref, number in TOKENS.findall(nodes[key]):
            elements.append(expand(ref, (*ancestors, key)) if ref else int(number) if number else text)
        return elements

    inputs = expand(match[2])
    if full:
        interface = {"stage": stage, "outputs": expand(match[1]), "inputs": inputs}
        trailing = nodes[entry][match.end():].lstrip()
        if trailing:
            interface["attributes"] = stage_properties(ir, nodes, metadata_operands(trailing.removeprefix(',')))
        return interface
    return resource_registration(stage, inputs)


def resource_registration(stage, inputs):
    resources = []
    for fields in inputs:
        if len(fields) < 2 or not (fields[1] in RESOURCE or "air.location_index" in fields and
                                    fields[1] not in {"air.vertex_input", "air.fragment_input"}):
            continue
        attributes = {}
        label = "operands"
        for item in fields[2:]:
            if isinstance(item, str) and item.startswith("air."):
                label = item
                attributes[label] = []
            else:
                attributes.setdefault(label, []).append(item)
        resources.append({"kind": fields[1], **attributes})
    return {"stage": stage, "resources": sorted(resources, key=lambda row: json.dumps(row, sort_keys=True))}


def extract(tool, root, relative, *, full=False):
    result = {}
    for offset in range(0, len(relative), 24):
        batch = relative[offset:offset + 24]
        dump = subprocess.check_output([tool, "-d", *batch], cwd=root, text=True)
        modules = re.split(r'^(.+?):\s*file format metallib\s*$', dump, flags=re.M)
        for path, contents in zip(modules[1::2], modules[2::2]):
            records = re.split(r'^0x[0-9a-fA-F]+ -- ([^:\n]+):\s*$', contents, flags=re.M)
            functions = {name: registration(ir, name, full=full) for name, ir in zip(records[1::2], records[2::2])}
            if set(functions) != set(exports(root / path)):
                raise ValueError(f"{path}: disassembly disagrees with the public export table")
            result[path] = functions
        if not set(batch) <= result.keys():
            raise ValueError(f"missing library disassembly: {set(batch) - result.keys()}")
    return result


def inventory(report):
    paths = set()
    for key, item in report["cases"].items():
        if item["status"] == "built":
            folder = "khronos" if key.split("-", 1)[1] in report["corpus"] else "stages"
            paths.add(f"{folder}/{key}.metallib")
    if "comapsRevision" in report:
        paths.update(f"comaps/{version}-default.metallib" for version in report["versions"])
    return paths


def signature(functions):
    return hashlib.sha256(json.dumps(functions, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def normalized_exports(path, version):
    table = exports(path, public=True)
    for fn in table.values():
        if fn["version"][2:] == list(map(int, version.split("."))):
            fn["version"] = fn["version"][:2] + ["selected MSL"]
    return table


def export_signature(path, version):
    return signature(normalized_exports(path, version))


def index_key(name):
    path = Path(name)
    version, stem = path.stem.split("-", 1)
    return str(path.parent / stem), version


def write_oracle(root, output):
    report = json.loads((root / "results.json").read_text())
    if report["compiler"] != "xcode":
        raise ValueError("only the pinned Xcode build can produce a registration baseline")
    tool = subprocess.check_output(["xcrun", "--sdk", "iphoneos", "--find", "metal-objdump"], text=True).strip()
    index, interfaces, public_exports = {}, {}, {}
    def record(key, version, functions, public):
        resources = {fn: resource_registration(value["stage"], value["inputs"]) for fn, value in functions.items()}
        index.setdefault(key, {}).setdefault(signature(resources), []).append(version)
        interfaces.setdefault(key, {}).setdefault(signature(functions), []).append(version)
        public_exports.setdefault(key, {}).setdefault(signature(public), []).append(version)

    units = {}
    if "comapsRevision" in report:
        if report["comapsRevision"] != comaps.REVISION:
            raise ValueError("CoMaps control uses a different source revision")
        files, _ = comaps.inventory(comaps.HERE / "upstream/comaps")
        units = {p.stem: [name for _, name in comaps.stage_declarations(p)] for p in files}
    for name, functions in extract(tool, root, sorted(inventory(report)), full=True).items():
        key, version = index_key(name)
        public = normalized_exports(root / name, version)
        record(key, version, functions, public)
        if key == "comaps/default":
            for stem, names in units.items():
                if names:
                    record("comaps-units/" + stem, version, {n: functions[n] for n in names},
                           {n: public[n] for n in names})
    output.write_text(json.dumps({"oracle": report["oracle"], "registrations": index, "exports": public_exports,
                                  "stageInterfaces": interfaces, "probeInputs": report["probeInputs"]},
                                 sort_keys=True, indent=2) + "\n")


def disassemble_candidate(tool, path, *, full=False):
    data = path.read_bytes()
    start, size, _, _, _, _, code, code_size = struct.unpack_from("<8Q", data, 24)
    pos = start + 4
    functions = {}
    for _ in range(struct.unpack_from("<I", data, start)[0]):
        tags, pos = record_tags(data, pos, start + 4 + size)
        name = tags[b"NAME"][:-1].decode()
        offset = struct.unpack("<3Q", tags[b"OFFT"])[2]
        length = struct.unpack("<Q", tags[b"MDSZ"])[0]
        if offset + length > code_size or code + code_size > len(data):
            raise ValueError(f"{path}: invalid function bitcode bounds")
        command = list(tool) if isinstance(tool, (list, tuple)) else [tool]
        ir = subprocess.check_output([*command, "-", "-o", "-"], input=data[code+offset:code+offset+length]).decode()
        functions[name] = registration(ir, name, full=full)
    if set(functions) != set(exports(path)):
        raise ValueError(f"{path}: incomplete export registrations")
    return functions


def check_portable(tool, root, baseline, jobs):
    report = json.loads((root / "results.json").read_text())
    oracle = json.loads(baseline.read_text())
    if report["oracle"] != oracle["oracle"]:
        raise ValueError("registration baseline targets a different Xcode")
    def check_one(name):
        key, version = index_key(name)
        public = export_signature(root / name, version)
        if version not in oracle["exports"].get(key, {}).get(public, []):
            return name + " (exports)"
        full = report.get("nativeOnly", False)
        digest = signature(disassemble_candidate(tool, root / name, full=full))
        field = "stageInterfaces" if full else "registrations"
        if version not in oracle[field].get(key, {}).get(digest, []):
            return name
    with concurrent.futures.ThreadPoolExecutor(jobs) as pool:
        differences = sorted(filter(None, pool.map(check_one, sorted(inventory(report)))))
    if differences:
        raise ValueError(f"{len(differences)} unexpected registrations: " + ", ".join(differences[:8]))
    print(f"Matched pinned Xcode exports and resource registrations for {len(inventory(report))} libraries")


def compare(left, right, output, baseline=None):
    tool = subprocess.check_output(["xcrun", "--sdk", "iphoneos", "--find", "metal-objdump"], text=True).strip()
    reports = [json.loads((root / "results.json").read_text()) for root in (left, right)]
    if reports[0]["oracle"] != reports[1]["oracle"] or reports[1]["compiler"] != "xcode":
        raise ValueError("different oracle or missing Xcode reference")
    shared = sorted(inventory(reports[0]) & inventory(reports[1]))
    full = reports[0].get("nativeOnly", False)
    a, b = (extract(tool, root, shared, full=full) for root in (left, right))
    differences, fingerprints = {}, {}
    totals = collections.defaultdict(collections.Counter)
    for path in shared:
        version = Path(path).name.split("-", 1)[0]
        counts = totals[version]
        if full:
            actual_public, expected_public = (normalized_exports(root / path, version) for root in (left, right))
            if actual_public != expected_public:
                key = path + "#public-exports"
                diff = {"candidate": actual_public, "xcode": expected_public}
                differences[key] = diff
                fingerprints[key] = signature(diff)
        for name in sorted(set(a[path]) | set(b[path])):
            actual, expected = a[path].get(name), b[path].get(name)
            counts["functions"] += 1
            if expected:
                resources = resource_registration(expected["stage"], expected["inputs"]) if full else expected
                counts["resources"] += len(resources["resources"])
            if actual != expected:
                key = path + "#" + name
                diff = {"candidate": actual, "xcode": expected}
                differences[key] = diff
                fingerprints[key] = hashlib.sha256(json.dumps(diff, sort_keys=True).encode()).hexdigest()
            else:
                counts["matchingFunctions"] += 1
    if not shared or not all(x["resources"] and x["functions"] for x in totals.values()):
        raise ValueError("empty binding inventory")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(dict(oracle=reports[1]["oracle"], host=reports[0]["compiler"],
                                     builds={"candidate": build_evidence(reports[0]), "xcode": build_evidence(reports[1])},
                                     fullStageInterfaces=full, totals=totals, differences=differences, fingerprints=fingerprints,
                                     registrations={"xcode": b, "candidate": a}),
                                 sort_keys=True, indent=2) + "\n")
    if fingerprints:
        allowed = json.loads(baseline.read_text()) if baseline else {}
        changed = {key for key, digest in fingerprints.items() if allowed.get(key) != digest}
        if changed:
            raise ValueError(f"{len(changed)} new binding differences (see {output}): {min(changed)}")
    return totals


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--candidate", type=Path)
    parser.add_argument("--xcode", type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--baseline", type=Path)
    parser.add_argument("--record-oracle", action="store_true")
    parser.add_argument("--llvm-dis", type=Path, help="verify local candidate against recorded Xcode bindings")
    parser.add_argument("--jobs", type=int, default=4)
    args = parser.parse_args()
    if args.record_oracle:
        write_oracle(args.xcode, args.output)
    elif args.llvm_dis:
        check_portable(args.llvm_dis, args.candidate, args.baseline, args.jobs)
    else:
        print(json.dumps(compare(args.candidate, args.xcode, args.output, args.baseline), sort_keys=True))
