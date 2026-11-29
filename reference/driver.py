#!/usr/bin/env python3
"""Experimental native Linux metal and metallib drivers. Requires stock LLVM 14."""

import argparse
from functools import cache
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from air import constant_tables, specialize_memory_copies, argument_activity, validate_derivatives
import atomic
import coherence
import constants
import layouts
import raytracing
import relations
import threadgroup
from library import Module, TARGET, library, unresolved_symbols, wrapped
from msl import ATTR, attributes, materialize_conditional_records, parse, split, stdlib
from numerics import aggregates, functions
from resources import CONST_ARG, texture_library, texture_intrinsics
from stages import GPU_TYPES, LAYOUT, Metadata, Stage, integer, interpolants, string


MODES = [(2, 4), (3, 0), (3, 1), (3, 2), (4, 0), (4, 1)]
STANDARDS = {f"metal{major}.{minor}": (major, minor) for major, minor in MODES if major >= 3}
STANDARDS.update({"ios-metal2.4": (2, 4), "macos-metal2.4": (2, 4)})
# SPIR's CPU-independent vectorizers introduce wide vectors and LLVM reduction
# intrinsics that the Apple pipeline compiler cannot lower. Keep source vectors.
AIR_OPT_FLAGS = ["-vectorize-slp=false", "-vectorize-loops=false"]


def bundled_llvm():
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent.parent / "libexec/llvm"
    path = os.environ.get("SWEETPAD_METAL_LLVM")
    return Path(path).resolve() if path else None


def tool(name):
    directory = bundled_llvm()
    if directory is not None:
        path = directory / name
        if not path.is_file():
            raise ValueError(f"missing standalone tool {path}")
        return str(path)
    path = shutil.which(name + "-14")
    if not path:
        raise ValueError(f"{name}-14 is required (install clang-14 and llvm-14)")
    return path


def run(command, *, show_diagnostics=False, **options):
    result = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, **options)
    if result.returncode:
        raise ValueError(result.stderr.decode(errors="replace").strip() or f"{command[0]} failed")
    if show_diagnostics and result.stderr:
        sys.stderr.buffer.write(result.stderr)
    return result.stdout


def target_info(target, standard=None):
    target = re.sub(r"-apple-macos(?=\d)", "-apple-macosx", target)
    match = TARGET.fullmatch(target)
    if not match:
        raise ValueError(f"unsupported Metal target '{target}'")
    osname, major, minor, sim = match.groups()
    floors = (12, 13, 14, 15, 26, 27) if osname == "macosx" else (15, 16, 17, 18, 26, 27)
    if int(major) not in floors:
        raise ValueError(f"unsupported Metal deployment target {target}")
    target_index = floors.index(int(major))
    language = MODES[target_index] if standard is None else STANDARDS.get(standard)
    if language is None:
        raise ValueError(f"unsupported Metal language mode '{standard}'")
    language_index = MODES.index(language)
    if language_index > target_index:
        major, minor = str(floors[language_index]), "0"
        target_index = language_index
    level = target_index + 4
    triple = f"air64_v2{level}-apple-{osname}{major}.{minor or '0'}.0{sim or ''}"
    return triple, level, language


def resolve_binding_indices(source, compiler):
    # Shared C/Metal headers often name resource slots with enums. Let the
    # same Clang evaluate their constant expressions before constructing AIR.
    slots = {"buffer", "texture", "sampler", "id", "attribute", "color", "index"}
    expressions = {}
    for group in ATTR.finditer(source):
        for name, value in attributes(group[0]).items():
            if name in slots and value and not value.isdecimal():
                expressions.setdefault(value, f"sp_binding_{len(expressions)}")
    if not expressions:
        return source
    enums = re.findall(r"\b(?:typedef\s+)?enum\b[^{};]*\{[^{}]*\}\s*\w*\s*;", source)
    globals_ = [f'extern "C" const int {symbol} = ({expr});' for expr, symbol in expressions.items()]
    evaluation = "\n".join(["using uint = unsigned; using ushort = unsigned short;", *enums, *globals_])
    ir = run([*compiler, "-S", "-emit-llvm", "-", "-o", "-"], input=evaluation.encode()).decode()
    values = dict(re.findall(r"^@(sp_binding_\d+) = [^\n]*?constant i32 (\d+)", ir, re.M))
    if set(values) != set(expressions.values()):
        raise ValueError("resource binding indices must be nonnegative integral constants")

    def substitute(group):
        text = group[0]
        for name, value in attributes(text).items():
            if name in slots and value in expressions:
                text = re.sub(r"\b" + name + r"\(\s*" + re.escape(value) + r"\s*\)",
                              name + "(" + values[expressions[value]] + ")", text)
        return text

    return ATTR.sub(substitute, source)


def native_frontend(compiler, headers, flags):
    return [*compiler, "-isystem", headers, "-fno-discard-value-names", "-fno-exceptions", "-fno-rtti",
            "-fno-ident", "-Werror=unknown-attributes", "-Werror=zero-length-array",
            "-Xclang", "-cl-single-precision-constant", *flags]


def native_stage_ir(compiler, headers, source, flags, expected):
    """Use Clang's bodies and resource ABI when it registered every expected stage."""
    if not (headers / "metal_stdlib").is_file():
        return None
    result = subprocess.run([*native_frontend(compiler, headers, flags), "-S", "-emit-llvm", "-O1",
                             source, "-o", "-"], capture_output=True, text=True)
    if result.returncode:
        return None
    ir = result.stdout
    nodes = dict(re.findall(r"^!(\d+) = !\{[^\n]*?\* @([\w.$]+), !\d+, !\d+(?:,|\})", ir, re.M))
    groups = re.findall(r"^!air\.(vertex|fragment|kernel|visible|intersection|object|mesh) = !\{([^}]*)\}", ir, re.M)
    stages = {(kind, nodes.get(n)) for kind, refs in groups for n in re.findall(r"!(\d+)", refs)}
    if "!sweetpad.metal.unregistered" in ir or stages != expected:
        return None
    return ir.replace("spir_func ", "")


def finish_native_air(module, args, work, triple, language):
    optimized = work / "native-optimized.bc"
    run([tool("opt"), *AIR_OPT_FLAGS, "-O2", "-o", optimized, "-"], input=module)
    return run([tool("metal-air"), triple, f"{language[0]}.{language[1]}", args.math_mode, optimized])


def compile_air(args, work):
    triple, level, language = target_info(args.target, args.std)
    source = args.inputs[0]
    version = language[0] * 100 + language[1] * 10
    if args.native_only and bundled_llvm() is None:
        raise ValueError("--native-only requires a patched SweetPad Metal toolchain")
    clang = tool("clang++")
    cpp_version = "-std=c++17" if language >= (4, 0) else "-std=c++14"
    native = bundled_llvm() is not None
    base = [clang, "-x", "metal" if native else "c++", "-target", "spir64", cpp_version, "-nostdinc"]
    defines = [f"-D{d}" for d in args.D] + [f"-I{i}" for i in args.I] + [f"-F{f}" for f in args.F]
    dependencies = []
    if args.MMD:
        if not args.MF:
            raise ValueError("-MMD requires -MF")
        dependencies = ["-MMD", "-MT", args.MT or str(args.o), "-MF", work / "deps"]
    math = ["-ffast-math"] if args.math_mode == "fast" else ["-ffp-contract=off"]
    diag = ["--serialize-diagnostics", args.diagnostics] if args.diagnostics else []
    fast_fp32 = int(args.fmetal_math_fp32_functions == "fast")
    flags = [f"-D__METAL_VERSION__={version}", f"-D__SWEETPAD_METAL_FAST_FP32__={fast_fp32}",
             *defines, *math, *diag]
    if args.native_only:
        frontend = native_frontend(base, bundled_llvm() / "resources/include", [*flags, *dependencies])
        module = run([*frontend, "-O1", "-emit-llvm", "-c", source, "-o", "-"], show_diagnostics=True)
        return finish_native_air(module, args, work, triple, language)
    for name in ("metal_stdlib", "metal_texture", "metal_simdgroup", "metal_integer", "metal_type_traits", "metal_atomic", "metal_raytracing", "simd/simd.h"):
        header = work / name
        header.parent.mkdir(exist_ok=True)
        header.touch()
        if name in ("metal_stdlib", "metal_texture", "metal_simdgroup", "metal_integer", "metal_type_traits", "metal_raytracing"):
            header.write_text(f"#pragma sweetpad_header {name}\n" + (CONST_ARG if name in ("metal_stdlib", "metal_texture") else ""))
        if name == "simd/simd.h":
            header.write_text("\n".join(
                f"#define vector_{base}{lanes} {base}{lanes}"
                for base in ("float", "half", "int", "uint", "short", "ushort", "char", "uchar", "long", "ulong")
                for lanes in (2, 3, 4)) + "\n")
    pre = run(
        [
            *base,
            "-E",
            "-P",
            "-isystem",
            work,
            f"-D__METAL_VERSION__={version}",
            *defines,
            *dependencies,
            source,
        ]
    ).decode()
    texture_header_only = "#pragma sweetpad_header metal_texture" in pre and "#pragma sweetpad_header metal_stdlib" not in pre
    pre = resolve_binding_indices(pre, base)
    pre = coherence.qualifiers(pre, language)
    if re.search(r"\bdouble\b", pre):
        raise ValueError("double is not a supported Metal value type")
    for expr in re.finditer(r"\bnew\b", pre):
        if language < (4, 1):
            raise ValueError("placement new requires MSL 4.1")
        if not pre[expr.end() :].lstrip().startswith("(") or not pre[: expr.start()].rstrip().endswith(
            (";", "{", "}")
        ):
            raise ValueError(
                "only placement construction in thread storage with a discarded result is implemented"
            )
    specialized, function_constants = constants.lower(pre)
    comparison_scopes = set() if relations.needed(specialized) else None
    structs, aliases, entries, source_text, declarations = parse(
        specialized, language, native_vectors=native, comparison_scopes=comparison_scopes)
    md = Metadata()
    @cache
    def storage_dump(name):
        code = (stdlib(language, qualified_methods=True) + aggregates(pre) + texture_library(pre)[0]
                + ATTR.sub("", layouts.layout_declarations(declarations))
                + f"\nstruct __sp_layout_probe {{ {name} element; }};\n"
                  "static_assert(sizeof(__sp_layout_probe) > 0, \"incomplete Metal record\");\n")
        dump = run([clang, "-x", "cl", "-target", "spir64", "-cl-std=clc++", "-cl-no-stdinc", "-nostdinc",
                    "-Xclang", "-fdump-record-layouts", "-Werror=zero-length-array", "-fsyntax-only", "-"], input=code.encode())
        return dump.decode()
    @cache
    def storage_record(name, field=None):
        dump = storage_dump(name)
        return layouts.array_dimensions(dump, name, field) if field else layouts.instantiated(dump, declarations)
    if (native and entries and not function_constants and not comparison_scopes
            and all(e.kind in ("kernel", "vertex", "fragment", "visible", "stitchable", "intersection", "object", "mesh") for e in entries)):
        direct = native_stage_ir(base, bundled_llvm() / "resources/include", source, flags,
                                 expected={("visible" if e.kind == "stitchable" else e.kind, e.name) for e in entries})
        if direct is not None:
            if (bundled_llvm() / "metal-air").is_file():
                return finish_native_air(direct.encode(), args, work, triple, language)
            return finalize_air(direct, Metadata(), args, work, triple, level, language, entries, qualified_methods=False)
    stages = [Stage(e, structs, aliases, md, storage_record) for e in entries]
    src = work / "shader.cpp"
    # All attributed interfaces must have been lowered above. Reject stray semantic annotations.
    supported = {
        "vertex_id",
        "instance_id",
        "base_vertex",
        "base_instance",
        "primitive_id",
        "thread_position_in_grid",
        "thread_position_in_threadgroup",
        "thread_index_in_threadgroup",
        "thread_index_in_simdgroup",
        "threads_per_simdgroup",
        "threadgroup_position_in_grid",
        "threads_per_threadgroup",
        "threadgroups_per_grid",
        "barycentric_coord",
        "position",
        "user",
        "flat",
        "center_perspective",
        "center_no_perspective",
        "centroid_perspective",
        "centroid_no_perspective",
        "sample_perspective",
        "sample_no_perspective",
        "post_depth_coverage",
        "invariant",
        "color",
        "index",
        "stencil",
        "raster_order_group",
        "buffer",
        "payload",
        "stage_in",
        "attribute",
        "texture",
        "sampler",
        "depth",
        "point_size",
        "early_fragment_tests",
        "front_facing",
        "point_coord",
        "sample_mask",
        "sample_id",
        "render_target_array_index",
        "grid_size",
        "grid_origin",
        "clip_distance",
        "viewport_array_index",
        "id",
    }
    def emit_clang_attributes(group):
        fields = split(group[1])
        retained = [field for field in fields if re.fullmatch(r"clang\s*::\s*optnone", field)]
        remaining = [field for field in fields if field not in retained]
        if remaining and not attributes("[[" + ",".join(remaining) + "]]").keys() <= supported | {"maybe_unused"}:
            raise ValueError(f"unsupported Metal annotation {group[0]}")
        return "[[clang::optnone]]" if retained else ""

    body_source = ATTR.sub(emit_clang_attributes, source_text)
    if comparison_scopes:
        body_source = "\n".join((relations.BEGIN, body_source, relations.END))
    qualified_methods = bool(
        re.search(r"\)\s*(?:const\s+)?(?:threadgroup|thread|device|constant)\s*[{;]", pre)
    )
    qualified_methods |= bool(re.search(r"\barray\s*<\s*(?:metal::)?(?:texture\w*|depth\w*|sampler)\b", pre))
    textures, depth_wrappers = texture_library(pre)
    includes = (bundled_llvm() / "resources/include" if getattr(sys, "frozen", False)
                else Path(__file__).resolve().parents[1] / "native/include")
    shared_headers = []
    ray_header = "#pragma sweetpad_header metal_raytracing" in pre
    if ray_header:
        shared_headers.append("#define SWEETPAD_TRANSLATED_RAY\n" + (includes / "metal_raytracing").read_text())
    for header, names in (("metal_simdgroup", r"simd_(?:all|any|ballot|vote|shuffle|broadcast(?:_first)?)|quad_(?:all|any)"),
                          ("metal_integer", r"popcount|clz|ctz|extract_bits|absdiff|addsat|subsat|hadd|rhadd|min3|max3|median3"),
                          ("metal_type_traits", r"enable_if|is_integral")):
        if (any("#pragma sweetpad_header " + h in pre for h in ("metal_stdlib", header))
                and re.search(r"\b(?:" + names + r")\b", pre)):
            shared_headers.append((includes / header).read_text())
    implementation = (
        "\n".join(shared_headers) + "\n" + functions("" if texture_header_only else pre, args.fmetal_math_fp32_functions == "fast")
        + GPU_TYPES
        + interpolants(pre)
        + textures
        + atomic.declarations(pre, language, includes)
        + threadgroup.barriers(language)
        + "\n"
        + "\n".join(dict.fromkeys(f for s in stages for f in s.forwards))
        + "\n"
        + body_source
        + "\n"
        + "\n".join(dict.fromkeys(h for s in stages for h in s.helpers))
        + "\n"
        + "\n".join(s.cpp() for s in stages)
    )
    def frontend(qualified, storage_copies, constant_copies):
        program = implementation
        if qualified and "reinterpret_cast" in body_source and "constant" in body_source:
            # Every constant-address layer is read-only, including each pointer
            # in a cast to a reference to an array. A method address qualifier
            # describes its receiver and retains the method's own cv-qualifiers.
            body = re.sub(r"(\)\s*(?:const\s+)?)constant\b(?=\s*(?:\{|;|noexcept))",
                          r"\1__constant", body_source)
            body = re.sub(r"\b(?:const\s+constant|constant\s+const)\b", "const __constant", body)
            body = re.sub(r"\bconstant\b", "const __constant", body)
            program = implementation.replace(body_source, body, 1)
        src.write_text(
            stdlib(language, qualified, storage_copies, constant_copies=constant_copies, math_available=not texture_header_only,
                   bool_vectors=comparison_scopes is not None or bool(re.search(r"\bbool[234]\b|\bvec\s*<\s*bool\s*,", pre)))
            + aggregates(pre + (" float4x3" if ray_header else ""), storage_copies)
            + program
        )
        compiler = (
            [clang, "-x", "cl", "-target", "spir64", "-cl-std=clc++", "-cl-no-stdinc", "-nostdinc",
             *(["-Xclang", "-fmetal-language"] if native else [])]
            if qualified
            else base
        )
        if comparison_scopes:
            relations.lower(src, [*compiler, f"-D__METAL_VERSION__={version}",
                                  "-Xclang", "-cl-single-precision-constant"], comparison_scopes, run)
        record_conditional = qualified and "?" in pre
        command = [
            *compiler,
            f"-D__METAL_VERSION__={version}",
            "-S",
            "-emit-llvm",
            "-Xclang",
            "-cl-single-precision-constant",
            "-O1",
            *(["-Xclang", "-fpreserve-vec3-type"] if "__sp_device_coherent" in pre else []),
            "-fno-exceptions",
            "-fno-rtti",
            "-fno-strict-aliasing",
            *math,
            *diag,
            "-fno-ident",
            "-Werror=unknown-attributes",
            "-Werror=undefined-inline",
            *(["-fdiagnostics-print-source-range-info", "-ferror-limit=0"] if record_conditional else ["-ferror-limit=2"]),
            src,
            "-o",
            "-",
        ]
        try:
            return run(command).decode()
        except ValueError as error:
            if not record_conditional or not materialize_conditional_records(src, str(error)):
                raise
            return run(command).decode()

    storage_copies = constant_copies = False
    while True:
        try:
            ir = frontend(qualified_methods, storage_copies, constant_copies)
            break
        except ValueError as error:
            message = str(error)
            element = re.search(r"no viable conversion from '([A-Za-z_]\w*)' to", message)
            constant_array = element and re.search(
                r"\bconstant\s+" + re.escape(element[1]) + r"\s+\w+\s*\[", pre)
            if not qualified_methods and (
                    "no viable overloaded operator[]" in message and "matrix<" in message
                    or "'this' object is in address space" in message and "method expects object" in message):
                qualified_methods = True
            elif not storage_copies and "no viable overloaded '='" in message and "address space" in message:
                storage_copies = True
            elif (not constant_copies and (
                    "no matching constructor" in message and any(
                        "cannot bind reference in address space '" + space + "'" in message for space in ("__constant", "2"))
                    or constant_array or qualified_methods and "candidate disabled: argument must be known at compile time" in message)):
                # enable_if first converts every argument. An unrelated record
                # passed by value from constant storage can hide a viable overload.
                constant_copies = True
            else:
                raise
            qualified_methods = True
    ir = threadgroup.allocations(ir.replace("spir_func ", ""))
    ir = constants.initializers(ir, function_constants, md)
    ir = texture_intrinsics(ir, depth_wrappers)
    ir = re.sub(r"^define (.*?)void @__sp_impl_", r"define internal \1void @__sp_impl_", ir, flags=re.M)
    if any('%"struct.metal::_imageblock_base"' in t for s in stages for t, p in s.parameters):
        ir += '\n%struct._imageblock_t = type opaque\n%"struct.metal::_imageblock_base" = type { %struct._imageblock_t addrspace(4)* }\n'
    ir += "\n" + "\n".join(s.llvm() for s in stages)
    return finalize_air(ir, md, args, work, triple, level, language, entries, qualified_methods)


def finalize_air(ir, md, args, work, triple, level, language, entries, qualified_methods):
    ir = coherence.memory_operations(ir)
    ir = raytracing.transform_columns(ir)
    md.add("version", integer(2), integer(level), integer(0))
    md.add("language_version", string("Metal"), integer(language[0]), integer(language[1]), integer(0))
    if level == 9 and "-apple-macosx" in triple:
        limits = {"device_buffers": 31, "constant_buffers": 31, "threadgroup_buffers": 31,
                  "textures": 128, "read_write_textures": 8, "samplers": 16}
        flags = [md.node(integer(7), string("air.max_" + key), integer(value))
                 for key, value in limits.items()]
        pattern = r"^!llvm\.module\.flags = !\{([^}]*)\}"
        match = re.search(pattern, ir, re.M)
        operands = [match[1], *flags] if match and match[1] else flags
        declaration = "!llvm.module.flags = !{" + ", ".join(operands) + "}"
        ir = re.sub(pattern, declaration, ir, flags=re.M) if match else ir + "\n" + declaration + "\n"
    md.add("compile_options", string("air.compile.framebuffer_fetch_enable"))
    if args.math_mode == "fast":
        md.add("compile_options", string("air.compile.fast_math_enable"))
    merged = work / "merged.ll"
    module_ir = ir + "\n" + md.emit() + "\n"
    if level == 4:
        # AIR 2.4 encodes the address space in the pointer type only. This
        # applies to both stage parameters and pointers inside argument buffers.
        module_ir = re.sub(
            r'^(!\d+ = !\{i32 \d+, !"air\.(?:indirect_)?buffer", [^\n]*?), !"air\.address_space", i32 \d+',
            r"\1", module_ir, flags=re.M,
        )
    merged.write_text(module_ir)
    optimized = run([tool("opt"), "-S", *AIR_OPT_FLAGS, "-O2", merged, "-o", "-"]).decode()
    if qualified_methods and "addrspace(4)" in optimized:
        concrete = specialize_memory_copies(optimized)
        if concrete != optimized:
            optimized = run(
                [tool("opt"), "-S", "-passes=function(dce),strip-dead-prototypes", "-o", "-", "-"],
                input=concrete.encode(),
            ).decode()
    if qualified_methods and "addrspace(4)" in optimized:
        native_dir = bundled_llvm()
        helper = native_dir / "metal-air-opt" if native_dir else os.environ.get("SWEETPAD_AIR_OPT")
        if helper and Path(helper).is_file():
            inferred = run([helper], input=optimized.encode())
            optimized = run([tool("opt"), "-S", *AIR_OPT_FLAGS, "-O2", "-o", "-", "-"], input=inferred).decode()
    if qualified_methods and ("addrspacecast" in optimized or "addrspace(4)" in optimized):
        raise ValueError(
            "escaping generic pointers in address-space-qualified methods are not implemented"
        )
    tables = constant_tables(optimized)
    if tables != optimized:
        # Stock LLVM 14's SPIR target does not supply a generic address space for
        # this pass. Select flat address space zero for inference only. No target
        # instructions or backend passes run here, and the AIR triple is set below.
        optimized = run(
            [tool("opt"), "-S", "-mtriple=nvptx64", "-infer-address-spaces", "-o", "-", "-"],
            input=tables.encode(),
        ).decode()
        if "addrspacecast" in optimized:
            raise ValueError("escaping constant address-space pointers are not implemented")
    validate_derivatives(optimized, entries)
    optimized = argument_activity(optimized)
    optimized = constants.prune(optimized)
    optimized = re.sub(r'^target triple = ".*"', f'target triple = "{triple}"', optimized, flags=re.M)
    optimized = re.sub(
        r'^target datalayout = ".*"', f'target datalayout = "{LAYOUT}"', optimized, flags=re.M
    )
    optimized = re.sub(r'^source_filename = ".*"', 'source_filename = "metal"', optimized, flags=re.M)
    return wrapped(run([tool("llvm-as"), "-o", "-", "-"], input=optimized.encode()))


def entry_modules(modules, work):
    # Each MTLB registration addresses one standalone AIR module. Keep only that
    # stage and its reachable helper functions. Other stages can have incompatible
    # resource bindings, even when compiled from the same source.
    result = []
    for module in modules:
        if len(module.entries) <= 1 and "!air.function_constants =" not in module.ir:
            result.append(module)
            continue
        stage_nodes = dict(re.findall(r"^!(\d+) = !\{[^\n]*?@([\w.$]+), !\d+, !\d+", module.ir, re.M))

        def named(match):
            refs = [ref for ref in re.findall(r"!(\d+)", match[2]) if stage_nodes.get(ref) == name]
            return f"!air.{match[1]} = !{{!{refs[0]}}}" if refs else ""

        for name, _, _ in module.entries:
            ir = re.sub(
                r"^!air\.(vertex|fragment|kernel|visible|mesh|object|intersection) = !\{(.*)\}$",
                named,
                module.ir,
                flags=re.M,
            )
            preserved = [
                name,
                *re.findall(r"^define [^@\n]*@(__sp_stitch_" + re.escape(name) + r"_\w+)\(", ir, re.M),
            ]
            ir = run(
                [
                    tool("opt"),
                    "-S",
                    "-mtriple=spir64",
                    "-internalize-public-api-list=" + ",".join(preserved),
                    *AIR_OPT_FLAGS, "-passes=internalize,globaldce,default<O2>",
                    "-o",
                    "-",
                    "-",
                ],
                input=ir.encode(),
            ).decode()
            ir = re.sub(r'^target triple = ".*"', f'target triple = "{module.target}"', ir, flags=re.M)
            output = work / "entry.bc"
            run([tool("llvm-as"), "-o", output, "-"], input=constants.linked_descriptors(ir).encode())
            result.append(Module.read(output, tool("llvm-dis")))
    return result


def link(paths, work, expected_target):
    disassembler = tool("llvm-dis")
    modules = [Module.read(p, disassembler) for p in paths]
    if expected_target and expected_target != modules[0].target:
        raise ValueError("Metal link target disagrees with AIR input")
    if any((m.target, m.versions[:2]) != (modules[0].target, modules[0].versions[:2]) for m in modules):
        raise ValueError("cannot link AIR modules for different deployment targets")
    names = set()
    for module in modules:
        for name, _, _ in module.entries:
            if name in names:
                raise ValueError(f"duplicate Metal function '{name}'")
            names.add(name)
    if len(modules) == 1 and not modules[0].unresolved:
        return library(entry_modules(modules, work))
    # Only the primary translation unit owns the public stage registrations.
    # Import ordinary helper definitions (and their transitive dependencies) by symbol.
    donors = []
    for i, module in enumerate(modules):
        donor = work / f"definitions-{i}.bc"
        ir = re.sub(r"^!air\.\w+ = .*\n", "", module.ir, flags=re.M)
        run([tool("llvm-as"), "-o", donor, "-"], input=ir.encode())
        donors.append(donor)
    combined = work / "definitions.bc"
    run([tool("llvm-link"), *donors, "-o", combined])
    missing = unresolved_symbols(run([disassembler, combined, "-o", "-"]).decode())
    if missing:
        raise ValueError("unresolved Metal symbols: " + ", ".join(sorted(missing)))
    linked = []
    for i, module in enumerate(modules):
        if not module.entries:
            continue
        if not module.unresolved:
            linked.append(module)
            continue
        output = work / f"linked-{i}.bc"
        run([tool("llvm-link"), "--only-needed", paths[i], combined, "-o", output])
        result = Module.read(output, disassembler)
        if result.unresolved:
            raise ValueError("unresolved Metal symbols: " + ", ".join(sorted(result.unresolved)))
        linked.append(result)
    return library(entry_modules(linked or modules, work))


def main(argv):
    if not argv:
        raise ValueError("usage: driver.py {metal|metallib} [options]")
    parser = argparse.ArgumentParser(prog=argv[0], allow_abbrev=False)
    parser.add_argument(
        "--version", "-v", action="version", version="SweetPad experimental Metal compiler (LLVM 14)"
    )
    parser.add_argument("--native-only", action="store_true",
                        help="require native Clang stage lowering and the native AIR linker")
    parser.add_argument("-o", required=True, type=Path)
    parser.add_argument("inputs", nargs="+", type=Path)
    if argv[0] == "metal":
        parser.add_argument("-c", action="store_true")
        parser.add_argument("-target", required=True)
        parser.add_argument("-std")
        parser.add_argument("-D", action="append", default=[])
        parser.add_argument("-I", action="append", default=[])
        parser.add_argument("-F", action="append", default=[])
        parser.add_argument("-isysroot")
        parser.add_argument("-MMD", action="store_true")
        parser.add_argument("-MT")
        parser.add_argument("-MF", type=Path)
        parser.add_argument("-serialize-diagnostics", dest="diagnostics")
        parser.add_argument(
            "-fmetal-math-mode", dest="math_mode", choices=["safe", "fast"], default="fast"
        )
        parser.add_argument("-fmetal-math-fp32-functions", choices=["precise", "fast"], default="fast")
        parser.add_argument("-gline-tables-only", "-frecord-sources", dest="debug", action="store_true")
    elif argv[0] != "metallib":
        raise ValueError("select metal or metallib")
    args = parser.parse_args(argv[1:])
    with tempfile.TemporaryDirectory(prefix="sweetpad-metal-") as tmp:
        if argv[0] == "metal" and args.c:
            if len(args.inputs) != 1:
                raise ValueError("metal -c expects one source file")
            data = compile_air(args, Path(tmp))
            if args.debug:
                print(
                    "sweetpad metal: source-level Metal debugging is unavailable in this compiler",
                    file=sys.stderr,
                )
            if args.MMD:
                atomic_write(args.MF, (Path(tmp) / "deps").read_bytes())
        else:
            if any(p.suffix != ".air" for p in args.inputs):
                raise ValueError("linking requires .air inputs; compile .metal sources with -c")
            expected = target_info(args.target, args.std)[0] if argv[0] == "metal" else None
            if args.native_only:
                directory = bundled_llvm()
                if directory is None or not (directory / "metal-lib").is_file():
                    raise ValueError("--native-only requires the native metal-lib linker")
                output = Path(tmp) / "linked.metallib"
                run([directory / "metal-lib", *(["-target", expected] if expected else []),
                     *args.inputs, "-o", output])
                data = output.read_bytes()
            else:
                data = link(args.inputs, Path(tmp), expected)
        atomic_write(args.o, data)


def atomic_write(path, data):
    try:
        mode = path.stat().st_mode & 0o777
    except FileNotFoundError:
        mask = os.umask(0)
        os.umask(mask)
        mode = 0o666 & ~mask
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as out:
        temp = out.name
        try:
            out.write(data)
            os.fchmod(out.fileno(), mode)
            out.close()
            os.replace(temp, path)
        finally:
            if os.path.exists(temp):
                os.unlink(temp)


if __name__ == "__main__":
    try:
        main(sys.argv[1:])
    except (ValueError, OSError, subprocess.CalledProcessError) as error:
        sys.exit(f"sweetpad metal: {error}")
