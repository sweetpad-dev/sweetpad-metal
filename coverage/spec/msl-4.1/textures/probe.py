"""Run the §6.13 Xcode acceptance probes against the reference driver and direct patched Clang."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
ACCESS = {
    "sample": ("sample",),
    "read": ("sample", "read", "read_write"),
    "write": ("write", "read_write"),
    "gather": ("sample",),
    "fence": ("sample", "read", "write", "read_write"),
}
OPERANDS = ("sample", "read", "write", "read_write")


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def info(*command):
    return subprocess.check_output(list(map(str, command)), text=True).strip()


def probe(command, expected_token):
    p = subprocess.run(list(map(str, command)), capture_output=True, text=True)
    if p.returncode == 0:
        return {"outcome": "accepted"}
    lines = p.stderr.splitlines()
    errors = [line.split("error: ", 1)[1] for line in lines if "error: " in line]
    # Infrastructure failures and unrelated parse errors must not satisfy negative tests.
    mentions_call = re.search(r"\." + re.escape(expected_token) + r"\s*\(", p.stderr)
    if p.returncode < 0 or not errors or (expected_token not in errors[0] and not mentions_call):
        raise RuntimeError(f"unexpected diagnostic for {expected_token!r}: {p.stderr[:1800]}")
    return {"outcome": "rejected", "diagnostic": errors[0]}


def cases():
    yield "texture-header", "4.1", "header.metal", [], "accepted", "metal_texture"
    for op, legal in ACCESS.items():
        for access in OPERANDS:
            yield f"{op}/{access}", "4.1", "probe.metal", [
                "-DOP_" + op.upper(), "-DTEX_ACCESS=" + access
            ], "accepted" if access in legal else "rejected", op
    for version in ("4.0", "4.1"):
        yield "multisample-sampler/" + version, version, "probe.metal", [
            "-DMULTISAMPLE"
        ], "accepted" if version == "4.1" else "rejected", "read"
    for name, define, token in (("dynamic-component", "DYNAMIC_COMPONENT", "gather"),
                                ("explicit-level-and-clamp", "EXPLICIT_CLAMP", "sample")):
        yield name, "4.1", "probe.metal", ["-DTEX_ACCESS=sample", "-D" + define], "rejected", token


def compile_and_link(compiler, linker, mode, defines, source, expected_token, work):
    air = work / "test.air"
    output = work / "test.metallib"
    result = probe([*compiler, "-std=metal" + mode, *defines, "-c", source, "-o", air], expected_token)
    if result["outcome"] == "accepted":
        subprocess.run([*linker, air, "-o", output], check=True, capture_output=True)
        if output.read_bytes()[:4] != b"MTLB":
            raise ValueError("linker did not produce a Metal library")
    return result


def reference_files(root):
    return {p.name: digest(p) for p in sorted((root / "reference").glob("*.py"))}


def native_case(compiler, key, mode, defines, source, token, work):
    output = work / "direct.ll"
    version = int(mode.replace(".", "")) * 10
    result = probe([*compiler, "-x", "metal", "-target", "spir64", "-std=c++17",
                    f"-D__METAL_VERSION__={version}", "-Werror=unknown-attributes", "-S", "-emit-llvm", "-O1",
                    *defines, source, "-o", output], token)
    if result["outcome"] == "accepted":
        ir = output.read_text()
        operation = key.split("/")[0]
        operation = {"texture-header": "read", "multisample-sampler": "read"}.get(operation, operation)
        shape = "2d_ms" if key.startswith("multisample-") else "2d"
        symbol = f"air.{operation}_texture_{shape}" + ("" if operation == "fence" else ".v4f32")
        if not re.search(r"\bcall [^\n]*@" + re.escape(symbol) + r"\(", ir):
            raise ValueError(f"{key}: direct Clang omitted {symbol}")
        signature = re.search(r"^define [^\n]*@inspect\([^\n]*!sweetpad\.metal\.kernel !(\d+)", ir, re.M)
        if not signature:
            raise ValueError(f"{key}: no resource metadata on the direct kernel")
        nodes = dict(re.findall(r"^!(\d+) = !\{(.*)\}$", ir, re.M))
        params = [nodes[index] for index in re.findall(r"!(\d+)", nodes[signature[1]])]
        result.update(airIntrinsic=symbol, kernelParameters=params)
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--reference", type=Path, required=True, help="Python reference bundle with bin/metal and bin/metallib")
    p.add_argument("--clang", type=Path, required=True, help="direct patched Linux clang executable")
    p.add_argument("--executor", action="append", default=[], help="prefix argument for Linux commands on a shared filesystem")
    p.add_argument("--work-parent", type=Path, required=True, help="existing directory shared with the Linux host")
    p.add_argument("--output", type=Path, required=True)
    args = p.parse_args()
    oracle = json.loads((ROOT / "tests/oracle.json").read_text())
    actual = dict(target=oracle["target"], xcode=info("xcodebuild", "-version"),
                  sdkVersion=info("xcrun", "--sdk", "macosx", "--show-sdk-version"),
                  sdkBuild=info("xcrun", "--sdk", "macosx", "--show-sdk-build-version"))
    if actual != oracle:
        raise ValueError(f"Xcode/SDK differs from the pinned oracle: {actual}")
    xmetal = info("xcrun", "--sdk", "iphoneos", "--find", "metal")
    sdk = info("xcrun", "--sdk", "macosx", "--show-sdk-path")
    target = oracle["target"]
    bundle = args.reference.resolve()
    manifest = json.loads((bundle / "manifest.json").read_text())
    if manifest["engine"] != "Python reference and system LLVM 14":
        raise ValueError("reference probe requires the Python/system LLVM bundle")
    metal = [*args.executor, str(bundle / "bin/metal")]
    metallib = [*args.executor, str(bundle / "bin/metallib")]
    clang = args.clang.resolve()
    native = [*args.executor, str(clang)]
    ref_files = reference_files(ROOT)
    with tempfile.TemporaryDirectory(dir=args.work_parent.resolve(), prefix="msl613-") as tmp:
        work = Path(tmp)
        macros = info(*native, "-x", "metal", "-target", "spir64", "-dM", "-E", "/dev/null")
        if "#define __SWEETPAD_METAL__ 1" not in macros.splitlines():
            raise ValueError("clang lacks the project's Metal language patch")
        xcode = [xmetal, "-isysroot", sdk, "-target", target]
        records = {}
        for key, mode, name, defines, expected, token in cases():
            source = HERE / name
            control = compile_and_link([*xcode, "-fmodules-cache-path=" + str(work / "modules")],
                                       xcode, mode, defines, source, token, work)
            if control["outcome"] != expected:
                raise ValueError(f"review specification and Xcode for {key}: {control}")
            candidate = compile_and_link([*metal, "-target", target], metallib, mode, defines, source, token, work)
            records[key] = {"xcode": control, "python": candidate,
                            "native": native_case(native, key, mode, defines, source, token, work)}
    if ref_files != reference_files(ROOT):
        raise ValueError("reference sources changed during the run")
    payload = dict(oracle=oracle, sources={n: digest(HERE / n) for n in ("probe.metal", "header.metal")},
                   python=dict(compiler=info(*metal, "--version").splitlines()[0], manifest=manifest,
                               binary=digest(bundle / "bin/metal"), linker=digest(bundle / "bin/metallib"),
                               referenceFiles=ref_files),
                   native=dict(compiler=info(*native, "--version").splitlines()[0], binary=digest(clang),
                               target="spir64", metalDialectMacro=True),
                   cases=records)
    args.output.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n")


if __name__ == "__main__":
    main()
