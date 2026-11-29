import json
from pathlib import Path
import tempfile
import unittest
from types import SimpleNamespace

from build_cache import Cache, fingerprint, key, source_key


class BuildCacheTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.outputs = [self.root / "shader.air", self.root / "shader.metallib"]
        for file in self.outputs:
            file.write_bytes(file.name.encode())

    def test_compiler_identity_includes_native_metal_headers(self):
        bundle = self.root / "bundle"
        tools = bundle / "bin"
        tools.mkdir(parents=True)
        include = bundle / "libexec/llvm/resources/include"
        include.mkdir(parents=True)
        header = include / "metal_texture"
        args = SimpleNamespace(compiler="linux", target="air64-apple-macosx27.0", tools=tools)
        def identity():
            return fingerprint(args, [str(tools / "metal")], [str(tools / "metallib")], "test", self.root)
        header.write_text("first")
        first = identity()
        header.write_text("second")
        self.assertNotEqual(first, identity())

    def test_compiler_identity_includes_native_air_writer_and_linker(self):
        bundle = self.root / "bundle"
        tools, llvm = bundle / "bin", bundle / "libexec/llvm"
        tools.mkdir(parents=True)
        llvm.mkdir(parents=True)
        args = SimpleNamespace(compiler="linux", target="air64-apple-macosx27.0", tools=tools)
        def identity():
            return fingerprint(args, [str(tools / "metal")], [str(tools / "metallib")], "test", self.root)
        for name in ("metal-air", "metal-lib"):
            with self.subTest(tool=name):
                baseline = identity()
                (llvm / name).write_text("new native binary")
                self.assertNotEqual(baseline, identity())

    def test_snapshot_uses_its_reference_sources_and_headers(self):
        bundle = self.root / "bundle"
        reference = bundle / "sources/reference"
        reference.mkdir(parents=True)
        tools = bundle / "bin"
        tools.mkdir()
        (bundle / "manifest.json").write_text(json.dumps({"referenceDirectory": str(reference)}))
        args = SimpleNamespace(compiler="candidate", tools=tools, target="test")
        def identity():
            return fingerprint(args, [str(tools / "metal")], [str(tools / "metallib")], "test", self.root / "tests")
        baseline = identity()
        live = self.root / "native/include"
        live.mkdir(parents=True)
        (live / "metal_stdlib").write_text("next experiment")
        self.assertEqual(baseline, identity())
        (reference / "driver.py").write_text("frozen driver")
        driver = identity()
        self.assertNotEqual(baseline, driver)
        headers = reference.parent / "native/include"
        headers.mkdir(parents=True)
        (headers / "metal_stdlib").write_text("frozen header")
        self.assertNotEqual(driver, identity())

    def test_content_flags_toolchain_fresh_and_output_integrity(self):
        source = self.root / "shader.metal"
        header = self.root / "header.h"
        source.write_text('#include "header.h"\n')
        header.write_text('constant int value = 1;\n')
        def signature(mode):
            return key([source_key(source), "-std=metal" + mode])
        result = {"status": "built", "exports": {"main": 2}}
        stored = signature("3.2")
        cache = Cache(self.root, "compiler-1", False)
        cache.put("probe", stored, result, self.outputs)
        cache.save()
        def lookup(version="compiler-1", fresh=False, mode="3.2"):
            return Cache(self.root, version, fresh).get("probe", signature(mode), self.outputs)
        self.assertEqual(lookup(), result)
        self.assertIsNone(lookup("compiler-2"))
        self.assertIsNone(lookup(fresh=True))
        self.assertIsNone(lookup(mode="4.1"))
        header.write_text("constant int value = 2;\n")
        self.assertIsNone(lookup())
        header.write_text("constant int value = 1;\n")
        self.outputs[0].write_bytes(b"corrupt")
        self.assertIsNone(lookup())
        self.outputs[0].write_bytes(self.outputs[0].name.encode())
        self.outputs[1].unlink()
        self.assertIsNone(lookup())

    def test_conservative_failures_and_incomplete_cache_never_hide_work(self):
        cache = Cache(self.root, "compiler", False)
        rejected = {"status": "compile-rejected", "diagnostic": "mesh functions require MSL 3.0 or later"}
        cache.put("p", "key", rejected, self.outputs)
        self.assertEqual(cache.get("p", "key", self.outputs), rejected)
        for diagnostic in ("error: no space left on device", "fatal error: file not found", "unexpected transport exit"):
            cache.put("p", "key", {"status": "compile-rejected", "diagnostic": diagnostic}, self.outputs)
            self.assertIsNone(cache.get("p", "key", self.outputs))
        for files in (None, {}, {"shader.air": "wrong-checksum"}):
            cache.entries["p"] = {"key": "key", "files": files, "result": {"status": "built"}}
            self.assertIsNone(cache.get("p", "key", self.outputs))
        cache.path.write_text("incomplete JSON")
        self.assertIsNone(Cache(self.root, "compiler", False).get("p", "key", self.outputs))
        cache.path.write_text(json.dumps({"identity": "compiler", "entries": []}))
        self.assertIsNone(Cache(self.root, "compiler", False).get("p", "key", self.outputs))

    def test_transitive_includes_cycles_and_missing_headers(self):
        source, first, nested = [self.root / p for p in ("probe.metal", "first.h", "nested.h")]
        source.write_text('#include "first.h"\n')
        first.write_text('#include "nested.h"\n')
        missing = source_key(source)
        nested.write_text('#include "./first.h"\n')
        before = source_key(source)
        self.assertNotEqual(before, missing)
        nested.write_text('#include "./first.h"\n#define WORDS 4\n')
        self.assertNotEqual(before, source_key(source))


if __name__ == "__main__":
    unittest.main()
