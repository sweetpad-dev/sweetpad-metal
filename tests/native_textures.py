"""Check direct Clang code generation, resource slots and overload rejection."""
from pathlib import Path
import re
import subprocess
import sys

CLANG = Path(sys.argv[1]).resolve()
SOURCE = Path(__file__).with_name("NativeTexture.metal")


def compile_shader(version, *flags, rejected=None):
    command = [CLANG, "-target", "spir64", "-x", "metal", "-std=c++17" if version >= 400 else "-std=c++14",
               f"-D__METAL_VERSION__={version}", "-Werror=unknown-attributes", "-S", "-emit-llvm", "-O1",
               *flags, SOURCE, "-o", "-"]
    result = subprocess.run(command, capture_output=True, text=True)
    if rejected:
        errors = [line for line in result.stderr.splitlines() if "error:" in line]
        if result.returncode <= 0 or not any(rejected in line for line in errors):
            raise ValueError(f"expected rejection at {rejected}: {result.stderr}")
    elif result.returncode:
        raise ValueError(result.stderr)
    return result.stdout


def require(ir, *expected):
    for value in expected:
        if value not in ir:
            raise ValueError(f"missing {value} in direct Clang IR\n{ir}")


for version in (240, 300, 310, 320, 400, 410):
    ir = compile_shader(version)
    require(ir, "@nativeReads(", "!sweetpad.metal.kernel", '@air.read_texture_2d.i16.v4f32(',
            '@air.read_texture_2d_ms.i16.v4f32(', '@air.read_texture_2d_ms_array.i16.v4f32(')
    for position, (kind, slot, name) in enumerate((("texture", 1, "t"), ("texture", 2, "ms"),
            ("texture", 3, "layers"), ("sampler", 4, "s"), ("buffer", 5, "out"), ("buffer", 6, "i"))):
        require(ir, f'!{{i32 {position}, !"{kind}", i32 {slot}, !"{name}"}}')
    if version == 410:
        ir = compile_shader(version, "-DADDRESSED")
        for dim in ("2d_ms", "2d_ms_array"):
            if not re.search(r"call \{ <4 x float>, i8 \} @air\.read_texture_" + dim + r"\.v4f32\(", ir):
                raise ValueError("direct read lost its AIR aggregate return")
    else:
        compile_shader(version, "-DADDRESSED", rejected="read")

for op, allowed in (("read", {"read", "sample", "read_write"}), ("write", {"write", "read_write"}),
                    ("sample", {"sample"})):
    for mode in ("read", "write", "sample", "read_write"):
        compile_shader(410, "-DCHECK_ACCESS", "-DMODE=" + mode, "-D" + op.upper(),
                       rejected=None if mode in allowed else op)
print("Direct Clang texture IR and bindings passed in six MSL modes, plus all 12 access combinations.")
