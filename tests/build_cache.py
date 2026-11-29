"""Content-checked incremental results for a single compiler's parity output directory."""
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
from contextlib import contextmanager


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def key(value):
    data = json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(data).hexdigest()


def atomic_json(path, value):
    with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, delete=False) as f:
        temp = Path(f.name)
        try:
            json.dump(value, f, separators=(",", ":"), sort_keys=True)
        except BaseException:
            temp.unlink(missing_ok=True)
            raise
    try:
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)


@contextmanager
def build_lock(root):
    root.mkdir(parents=True, exist_ok=True)
    with (root / ".build.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        yield


def source_key(path, active=()):
    path = path.resolve()
    if path in active:
        return ("recursive-include", path.name)
    data = path.read_bytes()
    headers = []
    for match in re.finditer(rb'^\s*#\s*include\s*"([^"]+)"', data, re.M):
        header = path.parent / os.fsdecode(match[1])
        headers.append(source_key(header, (*active, path)) if header.is_file() else ["missing", os.fsdecode(match[1])])
    return key([hashlib.sha256(data).hexdigest(), headers])


def fingerprint(args, prefix, linker, version, here):
    paths = set()
    def add(path):
        if path and Path(path).is_file():
            paths.add(Path(path).resolve())
    def tree(path):
        if path.is_dir():
            for file in path.rglob("*"):
                add(file)
    for tool in (prefix[0], linker[0]):
        add(tool)
    if args.compiler == "xcode":
        sdk = Path(prefix[prefix.index("-isysroot") + 1])
        add(sdk / "SDKSettings.json")
        resource = subprocess.check_output([prefix[0], "-print-resource-dir"], text=True).strip()
        tree(Path(resource) / "include")
        tree(sdk / "usr/include/simd")
    else:
        installed = set()
        reference = here.parent / "reference"
        if args.tools:
            root = args.tools.resolve().parent
            manifest = root / "manifest.json"
            add(manifest)
            if manifest.is_file():
                metadata = json.loads(manifest.read_text())
                if metadata.get("referenceDirectory"):
                    reference = Path(metadata["referenceDirectory"])
                if metadata.get("llvmDirectory"):
                    installed.add(Path(metadata["llvmDirectory"]))
            installed.add(root / "libexec/llvm")
            tree(root / "bin/_internal")
        if os.environ.get("SWEETPAD_METAL_LLVM"):
            installed.add(Path(os.environ["SWEETPAD_METAL_LLVM"]))
        for folder in installed:
            tree(folder / "resources/include")
            for tool in ("clang", "opt", "llvm-dis", "llvm-as", "llvm-link", "metal-air-opt", "metal-air", "metal-lib"):
                add(folder / tool)
        for tool in ("clang++", "opt", "llvm-dis", "llvm-as", "llvm-link", "metal-air-opt", "metal-air", "metal-lib"):
            add(shutil.which(tool + "-14"))
        add(os.environ.get("SWEETPAD_AIR_OPT"))
        add(sys.executable)
        for file in reference.glob("*.py"):
            add(file)
        tree(reference.parent / "native/include")
    env = {k: os.environ.get(k) for k in ("CPATH", "CPLUS_INCLUDE_PATH", "SDKROOT", "DEVELOPER_DIR",
                                           "MACOSX_DEPLOYMENT_TARGET", "SWEETPAD_METAL_LLVM")}
    return key([2, args.compiler, args.target, version, prefix, linker, env,
                sorted((str(path), digest(path)) for path in paths)])


class Cache:
    def __init__(self, root, identity, fresh):
        self.path = root / ".compiler-cache.json"
        self.identity = identity
        self.hits = 0
        self.misses = 0
        self.entries = {}
        if not fresh and self.path.is_file():
            try:
                old = json.loads(self.path.read_text())
                if old["identity"] == identity and isinstance(old["entries"], dict):
                    self.entries = old["entries"]
            except (ValueError, KeyError, TypeError):
                pass

    def get(self, name, signature, outputs):
        entry = self.entries.get(name, {})
        if isinstance(entry, dict) and entry.get("key") == signature and isinstance(entry.get("result"), dict):
            checks = entry.get("files")
            status = entry["result"].get("status")
            try:
                if status == "built":
                    valid = isinstance(checks, dict) and checks.keys() == {p.name for p in outputs} and all(
                        digest(path) == checks[path.name] for path in outputs)
                else:
                    msg = entry["result"].get("diagnostic", "")
                    valid = status in ("compile-rejected", "link-rejected") and checks == {} and msg and not (
                        "warning:" in msg and "error:" not in msg)
            except (KeyError, OSError):
                valid = False
            if valid:
                self.hits += 1
                return entry["result"]
        self.misses += 1

    def put(self, name, signature, result, outputs):
        self.entries.pop(name, None)
        checks = {}
        if result["status"] == "built":
            checks = {path.name: digest(path) for path in outputs}
        else:
            msg = result.get("diagnostic", "")
            transient = r"no space left|file not found|cannot open|could not (?:open|load)|killed|internal compiler error|permission denied|segmentation fault|timed out"
            if re.search(transient, msg, re.I) or not re.search(r"\berror:|unsupported|not implemented|requires? MSL|not a supported Metal", msg):
                return result
        self.entries[name] = {"key": signature, "result": result, "files": checks}
        return result

    def save(self):
        atomic_json(self.path, {"identity": self.identity, "entries": self.entries})
