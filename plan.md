# Metal compiler compatibility plan

Our long-term goal is 100% compatibility with Apple’s offline Metal compiler and library linker. A shader that Xcode accepts should compile, link, expose the same interface, and produce equivalent results on an Apple GPU. Invalid inputs should fail at the same build step for the same reason. Measure each claim against a named Xcode build, SDK, deployment target, MSL mode, and GPU where applicable.

## Milestones

1. **Reach parity on the pinned corpus.** Develop and test with local Linux and macOS binaries in this repository. Cover the 443 distinct Khronos shader sources, the 12 CoMaps shader files and their 59 pipeline entries, and probes for all nine function kinds. Build HelloTriangle twice from identical sources and compare what the two apps render. Once this milestone passes, publish the standalone binaries and verify the published packages. [Corpus baseline](tests/coverage.json)
2. **Cover the full language specification.** Start the feature inventory alongside corpus work. Implement and verify every applicable rule, including features that no pinned project exercises. The initial six modes are MSL 2.4, 3.0, 3.1, 3.2, 4.0, and 4.1. The initial reference is Xcode 27.2 build `27B5019j`, macOS SDK 27.2 build `26B5086k`, and target `air64-apple-macosx27.0`. Extend the test matrix to cover older version boundaries, other platforms, and GPU families where the specification distinguishes their behavior. [Xcode reference](tests/oracle.json)

## Extract the feature list

- Pin Apple’s MSL 4.1 specification dated June 4, 2026. Its SHA-256 is `41538b30d2f1140a5b2a0c84ce0a9f7b67bf0c707e224cfea0bfe5a44aa26cf5`. Extract the text with page and table layout preserved. Index numbered sections, declarations, table rows, and restrictions stated in prose. [Apple’s specification](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf)
- Give each independently testable rule a stable ID. Record its section and page, operation or overload, allowed types and stages, version and platform limits, and links to tests. Review shared rules and cross-references so each rule is counted once. Record where the spec permits multiple results or leaves behavior undefined.
- Start with texture functions in §6.13. The first pass identified 238 texture subsection and operation-family pairs, 55 named math functions in Table 6.4, and nine function kinds in §5.1. These 302 candidates seed the inventory. For example, §6.13.8 adds a sampler-taking multisample read in MSL 4.1. Give that overload its own row and test both sides of the 4.0/4.1 boundary. [Multisampled textures](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=269)

## Implement and verify each gap

1. Pick the highest-impact uncovered rule or group of failures. Reduce a real shader or write a minimal probe. Record Xcode’s behavior for a valid use, an invalid use or version boundary where specified, and an observable GPU result where applicable.
2. Implement the underlying feature in the standalone toolchain. Maintain native Clang changes as ordered patches against the pinned LLVM revision. Use the Python implementation as a reference during the transition. [LLVM revision](llvm/REVISION) · [Patch series](llvm/series)
3. Run the reduced probe and its original shader, then the full six-mode suite. Compare compile and link outcomes, exported functions and stages, resource bindings and layouts, and pixels or buffer values. Use the numerical tolerances the spec allows. Exercise linker behavior with multiple input files, including symbol resolution and failure cases. [Suite](tests/verify.py) · [Binding comparison](tests/bindings.py) · [Project comparison](tests/adoption.py)

## Measure progress and handle upgrades

Report **inventory completeness** as reviewed source items divided by indexed items. Report **compatibility** as passing applicable rule-and-target cases divided by all applicable cases in the inventory. Show compile, link, binding, and GPU results separately. Keep untested cases, unavailable hardware, and differences between the spec and Xcode visible in the report.

When Apple updates the spec, SDK, or Xcode, diff the inventory and rerun the affected probes against the new reference. CI should flag unclassified changes and regressions. Claim full compatibility for a named matrix only when every source item has been reviewed, every applicable case has passing evidence, and the end-to-end project tests pass.
