# Metal Shading Language 4.1 · Texture functions

The checklist has one row for every overload identified in §6.13 and one for each indexed restriction or specified behavior. Each row gives the section, printed page and evidence for each compiler. Start with the coverage table or search for a receiver such as `texture2d_ms`. [Coverage and complete checklist](CHECKLIST.md)

## Specification and denominator

This inventory uses the June 4, 2026 edition of the MSL 4.1 specification, pages 237–289. Its SHA-256 is `41538b30d2f1140a5b2a0c84ce0a9f7b67bf0c707e224cfea0bfe5a44aa26cf5`. Apple can replace the file at the same URL. The extractor checks the hash before reading it. [Apple’s Metal Shading Language Specification](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=237)

- **668 overloads.** The section contains 545 printed declaration occurrences across the introduction and §§6.13.1–6.13.18. The inventory expands the seven named atomic fetch operations and the dimension-specific choices for `lod_options`. Repeated declarations of the same sampling option count once. Default arguments and element types stay on their generic declaration. Helper constructors, sparse and block result accessors, the texture fence and free null predicates are included. The table preserves parameter names, types, defaults, return types, qualifiers and per-declaration availability. [Machine-readable overloads](overloads.tsv)
- **147 restrictions and behaviors.** The table indexes access rules, coordinate and offset limits, LOD, sparse residency, depth comparisons, pixel formats, atomics, dimensions, platform and version gates, synchronization and null textures. Each allowed receiver in Table 6.22 and each face index in Table 6.23 has an entry. This count reflects the checklist’s grouping of the prose. The scope includes §6.13’s explicit cross-references. Detailed rules inside the referenced chapters belong to those chapters. [Machine-readable rules](restrictions.tsv)
- **One row, one vote.** Both percentages use all 815 entries. Tested means the engine has direct evidence for the row. Matched means the observation met the test’s criterion. Every other row is explicitly untested for that engine. Hardware-specific and undefined-behavior rules stay visible in the denominator. An undefined value cannot supply a deterministic expected GPU result.

The printed specification has a few inconsistencies. The extractor recognizes omitted parameter commas in sparse declarations and normalizes equivalent zero-vector defaults. It uses the receiver-specific atomic fetch names, while the introduction uses the suffix `_explicit`. Table 6.22 lists a texture-buffer block size although §6.13.16 omits a corresponding prototype. The block-size rule and the published declaration count retain that distinction. The historical depth-comparison wording on pages 271, 275, 280 and 283 and the depth multisample-array null predicate on page 289 retain their own entries.

## What a test establishes

The oracle is Xcode 27.2 build `27B5019j`, macOS SDK 27.2 build `26B5086k`, targeting `air64-apple-macosx27.0`. The runtime observations are from an Apple M3 Pro. The checklist takes MSL 4.1 observations from the repository’s six-mode suite. The new sampler-based multisample read also has an MSL 4.0 negative control. [Pinned oracle](../../../../tests/oracle.json)

| Evidence | Criterion |
|---|---|
| GPU match | The linked call runs with concrete inputs. The candidate and Xcode libraries have matching exported functions and resource registrations. Both return the expected pixels or buffer values on the same GPU. |
| Acceptance match | The candidate follows Xcode on every accepted and rejected input for the rule. The reference must link accepted inputs. Direct Clang must emit the expected AIR intrinsic and kernel parameter slots. |
| Compile only | Xcode accepts the overload. The reference produced a Metal library or direct Clang emitted the operation and its kernel parameter slots in LLVM IR. The overload still needs a GPU observation for that engine. |
| Difference | At least one observed candidate result differs from Xcode. Source-level rejections record the diagnostic. |
| Untested | No observation for this engine is linked to this row. |

The Python lane uses the Linux reference driver and system LLVM 14. The native lane measures the patched Linux Clang compiling the original source for the project’s intermediate target `spir64`. The checklist records the compiler fingerprint. For each direct GPU witness it checks the Clang marker on every exported kernel in the linked library, compares its resource registrations with Xcode, and replays that library on the Apple GPU. Both lanes use the project’s linker. [Direct Linux libraries and GPU observations](native-gpu-evidence.json)

A row with a GPU match covers the concrete types, stage, arguments and observed values exercised by its linked shader. The color gather probe checks all four result lanes and component selectors against a texture with distinct texels and channels. A fragment probe exercises minimum LOD with implicit, biased and gradient sampling. The fence probe checks a write followed by a read in one GPU thread. Multiple source files or modes reaching one overload still count once. [Rule-to-test mapping](claims.tsv) · [Per-probe GPU values, exports and binding signatures](gpu-evidence.json) · [Compile outcomes, diagnostics and binary identities](compile-evidence.json)

## Reproduce and update

Run these commands from the repository root using Python 3.11 or newer. The default check uses the stored observations. It validates source digests, registration references, test locations and every generated status, and fails if the rendered checklist is stale.

```sh
checklist=coverage/spec/msl-4.1/textures
python3 -B "$checklist/check.py"
```

To audit the inventory against the original PDF, install Poppler’s `pdftotext` and give the checker the pinned file. A completed local feedback run can independently reproduce the recorded GPU snapshot.

```sh
python3 -B "$checklist/check.py" --pdf "$MSL41_PDF"
python3 -B "$checklist/check.py" --run "$RECORDED_FEEDBACK_RUN"
```

For a fresh measurement, select the pinned Xcode with `DEVELOPER_DIR`. The example uses a Linux VM sharing the checkout and the build directory. Supply the path to the reference bundle, the actual patched Clang binary and a completed Python feedback run. The probe runner uses its own temporary module cache and build products. [Repository feedback tests](../../../../tests/README.md#local-feedback-loop)

```sh
python3 -B "$checklist/probe.py" --reference "$PYTHON_BUNDLE" --clang "$PATCHED_LINUX_CLANG" \
  --executor orb --executor=-m --executor "$LINUX_VM" --work-parent build \
  --output "$checklist/compile-evidence.json"
python3 -B "$checklist/evidence.py" "$NEW_FEEDBACK_RUN" --output "$checklist/gpu-evidence.json"
python3 -B "$checklist/evidence.py" "$NATIVE_FEEDBACK_RUN" --native-candidate "$NATIVE_RESULTS" \
  --xcode "$XCODE_CONTROLS" --output "$checklist/native-gpu-evidence.json"
python3 -B "$checklist/check.py" --write
python3 -B "$checklist/check.py" --run "$NEW_FEEDBACK_RUN" --native-run "$NATIVE_FEEDBACK_RUN" \
  --native-candidate "$NATIVE_RESULTS" --xcode "$XCODE_CONTROLS"
```

To add a witness, map its stable rule ID to the exact source line and record the relevant test inputs and observed outputs. A new specification edition gets its own directory and PDF checksum so the earlier denominator and results remain reproducible.
