"""Verify Clang's integer overloads and linked kernels independently of the fallback frontend."""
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
original = here / "upstream/spirv-cross/reference/shaders-msl/intel/shader-integer-functions2.asm.comp"
cases = [(here / "NumericIntegers.metal", "stages/numeric-integers", ("median3.s.v4i32", "abs_diff.s.i32")),
         (original, "khronos/" + hashlib.sha256(original.read_bytes()).hexdigest(), ("sub_sat.s.i32", "rhadd.u.i32"))]
with tempfile.TemporaryDirectory() as tmp:
    obj, lib = Path(tmp) / "math.air", Path(tmp) / "math.metallib"
    for mode in ("2.4", "3.0", "3.1", "3.2", "4.0", "4.1"):
        version = int(mode.replace(".", "")) * 10
        for src, key, operations in cases:
            ir = subprocess.check_output([clang, "-target", "spir64", "-x", "metal", "-std=c++17" if version>=400 else "-std=c++14",
                f"-D__METAL_VERSION__={version}", "-Werror=unknown-attributes", "-S", "-emit-llvm", "-O1", src, "-o", "-"], text=True)
            for symbol in ("!sweetpad.metal.kernel", *("@air." + op + "(" for op in operations)):
                if symbol not in ir:
                    raise ValueError(f"{src.name} in {mode} omitted {symbol}")
            if tools:
                std = ("macos-" if mode == "2.4" else "") + "metal" + mode
                subprocess.run([tools / "metal","-std="+std,"-target",oracle["oracle"]["target"],"-c",src,"-o",obj],check=True)
                dis = clang.with_name("llvm-dis")
                if "!sweetpad.metal.kernel" not in subprocess.check_output([dis,obj,"-o","-"],text=True):
                    raise ValueError(f"{src.name} fell back from native Clang in {mode}")
                subprocess.run([tools / "metallib",obj,"-o",lib],check=True)
                registration = bindings.signature(bindings.disassemble_candidate(dis,lib))
                exports = bindings.export_signature(lib,mode)
                if (mode not in oracle["registrations"][key].get(registration,())
                        or mode not in oracle["exports"][key].get(exports,())):
                    raise ValueError(f"{src.name} in {mode} differs from Xcode")
print("The two integer kernels passed direct Clang checks in all six modes.")
