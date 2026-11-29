#!/usr/bin/env python3
"""Offline driver regressions. Set SWEETPAD_METAL_TOOLS to exercise a local binary bundle."""

import json
import os
from pathlib import Path
import re
import struct
import subprocess
import sys
import tempfile
import unittest

from verify import DRIVER, HERE, check_rejections, exports


class DriverTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.work = Path(tmp.name)

    def invoke(self, tool, *args, success=True):
        tools = os.environ.get("SWEETPAD_METAL_TOOLS")
        command = [str(Path(tools).resolve() / tool)] if tools else [sys.executable, str(DRIVER), tool]
        result = subprocess.run(
            [*command, *map(str, args)], cwd=self.work, text=True, capture_output=True
        )
        self.assertEqual(result.returncode == 0, success, result.stderr)
        return result

    def compile(self, source, *opts, target="air64-apple-macosx27.0", out="test.air", success=True):
        return self.invoke("metal", "-c", "-target", target, *opts, source, "-o", out, success=success)

    def test_corpus_rejection_checks_phase_and_feature(self):
        baseline = json.loads((HERE / "coverage.json").read_text())
        source = "asm/frag/pull-model-interpolation.asm.msl23.frag"
        row = {"status": "compile-rejected", "diagnostic": "error: parameter may not be qualified with an address space"}
        report = {"compiler": "test", "versions": ["4.1"], "corpus": {"probe": [source]}, "cases": {"4.1-probe": row}}
        check_rejections(report, baseline)
        for override in ({"status": "link-rejected"}, {"diagnostic": "error: header not found"}):
            with self.subTest(override=override), self.assertRaisesRegex(ValueError, "pull-model-interpolation"):
                check_rejections({**report, "cases": {"4.1-probe": {**row, **override}}}, baseline)

    def test_coherent_device_operations_and_version_gates(self):
        src = self.work / "coherent.metal"
        prefix = "#include <metal_stdlib>\nusing namespace metal;\n"
        for typ, suffix in (("bool","i8"), ("ushort","i16"), ("uint","i32"), ("ulong","i64"),
                            ("half","f16"), ("float3","v3f32"), ("uint2","v2i32"), ("half4","v4f16")):
            with self.subTest(typ=typ):
                src.write_text(prefix + f"kernel void k(coherent device {typ} *p [[buffer(0)]]) {{p[1]=p[0];}}")
                self.assertIn("coheren", self.compile(src,"-std=metal3.1",success=False).stderr)
                self.compile(src,"-std=metal3.2")
                ir = self.air_ir()
                for operation in ("load","store"):
                    self.assertIn(f"@air.{operation}.device_coherent.{suffix}.p1{suffix}(",ir)
        src.write_text(prefix + "kernel void k(texture2d<float,access::sample,memory_coherence_device> t [[texture(0)]],"
                       " sampler s [[sampler(0)]], device float4 *out [[buffer(0)]]) {*out=t.sample(s,float2(0));}")
        self.assertIn("sample",self.compile(src,"-std=metal4.1",success=False).stderr)

    def test_argument_id_binds_to_field_before_array_bounds(self):
        src = self.work / "binding.metal"
        for field, valid in (("p [[id(1)]][2]", True), ("p[2] [[id(1)]]", False)):
            src.write_text("#include <metal_stdlib>\nusing namespace metal;\nstruct B { constant uint *" +
                           field + "; }; kernel void k(constant B &b [[buffer(0)]], device uint *o [[buffer(1)]])"
                           "{ *o = *b.p[1]; }")
            self.compile(src, "-std=metal4.1", success=valid)

    def test_fragment_color_indices_and_stencil_types(self):
        source = self.work / "outputs.metal"
        prefix = "#include <metal_stdlib>\nusing namespace metal;\n"
        for fields, valid in (
            ("float4 a [[color(0),index(1)]];", True), ("float4 a [[color(1),index(0)]];", True),
            ("ushort a [[stencil]];", True), ("float4 a [[index(1)]];", False),
            ("float4 a [[color(0),index(2)]];", False), ("float4 a [[color(1),index(1)]];", False),
            ("float4 a [[color(8)]];", False), ("float4 a [[color(0)]];float4 b [[color(0),index(0)]];", False),
            ("float a [[stencil]];", False), ("int a [[stencil]];", False), ("uchar a [[stencil]];", False),
            ("uint a [[stencil]]; uint b [[stencil]];", False), ("uint a [[stencil,color(0)]];", False),
            ("uint a [[stencil(1)]];", False),
            ("float4 a [[color(0)]]; half4 b [[color(0),index(1)]];", False),
            ("float4 b [[color(0),index(1)]]; float2 a [[color(0)]];", False),
            ("float4 b [[color(0),index(1)]]; float4 a [[color(0)]];", True),
            ("float4 a; float4 b [[color(1)]];", False), ("ushort4 a [[color(2)]];", True),
            ("bool a [[color(0)]];", False), ("long a [[color(0)]];", False),
            ("uchar4 a [[color(0)]];", False),
        ):
            with self.subTest(fields=fields):
                source.write_text(prefix + "struct Outputs {" + fields + "}; fragment Outputs draw() {return {};}")
                self.compile(source, "-std=metal4.1", success=valid)

    def test_float_atomic_overload_restrictions(self):
        source = self.work / "atomic.metal"
        prefix = "#include <metal_atomic>\nusing namespace metal;\n"
        for space, mode, op, order, valid in (
            ("device", "3.0", "add", "memory_order_relaxed", True),
            ("device", "4.1", "min", "memory_order_relaxed", False),
            ("device", "4.1", "and", "memory_order_relaxed", False),
            ("device", "4.1", "add", "memory_order_acquire", False),
            ("device", "4.1", "add", "memory_order(*dynamic)", False),
            ("threadgroup", "4.0", "add", "memory_order_relaxed", False),
            ("threadgroup", "4.1", "add", "memory_order_relaxed", True),
        ):
            with self.subTest(space=space, mode=mode, op=op, order=order):
                local = "threadgroup atomic_float group;" if space == "threadgroup" else ""
                arg = "&group" if local else "value"
                source.write_text(prefix + "kernel void change(device atomic_float *value [[buffer(0)]], device int *dynamic [[buffer(1)]]) {"
                                  + local + f"atomic_fetch_{op}_explicit({arg}, 1.0f, {order});}}")
                self.compile(source, "-std=metal" + mode, success=valid)

    def test_subgroup_parameter_restrictions(self):
        source = self.work / "lane.metal"
        prefix = "#include <metal_stdlib>\nusing namespace metal;\n"
        for attr in ("thread_index_in_simdgroup", "threads_per_simdgroup"):
            for ty in ("ushort", "uint", "int", "uint2"):
                valid = ty in {"ushort", "uint"}
                for stage, ret, body in (("fragment", "float4", "return float4(0);"), ("kernel", "void", "")):
                    source.write_text(prefix + f"{stage} {ret} f({ty} x [[{attr}]]) {{{body}}}\n")
                    result = self.compile(source, "-std=metal4.1", success=valid)
                    if not valid:
                        self.assertIn(attr, result.stderr)
            source.write_text(prefix + f"vertex float4 f(uint x [[{attr}]]) {{return float4(0);}}\n")
            self.assertIn(attr, self.compile(source, success=False).stderr)
            source.write_text(prefix + f"kernel void f(uint x [[{attr}]], uint y [[{attr}]]) {{}}\n")
            self.assertIn("duplicate", self.compile(source, success=False).stderr)

    def test_texture_gather_overloads(self):
        src = self.work / "gather.metal"
        for kind, coord, slice_arg, offset, legal in (
                ("texture1d", "0.5f", "", "", False), ("texture3d", "float3(0.5f)", "", ", int3(0)", False),
                ("texture2d", "float2(0.5f)", "", ", int2(0)", True),
                ("texture2d_array", "float2(0.5f)", ", 1u", ", int2(0)", True),
                ("texturecube", "float3(1,0,0)", "", "", True),
                ("texturecube_array", "float3(1,0,0)", ", 1u", "", True)):
            for scalar in ("float", "half", "uint", "int") if legal else ("float",):
                src.write_text("#include <metal_texture>\nusing namespace metal;\n"
                    f"kernel void k({kind}<{scalar}> t [[texture(1)]], sampler s [[sampler(3)]], "
                    f"device {scalar}4 *out [[buffer(0)]]) {{ *out = t.gather(s, {coord}{slice_arg}{offset}, component::z); }}")
                with self.subTest(kind=kind, scalar=scalar):
                    result = self.compile(src, "-std=metal4.1", success=legal)
                    if not legal:
                        self.assertIn("gather", result.stderr)

    def test_texture_component_must_be_constant(self):
        src = self.work / "component.metal"
        prefix = ("#include <metal_stdlib>\nusing namespace metal;\n"
                  "template<class T> float4 fetch(T t, sampler s, component c) METAL_CONST_ARG(c) "
                  "{ return t.gather(s, float2(0.5f), int2(0), component::w); }\n"
                  "kernel void k(texture2d<float> t [[texture(0)]], sampler s [[sampler(0)]], "
                  "device float4 *out [[buffer(0)]]) { *out = ")
        for call in ("t.gather(s,float2(0),int2(0),component(uint(out->x)))",
                     "fetch(t,s,component(uint(out->x)))", "t.sample(s,float2(0),level(1),min_lod_clamp(2))"):
            src.write_text(prefix + call + "; }")
            self.assertIn(call.split("(")[0].split(".")[-1], self.compile(src,"-std=metal4.1",success=False).stderr)
        src.write_text(prefix + "fetch(t,s,component::w); }")
        self.compile(src,"-std=metal4.1")

    def test_readonly_vector_helpers_preserve_source_diagnostics(self):
        sources = {
            "packed": ("struct Positions { packed_float3 xyz; packed_float2 uv; };\n"
                       "vertex float4 start(constant Positions& v [[buffer(0)]]) { "
                       "float3 pos = float3(v.xyz); "
                       "return float4(pos.xy + float2(v.uv), pos.z, 1.0f); }", 0),
            "boolean": ("vertex float4 start(constant float2& v [[buffer(0)]]) { "
                        "bool2 mask = bool2(v); return float4(float2(mask), 0.0f, 1.0f); }", 0),
            "authored": ("vertex float4 start() { const const float v = 0.5f; return float4(v); }", 1),
        }
        for name, (source, count) in sources.items():
            with self.subTest(shader=name):
                path = self.work / (name + ".metal")
                diagnostics = path.with_suffix(".dia")
                path.write_text("#include <metal_stdlib>\nusing namespace metal;\n" + source + "\n")
                self.compile(path, "-std=metal4.1", "-serialize-diagnostics", diagnostics)
                self.assertEqual(diagnostics.read_bytes().count(b"duplicate 'const' declaration specifier"), count)

    def test_swift_build_flags_dependencies_and_link_target(self):
        header = self.work / "value.h"
        header.write_text("#define STEP 3u\n")
        (self.work / "shader.metal").write_text(
            '#include <metal_stdlib>\n#include "value.h"\n'
            "typedef struct { uint value; } Word;\n"
            "kernel void update(device Word *a [[buffer(2)]], uint i [[thread_position_in_grid]]) "
            "{ a[i].value += STEP; }\n"
        )
        target = "air64-apple-ios15.6-simulator"
        flags = (
            "-MMD",
            "-MT",
            "dependencies",
            "-MF",
            "shader.dat",
            "-serialize-diagnostics",
            "shader.dia",
            "-fmetal-math-mode=fast",
            "-fmetal-math-fp32-functions=fast",
            "-frecord-sources",
            "-gline-tables-only",
        )
        self.compile("shader.metal", *flags, target=target)
        self.assertTrue((self.work / "shader.dia").is_file())
        deps = (self.work / "shader.dat").read_text()
        self.assertIn("value.h", deps)
        self.assertIn("shader.metal", deps)
        self.assertNotIn("sweetpad-metal-", deps)
        self.invoke("metal", "-target", target, "-frecord-sources", "test.air", "-o", "default.metallib")
        self.assertEqual(
            exports(self.work / "default.metallib"), {"update": {"type": 2, "version": [2, 4, 2, 4]}}
        )
        original = (self.work / "test.air").read_bytes()
        self.compile("shader.metal", *flags, target=target)
        self.assertEqual((self.work / "test.air").read_bytes(), original)
        header.write_text("#define STEP 17u\n")
        self.compile("shader.metal", *flags, target=target)
        self.assertNotEqual((self.work / "test.air").read_bytes(), original)
        result = self.invoke(
            "metal", "-target", "air64-apple-ios15.6", "test.air", "-o", "wrong", success=False
        )
        self.assertIn("target", result.stderr)
        self.assertFalse((self.work / "wrong").exists())

    def test_deployment_buffer_registrations(self):
        # Fingerprints of the complete public buffer descriptions in Xcode 27.2 (27B5019j).
        from bindings import registration, signature
        legacy = "06b93368d0dc549d0b1d4be69e6686431d59a9b64b283fb6d9dbb40708617050"
        modern = "9daa493fe02fadc5c54b9626f92e329c47cbe8268c71621cc7b03f5000ed07bc"
        for platform, oldest, floors, suffix, old_standard in (
            ("macosx", "12.0", ("13.0", "14.0", "15.0", "26.0", "27.0"), "", "macos-metal2.4"),
            ("ios", "15.6", ("16.0", "17.0", "18.0", "26.0", "27.0"), "-simulator", "ios-metal2.4"),
        ):
            raised = zip(("metal3.0", "metal3.1", "metal3.2", "metal4.0", "metal4.1"), floors, range(5, 10))
            for target, standard, effective, air, expected in (
                (oldest, None, oldest, 4, legacy),
                (oldest, old_standard, oldest, 4, legacy),
                *((oldest, mode, minimum, level, modern) for mode, minimum, level in raised),
                (floors[-1], old_standard, floors[-1], 9, modern),
            ):
                with self.subTest(platform=platform, target=target, standard=standard):
                    requested = f"air64-apple-{platform}{target}{suffix}"
                    flags = [f"-std={standard}"] if standard else ["-gline-tables-only", "-frecord-sources"]
                    self.compile(HERE / "DeploymentBuffers.metal", *flags, target=requested)
                    ir = self.air_ir()
                    triple = f"air64_v2{air}-apple-{platform}{effective}.0{suffix}"
                    self.assertIn(f'target triple = "{triple}"', ir)
                    functions = {name: registration(ir, name) for name in ("direct_buf", "indirect_buf")}
                    self.assertEqual(signature(functions), expected)
                    self.invoke("metal", "-target", requested, *flags, "test.air", "-o", "test.metallib")
                    self.assertEqual(set(exports(self.work / "test.metallib")), set(functions))

    def test_apple_linker_public_record_lengths(self):
        shader = self.work / "public.metal"
        shader.write_text(
            "#include <metal_stdlib>\nusing namespace metal;\n"
            "constant uint variant [[function_constant(0)]];\n"
            "struct Input { float2 xy [[attribute(0)]]; float weight [[attribute(1)]]; };\n"
            "vertex float4 public_vertex(Input in [[stage_in]]) "
            "{ return float4(in.xy, in.weight, float(variant)); }\n"
            "fragment float4 empty_fragment() { return float4(1); }\n"
        )
        self.compile(shader)
        self.invoke("metallib", "test.air", "-o", "public.metallib")
        lib = self.work / "public.metallib"
        expected = exports(lib, public=True)
        self.assertEqual(set(expected["public_vertex"]["attributes"]), {"xy", "weight"})
        self.assertIn("variant", expected["public_vertex"]["constants"])
        self.assertFalse(expected["empty_fragment"]["attributes"])

        # Xcode's standalone metallib excludes the four-byte size field.
        # Its metal link driver includes it. Offsets and tag payloads agree.
        data = bytearray(lib.read_bytes())
        _, _, start, size = struct.unpack_from("<4Q", data, 24)
        pos = start
        while pos < start + size:
            length, = struct.unpack_from("<I", data, pos)
            self.assertGreaterEqual(length, 8)
            struct.pack_into("<I", data, pos, length - 4)
            pos += length
        self.assertEqual(pos, start + size)
        lib.write_bytes(data)
        self.assertEqual(exports(lib, public=True), expected)
        struct.pack_into("<I", data, start, size + 4)
        lib.write_bytes(data)
        with self.assertRaisesRegex(ValueError, "record bounds"):
            exports(lib, public=True)

    def test_xcode_language_mode_spellings(self):
        # Xcode accepts both historical 2.4 spellings on either platform.
        source = HERE / "DeploymentBuffers.metal"
        self.compile(source, "-std=ios-metal2.4")
        for spelling in ("metal2.4", "ios-metal3.0", "macos-metal4.1", "metal3.00"):
            with self.subTest(spelling=spelling):
                self.assertIn(spelling, self.compile(source, "-std=" + spelling, success=False).stderr)

    def require_native_tools(self):
        local = os.environ.get("SWEETPAD_METAL_TOOLS")
        if local:
            bundle = Path(local).resolve().parent
            manifest = bundle / "manifest.json"
            metadata = json.loads(manifest.read_text()) if manifest.is_file() else {}
            llvm = Path(metadata.get("llvmDirectory", bundle / "libexec/llvm"))
        else:
            llvm = Path(os.environ.get("SWEETPAD_METAL_LLVM", self.work))
        if not all((llvm / name).is_file() for name in ("metal-air", "metal-lib", "clang")):
            self.skipTest("requires the locally built native Metal toolchain")

    def test_direct_resource_arrays_have_the_native_abi_in_both_driver_modes(self):
        self.require_native_tools()
        from bindings import registration
        shader = HERE / "ResourceArrays.metal"
        with self.subTest(source=shader.name):
            results = []
            for flags in ([], ["--native-only"]):
                self.compile(shader, "-std=metal4.1", *flags)
                ir = self.air_ir()
                signature = next(line for line in ir.splitlines() if line.startswith("define ") and "@readArrays(" in line)
                self.assertRegex(signature, r"byval\(\[2 x %struct\._texture_2d_t addrspace\(1\)\*\]\)")
                results.append(registration(ir, "readArrays", full=True))
            self.assertEqual(*results)

    def test_native_multi_module_link_and_output_preservation(self):
        self.require_native_tools()
        prefix = "#include <metal_stdlib>\nusing namespace metal;\n"
        (self.work / "helper.metal").write_text(prefix + "uint helper(uint n) { return n + 1; }")
        (self.work / "entry.metal").write_text(prefix + "uint helper(uint);\n"
            "kernel void write(device uint *p [[buffer(0)]]) { *p = helper(*p); }")
        for name in ("helper", "entry"):
            self.compile(name + ".metal", "--native-only", out=name + ".air")
        library = self.work / "joined.metallib"
        for modules in (("helper.air", "entry.air"), ("entry.air", "helper.air")):
            self.invoke("metallib", "--native-only", *modules, "-o", library)
            self.assertEqual(list(exports(library)), ["write"])
        original = library.read_bytes()
        for modules, message in ((["entry.air"], "unresolved Metal symbols"),
                                 (["entry.air", "entry.air"], "duplicate Metal function")):
            result = self.invoke("metallib", "--native-only", *modules, "-o", library, success=False)
            self.assertIn(message, result.stderr)
            self.assertEqual(library.read_bytes(), original)

    def test_native_partial_stage_and_successful_diagnostics(self):
        self.require_native_tools()
        shader = self.work / "stages.metal"
        prefix = "#include <metal_stdlib>\nusing namespace metal;\n"
        good = "fragment float4 paint() { return float4(1); }\n"
        shader.write_text(prefix + good)
        self.compile(shader, "--native-only")
        air = self.work / "test.air"
        shader.write_text(prefix + good + "fragment void noColor() {}")
        self.compile(shader, "--native-only")
        self.invoke("metallib", "--native-only", air, "-o", "stages.metallib")
        self.assertEqual(sorted(exports(self.work / "stages.metallib")), ["noColor", "paint"])
        original = air.read_bytes()
        shader.write_text(prefix + good + "vertex float invalidPosition() { return 1; }")
        error = self.compile(shader, "--native-only", success=False)
        self.assertIn("could not emit the complete Metal stage interface", error.stderr)
        self.assertEqual(air.read_bytes(), original)
        shader.write_text(prefix + "void duplicate(thread thread float *p);\n" + good)
        for mode, warning in (("metal4.0", False), ("metal4.1", True)):
            result = self.compile(shader, "--native-only", "-std=" + mode)
            self.assertEqual("multiple identical address spaces" in result.stderr, warning)

    def test_native_buffer_metadata_by_deployment(self):
        self.require_native_tools()
        from bindings import registration
        shader = self.work / "buffer.metal"
        shader.write_text("#include <metal_stdlib>\nusing namespace metal;\n"
                          "kernel void write(device uint *p [[buffer(2)]]) { p[0] = 9; }")
        for target, legacy in (("air64-apple-ios15.6-simulator", True), ("air64-apple-macosx27.0", False)):
            self.compile(shader, "--native-only", "-std=macos-metal2.4", target=target)
            parameters = registration(self.air_ir(), "write")["resources"]
            self.assertEqual(len(parameters), 1)
            self.assertEqual(parameters[0]["air.location_index"], [2, 1])
            self.assertEqual(parameters[0].get("air.address_space"), None if legacy else [1])

    def test_multi_entry_multiple_modules_and_duplicate_exports(self):
        self.compile(HERE / "Kinds.metal", "-DVERTEX", "-DFRAGMENT", out="render.air")
        self.compile(HERE / "Kinds.metal", "-DCOMPUTE", out="compute.air")
        self.invoke("metallib", "compute.air", "render.air", "-o", "joined.metallib")
        lib = self.work / "joined.metallib"
        self.assertEqual(sorted(exports(lib)), ["increment", "origin", "shade"])
        saved = lib.read_bytes()
        repeated = self.invoke("metallib", "compute.air", "compute.air", "-o", lib, success=False)
        self.assertIn("duplicate Metal function", repeated.stderr)
        self.assertEqual(lib.read_bytes(), saved)

    def test_modf_requires_writable_thread_output(self):
        source = self.work / "modf.metal"
        for space in ("thread", "threadgroup", "device", "constant"):
            with self.subTest(space=space):
                source.write_text("#include <metal_stdlib>\nusing namespace metal;\n"
                                  f"float splitValue(float x, {space} float &whole) {{ return modf(x, whole); }}\n")
                result = self.compile(source, "-std=metal4.1", success=space == "thread")
                if space != "thread":
                    self.assertIn("modf", result.stderr)

    def test_explicitly_deleted_constant_copy(self):
        source = self.work / "deleted-copy.metal"
        source.write_text("#include <metal_stdlib>\n"
                          "struct Value { int n; Value() = default; Value(const constant Value&) = delete; };\n"
                          "int read(constant Value &source) { Value local = source; return local.n; }\n")
        for mode in ("macos-metal2.4", "metal4.1"):
            with self.subTest(mode=mode):
                result = self.compile(source, "-std=" + mode, success=False)
                self.assertIn("call to deleted constructor", result.stderr)

    def test_kernel_stage_input_exports(self):
        source = self.work / "input.metal"
        source.write_text("#include <metal_stdlib>\nusing namespace metal;\n"
                          "struct Input { float4 position [[attribute(0)]]; uint weight [[attribute(3)]]; };\n"
                          "kernel void consume(Input in [[stage_in]], device float *out [[buffer(0)]]) "
                          "{ out[0] = in.position.x; }\n")
        self.compile(source, "-std=metal4.1")
        self.invoke("metallib", "test.air", "-o", "input.metallib")
        public = exports(self.work / "input.metallib", public=True)["consume"]
        self.assertEqual(public["attributes"], {"position": [0,6,True], "weight": [3,33,False]})

    def air_ir(self):
        local = os.environ.get("SWEETPAD_METAL_TOOLS")
        dis = "llvm-dis-14"
        if local:
            bundle = Path(local).resolve().parent
            manifest = bundle / "manifest.json"
            metadata = json.loads(manifest.read_text()) if manifest.is_file() else {}
            bundled = Path(metadata.get("llvmDirectory", bundle / "libexec/llvm")) / "llvm-dis"
            if bundled.is_file():
                dis = bundled
        return subprocess.check_output([dis, self.work / "test.air", "-o", "-"], text=True)

    def test_derivatives_follow_reachable_stage_calls(self):
        shader = self.work / "derivatives.metal"
        prelude = ("#include <metal_stdlib>\nusing namespace metal;\n"
                   "__attribute__((noinline)) float slope(float x) { return dfdx(x); }\n")
        for stage, entry, legal in (
                ("fragment", "fragment float4 f(constant float &v [[buffer(0)]]) {return float4(slope(v));}", True),
                ("visible", "[[visible]] float f(float v) {return slope(v);}", True),
                ("vertex", "vertex float4 f(constant float &v [[buffer(0)]]) {return float4(slope(v));}", False),
                ("kernel", "kernel void k(device float *v [[buffer(0)]]) {v[0]=slope(v[1]);}", False),
                ("unreachable", "kernel void k(device float *v [[buffer(0)]]) {if(false) v[0]=slope(v[1]);}", True)):
            with self.subTest(stage=stage):
                shader.write_text(prelude + entry)
                outcome=self.compile(shader,"-std=metal4.1",success=legal)
                if not legal:
                    self.assertIn("unsupported derivative dfdx",outcome.stderr)

    def test_fp32_library_precision_is_independent_of_math_mode(self):
        src = self.work / "math.metal"
        src.write_text("#include <metal_stdlib>\nusing namespace metal;\n"
            "kernel void k(device float *p [[buffer(0)]]) {p[0]=powr(p[1],p[2]);p[3]=sign(p[4]);}")
        for standard in ("macos-metal2.4","metal4.1"):
            for flags, fast_math, fast_functions in (([],True,True),(["-fmetal-math-mode=safe"],False,True),
                    (["-fmetal-math-fp32-functions=precise"],True,False),
                    (["-fmetal-math-mode=safe","-fmetal-math-fp32-functions=precise"],False,False)):
                with self.subTest(standard=standard,flags=flags):
                    self.compile(src,"-std="+standard,*flags)
                    ir=self.air_ir()
                    self.assertEqual('!"air.compile.fast_math_enable"' in ir,fast_math)
                    self.assertIn("@air." + ("fast_" if fast_functions else "") + "powr.f32(",ir)
                    self.assertIn("@air.sign.f32(",ir)

    def test_optnone_keeps_a_real_helper(self):
        self.compile(HERE / "HighMultiply.metal", "-std=metal4.1")
        ir = self.air_ir()
        helpers = re.findall(r"^define [^\n]*@[^\s(]*upper[^\s(]*\([^\n]*\) [^{\n]*?#(\d+) ", ir, re.M)
        self.assertTrue(helpers)
        for group in set(helpers):
            attributes = re.search(r"^attributes #" + group + r" = \{([^}]*)\}", ir, re.M)
            self.assertIn("optnone", attributes[1])
            self.assertIn("noinline", attributes[1])
        self.assertIn("@air.mul_hi.s.i64(", ir)
        self.assertIn("@air.mul_hi.u.v2i32(", ir)

    def test_recursive_address_kernel_keeps_air_legal_integer_reductions(self):
        source = HERE / "upstream/spirv-cross/reference/shaders-msl/comp/buffer_device_address-recursive-struct-pointers.msl23.comp"
        self.compile(source, "-std=metal4.1")
        ir = self.air_ir()
        self.assertIn('!"air.indirect_buffer"', ir)
        self.assertNotIn("@llvm.vector.reduce.or.v8i32", ir)

    def test_integer_header_and_generated_minmax_overloads(self):
        source = HERE / "upstream/spirv-cross/reference/shaders-msl/comp/shader_ballot.msl22.comp"
        self.compile(source, "-std=metal4.1")
        self.invoke("metallib", "test.air", "-o", "ballot.metallib")
        self.assertEqual(list(exports(self.work / "ballot.metallib")), ["main0"])

    def test_comparison_masks_in_generated_numeric_helpers(self):
        corpus = HERE / "upstream/spirv-cross/reference/shaders-msl"
        for name in ("asm/comp/quantize.asm.comp", "desktop-only/comp/extended-arithmetic.desktop.comp",
                     "vert/basic.for-tess.vert", "vert/sign-int-types.vert"):
            with self.subTest(name=name):
                self.compile(corpus / name, "-std=metal4.1")

    def test_boolean_comparison_conversions(self):
        source = self.work / "comparison.metal"
        start = ("#include <metal_stdlib>\nusing namespace metal;\n"
                 "kernel void compare(constant float4 &a [[buffer(0)]], device uint *o [[buffer(1)]]) { ")
        for statement in ("bool4 v = int4(1);", "bool4 v = float4(1);",
                          "bool4 v = isordered(int4(1),int4(2));",
                          "bool4 v = isunordered(float2(1),float4(2));"):
            with self.subTest(statement=statement):
                source.write_text(start + statement + " o[0] = v.x; }\n")
                self.compile(source, "-std=metal4.1", success=False)
        source.write_text(start + "float4 v=float4(a<a.yzwx); o[0]=uint(v.x); }\n")
        self.compile(source, "-std=metal4.1")

    def test_interpolation_registrations(self):
        corpus = HERE / "upstream/spirv-cross/reference/shaders-msl"
        self.compile(corpus / "frag/interpolation-qualifiers.frag")
        ir = self.air_ir()
        for slot, qualifier in enumerate(("center perspective", "center no_perspective", "centroid perspective",
                                           "centroid no_perspective", "sample perspective", "sample no_perspective", "flat")):
            fields = ", ".join('!"air.' + word + '"' for word in qualifier.split())
            self.assertIn(f'!"user(locn{slot})", {fields}', ir)
        self.compile(corpus / "vert/invariant.msl21.vert")
        self.assertIn('!"air.position", !"air.invariant"', self.air_ir())
        self.compile(corpus / "frag/post-depth-coverage.ios.msl2.frag")
        self.assertIn('!"air.sample_mask_in", !"air.post_depth_coverage"', self.air_ir())
        self.compile(corpus / "asm/frag/pull-model-interpolation.asm.msl23.frag", "-std=metal4.0")
        self.assertIn('!"user(locn3)", !"air.flat"', self.air_ir())
        self.assertIn("address space", self.compile(
            corpus / "asm/frag/pull-model-interpolation.asm.msl23.frag", "-std=metal4.1", success=False).stderr)

    def test_unsupported_inputs_fail_without_replacing_output(self):
        out = self.work / "saved.air"
        out.write_bytes(b"previous successful build")
        shader = self.work / "invalid.metal"
        for body, diagnostic in (
            ("fragment uint f(uint x [[thread_position_in_grid]]) { return x; }", "fragment input"),
            ("kernel void f(uint x [[nonexistent]]) {}", "kernel input"),
            ("kernel void f(device uint *p [[buffer(0)]]) { *p = missing(); }", "missing"),
        ):
            with self.subTest(body=body):
                shader.write_text("#include <metal_stdlib>\n" + body)
                self.assertIn(diagnostic, self.compile(shader, out=out, success=False).stderr)
                self.assertEqual(out.read_bytes(), b"previous successful build")

    def test_texture_header_integer_widths_and_version(self):
        self.compile(HERE / "TextureShapes.metal")
        ir = self.air_ir()
        for name in ("read_texture_1d.i16.v4f32", "read_texture_3d.v4f32", "sample_texture_cube_grad.v4f32"):
            self.assertIn("@air." + name + "(", ir)
        self.compile(HERE / "MultisampleSampler.metal", "-std=metal4.1")
        ir = self.air_ir()
        self.assertIn("@air.read_texture_2d_ms_array.v4f32(", ir)
        self.assertNotIn("@air.get_read_sampler", ir)
        self.assertIn("read", self.compile(HERE / "MultisampleSampler.metal", "-std=metal4.0", success=False).stderr)
        reduced = self.work / "texture.metal"
        for expression, diagnostic in (("image.read(1)", "ambiguous"), ("image.read(1u, i)", "constant zero"),
                                      ("image.get_width(1u)", "constant zero"), ("dot(float2(1),float2(1))", "dot")):
            with self.subTest(expression=expression):
                reduced.write_text("#include <metal_texture>\nusing namespace metal; "
                                   "fragment float4 f(texture1d<float> image [[texture(0)]], "
                                   "constant uint &i [[buffer(0)]]) { return float4(" + expression + "); }")
                self.assertIn(diagnostic, self.compile(reduced, success=False).stderr)

    def test_grid_region_declarations(self):
        shader = self.work / "region.metal"
        for parameters, error in (
            ("ushort2 start [[grid_origin]], ushort2 size [[grid_size]]", None),
            ("uint2 start [[grid_origin]], ushort3 id [[thread_position_in_grid]]", None),
            ("int3 start [[grid_origin]]", "invalid"),
            ("uint4 start [[grid_origin]]", "invalid"),
            ("uint3 start [[grid_origin]], ushort3 size [[grid_size]]", "matching types"),
            ("uint3 start [[grid_origin]], uint2 again [[grid_origin]]", "duplicate"),
        ):
            with self.subTest(parameters=parameters):
                shader.write_text("kernel void region(" + parameters + ") {}")
                result = self.compile(shader, success=not error)
                if error:
                    self.assertIn(error, result.stderr)

    def test_link_helper_from_a_different_translation_unit(self):
        (self.work / "helper.metal").write_text("uint helper(uint x) { return x * 3u; }")
        (self.work / "consumer.metal").write_text(
            "uint helper(uint); kernel void write(device uint *p [[buffer(0)]]) { *p = helper(*p); }"
        )
        self.compile("helper.metal", out="helper.air")
        self.compile("consumer.metal", out="consumer.air")
        self.invoke("metallib", "helper.air", "consumer.air", "-o", "combined.metallib")
        lib = self.work / "combined.metallib"
        self.assertEqual(list(exports(lib)), ["write"])
        original = lib.read_bytes()
        error = self.invoke("metallib", "consumer.air", "-o", lib, success=False)
        self.assertIn("unresolved Metal symbols", error.stderr)
        self.assertEqual(lib.read_bytes(), original)
        (self.work / "unexported.metal").write_text(
            "uint missing(uint); uint other(uint x){ return missing(x); }"
        )
        self.compile("unexported.metal", out="unexported.air")
        error = self.invoke("metallib", "unexported.air", "-o", lib, success=False)
        self.assertIn("unresolved Metal symbols", error.stderr)
        self.assertEqual(lib.read_bytes(), original)

    def test_function_constant_index_bounds(self):
        shader = self.work / "specialize.metal"
        body = "kernel void apply(device int *p [[buffer(0)]]) { *p += step; }"
        shader.write_text("constant int step [[function_constant(65535)]];\n" + body)
        self.compile(shader)
        self.invoke("metallib", "test.air", "-o", "test.metallib")
        entry = exports(self.work / "test.metallib", public=True)["apply"]
        self.assertEqual(entry["constants"], {"step": [65535, 29, True]})
        shader.write_text("constant int step [[function_constant(65536)]];\n" + body)
        self.assertIn("exceeds 65535", self.compile(shader, success=False).stderr)

    def test_record_array_bounds_are_integral_compile_time_values(self):
        source = self.work / "bounds.metal"
        for prefix, expected in (("constant int n = 2;", True), ("constant int n = -1;", False),
                                 ("constant int n = 0;", False), ("constant float n = 2.5;", False),
                                 ("constant int n [[function_constant(1)]];", False)):
            source.write_text("#include <metal_stdlib>\nusing namespace metal;\n" + prefix +
                              "\nstruct R { uint p[n]; uint tail; };\n"
                              "kernel void k(constant R& r [[buffer(0)]], device uint *out [[buffer(1)]]) { *out=r.tail; }")
            for mode in ("macos-metal2.4", "metal4.1"):
                with self.subTest(prefix=prefix, mode=mode):
                    self.compile(source, "-std="+mode, success=expected)

    def test_storage_copy_preserves_const_members(self):
        shader = self.work / "immutable.metal"
        shader.write_text(
            "struct Immutable { const int value; };\n"
            "kernel void copy(device int *out [[buffer(0)]], constant int *in [[buffer(1)]]) {\n"
            "  *reinterpret_cast<device Immutable *>(out) = *reinterpret_cast<constant Immutable *>(in);\n}"
        )
        result = self.compile(shader, success=False)
        self.assertRegex(result.stderr, "implicitly.deleted|nontrivial Metal storage copy")
        self.assertFalse((self.work / "test.air").exists())

    def test_language_feature_availability(self):
        for kind in ("MESH", "OBJECT"):
            result = self.compile(
                HERE / "Kinds.metal", "-std=macos-metal2.4", "-D" + kind, success=False
            )
            self.assertIn("require MSL 3.0", result.stderr)
        result = self.compile(
            HERE / "Language.metal", "-std=metal4.0", "-DREQUIRE_PLACEMENT", success=False
        )
        self.assertIn("placement new requires MSL 4.1", result.stderr)
        self.compile(HERE / "Language.metal", "-std=metal4.1", "-DREQUIRE_PLACEMENT")


if __name__ == "__main__":
    unittest.main()
