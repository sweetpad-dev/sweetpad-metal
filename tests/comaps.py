"""Compile the pinned CoMaps Xcode target, then exercise its own program table."""

from concurrent.futures import ThreadPoolExecutor
import gpu
import build_cache
import base64
import hashlib
import json
from pathlib import Path
import re
import subprocess

HERE = Path(__file__).resolve().parent
REVISION = "27ea5a9b92b266abe6d1b690e02ad5c89bf95217"


def stage_declarations(path):
    source = re.sub(r"//[^\n]*|/\*.*?\*/", "", path.read_text(), flags=re.S)
    return re.findall(r"\b(vertex|fragment|kernel)\s+\w+\s+(\w+)\s*\(", source)


def inventory(root):
    shaders = root / "libs/shaders/Metal"
    project = root / "xcode/shaders/shaders.xcodeproj/project.pbxproj"
    table = root / "libs/shaders/metal_program_pool.mm"
    phase = (
        project.read_text()
        .split("/* Begin PBXSourcesBuildPhase section */")[1]
        .split("/* End PBXSourcesBuildPhase section */")[0]
    )
    files = sorted({shaders / name for name in re.findall(r"/\* (\w+\.metal) in Sources \*/", phase)})
    inputs = [*files, shaders / "shaders_lib.h", project, table]
    digest = hashlib.sha256()
    for path in inputs:
        digest.update(str(path.relative_to(root)).encode() + b"\0" + path.read_bytes() + b"\0")
    if digest.hexdigest() != "014edb2d2cc191c57dfeb12771b75cc2b5f92dfb72faabc646fe6eb776c9fbe3":
        raise ValueError(f"CoMaps build inputs differ from {REVISION}: {digest.hexdigest()}")
    stages = {}
    for path in files:
        for kind, name in stage_declarations(path):
            if name in stages:
                raise ValueError(f"duplicate CoMaps stage {name}")
            stages[name] = kind
    programs, outside = [], []
    for line in table.read_text().splitlines():
        if 'ProgramInfo("' not in line:
            continue
        row = re.fullmatch(r'\s*ProgramInfo\("(\w+)", "(\w+)", (\{.*\})\),\s*//\s*(\w+)\s*', line)
        if not row:
            raise ValueError(f"unrecognized CoMaps program: {line}")
        vertex, fragment, layout, name = row.groups()
        if vertex not in stages or fragment not in stages:
            outside.append(name)
            continue
        buffers = {
            str(index): slot
            for slot, (a, b) in enumerate(re.findall(r"\{(\d+),\s*(\d+)\}", layout))
            for index in range(int(a), int(b) + 1)
        }
        programs.append(dict(name=name, vertex=vertex, fragment=fragment, buffers=buffers))
    return files, dict(revision=REVISION, stages=stages, programs=programs, outsideTarget=outside)


def build(args, output, modes, prefix, linker, exports, cache):
    files, manifest = inventory(args.comaps)
    dest = output / "comaps"
    dest.mkdir(exist_ok=True)

    source_ids = {path: build_cache.source_key(path) for path in files}

    def compile_unit(item):
        version, source = item
        air = dest / f"{version}-{source.stem}.air"
        language = ("macos-" if version == "2.4" else "") + "metal" + version
        signature = build_cache.key([source_ids[source], args.target, language, "metal-math-fast+fp32-fast"])
        slot = "comaps/" + air.name
        if cache.get(slot, signature, [air]):
            return
        subprocess.run(
            [
                *prefix,
                "-std=" + language,
                "-target",
                args.target,
                "-fmetal-math-mode=fast",
                "-fmetal-math-fp32-functions=fast",
                "-c",
                source,
                "-o",
                air,
            ],
            check=True,
        )

        cache.put(slot, signature, {"status": "built"}, [air])

    with ThreadPoolExecutor(args.jobs) as pool:
        list(pool.map(compile_unit, ((v, f) for v in modes for f in files)))
    manifest["sources"] = [p.name for p in files]
    manifest["exports"] = {}
    for version in modes:
        lib = dest / f"{version}-default.metallib"
        units = [dest / f"{version}-{f.stem}.air" for f in files]
        signature = build_cache.key([build_cache.digest(unit) for unit in units])
        slot = "comaps/" + lib.name
        if not cache.get(slot, signature, [lib]):
            subprocess.run([*linker, *units, "-o", lib], check=True)
            cache.put(slot, signature, {"status": "built"}, [lib])
        result = exports(lib)
        if result.keys() != manifest["stages"].keys():
            raise ValueError(f"unexpected CoMaps exports in {lib}")
        manifest["exports"][version] = result
    (dest / "manifest.json").write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n")
    return manifest


def build_observer(dest):
    swift = dest / "CoMapsRuntime"
    subprocess.run(
        [
            "xcrun",
            "--sdk",
            "macosx",
            "swiftc",
            "-swift-version",
            "5",
            *sorted((HERE / "comaps").glob("*.swift")),
            "-o",
            swift,
        ],
        check=True,
    )
    return swift


def compare(roots, versions, dest, runner, host):
    manifests = [json.loads((root / "comaps/manifest.json").read_text()) for root in roots]
    if manifests[0] != manifests[1]:
        raise ValueError("CoMaps inventories or exported function tables differ")
    manifest = manifests[0]
    table = dest / "comaps-programs.json"
    table.write_text(json.dumps(manifest["programs"]))
    swift = build_observer(dest)
    names = ("comaps-screen", "comaps-smaa", "comaps-depth", "comaps-depth-only", "comaps-rect")
    requests = {f"{i}/{v}/{case}": [case, root / "comaps" / f"{v}-default.metallib", ".", v, "-"]
                for i, root in enumerate(roots) for v in versions for case in names}
    frames = gpu.batch(runner, requests)
    results = {}
    for v in versions:
        observations = []
        for i, root in enumerate(roots):
            lib = root / "comaps" / f"{v}-default.metallib"
            observation = json.loads(subprocess.check_output([swift, lib, table]))
            for case in names:
                image = frames[f"{i}/{v}/{case}"]
                if "error" in image:
                    raise ValueError(f"CoMaps {v} {case}: {image['error']}")
                observation[case] = image["values"]
                if case in ("comaps-depth", "comaps-rect") and image["values"] != [191, 64, 0, 255, 256]:
                    raise ValueError(f"{lib}: unexpected {case} colors: {image['values']}")
                if case == "comaps-depth-only" and image["values"] != [0, 255, 0, 255, 256]:
                    raise ValueError(f"{lib}: depth-only draw changed the color target")
            observations.append(observation)
        a, b = observations
        differences = [key for key in a if a[key] != b.get(key)]
        mismatches = {}
        for name in a["programFrames"].keys() & b["programFrames"].keys():
            left, right = (base64.b64decode(row["programFrames"][name]) for row in (a, b))
            if left != right:
                mismatches[name] = sum(
                    left[i : i + 4] != right[i : i + 4] for i in range(0, len(right), 4)
                )
        pairs = {(p["vertex"], p["fragment"]) for p in manifest["programs"]}
        errors = [x["errors"] for x in observations]
        cleared = {
            k
            for k, frame in b["programFrames"].items()
            if base64.b64decode(frame) == bytes([0, 255, 255, 0]) * 256
        }
        ok = (
            not differences
            and not any(errors)
            and a["stages"] == manifest["stages"]
            and cleared == {"ClearDepth"}
        )
        results[v] = dict(
            match=ok,
            differences=differences,
            pipelineErrors=errors,
            distinctPairs=len(pairs),
            pipelineRows=len(manifest["programs"]),
            exports=len(manifest["stages"]),
            colorDraws=len(b["programFrames"]) - len(cleared),
            preservedClearColor=sorted(cleared),
            differentPixelCounts=mismatches,
        )
        for label, observation in zip((host, "xcode"), observations):
            (dest / f"comaps-{v}-{label}.json").write_text(
                json.dumps(observation, sort_keys=True) + "\n"
            )
    return results
