"""Capture the texture witnesses from a full six-mode feedback run, including its build identities."""
import argparse
import hashlib
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
sys.path.insert(0, str(ROOT / "tests"))
from build_cache import source_key

GPU_TESTS = {
    "texture-io": "tests/Textures.metal",
    "depth-sampling": "tests/Depth.metal",
    "multisample": "tests/Multisample.metal",
    "multisample-sampler": "tests/MultisampleSampler.metal",
    "texture-shapes": "tests/TextureShapes.metal",
    "depth-cube": "tests/DepthCube.metal",
    "khronos-cube-copy": "tests/upstream/spirv-cross/reference/shaders-msl/comp/image-cube-array-load-store.comp",
    "khronos-texture-buffer": "tests/upstream/spirv-cross/reference/shaders-msl/frag/buffer-read-write.texture-buffer-native.msl21.frag",
    "texture-atomics": "tests/TextureAtomics.metal",
    "resource-arrays": "tests/ResourceArrays.metal",
    "khronos-depth": "tests/upstream/spirv-cross/reference/shaders-msl/frag/sample-depth-separate-image-sampler.frag",
}
ARTIFACTS = ("gpu/comparison.json", "bindings.json", "project/adoption.json")


def load(path):
    return json.loads(path.read_text())


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def signature(record):
    return hashlib.sha256(json.dumps(record, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def capture(run):
    report, bindings, project = [load(run / f) for f in ARTIFACTS]
    oracle = load(ROOT / "tests/oracle.json")
    registry = load(ROOT / "coverage/registrations.json")
    if not (report["candidateHost"] == bindings["host"] == "linux"
            and project["compiler"]["engine"] == "Python reference and system LLVM 14"
            and project["compiler"]["engine"] in report["candidateToolchain"]
            and project["oracle"] == bindings["oracle"] == registry["oracle"] == oracle
            and report["xcode"] == oracle["xcode"] and report["target"] == oracle["target"]
            and report["builds"] == bindings["builds"] and len(report["builds"]) == 2
            and not report["failures"] and not bindings["differences"]):
        raise ValueError("requires a passing Python reference run on Linux with the pinned Xcode/SDK")
    if set(report["corpusCounts"]) != {"2.4", "3.0", "3.1", "3.2", "4.0", "4.1"}:
        raise ValueError("incomplete feedback run")
    tests = {}
    for name, relative in GPU_TESTS.items():
        path = ROOT / relative
        result = report["runtime"]["4.1-" + name]
        if not (result["match"] and result["linux"] == result["xcode"] and result["linux"]["values"]
                and result["linux"]["kind"] == name):
            raise ValueError(f"missing or differing runtime observation for {name}")
        category = "stages"
        label = name
        if name.startswith("khronos-"):
            category, label = "khronos", sha(path)
            if not relative.endswith("/" + result["path"]):
                raise ValueError("Khronos observation points to a different shader")
        elif source_key(path) != report["probeInputs"]["stages/" + name]:
            raise ValueError(f"source changed since the run: {relative}")
        lib = f"{category}/4.1-{label}.metallib"
        candidate = bindings["registrations"]["candidate"][lib]
        control = bindings["registrations"]["xcode"][lib]
        key = category + "/" + label
        if not candidate or candidate != control or "4.1" not in registry["registrations"][key][signature(control)]:
            raise ValueError(f"library registrations differ for {name}")
        exports = [digest for digest, modes in registry["exports"][key].items() if "4.1" in modes]
        if len(exports) != 1:
            raise ValueError(f"ambiguous export signature for {name}")
        tests[name] = dict(file=relative, sourceSha256=sha(path), registrationSha256=signature(control),
                           exportSha256=exports[0], functions=sorted(control),
                           libraryKey=key, gpu=result["linux"]["gpu"], python=result["linux"]["values"],
                           xcode=result["xcode"]["values"])
    return dict(oracle=oracle, engine=project["compiler"], executables=project["executableSha256"],
                builds=report["builds"], gpuHarness=report["gpuHarness"], khronosRevision=report["khronosRevision"],
                reportSha256={f: sha(run / f) for f in ARTIFACTS}, mode="4.1", tests=tests)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("run", type=Path, help="completed feedback run with gpu/, bindings.json and project/")
    p.add_argument("--output", type=Path, required=True)
    a = p.parse_args()
    a.output.write_text(json.dumps(capture(a.run), indent=2, sort_keys=True) + "\n")
