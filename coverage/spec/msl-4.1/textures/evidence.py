"""Capture the texture witnesses from a full six-mode feedback run, including its build identities."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
sys.path.insert(0, str(ROOT / "tests"))
from build_cache import source_key
from verify import build_evidence
from bindings import export_signature, extract as registrations

GPU_TESTS = {
    "texture-io": "tests/Textures.metal",
    "texture-sampling": "tests/TextureSampling.metal",
    "texture-mip-clamp": "tests/TextureMipClamp.metal",
    "khronos-color-gather-array": "tests/upstream/spirv-cross/reference/shaders-msl/frag/gather-const-offsets.frag",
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
DIRECT_TESTS = ("multisample", "multisample-sampler", "texture-sampling")


def load(path):
    return json.loads(path.read_text())


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def signature(record):
    return hashlib.sha256(json.dumps(record, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def capture(run, native_candidate=None, xcode=None):
    report, bindings, project = [load(run / f) for f in ARTIFACTS]
    oracle = load(ROOT / "tests/oracle.json")
    registry = load(ROOT / "coverage/registrations.json")
    engine = "patched LLVM" if native_candidate else "Python reference and system LLVM 14"
    lane = "native" if native_candidate else "python"
    if not (report["candidateHost"] == bindings["host"] == "linux"
            and project["compiler"]["engine"] == engine
            and engine in report["candidateToolchain"]
            and project["oracle"] == bindings["oracle"] == registry["oracle"] == oracle
            and report["xcode"] == oracle["xcode"] and report["target"] == oracle["target"]
            and report["builds"] == bindings["builds"] and len(report["builds"]) == 2
            and not report["failures"] and not bindings["differences"]):
        raise ValueError(f"requires a passing {engine} run on Linux with the pinned Xcode/SDK")
    if set(report["corpusCounts"]) != {"2.4", "3.0", "3.1", "3.2", "4.0", "4.1"}:
        raise ValueError("incomplete feedback run")
    tests = {}
    names = DIRECT_TESTS if native_candidate else GPU_TESTS
    if native_candidate:
        dumper = subprocess.check_output(["xcrun", "--sdk", "iphoneos", "--find", "metal-objdump"], text=True).strip()
        if build_evidence(load(native_candidate / "results.json")) != report["builds"]["candidate"]:
            raise ValueError("native libraries and GPU run have different compiler build identities")
    for name in names:
        relative = GPU_TESTS[name]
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
                           libraryKey=key, gpu=result["linux"]["gpu"], xcode=result["xcode"]["values"])
        tests[name][lane] = result["linux"]["values"]
        if native_candidate:
            library = native_candidate / lib
            ir = subprocess.check_output([dumper, "-d", library], text=True)
            marked = re.findall(r"^define [^\n]*?@([\w.$]+)\([^\n]*!sweetpad\.metal\.kernel !\d+ \{", ir, re.M)
            if set(marked) != set(control):
                raise ValueError(f"{lib} contains a kernel from the reference frontend")
            if (registrations(dumper, native_candidate, [lib])[lib] != control
                    or export_signature(library, "4.1") != exports[0]):
                raise ValueError(f"{lib} no longer has the verified interface")
            observed = subprocess.check_output([run / "gpu/Runtime", name, library, xcode / "stages",
                                                "4.1", run / "gpu/Consumer.metallib"], text=True)
            if json.loads(observed) != result["linux"]:
                raise ValueError(f"{lib} no longer reproduces the GPU observation")
            tests[name].update(librarySha256=sha(library), directFunctions=sorted(marked))
    additional = {"compilerSha256": sha(Path(project["compiler"]["llvmDirectory"]) / "clang")} if native_candidate else {}
    return dict(oracle=oracle, engine=project["compiler"], executables=project["executableSha256"], **additional,
                builds=report["builds"], gpuHarness=report["gpuHarness"], khronosRevision=report["khronosRevision"],
                reportSha256={f: sha(run / f) for f in ARTIFACTS}, mode="4.1", tests=tests)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("run", type=Path, help="completed feedback run with gpu/, bindings.json and project/")
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--native-candidate", type=Path, help="inspect the actual linked Linux libraries for direct Clang provenance")
    p.add_argument("--xcode", type=Path, help="Xcode controls for replaying direct libraries on the GPU")
    a = p.parse_args()
    if bool(a.native_candidate) != bool(a.xcode):
        p.error("supply --native-candidate and --xcode together")
    a.output.write_text(json.dumps(capture(a.run, a.native_candidate, a.xcode), indent=2, sort_keys=True) + "\n")
