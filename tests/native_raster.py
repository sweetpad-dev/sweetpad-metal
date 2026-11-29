"""Compare complete native stage registrations and public exports to the six-mode Xcode controls."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import tempfile

import bindings
import build_cache
import comaps
import verify


CASES = (
    "vertex", "fragment", "compute", "visible", "stitchable", "intersection", "raster-outputs",
    "frag/dual-source-blending.frag", "frag/stencil-export.msl21.frag",
    "asm/vert/copy-memory-interface.asm.vert", "frag/false-loop-init.frag",
    "asm/comp/global-parameter-name-alias.asm.comp", "comp/functions.comp",
    "frag/interface-block-member-locations.frag", "comp/mat3.comp", "comp/rmw-matrix.comp",
    "frag/ubo_layout.frag", "vert/read-from-row-major-array.vert", "comp/inverse.comp",
    "vert/in_out_array_mat.vert", "asm/comp/relaxed-block-layout.asm.comp", "packed-vectors", "fixed-buffer",
    "specialization", "vulkan/frag/spec-constant.vk.frag", "depth-sampling", "depth-cube", "specialized-storage", "numeric-float",
    "asm/comp/replicated-composites.spv16.asm.comp", "comp/struct-packing.comp",
    "asm/vert/clip-distance-plain-variable.no-user-varying.asm.vert", "frag/sample-mask-in-and-out.fixed-sample-mask.frag",
    "texture-shapes", "untyped", "ray-query",
    "asm/comp/quantize.asm.comp", "asm/comp/uint_smulextended.asm.comp",
    "frag/fp16-trancendentals.frag", "comp/modf.comp", "asm/frag/ord-not-equal.asm.frag",
    "comp/image-cube-array-load-store.comp", "asm/frag/bitcast-ptr-vec.argument-tier-1.msl23.asm.frag",
    "frag/barycentric-nv.msl22.frag", "frag/barycentric-nv-nopersp.msl22.frag",
    "frag/buffer-read-write.texture-buffer-native.msl21.frag",
    "bool-vectors", "resource-arrays", "binding-views", "descriptor-record", "helper", "threadgroup",
    "asm/comp/atomic-increment.asm.comp", "frag/control-dependent-in-branch.desktop.frag",
    "frag/interpolation-qualifiers.frag", "comaps/debug_rect", "comaps/screen_quad",
    "comp/coherent.msl32.argument.comp", "comp/coherent.msl32.comp", "comp/shader_ballot.msl22.comp",
    "comp/atomic-image.msl31.comp", "frag/pixel-interlock-ordered.msl31.frag",
)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("llvm_dis", type=Path)
    parser.add_argument("tools", type=Path)
    args = parser.parse_args()
    tools, dis = args.tools.resolve(), args.llvm_dis.resolve()
    oracle = json.loads((verify.HERE.parent / "coverage/registrations.json").read_text())
    if oracle["oracle"] != json.loads((verify.HERE / "oracle.json").read_text()):
        raise ValueError("refresh the raster controls for the selected Xcode")
    files, _ = comaps.inventory(verify.HERE / "upstream/comaps")
    units = {p.stem: p for p in files}
    baseline = json.loads((verify.HERE / "coverage.json").read_text())
    rules = {path: rule for rule in json.loads((verify.HERE / "rejections.json").read_text()) for path in rule["paths"]}
    accepted = rejected = 0
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        air, lib = root / "shader.air", root / "shader.metallib"
        for case in dict.fromkeys((*verify.STAGES, *verify.PROBES, *CASES)):
            flags = []
            if case.startswith("comaps/"):
                stem = case.split("/")[1]
                source, key = units[stem], "comaps-units/" + stem
            elif "/" in case:
                source = verify.HERE / "upstream/spirv-cross/reference/shaders-msl" / case
                key = "khronos/" + hashlib.sha256(source.read_bytes()).hexdigest()
            else:
                source = verify.HERE / verify.PROBES.get(case, "Kinds.metal")
                key = "stages/" + case
                if build_cache.source_key(source) != oracle["probeInputs"][key]:
                    raise ValueError(f"refresh the Xcode control for {case}")
                if case in verify.STAGES:
                    flags = ["-D" + case.upper()]
            for mode in verify.VERSIONS:
                standard = ("macos-" if mode == "2.4" else "") + "metal" + mode
                phase = "compile-rejected"
                result = subprocess.run([tools / "metal", "--native-only", "-target", oracle["oracle"]["target"],
                                         "-std=" + standard, *flags, "-c", source, "-o", air], capture_output=True, text=True)
                if not result.returncode:
                    phase = "link-rejected"
                    result = subprocess.run([tools / "metallib", "--native-only", air, "-o", lib], capture_output=True, text=True)
                rule = None
                if case in baseline["xcodeRejected"][mode]:
                    rule = rules[case]
                elif verify.gated_probe(case, mode):
                    rule = {"phase": "compile-rejected", "diagnostic": verify.PROBE_REJECTION_DIAGNOSTICS[case]}
                if rule:
                    diagnostic = verify.rejection({"diagnostic": result.stderr})
                    if not result.returncode or phase != rule["phase"] or not re.search(rule["diagnostic"], diagnostic):
                        raise ValueError(f"{case} MSL {mode} expected {rule}, observed {result.returncode} at {phase}: {diagnostic}")
                    rejected += 1
                    continue
                if result.returncode:
                    raise ValueError(f"{case} MSL {mode} {phase}: {result.stderr}")
                accepted += 1
                public = bindings.export_signature(lib, mode)
                if mode not in oracle["exports"][key].get(public, []):
                    raise ValueError(f"{case} MSL {mode} has different public exports")
                stages = bindings.disassemble_candidate(dis, lib, full=True)
                if mode not in oracle["stageInterfaces"][key].get(bindings.signature(stages), []):
                    raise ValueError(f"{case} MSL {mode} has different stage registrations: {stages}")
    print(f"{accepted} native libraries matched complete Xcode registrations and exports; {rejected} matched Xcode rejections")


if __name__ == "__main__":
    main()
