"""Check native buffer reflection and the linked libraries against the Xcode registrations."""
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile

import bindings

here = Path(__file__).resolve().parent
clang = Path(sys.argv[1]).resolve()
tools = Path(sys.argv[2]).resolve() if len(sys.argv) > 2 else None
oracle = json.loads((here.parent / "coverage/registrations.json").read_text())
cases = [(here / "GpuAddress.metal", "walk", "stages/gpu-address"),
         (here / "ConstantDimensions.metal", "gridAt", "stages/constant-dimensions"),
         (here / "RayQuery.metal", "traceInstances", "stages/ray-query"),
         (here / "FloatAtomics.metal", "floatAtomics", "stages/float-atomics")]
folder = here / "upstream/spirv-cross/reference/shaders-msl/asm/comp"
for name in ("bda-ptr-access-chain-loaded-pointer", "bda-ptr-access-chain-loaded-pointer-array"):
    path = folder / (name + ".spv16.msl23.asm.comp")
    cases.append((path, "main0", "khronos/" + hashlib.sha256(path.read_bytes()).hexdigest()))
atomic_source = folder.parent.parent / "comp/atomic-float.msl3.comp"
cases.append((atomic_source, "main0", "khronos/" + hashlib.sha256(atomic_source.read_bytes()).hexdigest()))

with tempfile.TemporaryDirectory() as tmp:
    obj, lib = Path(tmp) / "record.air", Path(tmp) / "record.metallib"
    for mode in ("2.4", "3.0", "3.1", "3.2", "4.0", "4.1"):
        version = int(mode.replace(".", "")) * 10
        std = ("macos-" if mode == "2.4" else "") + "metal" + mode
        integer_ir = subprocess.check_output([clang, "-target", "spir64", "-x", "metal",
            "-std=c++17" if version >= 400 else "-std=c++14", f"-D__METAL_VERSION__={version}",
            "-Werror=unknown-attributes", "-S", "-emit-llvm", "-O1", here / "IntegerAtomics.metal", "-o", "-"], text=True)
        for intrinsic in ("global.min.s.i32", "global.max.s.i32", "global.cmpxchg.weak.i32",
                          "global.xor.s.i32", "local.min.u.i32", "local.or.u.i32", "local.and.u.i32", "local.xchg.i32"):
            if not re.search(r"\bcall\b[^\n@]*@air\.atomic\." + re.escape(intrinsic) + r"\(", integer_ir):
                raise ValueError(f"MSL {mode} did not emit the Xcode integer atomic {intrinsic}")
        for source, function, key in cases:
            if mode == "2.4" and source in (here / "FloatAtomics.metal", atomic_source):
                rejected = subprocess.run([clang, "-target", "spir64", "-x", "metal", "-std=c++14",
                                           "-D__METAL_VERSION__=240", "-fsyntax-only", source], capture_output=True)
                if not rejected.returncode or b"atomic_float" not in rejected.stderr:
                    raise ValueError("native Clang must diagnose atomic_float in MSL 2.4")
                continue
            ir = subprocess.check_output([clang, "-target", "spir64", "-x", "metal",
                "-std=c++17" if version >= 400 else "-std=c++14", f"-D__METAL_VERSION__={version}",
                "-Werror=unknown-attributes", "-S", "-emit-llvm", "-O1", source, "-o", "-"], text=True)
            registered = bindings.signature({function: bindings.registration(ir, function)})
            if function == "floatAtomics":
                for operation in ("load", "store", "add", "sub", "xchg", "cmpxchg.weak"):
                    for space in (("global", "local") if mode == "4.1" else ("global",)):
                        if f"@air.atomic.{space}.{operation}.f32" not in ir:
                            raise ValueError(f"missing native {space} atomic {operation} in {mode}")
            if function == "traceInstances":
                for state in ("candidate", "committed"):
                    for direction in ("object_to_world", "world_to_object"):
                        symbol = f"@air.get_{state}_{direction}_transform_intersection_query.instancing.triangle_data"
                        if not re.search(r"call \{ <3 x float>, <3 x float>, <3 x float>, <3 x float> \} " + re.escape(symbol), ir):
                            raise ValueError(f"native Clang omitted the four-column return of {symbol} in {mode}")
                if "__sp_ray_" in ir or "%struct._instance_acceleration_structure_t addrspace(1)*" not in ir:
                    raise ValueError(f"native Clang omitted the ray resource ABI in {mode}")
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
print("Native buffer, atomic and acceleration structure registrations match Xcode in all six modes.")
