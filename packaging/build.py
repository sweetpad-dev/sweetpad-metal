"""Package the driver, CPython runtime and patched LLVM executables together."""
import argparse
import hashlib
import importlib.metadata
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import sysconfig
import tarfile

ROOT = Path(__file__).resolve().parents[1]
HOSTS = {("Darwin", "arm64"): "macos-arm64", ("Linux", "aarch64"): "linux-arm64",
         ("Linux", "x86_64"): "linux-x86_64"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("toolchain", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    host = HOSTS[(platform.system(), platform.machine())]
    version = (ROOT / "VERSION").read_text().strip()
    name = f"sweetpad-metal-{version}-{host}"
    directory = args.output.resolve()
    bundle = directory / name
    bundle.mkdir(parents=True)
    subprocess.run([sys.executable, "-m", "PyInstaller", "--noconfirm", "--onedir",
                    "--name", "sweetpad-metal", "--paths", str(ROOT / "reference"),
                    "--distpath", str(directory / "frozen"), "--specpath", str(directory / "spec"),
                    "--workpath", str(directory / "objects"), str(ROOT / "reference/entry.py")],
                   check=True)
    shutil.move(directory / "frozen/sweetpad-metal", bundle / "bin")
    for alias in ("metal", "metallib"):
        (bundle / "bin" / alias).symlink_to("sweetpad-metal")
    shutil.copytree(args.toolchain, bundle / "libexec/llvm", symlinks=True)
    (bundle / "llvm").mkdir()
    for filename in ("llvm/REVISION", "VERSION", "LICENSE"):
        shutil.copy(ROOT / filename, bundle / filename)
    licenses = bundle / "licenses"
    licenses.mkdir()
    shutil.copy(Path(sysconfig.get_path("stdlib")) / "LICENSE.txt", licenses / "Python.txt")
    package = importlib.metadata.distribution("pyinstaller")
    for item in package.files:
        if item.name in ("COPYING.txt", "COPYING", "LICENSE", "LICENSE.txt"):
            shutil.copy(package.locate_file(item), licenses / "PyInstaller.txt")
            break
    else:
        raise RuntimeError("could not locate PyInstaller's license")
    # Both personalities and patched Clang must work without tools on PATH.
    environment = dict(os.environ, PATH=str(directory / "empty-path"))
    for executable in ("metal", "metallib"):
        subprocess.run([bundle / "bin" / executable, "--version"], env=environment, check=True)
    air = directory / "untyped.air"
    lib = directory / "untyped.metallib"
    subprocess.run([bundle / "bin/metal", "-c", ROOT / "tests/Untyped.metal", "-target",
                    "air64-apple-macosx27.0", "-o", air], env=environment, check=True)
    subprocess.run([bundle / "bin/metallib", air, "-o", lib], env=environment, check=True)
    revision = subprocess.check_output(["git", "-C", ROOT, "rev-parse", "HEAD"], text=True).strip()
    (bundle / "manifest.json").write_text(json.dumps({
        "version": version, "host": host, "commit": revision,
        "llvm": (bundle / "llvm/REVISION").read_text().strip(),
        "python": platform.python_version(), "pyinstaller": package.version}, indent=2) + "\n")
    archive = directory / (name + ".tar.gz")
    with tarfile.open(archive, "w:gz", compresslevel=6) as out:
        out.add(bundle, arcname=name)
    print(f"{hashlib.sha256(archive.read_bytes()).hexdigest()}  {archive.name}")


if __name__ == "__main__":
    main()
