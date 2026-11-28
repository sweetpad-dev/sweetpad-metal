"""Validate the evidence and render the versioned MSL 4.1 §6.13 checklist."""
import argparse
from collections import Counter
import csv
from pathlib import Path
import re
import sys

import evidence
import extract
import probe

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
SPEC = "https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf"
PRINTED = (6, 26, 27, 53, 54, 50, 46, 47, 9, 10, 41, 41, 9, 9, 41, 42, 18, 1, 15)
TOTAL_OVERLOADS, TOTAL_RULES = 668, 147
SECTIONS = {"6.13", *("6.13." + str(i) for i in range(1, 19))}
ENGINES = ("python", "native")
MATCHED = {"GPU match", "Acceptance match"}
COMPILE_TESTS = {
    "header": ("header.metal", ["texture-header"]),
    **{"access-" + op: ("probe.metal", [op + "/" + a for a in probe.OPERANDS]) for op in probe.ACCESS},
    "ms-sampler": ("probe.metal", ["multisample-sampler/4.0", "multisample-sampler/4.1"]),
}


def require(ok, why):
    if not ok:
        raise ValueError(why)


def read_table(name):
    with (HERE / name).open(newline="") as stream:
        rows = list(csv.DictReader(stream, delimiter="\t"))
    ids = [r["id"] for r in rows]
    require(len(ids) == len(set(ids)), f"duplicate row in {name}")
    return rows


def inputs():
    overloads, restrictions, claims = (read_table(n + ".tsv") for n in ("overloads", "restrictions", "claims"))
    require((len(overloads), len(restrictions)) == (TOTAL_OVERLOADS, TOTAL_RULES), "inventory size changed")
    all_rows = overloads + restrictions
    ids = {row["id"] for row in all_rows}
    require(len(ids) == len(all_rows), "restriction and overload IDs overlap")
    require(all(row["id"] in ids for row in claims), "claim references an unknown rule")
    indexed = set()
    for row in all_rows:
        scopes = set(row["sections"].split(","))
        pages = [int(p) for p in row["pages"].split(",")]
        require(scopes <= SECTIONS and min(pages) >= 237 and max(pages) <= 289, f"invalid location for {row['id']}")
        indexed.update(scopes)
    require(indexed == SECTIONS, "a subsection is missing")
    return overloads, restrictions, claims


def validate(gpu, comp, native):
    pinned = evidence.load(ROOT / "tests/oracle.json")
    require(gpu["oracle"] == native["oracle"] == comp["oracle"] == pinned
            and gpu["mode"] == native["mode"] == "4.1", "oracle or mode changed")
    registry = evidence.load(ROOT / "coverage/registrations.json")
    require(registry["oracle"] == pinned, "registration oracle changed")
    require(gpu["engine"]["engine"] == comp["python"]["manifest"]["engine"] ==
            "Python reference and system LLVM 14", "unexpected reference engine")
    require(comp["native"]["metalDialectMacro"] is True and comp["native"]["target"] == "spir64"
            and re.fullmatch(r"[0-9a-f]{64}", comp["native"]["binary"]), "missing direct Clang identity")
    require(set(gpu["tests"]) == set(evidence.GPU_TESTS), "incomplete GPU snapshot")
    require(native["engine"]["engine"] == "patched LLVM" and native["compilerSha256"] == comp["native"]["binary"]
            and set(native["tests"]) == {"multisample", "multisample-sampler"}, "incomplete direct GPU snapshot")
    for name, file in evidence.GPU_TESTS.items():
        data = gpu["tests"][name]
        path = ROOT / file
        require(data["file"] == file and data["sourceSha256"] == evidence.sha(path), f"changed witness: {file}")
        require(data["xcode"] == data["python"] and data["xcode"] and data["functions"] and data["gpu"],
                f"incomplete GPU evidence: {name}")
        key = data["libraryKey"]
        if key.startswith("stages/"):
            require(registry["probeInputs"][key] == evidence.source_key(path), f"changed shader inputs: {file}")
        else:
            require(key == "khronos/" + data["sourceSha256"], "incorrect Khronos content key")
        for table, field in (("registrations", "registrationSha256"), ("exports", "exportSha256")):
            require("4.1" in registry[table][key][data[field]], f"missing pinned {table}: {name}")
        if name in native["tests"]:
            direct = native["tests"][name]
            same = ("file", "sourceSha256", "libraryKey", "registrationSha256", "exportSha256", "gpu", "xcode", "functions")
            require(all(direct[k] == data[k] for k in same) and direct["native"] == data["xcode"]
                    and direct["directFunctions"] == data["functions"] and re.fullmatch(r"[0-9a-f]{64}", direct["librarySha256"]),
                    f"missing direct compiled library, resource registrations or GPU values: {name}")
    for file in ("probe.metal", "header.metal"):
        require(evidence.sha(HERE / file) == comp["sources"][file], f"changed acceptance witness: {file}")
    cases = list(probe.cases())
    require(set(comp["cases"]) == {c[0] for c in cases}, "compile evidence is incomplete")
    for key, _, _, _, expected, _ in cases:
        case = comp["cases"][key]
        require(set(case) == {"xcode", *ENGINES}, f"invalid attribution: {key}")
        require(case["xcode"]["outcome"] == expected, f"spec and Xcode differ: {key}")
        for lane, item in case.items():
            state = item["outcome"]
            require(state in {"accepted", "rejected"} and (state == "rejected") == bool(item.get("diagnostic")),
                    f"invalid compile observation: {key}, {lane}")
        item = case["native"]
        if item["outcome"] == "accepted":
            params = [("texture", "tex"), ("buffer", "out")]
            if key != "texture-header":
                params.insert(1, ("sampler", "edge" if key.startswith("multisample-") else "filter"))
            expected_params = [f'i32 {i}, !"{kind}", i32 0, !"{name}"' for i, (kind, name) in enumerate(params)]
            require(item.get("kernelParameters") == expected_params and item.get("airIntrinsic", "").startswith("air."),
                    f"missing direct code generation or different resource slots: {key}")


def outcomes(claims, gpu, comp, native):
    results = {}
    for claim in claims:
        rule = claim["id"]
        for lane in ENGINES:
            override = claim.get("native_test") if lane == "native" else None
            key = override or claim["test"]
            line = int(claim["native_line"] if override else claim["line"])
            if key in (native if lane == "native" else gpu)["tests"]:
                file = ROOT / gpu["tests"][key]["file"]
                state = "GPU match"
            elif key in gpu["tests"]:
                continue
            else:
                file_name, case_keys = COMPILE_TESTS[key]
                file = HERE / file_name
                cases = [comp["cases"][k] for k in case_keys]
                if any(c[lane]["outcome"] != c["xcode"]["outcome"] for c in cases):
                    state = "Difference"
                elif "(" in rule:
                    state = "Compile only"
                else:
                    state = "Acceptance match"
            lines = file.read_text().splitlines()
            require(0 < line <= len(lines), f"missing evidence line: {rule}")
            if "(" in rule:
                method = rule.split("(", 1)[0].split(".")[-1]
                require(re.search(r"\b" + method + r"\b", lines[line - 1]), f"wrong overload at {file}:{line}: {rule}")
            target = file.name if file.parent == HERE else "../../../../" + str(file.relative_to(ROOT))
            results[rule, lane] = (state, target + "#L" + str(line))
    return results


def count_table(groups, results):
    lines = ["| Engine | Inventory | Matched | Tested | Differences | Compile only | Untested |",
             "|---|---|---:|---:|---:|---:|---:|"]
    for lane, label in (("python", "Python reference"), ("native", "Native Clang")):
        for title, rows in groups:
            c = Counter(results.get((r["id"], lane), ("Untested", ""))[0] for r in rows)
            matched = sum(c[k] for k in MATCHED)
            tested = len(rows) - c["Untested"]
            def fraction(n):
                return f"{n}/{len(rows)} ({n / len(rows):.2%})"
            lines.append(f"| {label} | {title} | {fraction(matched)} | {fraction(tested)} | "
                         f"{c['Difference']} | {c['Compile only']} | {c['Untested']} |")
    return lines


def status_cell(row, lane, results):
    state, href = results.get((row["id"], lane), ("Untested", ""))
    return "Untested" if state == "Untested" else f"[{state}]({href})"


def render(overloads, rules, results):
    lines = ["# MSL 4.1 texture checklist", "",
             "The denominator counts each distinct published overload and each indexed restriction once. "
             "A GPU match covers the linked call with its tested inputs. An acceptance match covers the specified "
             "allow/reject cases. Tested includes recorded differences and compile-only results. "
             "Each engine has its own evidence. [Scope, oracle and reproduction](README.md)", "",
             *count_table((("Overloads", overloads), ("Restrictions", rules), ("All entries", overloads + rules)), results),
             "", "## Restrictions and specified behavior", "",
             "| Rule | § and PDF page | Requirement | Python reference | Native Clang |", "|---|---|---|---|---|"]
    def location(row):
        pages = row["pages"]
        return row["sections"].replace(",", ", ") + f" [p. {pages.replace(',', ', ')}]({SPEC}#page={pages.split(',')[0]})"
    def states(row):
        return " | ".join(status_cell(row, lane, results) for lane in ENGINES)
    for row in rules:
        lines.append(f"| `{row['id']}` | {location(row)} | {row['rule']} | {states(row)} |")
    lines.extend(["", "## Overloads", "",
                  "Types, argument order, defaults, return types and qualifiers are recorded in "
                  "[overloads.tsv](overloads.tsv). The availability column gives the language floor stated "
                  "in §6.13. A base entry has no additional floor stated for that declaration. "
                  "Receiver, platform and access restrictions above also apply."])
    groups = {}
    for row in overloads:
        groups.setdefault(row["id"].split(".", 1)[0], []).append(row)
    for owner, rows in groups.items():
        lines.extend(["", "### " + owner, "", "| Signature | § and PDF page | Availability | Python reference | Native Clang |",
                      "|---|---|---|---|---|"])
        for row in rows:
            lines.append(f"| `{row['id']}` | {location(row)} | {row['availability']} | {states(row)} |")
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true", help="regenerate CHECKLIST.md after updating evidence")
    parser.add_argument("--pdf", type=Path, help="re-extract all overloads from the exact pinned Apple PDF")
    parser.add_argument("--run", type=Path, help="cross-check GPU evidence against the original feedback output")
    parser.add_argument("--native-run", type=Path, help="replay the directly compiled kernels from this feedback run")
    parser.add_argument("--native-candidate", type=Path)
    parser.add_argument("--xcode", type=Path)
    opts = parser.parse_args()
    overloads, rules, claims = inputs()
    gpu, comp = (evidence.load(HERE / n) for n in ("gpu-evidence.json", "compile-evidence.json"))
    native = evidence.load(HERE / "native-gpu-evidence.json")
    validate(gpu, comp, native)
    if opts.pdf:
        catalog, printed = extract.from_pdf(opts.pdf)
        require(tuple(printed[i] for i in range(19)) == PRINTED, "per-section declaration counts changed")
        require(extract.as_tsv(catalog) == (HERE / "overloads.tsv").read_text(), "PDF overload inventory differs")
    if opts.run:
        require(evidence.capture(opts.run) == gpu, "raw GPU/binding evidence differs from recorded snapshot")
    if any((opts.native_run, opts.native_candidate, opts.xcode)):
        require(all((opts.native_run, opts.native_candidate, opts.xcode)), "native replay needs --native-run, --native-candidate and --xcode")
        require(evidence.capture(opts.native_run, opts.native_candidate, opts.xcode) == native, "direct GPU snapshot differs")
    results = outcomes(claims, gpu, comp, native)
    expected = render(overloads, rules, results)
    doc = HERE / "CHECKLIST.md"
    if opts.write:
        doc.write_text(expected)
    else:
        require(doc.read_text() == expected, "stale checklist, regenerate with --write")
    print("\n".join(count_table((("All entries", overloads + rules),), results)))


if __name__ == "__main__":
    try:
        main()
    except (ValueError, KeyError, FileNotFoundError) as exc:
        sys.exit(f"checklist: {exc}")
