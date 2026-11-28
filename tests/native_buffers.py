"""Check native buffer reflection and the linked libraries against the Xcode registrations."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile

import bindings

here = Path(__file__).resolve().parent
clang = Path(sys.argv[1]).resolve()
tools = Path(sys.argv[2]).resolve() if len(sys.argv) > 2 else None
oracle = json.loads((here.parent / "coverage/registrations.json").read_text())
cases = [(here / "GpuAddress.metal", "walk", "stages/gpu-address"),
         (here / "ConstantDimensions.metal", "gridAt", "stages/constant-dimensions")]
folder = here / "upstream/spirv-cross/reference/shaders-msl/asm/comp"
for name in ("bda-ptr-access-chain-loaded-pointer", "bda-ptr-access-chain-loaded-pointer-array"):
    path = folder / (name + ".spv16.msl23.asm.comp")
    cases.append((path, "main0", "khronos/" + hashlib.sha256(path.read_bytes()).hexdigest()))

with tempfile.TemporaryDirectory() as tmp:
    obj, lib = Path(tmp) / "record.air", Path(tmp) / "record.metallib"
    for mode in ("2.4", "3.0", "3.1", "3.2", "4.0", "4.1"):
        version = int(mode.replace(".", "")) * 10
        std = ("macos-" if mode == "2.4" else "") + "metal" + mode
        for source, function, key in cases:
            ir = subprocess.check_output([clang, "-target", "spir64", "-x", "metal",
                "-std=c++17" if version >= 400 else "-std=c++14", f"-D__METAL_VERSION__={version}",
                "-Werror=unknown-attributes", "-S", "-emit-llvm", "-O1", source, "-o", "-"], text=True)
            registered = bindings.signature({function: bindings.registration(ir, function)})
            expected = oracle["registrations"][key]
            if mode not in expected.get(registered, []):
                raise ValueError(f"native Clang record layout differs from Xcode for {source.name} in {mode}")
            if tools:
                subprocess.run([tools / "metal", "-target", oracle["oracle"]["target"], "-std=" + std,
                                "-c", source, "-o", obj], check=True)
                dis = clang.with_name("llvm-dis")
                if "!sweetpad.metal.kernel" not in subprocess.check_output([dis, obj, "-o", "-"], text=True):
                    raise ValueError(f"{source.name} fell back from native Clang in {mode}")
                subprocess.run([tools / "metallib", obj, "-o", lib], check=True)
                linked = bindings.signature(bindings.disassemble_candidate(dis, lib))
                exports = bindings.export_signature(lib, mode)
                if mode not in expected.get(linked, []) or mode not in oracle["exports"][key].get(exports, []):
                    raise ValueError(f"linked record kernel differs from Xcode for {source.name} in {mode}")
print("Native record layouts match Xcode for recursive pointers, named array bounds and both Khronos kernels in all six modes.")
