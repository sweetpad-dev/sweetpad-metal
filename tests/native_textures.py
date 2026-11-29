"""Check direct Clang code generation, resource slots and overload rejection."""
from pathlib import Path
import json
import re
import subprocess
import sys
import tempfile

import bindings

CLANG = Path(sys.argv[1]).resolve()
SOURCE = Path(__file__).with_name("NativeTexture.metal")


def compile_shader(version, *flags, rejected=None, source=SOURCE):
    command = [CLANG, "-target", "spir64", "-x", "metal", "-std=c++17" if version >= 400 else "-std=c++14",
               f"-D__METAL_VERSION__={version}", "-Werror=unknown-attributes", "-S", "-emit-llvm", "-O1",
               *flags, source, "-o", "-"]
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
    for scalar, suffix, fixture in (("float", "f32", "TextureSampling.metal"),
                                    ("half", "f16", "HalfTextureSampling.metal")):
        ir = compile_shader(version, source=SOURCE.with_name(fixture))
        gather = "@air.gather_texture_2d.v4" + suffix + "("
        require(ir, "!sweetpad.metal.kernel", gather, "@air.fence_texture_2d(",
                "@air.read_texture_2d.v4" + suffix + "(", "@air.write_texture_2d.v4" + suffix + "(",
                f'!"texture2d<{scalar}, read_write>"')
        calls = [line for line in ir.splitlines() if "call " in line and gather in line]
        if not all(any(f"i32 {channel}, i32 0)" in line for line in calls) for channel in range(4)):
            raise ValueError(f"{fixture} lost its selected gather component")
    for scalar, suffix in (("uint", "u.v4i32"), ("int", "s.v4i32"),
                           ("ushort", "u.v4i16"), ("short", "s.v4i16")):
        ir = compile_shader(version, "-DTEXEL=" + scalar, source=SOURCE.with_name("IntegerTexels.metal"))
        for operation in ("read_texture_2d", "read_texture_2d.i16", "sample_texture_2d",
                          "sample_texture_2d_grad", "gather_texture_2d",
                          "write_texture_2d", "write_texture_2d.i16"):
            require(ir, "@air." + operation + "." + suffix + "(")
    ir = compile_shader(version)
    require(ir, "@nativeReads(", "!sweetpad.metal.kernel", '@air.read_texture_2d.i16.v4f32(',
            '@air.read_texture_2d_ms.i16.v4f32(', '@air.read_texture_2d_ms_array.i16.v4f32(')
    require(ir, "!air.kernel =", '!"texture2d<float, sample>"', '!"texture2d_ms<float, read>"',
            '!"texture2d_ms_array<float, read>"', '!"air.buffer_size", i32 4')
    signature = next(line for line in ir.splitlines() if line.startswith("define ") and "@nativeReads(" in line)
    require(signature, "%struct._texture_2d_t addrspace(1)*", "%struct._sampler_t addrspace(2)*")
    if "byval" in signature:
        raise ValueError("native kernel still receives by-value C++ resource wrappers")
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

if len(sys.argv) > 2:
    tools = Path(sys.argv[2]).resolve()
    root = SOURCE.parents[1]
    oracle = json.loads((root / "coverage/registrations.json").read_text())
    dis = CLANG.with_name("llvm-dis")
    with tempfile.TemporaryDirectory() as tmp:
        obj = Path(tmp) / "result.air"
        lib = Path(tmp) / "result.metallib"
        for mode in ("2.4", "3.0", "3.1", "3.2", "4.0", "4.1"):
            sources = {"multisample": "Multisample.metal", "texture-sampling": "TextureSampling.metal"}
            if mode == "4.1":
                sources["multisample-sampler"] = "MultisampleSampler.metal"
            for name, file in sources.items():
                std = ("macos-" if mode == "2.4" else "") + "metal" + mode
                subprocess.run([tools / "metal", "-target", oracle["oracle"]["target"], "-std=" + std,
                                "-c", SOURCE.with_name(file), "-o", obj], check=True)
                require(subprocess.check_output([dis, obj, "-o", "-"], text=True), "!sweetpad.metal.kernel")
                subprocess.run([tools / "metallib", obj, "-o", lib], check=True)
                key = "stages/" + name
                registrations = bindings.signature(bindings.disassemble_candidate(dis, lib))
                exports = bindings.export_signature(lib, mode)
                if (mode not in oracle["registrations"][key].get(registrations, [])
                        or mode not in oracle["exports"][key].get(exports, [])):
                    raise ValueError(f"direct {name} in MSL {mode} differs from the pinned Xcode library")
    print("Thirteen linked native texture libraries matched the pinned Xcode exports and resource bindings.")
