"""Promote a passing Apple GPU and resource comparison into the versioned per-source coverage gate."""
import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))
import verify
import bindings as registration_checks


def read(path):
    return json.loads(path.read_text())


def write(path, data):
    path.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("candidate", "xcode", "comparison", "bindings", "adoption"):
        p.add_argument("--" + name, type=Path, required=True)
    args = p.parse_args()
    candidate, oracle = [read(root / "results.json") for root in (args.candidate, args.xcode)]
    report, bindings, adoption = (read(getattr(args, n)) for n in ("comparison", "bindings", "adoption"))
    builds = {"candidate": verify.build_evidence(candidate), "xcode": verify.build_evidence(oracle)}
    modes = set(verify.VERSIONS)
    required_probes = {v + "-" + probe for v in modes for probe in (*verify.ENTRIES, "specialization", *verify.KHRONOS_RUNTIME.values())}
    if (report.get("builds") != builds or bindings.get("builds") != builds or report["runtime"].keys() != required_probes or
        bindings["totals"].keys() != modes or report["comaps"].keys() != modes or
        report["failures"] or bindings["differences"] or adoption["matchingPixels"] != 1024 or
        candidate["oracle"] != bindings["oracle"] or adoption["oracle"] != oracle["oracle"] or
        candidate["versions"] != list(verify.VERSIONS) or candidate["corpus"] != oracle["corpus"]):
        sys.exit("requires the complete six-mode suite with matching runtime, registrations, and project")
    baseline_path = ROOT / "tests/coverage.json"
    baseline = read(baseline_path)
    for result in (candidate, oracle):
        verify.check_rejections(result, baseline)
    supported = {}
    for v in candidate["versions"]:
        gap_keys = report["corpusGaps"].keys()
        supported[v] = {min(names) for sha, names in candidate["corpus"].items()
                        if candidate["cases"][v + "-" + sha]["status"] == "built" and v + "-" + sha not in gap_keys}
        if not verify.supported_sources(baseline, v) <= supported[v]:
            sys.exit(f"regression in MSL {v}")
    recorded = ROOT / "coverage/registrations.json"
    old = read(recorded)
    if old["oracle"] != oracle["oracle"]:
        sys.exit("Xcode identity changed; review and record the new oracle before promoting coverage")
    if old.get("probeInputs") != oracle["probeInputs"]:
        output = args.comparison.parent / "xcode-registrations.json"
        registration_checks.write_oracle(args.xcode, output)
        new = read(output)
        for table in ("registrations", "exports"):
            for key, prior in old[table].items():
                if key.startswith("stages/") and old.get("probeInputs", {}).get(key) != oracle["probeInputs"].get(key):
                    continue
                if new[table].get(key) != prior:
                    sys.exit(f"Xcode {table} changed for an unchanged fixture: {key}")
        write(recorded, new)
    common = set.intersection(*supported.values())
    baseline["matchingSources"] = sorted(common)
    baseline["additionalMatchingSources"] = {v: sorted(names - common) for v, names in supported.items()}
    baseline["publicInterfaceSha256"] = verify.public_digests(args.xcode, oracle, baseline)
    write(baseline_path, baseline)
    gpu = next(row["xcode"]["gpu"] for row in report["runtime"].values() if "xcode" in row)
    output = {"oracle": oracle["oracle"], "gpu": gpu, "khronosRevision": oracle["revision"],
              "sourceCount": len(oracle["corpus"]), "modes": report["corpusCounts"],
              "bindings": bindings["totals"], "runtimeAndGatingCases": len(report["runtime"]),
              "comaps": report["comaps"], "realProject": {"upstream": adoption["source"], "revision": adoption["revision"],
              "inputSha256": adoption["inputsSha256"], "pixels": adoption["matchingPixels"],
              "frameSha256": adoption["builds"]["xcode"]["frameSha256"]}}
    write(ROOT / "coverage/current.json", output)
    # Store one diagnostic and upstream paths per distinct rejection across modes.
    gaps = {}
    for key, gap in report["corpusGaps"].items():
        v, sha = key.split("-", 1)
        item = {k: val for k, val in gap.items() if k != "diagnostic"}
        diagnostic = gap.get("diagnostic", "")
        if "/tmp/" in diagnostic or "/Users/" in diagnostic:
            diagnostic = diagnostic.splitlines()[0].split("error: ")[-1]
        item["diagnostic"] = diagnostic
        group = gaps.setdefault(sha, [])
        for prior in group:
            if {k: val for k, val in prior.items() if k != "modes"} == item:
                prior["modes"].append(v)
                break
        else:
            group.append(dict(item, modes=[v]))
    write(ROOT / "coverage/gaps.json", gaps)


if __name__ == "__main__":
    main()
