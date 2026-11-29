"""Build both compilers' controls, compare all six modes on Metal, and exercise the unchanged macOS app."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import platform
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
TESTS = ROOT / "tests"
sys.path.insert(0, str(TESTS))
import build_cache


def run_group(commands, evidence):
    def run(item):
        label, command = item
        log = evidence / (label + ".log")
        start = time.monotonic()
        with log.open("w") as stream:
            result = subprocess.run(command, cwd=ROOT, stdout=stream, stderr=subprocess.STDOUT)
        seconds = round(time.monotonic() - start, 2)
        if result.returncode:
            raise RuntimeError(f"{label} failed after {seconds}s ({log})\n" + "\n".join(log.read_text().splitlines()[-12:]))
        print(f"{label} passed in {seconds}s", flush=True)
        return label, seconds
    with ThreadPoolExecutor(len(commands)) as workers:
        return dict(workers.map(run, commands.items()))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tools", type=Path, required=True, help="bin directory in the candidate bundle")
    parser.add_argument("--executor", action="append", default=[], help="repeat for each Linux VM executor argument")
    parser.add_argument("--work", type=Path, default=ROOT / "build/feedback", help="stable cache and evidence directory")
    parser.add_argument("--candidate", type=Path, help="reuse an existing candidate build directory")
    parser.add_argument("--xcode", type=Path, help="reuse an existing Xcode build directory")
    parser.add_argument("--jobs", type=int, default=4, help="compile workers per compiler")
    parser.add_argument("--fresh", action="store_true", help="recompile all controls and candidates")
    parser.add_argument("--strict", action="store_true", help="require acceptance parity for the entire corpus")
    parser.add_argument("--native-only", action="store_true",
                        help="require native compiler and linker, full stage interfaces and six project builds")
    parser.add_argument("--promote", action="store_true", help="update versioned per-source coverage after every check passes")
    args = parser.parse_args()
    if platform.system() != "Darwin" or args.jobs < 1:
        parser.error("the full gate requires an Apple GPU host and at least one build worker")
    host = "linux" if args.executor else "macos"
    work, tools = args.work.resolve(), args.tools.resolve()
    candidate = (args.candidate or work / (host + "-native" if args.native_only else host)).resolve()
    native_flags = ["--native-only"] if args.native_only else []
    xcode = (args.xcode or work / "xcode").resolve()
    if len({candidate, xcode, work}) != 3:
        parser.error("use separate candidate and Xcode build directories")
    with build_cache.build_lock(work):
        evidence = Path(tempfile.mkdtemp(prefix="run-", dir=work))
        print(f"Evidence in {evidence}", flush=True)
        started = time.monotonic()
        verify = [TESTS / "verify.py", "build", "--jobs", str(args.jobs), *(["--fresh"] if args.fresh else [])]
        report, bindings, project = evidence / "gpu", evidence / "bindings.json", evidence / "project"
        project_command = [sys.executable, TESTS / "adoption.py", "--bundle", tools.parent,
                           "--compact", "--output", project, *native_flags,
                           *(["--all-modes"] if args.native_only else []), *("--executor=" + item for item in args.executor)]
        # The project builds both libraries in its own DerivedData and uses its own GPU observer.
        with ThreadPoolExecutor(1) as worker:
            project_result = worker.submit(run_group, {"project": project_command}, evidence)
            timings = run_group({
                host: [*args.executor, "python3", *verify, *native_flags, "--compiler", host, "--tools", tools, "--output", candidate],
                "xcode": [sys.executable, *verify, "--compiler", "xcode", "--output", xcode],
            }, evidence)
            timings.update(run_group({
                "gpu": [sys.executable, TESTS / "verify.py", "compare", "--candidate", candidate, "--xcode", xcode,
                        "--output", report, *(["--require-full-corpus"] if args.strict else [])],
                "bindings": [sys.executable, TESTS / "bindings.py", "--candidate", candidate, "--xcode", xcode,
                             "--output", bindings],
            }, evidence))
            timings.update(project_result.result())
        comparison = report / "comparison.json"
        adoption = project / "4.1" / "adoption.json" if args.native_only else project / "adoption.json"
        if args.promote:
            timings.update(run_group({"promote": [sys.executable, ROOT / "scripts/record-coverage.py",
                "--candidate", candidate, "--xcode", xcode, "--comparison", comparison, "--bindings", bindings,
                "--adoption", adoption, *(["--project-summary", project / "summary.json"] if args.native_only else [])]}, evidence))
        compared = json.loads(comparison.read_text())
        stats = {"seconds": round(time.monotonic() - started, 2), "steps": timings, "output": str(evidence),
                 "gpuCases": len(compared["runtime"]), "corpus": compared["corpusCounts"],
                 "matchingProjectPixels": json.loads(adoption.read_text())["matchingPixels"],
                 "cache": {label: json.loads((folder / "results.json").read_text())["cache"]
                           for label, folder in ((host, candidate), ("xcode", xcode))}}
        if args.native_only:
            modes = json.loads((project / "summary.json").read_text())["modes"]
            stats["nativeOnly"] = True
            stats["matchingProjectPixelsByMode"] = {row["languageVersion"]: row["matchingPixels"] for row in modes}
        build_cache.atomic_json(evidence / "summary.json", stats)
        build_cache.atomic_json(work / "latest.json", stats)
        print(json.dumps(stats, indent=2))


if __name__ == "__main__":
    main()
