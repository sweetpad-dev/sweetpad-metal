"""Rank current gaps or compare a small shader selection to the recorded Xcode oracle."""
import argparse
import concurrent.futures
from collections import defaultdict
import difflib
import fnmatch
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))
import bindings
import build_cache
import gpu
import verify


def read(path):
    return json.loads(path.read_text())


def compile_shader(compiler, linker, folder, path, mode, target, defines=()):
    air, lib = folder / "probe.air", folder / "probe.metallib"
    std = ("macos-" if mode == "2.4" else "") + "metal" + mode
    run = verify.result_of([*compiler, "-target", target, "-std=" + std, *defines, "-c", path, "-o", air])
    if run.returncode:
        return "compile", run, lib
    return "link", verify.result_of([*linker, air, "-o", lib]), lib


def reduce_shader(args):
    start = time.monotonic()
    oracle = read(ROOT / "tests/oracle.json")
    sdk = verify.check("xcrun", "--sdk", "macosx", "--show-sdk-path")
    identity = (verify.check("xcodebuild", "-version"), verify.check("xcrun", "--sdk", "macosx", "--show-sdk-version"),
                verify.check("xcrun", "--sdk", "macosx", "--show-sdk-build-version"))
    if identity != (oracle["xcode"], oracle["sdkVersion"], oracle["sdkBuild"]):
        raise ValueError("select the pinned Xcode and SDK in DEVELOPER_DIR")
    apple = verify.check("xcrun", "--sdk", "iphoneos", "--find", "metal")
    dump = verify.check("xcrun", "--sdk", "iphoneos", "--find", "metal-objdump")
    controls, tools = args.xcode.resolve(), args.tools.resolve()
    reference = [apple, "-isysroot", sdk]
    flags = ["--native-only"] if args.native_only else []
    compilers = {"xcode": ([*reference, "-x", "metal", "-fmodules-cache-path=" + str((controls / "modules").resolve())],
                          [*reference, "-target", oracle["target"]]),
                 "candidate": ([*args.executor, tools / "metal", *flags], [*args.executor, tools / "metallib", *flags])}
    failures = 0
    with tempfile.TemporaryDirectory(prefix="metal-reduction-", dir=args.work) as temp:
        scratch = Path(temp).resolve()
        def build(job):
            mode, label = job
            folder = scratch / mode / label
            folder.mkdir(parents=True)
            return job, compile_shader(*compilers[label], folder, args.source.resolve(), mode, oracle["target"])
        jobs = [(mode, label) for mode in args.modes for label in compilers]
        with concurrent.futures.ThreadPoolExecutor(args.jobs) as pool:
            results = dict(pool.map(build, jobs))
        for mode in args.modes:
            rows = {label: results[mode, label] for label in compilers}
            failed = {label: (phase, verify.rejection({"diagnostic": run.stderr}))
                      for label, (phase, run, _) in rows.items() if run.returncode}
            if failed:
                match = len(failed) == 2 and failed["xcode"][0] == failed["candidate"][0]
                print(mode, "matched rejection phase" if match else "different acceptance", json.dumps(failed))
            else:
                paths = [str((Path(mode) / label / "probe.metallib")) for label in compilers]
                exports = [verify.exports(scratch / path, public=True) for path in paths]
                interfaces = bindings.extract(dump, scratch, paths, full=args.native_only)
                match = exports[0] == exports[1] and interfaces[paths[0]] == interfaces[paths[1]]
                detail = "matches exports and resources" if match else "different exports or resources"
                if args.runtime:
                    requests = {label: [args.runtime, row[2], controls / "stages", mode, args.gpu_report / "Consumer.metallib"]
                                for label, row in rows.items()}
                    observed = gpu.batch(args.gpu_report / "Runtime", requests)
                    values = [observed[label].get("values") for label in compilers]
                    match = match and values[0] is not None and values[0] == values[1]
                    detail += " | GPU " + json.dumps(values[0] if match else observed)
                if not match:
                    detail += "\n" + json.dumps({"exports": exports, "registrations": interfaces}, indent=2)
                print(mode, detail)
            failures += not match
    print(f"{len(args.modes)-failures}/{len(args.modes)} reductions matched in {time.monotonic()-start:.2f}s")
    return int(bool(failures))


def binding_difference(xcode, key, mode, actual, expected_signature, *, full=False):
    part, stem = key.split("/", 1)
    name = f"{part}/{mode}-{stem}.metallib"
    objdump = subprocess.check_output(["xcrun", "--sdk", "iphoneos", "--find", "metal-objdump"], text=True).strip()
    expected = bindings.extract(objdump, xcode, [name], full=full)[name]
    if bindings.signature(expected) != expected_signature:
        raise ValueError(f"{name}: local Xcode control differs from the pinned oracle")
    def lines(reg):
        return json.dumps(reg, indent=2, sort_keys=True).splitlines()
    return "\n" + "\n".join(difflib.unified_diff(lines(expected), lines(actual), "Xcode", "candidate", n=2, lineterm=""))


def rank(args):
    groups = defaultdict(set)
    for conditions in read(ROOT / "coverage/gaps.json").values():
        for item in conditions:
            modes = item["modes"] if args.all_modes else [v for v in item["modes"] if v == args.mode]
            if not modes:
                continue
            message = item["diagnostic"]
            if not args.exact:
                message = re.sub(r"'[^']+'", "'…'", message)
            groups[message].update((min(item["paths"]), mode) for mode in modes)
    rows = []
    for msg, cells in sorted(groups.items(), key=lambda entry: (-len(entry[1]), entry[0]))[:args.limit]:
        sources = sorted({name for name, _ in cells})
        modes = sorted({mode for _, mode in cells})
        rows.append({"diagnostic": msg, "cells": len(cells), "sources": sources, "modes": modes})
    if args.json:
        print(json.dumps(rows))
        return
    for row in rows:
        units = f"{row['cells']} cells, " if args.all_modes else ""
        print(f"{units}{len(row['sources']):3} sources  {row['diagnostic']}  ({row['sources'][0]})")


def probe(args):
    start = time.monotonic()
    oracle = read(ROOT / "coverage/registrations.json")
    baseline = read(ROOT / "tests/coverage.json")
    if oracle["oracle"] != read(ROOT / "tests/oracle.json"):
        raise ValueError("recorded oracle identity changed")
    folder = ROOT / "tests/upstream/spirv-cross/reference/shaders-msl"
    inventory = defaultdict(list)
    for file in sorted(folder.rglob("*")):
        if file.suffix in {".vert", ".frag", ".comp"}:
            inventory[hashlib.sha256(file.read_bytes()).hexdigest()].append(str(file.relative_to(folder)))
    if verify.checksum(inventory) != baseline["inventorySha256"]:
        raise ValueError("corpus differs from the recorded oracle")
    gaps = read(ROOT / "coverage/gaps.json")
    selected = []
    for digest, paths in inventory.items():
        path = folder / paths[0]
        for mode in args.modes:
            path_match = args.path and any(fnmatch.fnmatch(p, pattern) for p in paths for pattern in args.path)
            groups = [g for g in gaps.get(digest, []) if mode in g["modes"]]
            diagnostic_match = args.diagnostic and any(re.search(args.diagnostic, g["diagnostic"]) for g in groups)
            source_match = args.contains and groups and re.search(args.contains, path.read_text())
            if path_match or diagnostic_match or source_match:
                selected.append((mode, "khronos/" + digest, path, paths[0], []))
    for case in dict.fromkeys(args.case):
        if case not in verify.PROBES and case not in verify.STAGES:
            raise ValueError(f"unknown stage/probe {case}")
        path = ROOT / "tests" / verify.PROBES.get(case, "Kinds.metal")
        if build_cache.source_key(path) != oracle.get("probeInputs", {}).get("stages/" + case):
            raise ValueError(f"{case}: probe changed since Xcode registration was recorded; test it with reduce")
        for mode in args.modes:
            selected.append((mode, "stages/" + case, path, case, ["-D" + case.upper()] if case in verify.STAGES else []))
    if not selected:
        raise ValueError("no inputs matched; use --path, --case, --contains, or --diagnostic")
    tools = args.tools.resolve()
    dis = args.llvm_dis or (tools.parent / "libexec/llvm/llvm-dis")
    if not args.llvm_dis and not dis.is_file():
        dis = "llvm-dis-14"
    disassembler = [args.host_llvm_dis] if args.host_llvm_dis else [*args.executor, dis]
    rejection_rules = {name: rule for rule in read(ROOT / "tests/rejections.json") for name in rule["paths"]}
    flags = ["--native-only"] if args.native_only else []
    exe = list(args.executor)
    if args.report:
        version = verify.check(*exe, str(tools / "metal"), "--version")
        compiler = argparse.Namespace(compiler="candidate", tools=tools, target=oracle["oracle"]["target"])
        def identity():
            return build_cache.fingerprint(compiler, [str(tools / "metal")], [str(tools / "metallib")],
                                           version, verify.HERE)
        before = identity()
    gpu_reference = read(args.gpu_report / "comparison.json") if args.gpu_report else None
    if gpu_reference and (gpu_reference["failures"] or gpu_reference["target"] != oracle["oracle"]["target"] or
                          gpu_reference["xcode"] != oracle["oracle"]["xcode"]):
        raise ValueError("the selected GPU report must pass against the pinned target and Xcode")
    if gpu_reference and gpu_reference.get("gpuHarness") != verify.gpu_harness(args.gpu_report / "Runtime", args.gpu_report / "Consumer.metallib"):
        raise ValueError("the GPU observer or its sources changed since this report; rerun the full comparison")
    with tempfile.TemporaryDirectory(prefix="metal-focus-", dir=args.work) as temp:
        def test(job):
            mode, key, path, label, defines = job
            work = Path(temp).resolve() / (mode + "-" + key.replace("/", "-"))
            work.mkdir()
            phase, result, lib = compile_shader([*exe, tools / "metal", *flags], [*exe, tools / "metallib", *flags],
                                                work, path, mode, oracle["oracle"]["target"], defines)
            expected = next((d for d, modes in oracle["registrations"].get(key, {}).items() if mode in modes), None)
            known_reject = label in baseline["xcodeRejected"][mode] or verify.gated_probe(label, mode)
            if not expected and not known_reject:
                raise ValueError(f"unclassified oracle cell {key} {mode}; refresh the Xcode controls")
            if result.returncode:
                message = verify.rejection({"diagnostic": result.stderr})
                if not known_reject:
                    return mode, label, "candidate rejected at " + phase, message, False
                rule = rejection_rules.get(label)
                if label in verify.PROBE_REJECTION_DIAGNOSTICS:
                    rule = {"phase": "compile-rejected", "diagnostic": verify.PROBE_REJECTION_DIAGNOSTICS[label]}
                if rule and (rule["phase"] != phase + "-rejected" or not re.search(rule["diagnostic"], message)):
                    return mode, label, "different rejection", message, False
                return mode, label, "both rejected", message, True
            if not expected:
                return mode, label, "candidate-only acceptance", "", False
            public = bindings.export_signature(lib, mode)
            if mode not in oracle["exports"].get(key, {}).get(public, []):
                return mode, label, "different exports", "", False
            try:
                registration = bindings.disassemble_candidate(disassembler, lib, full=args.native_only)
            except (ValueError, subprocess.CalledProcessError) as error:
                return mode, label, "library inspection failed", str(error), False
            if args.native_only:
                expected = next(d for d, modes in oracle["stageInterfaces"][key].items() if mode in modes)
            if bindings.signature(registration) != expected:
                detail = binding_difference(args.xcode, key, mode, registration, expected, full=args.native_only) if args.xcode else ""
                status = "different stage interfaces" if args.native_only else "different resource registrations"
                return mode, label, status, detail, False
            if gpu_reference:
                folder_name, stem = key.split("/", 1)
                kind = stem if folder_name == "stages" else verify.KHRONOS_RUNTIME.get(label)
                if kind:
                    if folder_name == "stages" and gpu_reference.get("probeInputs", {}).get(key) != build_cache.source_key(path):
                        raise ValueError(f"{key}: stale GPU shader control; test the change with reduce")
                    cached = gpu_reference["runtime"].get(mode + "-" + kind)
                    if not cached or not cached.get("match"):
                        raise ValueError(f"missing passing GPU control for {kind} in {mode}; run the full comparison")
                    runtime = [args.gpu_report / "Runtime", kind, lib, args.xcode / "stages", mode, args.gpu_report / "Consumer.metallib"]
                    execution = subprocess.run(runtime, capture_output=True, text=True)
                    if execution.returncode:
                        return mode, label, "GPU observer failed", execution.stderr.strip(), False
                    observed = json.loads(execution.stdout)["values"]
                    if observed != cached["xcode"]["values"]:
                        return mode, label, "different GPU values", str(observed), False
                    return mode, label, "matches exports, bindings and GPU", "", True
            return mode, label, "matches exports and bindings", "", True
        with concurrent.futures.ThreadPoolExecutor(args.jobs) as pool:
            results = list(pool.map(test, selected))
    for mode, label, status, message, ok in results:
        if not args.failures_only or not ok:
            print(f"{mode} {label}  {status}" + (f"  {message}" if not ok else ""))
    if args.report:
        if identity() != before:
            raise ValueError("compiler inputs changed during the focused run")
        args.report.parent.mkdir(parents=True, exist_ok=True)
        rows = [{"mode": mode, "source": label, "status": status, "detail": detail, "match": ok}
                for mode, label, status, detail, ok in results]
        build_cache.atomic_json(args.report, {"oracle": oracle["oracle"], "revision": verify.REVISION,
                                             "inventorySha256": baseline["inventorySha256"],
                                             "nativeOnly": args.native_only, "fullStageInterfaces": args.native_only, "compilerIdentity": before, "cases": rows})
    count = sum(row[-1] for row in results)
    print(f"{count}/{len(selected)} focused cells matched in {time.monotonic()-start:.2f}s")
    return int(count != len(selected))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    commands = p.add_subparsers(dest="command", required=True)
    r = commands.add_parser("rank")
    r.add_argument("--mode", choices=verify.VERSIONS, default="4.1")
    r.add_argument("--exact", action="store_true")
    r.add_argument("--all-modes", action="store_true", help="rank by the number of failing source/mode cells")
    r.add_argument("--json", action="store_true", help="emit paths and classifications for scripting")
    r.add_argument("--limit", type=int, default=10)
    b = commands.add_parser("probe")
    dis = b.add_mutually_exclusive_group()
    dis.add_argument("--llvm-dis", type=Path, help="candidate LLVM disassembler, run through the executor")
    dis.add_argument("--host-llvm-dis", type=Path, help="read shared candidate libraries with a host LLVM disassembler")
    b.add_argument("--report", type=Path, help="write a per-source and per-mode JSON report")
    b.add_argument("--path", action="append", default=[])
    b.add_argument("--case", action="append", default=[])
    b.add_argument("--diagnostic", help="regular expression over outstanding diagnostics")
    b.add_argument("--failures-only", action="store_true", help="print differences and the final match count")
    b.add_argument("--contains", help="regular expression over outstanding shader sources")
    d = commands.add_parser("reduce", help="compare a new shader with fresh Xcode output before adding it to the suite")
    d.add_argument("source", type=Path)
    d.add_argument("--runtime", help="name of the GPU observer for the reduced shader")
    for parser in (b, d):
        parser.add_argument("--tools", type=Path, required=True)
        parser.add_argument("--native-only", action="store_true", help="require native compilation and native linking")
        parser.add_argument("--modes", nargs="+", choices=verify.VERSIONS, default=["4.1"])
        parser.add_argument("--executor", action="append", default=[])
        parser.add_argument("--jobs", type=int, default=4)
        parser.add_argument("--work", type=Path, default=ROOT / "build", help="shared scratch directory for VM execution")
        parser.add_argument("--gpu-report", type=Path, help="local report directory containing Runtime and Consumer.metallib")
        parser.add_argument("--xcode", type=Path, required=parser is d, help="Xcode control directory for modules and companion stages")
    args = p.parse_args()
    if args.command == "rank":
        return rank(args)
    if args.gpu_report and not args.xcode:
        p.error("--gpu-report requires --xcode")
    if args.command == "reduce" and bool(args.runtime) != bool(args.gpu_report):
        p.error("use --runtime and --gpu-report together for a reduced GPU comparison")
    if args.jobs < 1:
        p.error("--jobs must be positive")
    args.modes = list(dict.fromkeys(args.modes))
    args.work.mkdir(parents=True, exist_ok=True)
    if args.command == "reduce":
        return reduce_shader(args)
    return probe(args)


if __name__ == "__main__":
    sys.exit(main())
