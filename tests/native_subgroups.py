"""Exercise subgroup Sema and native AIR, including the final linked binary when provided."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile

import bindings

clang = Path(sys.argv[1]).resolve()
tools = Path(sys.argv[2]).resolve() if len(sys.argv) > 2 else None
here = Path(__file__).resolve().parent
source = here / "Subgroup.metal"
registrations = json.loads((here.parent / "coverage/registrations.json").read_text())
target = registrations["oracle"]["target"]


def direct(version, path, error=None):
    mode = "c++17" if version >= 400 else "c++14"
    p = subprocess.run([clang, "-target", "spir64", "-x", "metal", "-std=" + mode,
        f"-D__METAL_VERSION__={version}", "-Werror=unknown-attributes", "-S", "-emit-llvm", "-O1", path, "-o", "-"],
        capture_output=True, text=True)
    if error:
        if p.returncode <= 0 or not any(error in l for l in p.stderr.splitlines() if "error:" in l):
            raise ValueError(f"expected {error}: {p.stderr}")
    elif p.returncode:
        raise ValueError(p.stderr)
    return p.stdout


with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    for mode in ("2.4", "3.0", "3.1", "3.2", "4.0", "4.1"):
        version = int(mode.replace(".", ""))*10
        ir = direct(version, source)
        for tag in ("!air.kernel =", "!sweetpad.metal.kernel", '!"air.thread_index_in_simdgroup"',
                    '!"air.threads_per_simdgroup"', "@air.simd_all(", "@air.simd_any(", "@air.quad_all(",
                    "@air.quad_any(", "@air.simd_ballot.i64(", "@air.simd_shuffle.u.i32(",
                    "@air.simd_broadcast.u.i32(", "@air.simd_broadcast_first.u.i32("):
            if tag not in ir:
                raise ValueError(f"missing native {tag} in {mode}")
        if tools:
            obj, lib = root / "votes.air", root / "votes.metallib"
            std = ("macos-" if mode == "2.4" else "") + "metal" + mode
            subprocess.run([tools / "metal", "-target", target, "-std=" + std, "-c", source, "-o", obj], check=True)
            dis = clang.with_name("llvm-dis")
            if "!sweetpad.metal.kernel" not in subprocess.check_output([dis, obj, "-o", "-"], text=True):
                raise ValueError(f"driver did not use native kernel codegen in {mode}")
            subprocess.run([tools / "metallib", obj, "-o", lib], check=True)
            signature = bindings.signature(bindings.disassemble_candidate(dis, lib))
            exports = bindings.export_signature(lib, mode)
            if (mode not in registrations["registrations"]["stages/subgroup"].get(signature, [])
                    or mode not in registrations["exports"]["stages/subgroup"].get(exports, [])):
                raise ValueError(f"linked subgroup kernel differs from Xcode in {mode}")

    sample = root / "types.metal"
    prelude = "#include <metal_stdlib>\nusing namespace metal;\n"
    for attr in ("threads_per_simdgroup", "thread_index_in_simdgroup"):
        for scalar in ("ushort", "uint", "int", "uint2"):
            sample.write_text(prelude + f"kernel void k({scalar} x [[{attr}]]) {{}}\n")
            direct(410, sample, None if scalar in ("ushort", "uint") else "not valid for Metal attribute")
        sample.write_text(prelude + f"kernel void k(uint a [[{attr}]], uint b [[{attr}]]) {{}}\n")
        direct(410, sample, "duplicate Metal input")
    for typ in ("bool", "unsigned long"):
        sample.write_text(prelude + f"kernel void k(device {typ} *p [[buffer(0)]]) {{ *p = simd_shuffle(*p,0); }}\n")
        direct(410, sample, "deleted function")
print("Direct Clang subgroup code generation passed in six modes, plus input and overload diagnostics.")
