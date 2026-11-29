# Native compiler coverage

The oracle is Xcode 27.2 (`27B5019j`), macOS SDK 27.2 (`26B5086k`), target `air64-apple-macosx27.0`, and an Apple M3 Pro. The native gate runs the candidate's patched Clang, AIR finalizer and library linker with `--native-only`. [Oracle](../tests/oracle.json) · [Reproduction commands](../tests/README.md#local-feedback-loop)

## Pinned corpus

The local arm64 Linux and macOS tools match all 443 distinct Khronos sources in all six language modes. For every accepted program, both the public export table and full stage inputs, outputs, resource bindings and stage properties match Xcode. Every rejected program matches the rejection phase and diagnostic category. [Source inventory](../tests/coverage.json) · [Registration signatures](registrations.json) · [Rejection categories](../tests/rejections.json)

| MSL | Matching acceptances | Matching rejections | Distinct sources |
| --- | ---: | ---: | ---: |
| 2.4 | 432 | 11 | 443 |
| 3.0 | 433 | 10 | 443 |
| 3.1 | 440 | 3 | 443 |
| 3.2 | 443 | 0 | 443 |
| 4.0 | 443 | 0 | 443 |
| 4.1 | 442 | 1 | 443 |
| **Total** | **2,633** | **25** | **2,658 source/mode pairs** |

All nine function kinds have Apple GPU probes. Vertex, fragment, compute, visible, stitchable, intersection and tile run in every mode. Object and mesh run in MSL 3.0 and later, and both receive Xcode's rejection in 2.4. The local gate compares 912 runtime and version-gating cases per host, including 593 Khronos shader observations, 18 Khronos pipeline-only checks, and 7 Khronos version gates. The other 294 cells cover the named probes. Across the complete set of linked libraries, the gate compared 3,456 function registrations and 5,405 bindings. [Kind fixtures](../tests/Kinds.metal) · [Apple GPU observer](../tests/Runtime.m) · [Per-mode totals](current.json)

## CoMaps and real app rendering

Both native compilers and linkers build all 12 pinned CoMaps Metal files. In all six MSL modes the linked library matches Xcode on all 89 exports, including public vertex attributes, and on the complete stage and resource interfaces. On the M3 Pro all 59 pipelines match on reflection and all 15,104 pixels per mode. Three additional transit scenes match in every mode. [Program table](../tests/upstream/comaps/libs/shaders/metal_program_pool.mm) · [Full-target regression](../tests/native_comaps.py) · [CoMaps GPU evidence](native-comaps.json)

Both hosts also build Apple’s identical-source HelloTriangle project in all six modes. Its two shader exports, vertex and fragment interfaces, two reflected buffers and 1,024 pixels per frame match Xcode. The frame SHA-256 is `22965d6365a02885ef2aec4551578508c85f97e9afdfaa604e0692f84e4d633a`. [Project comparison](../tests/adoption.py) · [Pinned app](../tests/upstream/hello-triangle)

## Regression coverage and limits

The portable native suite compares 507 linked libraries and 21 versioned rejections. The ordered LLVM series contains 37 patches against `f28c006a5895fc0e329fe15fead81e37457cb1d1`. Its compiler regressions cover the actual AIR calls for device-coherent reads and writes, the four-byte representation of Boolean-vector temporaries, tile imageblock ABI and placement constructor selection. The MSL 4.1 placement probe produces `[5, 8, 26, 62]` on the Apple GPU. [Portable suite](../tests/native_raster.py) · [Patch series](../llvm/series) · [Placement shader](../tests/PlacementConstruction.metal)

Zero differences remain in the pinned corpus for this SDK, deployment target and GPU. Execution coverage is limited to shaders with defined observers. Language features outside these fixtures, other GPU families and other targets have separate coverage. The versioned texture checklist tracks evidence for 815 MSL 4.1 specification entries. [Corpus gaps](gaps.json) · [Texture checklist](spec/msl-4.1/textures/CHECKLIST.md)
