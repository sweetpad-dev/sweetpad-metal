"""Build Apple's HelloTriangle macOS project with both shader toolchains and compare the app's library on Metal."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import plistlib
import shlex
import shutil
import subprocess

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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bundle", type=Path, required=True, help="local build or extracted CI artifact")
    parser.add_argument("--executor", action="append", default=[], help="prefix for running a local Linux binary on a shared-filesystem VM")
    parser.add_argument("--output", type=Path, required=True, help="new empty build directory")
    parser.add_argument("--compact", action="store_true", help="discard generated Xcode intermediates after capturing both app builds")
    args = parser.parse_args()
    work = args.output.resolve()
    work.mkdir(parents=True, exist_ok=True)
    if any(work.iterdir()):
        raise ValueError("use a new output directory so both builds execute their shader tasks")
    bin_dir = args.bundle.resolve() / "bin"
    source = work / "source"
    shutil.copytree(SOURCE, source)
    files = sorted(p.relative_to(SOURCE) for p in SOURCE.rglob("*") if p.is_file())
    toolchain = work / "toolchains/SweetPadMetal.xctoolchain"
    (toolchain / "usr/bin").mkdir(parents=True)
    (toolchain / "Info.plist").write_bytes(plistlib.dumps(dict(Identifier=IDENTIFIER, DisplayName="SweetPad Metal")))
    for name in ("metal", "metallib"):
        entry = toolchain / "usr/bin" / name
        if args.executor:
            prefix = shlex.join([*args.executor, str(bin_dir / name)])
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
    for host in ("xcode", "candidate"):
        dd = work / host
        cmd = ["xcodebuild", "-project", source / "HelloTriangle.xcodeproj", "-scheme", "HelloTriangle-macOS",
               "-configuration", "Release", "-destination", "generic/platform=macOS", "-derivedDataPath", dd,
               "MACOSX_DEPLOYMENT_TARGET=27.0", "ARCHS=arm64", "CODE_SIGNING_ALLOWED=NO", "build"]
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
    if (work / "xcode.rgba").read_bytes() != (work / "candidate.rgba").read_bytes():
        raise ValueError("the two builds rendered different pixels")
    if results["xcode"]["vertexBuffers"] != results["candidate"]["vertexBuffers"]:
        raise ValueError(f"vertex buffer registration differs: {results}")
    report = dict(source=UPSTREAM, revision=REVISION, inputsSha256=initial, oracle=oracle,
                  compiler=json.loads((bin_dir.parent / "manifest.json").read_text()),
                  executableSha256={name: digest(bin_dir / name) for name in ("metal", "metallib")},
                  executor=args.executor, builds=results, matchingPixels=1024)
    (work / "adoption.json").write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
    if args.compact:
        for host in results:
            for name in ("Build/Intermediates.noindex", "ModuleCache.noindex", "SDKStatCaches.noindex"):
                generated = work / host / name
                if generated.is_dir():
                    shutil.rmtree(generated)
    print(json.dumps(report, sort_keys=True))


if __name__ == "__main__":
    main()
