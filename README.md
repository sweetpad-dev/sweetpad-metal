# sweetpad-metal

> [!WARNING]
> **Experimental standalone project. SweetPad does not use this compiler or linker.** The proposed integration for Linux builds was closed without merging. [SweetPad PR #372](https://github.com/sweetpad-dev/sweetpad/pull/372)

`sweetpad-metal` compiles Metal Shading Language (MSL) source into `.air` files with `metal` and links them into `.metallib` libraries with `metallib`. Release **v0.1.3** provides binaries for Linux (arm64 and x86_64) and macOS (Apple silicon). [Downloads and verification reports](https://github.com/sweetpad-dev/sweetpad-metal/releases/tag/v0.1.3)

## Pinned coverage

The v0.1.3 native compiler and linker matched Xcode on **2,658 of 2,658 Khronos shader and MSL version combinations** on each of the three release platforms. The reference was Xcode 27.2 (`27B5019j`), macOS SDK 27.2 (`26B5086k`), targeting `air64-apple-macosx27.0`. The suite covers MSL 2.4, 3.0, 3.1, 3.2, 4.0, and 4.1. All GPU comparisons ran on an Apple M3 Pro. [Per-mode results](coverage/native.md#pinned-corpus) · [Release verification](https://github.com/sweetpad-dev/sweetpad-metal/releases/download/v0.1.3/verification.json)

| What was tested | Result against Xcode |
| --- | --- |
| Khronos SPIRV-Cross | The suite tested 443 distinct shaders in each mode. Both compilers built and linked 2,633 combinations and rejected the same 25 at compile time with matching diagnostic categories. [Per-source results](tests/coverage.json) · [Rejections](tests/rejections.json) |
| Linked libraries | All 2,633 matched on exported functions, stage inputs and outputs, resource bindings, and stage properties. The comparison covered 3,456 function registrations and 5,405 bindings across the six modes. [Registration data](coverage/registrations.json) |
| Apple GPU | Probes exercised all nine function kinds in their supported modes. Across the suite, 876 output comparisons matched. Three Khronos shaders lack defined runtime inputs, so their 18 cases check pipeline creation only. A further 18 cases check expected version rejections. [Runtime tests by function kind](tests/README.md#what-is-measured) |
| CoMaps | All 12 shader files built in every mode. In each mode, all 89 exports, 59 render pipelines, 15,104 pixels, and three transit scenes matched. [CoMaps results](coverage/native-comaps.json) |
| HelloTriangle | The same macOS project was built with Xcode and with the standalone tools. Both shader exports, both vertex buffer bindings, and all 1,024 pixels matched in every mode. [Project comparison](tests/adoption.py) |

### Known gaps

Beyond the pinned projects, the native frontend agreed with Xcode on **767 of 771** supplemental compile decisions. Xcode accepts four MSL 4.1 cases where a `coherent` or `coherent(device)` reference to a struct omits the address space. The native compiler rejects all four. [Sources and diagnostics](https://github.com/sweetpad-dev/sweetpad-metal/releases/download/v0.1.3/supplemental-language.json)

The MSL 4.1 texture checklist tracks 815 overloads and rules in §6.13. Native Clang has a verified match for **28 of 815** entries, one compile-only result, and 786 untested entries. The Python reference has 88 verified matches. Coverage of the rest of the language, other targets, and other GPUs is still open. [Texture checklist](coverage/spec/msl-4.1/textures/CHECKLIST.md) · [Compatibility plan](plan.md)

## Use the tools

Extract the archive for your host and add its `bin` directory to `PATH`. Each archive includes patched Clang, LLVM 14, and a Python runtime. The default driver combines native Clang with the Python reference frontend. Pass `--native-only` to both commands to use the native compiler, AIR finalizer, and linker tested above.

```sh
metal --native-only -target air64-apple-macosx27.0 -std=metal4.1 -c Shader.metal -o Shader.air
metallib --native-only Shader.air -o default.metallib
```

## Run locally

After building the tools in `build/local`, run a focused check or the complete native suite. The full comparison uses the pinned Xcode and an Apple GPU. It can also test libraries built in a local Linux VM. [Build instructions and Linux VM options](tests/README.md#local-feedback-loop)

```sh
python3 scripts/feedback.py rank --mode 4.1 --exact
python3 scripts/feedback.py probe --native-only --tools build/local/bin --path 'comp/*atomic*' --modes 3.1 4.1
python3 scripts/check-local.py --native-only --tools build/local/bin --strict
```
