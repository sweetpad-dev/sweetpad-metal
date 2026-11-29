"""Compare the pinned CoMaps Metal target and its pipelines on an Apple GPU."""
import argparse
import base64
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile

import bindings
import build_cache
import comaps
import verify


def main():
    files, manifest = comaps.inventory(verify.HERE / "upstream/comaps")
    units = {p.stem: p for p in files}
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tools", type=Path, required=True)
    parser.add_argument("--xcode", type=Path, required=True, help="pinned Xcode corpus output")
    parser.add_argument("--work", type=Path, required=True, help="scratch directory shared with the executor")
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--units", nargs="+", choices=units, default=sorted(units))
    parser.add_argument("--modes", nargs="+", choices=verify.VERSIONS, default=verify.VERSIONS)
    parser.add_argument("--executor", action="append", default=[])
    parser.add_argument("--jobs", type=int, default=3)
    args = parser.parse_args()
    tools, xcode = args.tools.resolve(), args.xcode.resolve()
    oracle = json.loads((verify.HERE / "oracle.json").read_text())
    control = json.loads((xcode / "results.json").read_text())
    if control["compiler"] != "xcode" or control["oracle"] != oracle or control["comapsRevision"] != comaps.REVISION:
        raise ValueError("CoMaps controls must come from the pinned target, source revision, Xcode and SDK")
    selected = [units[key] for key in dict.fromkeys(args.units)]
    stages = {name for p in selected for _, name in comaps.stage_declarations(p)}
    programs = [p for p in manifest["programs"] if p["vertex"] in stages and p["fragment"] in stages]
    if not programs:
        parser.error("the selected units must contain a complete CoMaps render pipeline")
    modes = list(dict.fromkeys(args.modes))
    linker = verify.check("xcrun", "--sdk", "iphoneos", "-f", "metallib")
    dump = verify.check("xcrun", "--sdk", "iphoneos", "-f", "metal-objdump")
    args.work.mkdir(parents=True, exist_ok=True)
    rows = {}
    with tempfile.TemporaryDirectory(dir=args.work, prefix="native-comaps-") as temporary:
        root = Path(temporary).resolve()
        observer = comaps.build_observer(root)
        table = root / "programs.json"
        table.write_text(json.dumps(programs))

        def compile_unit(job):
            mode, unit = job
            standard = ("macos-" if mode == "2.4" else "") + "metal" + mode
            subprocess.run([*args.executor, tools / "metal", "--native-only", "-target", oracle["target"],
                            "-std=" + standard, "-c", unit, "-o", root / f"{mode}-{unit.stem}.air"], check=True)

        with ThreadPoolExecutor(args.jobs) as pool:
            list(pool.map(compile_unit, [(ver, p) for ver in modes for p in selected]))
        for mode in modes:
            libs = [root / f"{mode}-{side}.metallib" for side in ("xcode", "native")]
            air = [f"{mode}-{p.stem}.air" for p in selected]
            subprocess.run([linker, *(xcode / "comaps" / name for name in air), "-o", libs[0]], check=True)
            subprocess.run([*args.executor, tools / "metallib", "--native-only", *(root / name for name in air),
                            "-o", libs[1]], check=True)
            public = [verify.exports(lib, public=True) for lib in libs]
            interfaces = bindings.extract(dump, root, [lib.name for lib in libs], full=True)
            if set(public[0]) != stages or public[0] != public[1] or interfaces[libs[0].name] != interfaces[libs[1].name]:
                raise ValueError(f"CoMaps {mode} linked exports or stage interfaces differ")
            complete = len(selected) == len(files)
            observer_flags = [] if complete else ["--programs-only"]
            apple, native = [json.loads(subprocess.check_output([observer, lib, table, *observer_flags])) for lib in libs]
            names = {p["name"] for p in programs}
            for observation in (apple, native):
                if observation["errors"] or set(observation["programFrames"]) != names or set(observation["interfaces"]) != names:
                    raise ValueError(f"CoMaps {mode} incomplete GPU observation: {observation['errors']}")
            if apple != native:
                mismatches = [n for n in names if apple["programFrames"][n] != native["programFrames"][n] or
                              apple["interfaces"][n] != native["interfaces"][n]]
                if apple["transitFrames"] != native["transitFrames"]:
                    mismatches.append("transit buffer and texture draws")
                raise ValueError(f"CoMaps {mode} GPU reflection or pixels differ for {sorted(mismatches)}")
            frame_bytes = {name: base64.b64decode(frame, validate=True) for name, frame in apple["programFrames"].items()}
            if any(len(frame) != 16 * 16 * 4 for frame in frame_bytes.values()):
                raise ValueError("unexpected CoMaps frame dimensions")
            if complete:
                cleared = {name for name, frame in frame_bytes.items() if frame == bytes([0, 255, 255, 0]) * 256}
                if cleared != {"ClearDepth"} or not apple["transitFrames"]:
                    raise ValueError(f"CoMaps {mode} has incomplete render coverage: cleared={sorted(cleared)}")
            rows[mode] = {"functions": len(stages), "programs": len(programs), "matchingPixels": 256 * len(programs),
                          "transitFrames": len(apple["transitFrames"]), "gpu": apple["gpu"], "interfaces": bindings.signature(apple["interfaces"]),
                          "frameSha256": {name: hashlib.sha256(frame).hexdigest() for name, frame in frame_bytes.items()}}
    build_cache.atomic_json(args.report, {"revision": comaps.REVISION, "oracle": oracle, "units": [p.name for p in selected],
                                         "modes": rows})
    for mode, row in rows.items():
        print(f"MSL {mode}: {row['functions']} exports, {row['programs']} pipelines, {row['matchingPixels']} matching pixels on {row['gpu']}")


if __name__ == "__main__":
    main()
