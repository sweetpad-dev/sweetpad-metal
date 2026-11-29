"""Build Apple's HelloTriangle macOS project with both shader toolchains and compare the app's library on Metal."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import plistlib
import re
import shlex
import shutil
import subprocess

import bindings
from verify import VERSIONS, exports

HERE = Path(__file__).resolve().parent
SOURCE = HERE / "upstream/hello-triangle"
REVISION = "867b0a622d53cdd6454298c774ed87cc20d65817"
UPSTREAM = "https://github.com/Swift-Education/UsingARenderPipelineToRenderPrimitives"
IDENTIFIER = "dev.sweetpad.metal"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def inputs(source, files):
    h = hashlib.sha256()
    for relative in files:
        h.update(str(relative).encode() + b"\0" + bytes.fromhex(digest(source / relative)))
    return h.hexdigest()


def strict_interface(library, dumper, candidate, mode):
    public = exports(library, public=True)
    if set(public) != {"vertexShader", "fragmentShader"}:
        raise ValueError(f"unexpected HelloTriangle exports in {library}: {public}")
    if mode and any(item["version"][2:] != list(map(int, mode.split("."))) for item in public.values()):
        raise ValueError(f"the library was built in a different MSL mode: {public}")
    if candidate:
        ir = subprocess.check_output([dumper, "-d", library], text=True)
        direct = re.findall(r"^define [^\n]*?@([\w.$]+)\([^\n]*!sweetpad\.metal\.graphics !\d+ \{", ir, re.M)
        if sorted(direct) != sorted(public) or "!sweetpad.metal.native_stages =" not in ir:
            raise ValueError("the linked HelloTriangle stages must both come from native Clang")
    signatures = bindings.extract(dumper, library.parent, [library.name], full=True)
    return {"exports": public, "stages": signatures[library.name]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bundle", type=Path, required=True, help="local build or extracted CI artifact")
    parser.add_argument("--executor", action="append", default=[], help="prefix for running a local Linux binary on a shared-filesystem VM")
    parser.add_argument("--output", type=Path, required=True, help="new empty build directory")
    parser.add_argument("--compact", action="store_true", help="discard generated Xcode intermediates after capturing both app builds")
    parser.add_argument("--native-only", action="store_true", help="require native Clang stages, native AIR output and native linking")
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--msl", choices=VERSIONS, help="build both copies of the project with this language version")
    modes.add_argument("--all-modes", action="store_true", help="compare six fresh app builds from the specified bundle")
    args = parser.parse_args()
    work = args.output.resolve()
    work.mkdir(parents=True, exist_ok=True)
    if any(work.iterdir()):
        raise ValueError("use a new output directory so both builds execute their shader tasks")
    if not args.all_modes:
        print(json.dumps(build_project(args, work, args.msl), sort_keys=True))
        return
    def build_mode(mode):
        folder = work / mode
        folder.mkdir()
        report = build_project(args, folder, mode)
        return {key: report[key] for key in ("languageVersion", "inputsSha256", "executableSha256",
                "matchingPixels", "nativeToolsSha256") if key in report}
    with ThreadPoolExecutor(2) as workers:
        reports = list(workers.map(build_mode, VERSIONS))
    for report in reports:
        for key in ("inputsSha256", "executableSha256", "nativeToolsSha256"):
            if report.get(key) != reports[0].get(key):
                raise ValueError(f"{key} changed across the six project builds")
    summary = {"bundle": str(args.bundle.resolve()), "modes": reports}
    (work / "summary.json").write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n")
    print(json.dumps(summary, sort_keys=True))


def build_project(args, work, mode):
    bin_dir = args.bundle.resolve() / "bin"
    source = work / "source"
    shutil.copytree(SOURCE, source)
    files = sorted(p.relative_to(SOURCE) for p in SOURCE.rglob("*") if p.is_file())
    toolchain = work / "toolchains/SweetPadMetal.xctoolchain"
    (toolchain / "usr/bin").mkdir(parents=True)
    (toolchain / "Info.plist").write_bytes(plistlib.dumps(dict(Identifier=IDENTIFIER, DisplayName="SweetPad Metal")))
    for name in ("metal", "metallib"):
        entry = toolchain / "usr/bin" / name
        if args.executor or args.native_only:
            flags = ["--native-only"] if args.native_only else []
            prefix = shlex.join([*args.executor, str(bin_dir / name), *flags])
            entry.write_text('#!/bin/sh\nexec ' + prefix + ' "$@"\n')
            entry.chmod(0o755)
        else:
            entry.symlink_to(bin_dir / name)
    control = Path(subprocess.check_output(["xcrun", "--sdk", "iphoneos", "-f", "metal"], text=True).strip())
    oracle = json.loads((HERE / "oracle.json").read_text())
    info = lambda *cmd: subprocess.check_output(cmd, text=True).strip()
    if (info("xcodebuild", "-version"), info("xcrun", "--sdk", "macosx", "--show-sdk-version"),
        info("xcrun", "--sdk", "macosx", "--show-sdk-build-version")) != (oracle["xcode"], oracle["sdkVersion"], oracle["sdkBuild"]):
        raise ValueError("Xcode or SDK differs from the pinned oracle")
    initial = inputs(source, files)
    probe = work / "Adoption"
    subprocess.run(["xcrun", "--sdk", "macosx", "clang", "-fobjc-arc", "-framework", "Foundation",
                    "-framework", "Metal", "-I", source / "Renderer", HERE / "Adoption.m", "-o", probe], check=True)
    results = {}
    dumper = info("xcrun", "--sdk", "iphoneos", "-f", "metal-objdump") if args.native_only else None
    for host in ("xcode", "candidate"):
        dd = work / host
        cmd = ["xcodebuild", "-project", source / "HelloTriangle.xcodeproj", "-scheme", "HelloTriangle-macOS",
               "-configuration", "Release", "-destination", "generic/platform=macOS", "-derivedDataPath", dd,
               "MACOSX_DEPLOYMENT_TARGET=27.0", "ARCHS=arm64", "CODE_SIGNING_ALLOWED=NO", "build"]
        if mode:
            standard = ("macos-metal" if mode == "2.4" else "metal") + mode
            cmd.insert(-1, "MTL_LANGUAGE_REVISION=Metal" + mode.replace(".", ""))
        env = {k: v for k, v in os.environ.items() if k not in ("TOOLCHAINS", "EXTERNAL_TOOLCHAINS_DIR")}
        if host == "candidate":
            cmd[1:1] = ["-toolchain", IDENTIFIER]
            env["EXTERNAL_TOOLCHAINS_DIR"] = str(toolchain.parent)
        log = work / (host + ".log")
        with log.open("w") as stream:
            subprocess.run(cmd, env=env, stdout=stream, stderr=subprocess.STDOUT, check=True)
        expected = {control.resolve()} if host == "xcode" else {(toolchain / "usr/bin" / n).resolve() for n in ("metal", "metallib")}
        actions = []
        for line in log.read_text().splitlines():
            if not line.startswith("    /") or "/metal " not in line and "/metallib " not in line:
                continue
            argv = shlex.split(line)
            if Path(argv[0]).name not in ("metal", "metallib"):
                continue
            if Path(argv[0]).resolve() not in expected:
                raise ValueError(f"{host}: unexpected compiler or linker: {argv[0]}")
            if "-c" in argv and any(x.endswith(".metal") for x in argv):
                if mode and "-std=" + standard not in argv:
                    raise ValueError(f"{host}: missing requested compiler language mode {standard}")
                actions.append("compile")
            elif any(x.endswith(".air") for x in argv) and "-o" in argv:
                actions.append("link")
        if actions != ["compile", "link"] or inputs(source, files) != initial:
            raise ValueError(f"{host}: incomplete build or changed project inputs: {actions}")
        lib = dd / "Build/Products/Release/HelloTriangle.app/Contents/Resources/default.metallib"
        frame = work / (host + ".rgba")
        observation = json.loads(subprocess.check_output([probe, lib, frame]))
        if set(observation["functions"]) != {"vertexShader", "fragmentShader"} or len(observation["vertexBuffers"]) != 2:
            raise ValueError(f"missing exported functions or vertex buffer bindings: {observation}")
        results[host] = dict(actions=actions, librarySha256=digest(lib), frameSha256=digest(frame), **observation)
        if args.native_only:
            results[host]["interface"] = strict_interface(lib, dumper, host == "candidate", mode)
    if (work / "xcode.rgba").read_bytes() != (work / "candidate.rgba").read_bytes():
        raise ValueError("the two builds rendered different pixels")
    if results["xcode"]["vertexBuffers"] != results["candidate"]["vertexBuffers"]:
        raise ValueError(f"vertex buffer registration differs: {results}")
    report = dict(source=UPSTREAM, revision=REVISION, inputsSha256=initial, oracle=oracle,
                  compiler=json.loads((bin_dir.parent / "manifest.json").read_text()),
                  executableSha256={name: digest(bin_dir / name) for name in ("metal", "metallib")},
                  executor=args.executor, builds=results, matchingPixels=1024)
    if mode:
        report["languageVersion"] = mode
    if args.native_only:
        if results["xcode"]["interface"] != results["candidate"]["interface"]:
            raise ValueError(f"native raster stage inputs, outputs or exports differ: {results}")
        manifest = report["compiler"]
        llvm = Path(manifest["llvmDirectory"]) if "llvmDirectory" in manifest else bin_dir.parent / "libexec/llvm"
        report["nativeToolsSha256"] = {tool: digest(llvm / tool) for tool in ("clang", "opt", "metal-air", "metal-lib")}
    (work / "adoption.json").write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
    if args.compact:
        for host in results:
            for name in ("Build/Intermediates.noindex", "ModuleCache.noindex", "SDKStatCaches.noindex"):
                generated = work / host / name
                if generated.is_dir():
                    shutil.rmtree(generated)
    return report


if __name__ == "__main__":
    main()
