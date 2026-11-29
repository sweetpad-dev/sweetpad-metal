"""Build developer metal and metallib executables against the local Python and LLVM toolchains."""
import argparse
import json
from pathlib import Path
import platform
import shlex
import shutil
import subprocess
import sys
import sysconfig
import tempfile

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--llvm", type=Path, help="directory containing the patched clang and LLVM tools")
    parser.add_argument("--snapshot", action="store_true", help="stage the reference sources and headers for an isolated local parity run")
    args = parser.parse_args()
    out = args.output.resolve()
    bin_dir = out / "bin"
    bin_dir.mkdir(parents=True, exist_ok=True)
    config = shutil.which(f"python{sys.version_info.major}.{sys.version_info.minor}-config")
    query = [config, "--embed", "--ldflags"] if config else [
        "pkg-config", "--libs", f"python-{sys.version_info.major}.{sys.version_info.minor}-embed"]
    ldflags = shlex.split(subprocess.check_output(query, text=True))
    compiler = shlex.split(sysconfig.get_config_var("CC"))
    tool = bin_dir / "sweetpad-metal"
    reference = ROOT / "reference"
    if args.snapshot:
        snapshot = Path(tempfile.mkdtemp(prefix="sources-", dir=out))
        shutil.copytree(reference, snapshot / "reference", ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        shutil.copytree(ROOT / "native/include", snapshot / "native/include")
        reference = snapshot / "reference"
    defines = [f'-DMETAL_REFERENCE={json.dumps(str(reference))}']
    defines.append(f'-DMETAL_AIR_OPT={json.dumps(str(out / "libexec/llvm/metal-air-opt"))}')
    defines.append(f'-DMETAL_MANIFEST={json.dumps(str(out / "manifest.json"))}')
    if args.llvm:
        defines.append(f'-DMETAL_LLVM={json.dumps(str(args.llvm.resolve()))}')
    subprocess.run([*compiler, "-O2", *defines, "-I" + sysconfig.get_path("include"),
                    ROOT / "scripts/development-driver.c", *ldflags, "-o", tool], check=True)
    for name in ("metal", "metallib"):
        alias = bin_dir / name
        if not alias.is_symlink():
            alias.symlink_to(tool.name)
    manifest = {"version": (ROOT / "VERSION").read_text().strip() + "-dev",
                "host": platform.system().lower() + "-" + platform.machine(),
                "commit": subprocess.check_output(["git", "-C", ROOT, "rev-parse", "HEAD"], text=True).strip(),
                "engine": "patched LLVM" if args.llvm else "Python reference and system LLVM 14"}
    if args.snapshot:
        manifest["referenceDirectory"] = str(reference)
    if args.llvm:
        manifest["llvmDirectory"] = str(args.llvm.resolve())
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")


if __name__ == "__main__":
    main()
