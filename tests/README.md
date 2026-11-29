# Compiler parity tests

The reference is Xcode 27.2, build 27B5019j, with macOS SDK 27.2, build 26B5086k, targeting `air64-apple-macosx27.0`. The hardware comparison requires a Mac with ray tracing, mesh shading, stitching, multisample array textures and tile shaders. The original measurement used an Apple M3 Pro. [Oracle identity](oracle.json)

## Reproduce

A checkout contains all fixture inputs and upstream licenses. Run these commands from the repository root with Python 3.11 or newer. Transfer the Linux output to the Mac before comparing. Use the local build or extracted CI artifact's absolute `bin` directory for `--tools`. Omit that option on Ubuntu to exercise the Python reference with Debian's `clang-14` and `llvm-14`.

```sh
python3 tests/test_driver.py
python3 tests/verify.py build --compiler linux --tools /opt/sweetpad-metal/bin --output build/linux
```

On the named Mac, select the exact Xcode in `DEVELOPER_DIR`.

```sh
python3 tests/verify.py build --compiler xcode --output build/xcode
python3 tests/verify.py compare --candidate build/linux --xcode build/xcode --output build/gpu
python3 tests/bindings.py --candidate build/linux --xcode build/xcode --output build/bindings.json
python3 tests/adoption.py --bundle /opt/sweetpad-metal --output build/hello-triangle
```

`build --compiler macos --tools …` exercises the macOS distribution. `--require-full-corpus` also fails for outstanding coverage gaps. New rejections of established passing shaders, unexpected acceptances, export or reflection changes, and differences in observed pixels or buffer values fail the normal gates.

## Local feedback loop

Build the development executables on their own host. Pass the directory containing patched Clang and LLVM tools to `--llvm` for the native toolchain. The Linux reference uses distro LLVM 14, its development headers, a C++ compiler, and Python development headers.

```sh
python3 scripts/build-local.py --output build/local
bash native/build.sh llvm-config-14 build/local/libexec/llvm/metal-air-opt
python3 scripts/feedback.py rank --mode 4.1 --exact
python3 scripts/feedback.py probe --tools build/local/bin --case threadgroup --modes 2.4 4.1
```

`probe` compiles and links only the selected cells, compares exports and resources to the pinned Xcode results, and exits nonzero on a difference. Select original fixtures with repeated `--path` globs, a `--diagnostic` expression or a `--contains` expression over outstanding shader sources. On the Mac, pass `--xcode` to print a field-level binding diff. Add `--gpu-report` pointing to a passing full run's `gpu` directory to dispatch each selected defined runtime probe against its Xcode observation.

Use `rank --all-modes --exact` to order diagnostics by the number of failing source-mode pairs. Add `--json` for the upstream paths in each group. Use `probe --failures-only` to print only differences and the final count.

For a new reduction, `reduce` builds the named file with both compilers and compares the two libraries directly. Pass `--runtime` and `--gpu-report` to execute both new libraries with the same GPU observer.

```sh
python3 scripts/feedback.py reduce tests/TextureAtomics.metal --tools build/local/bin \
  --xcode build/feedback/xcode --modes 2.4 3.1 4.1
```

Run the full suite after a feature group passes. On the Mac, set `DEVELOPER_DIR` to the selected Xcode. For a candidate built in a Linux VM that shares the repository, pass the executor as separate arguments. For a macOS candidate, omit the executor.

```sh
python3 scripts/check-local.py --tools build/local-linux/bin \
  --executor orb --executor=-m --executor sweetpad-linux --promote
```

The command builds all six modes, compares every jointly built library's exports and resources, exercises the Apple GPU probes and builds HelloTriangle from the same sources twice. It writes timings and evidence paths to `build/feedback/latest.json`. `--promote` updates the versioned coverage after these checks pass. `--strict` requires the whole corpus to match. Stable output directories allow reuse of previously compiled controls. `--fresh` recompiles every unit. The cache fingerprints the compiler and its inputs, including quoted headers, target and flags, and verifies each compiled file by SHA-256 before reuse.

For the native release gate, pass `--native-only --strict` to `scripts/check-local.py`. It builds the entire pinned corpus once per compiler, compares the full stage interfaces and public exports, runs the Apple GPU observers, and builds the identical-source app in every mode. A Linux executor lets the same Mac observe the outputs of a Linux build. Use a separate work directory for each host.

## Native raster compilation

The development tools accept `--native-only` on both `metal` and `metallib`. The Python command driver selects the target and starts four native binaries. Clang lowers shader bodies and stage interfaces, LLVM `opt` optimizes the module, `metal-air` writes AIR, and `metal-lib` links the library. A source containing an unimplemented stage interface fails the strict build as a whole. The default driver supports additional MSL forms through the reference frontend.

Build a development bundle with a patched LLVM toolchain, then run these commands on a Mac with the pinned Xcode selected. Each project build uses a fresh directory. The last command also runs on Linux and writes one result per unique source and language mode. A nonzero exit indicates differences from Xcode.

```sh
python3 tests/native_comaps.py --tools build/local/bin --xcode build/feedback/xcode \
  --work build/feedback --report build/feedback/native-comaps.json
python3 tests/native_raster.py "$LLVM_TOOLS/llvm-dis" build/local/bin
python3 scripts/feedback.py reduce tests/PlacementConstruction.metal --native-only \
  --tools build/local/bin --xcode build/feedback/xcode --gpu-report "$GPU_REPORT" \
  --runtime language --modes 2.4 3.0 3.1 3.2 4.0 4.1
python3 tests/adoption.py --bundle build/local --native-only --msl 4.1 --compact \
  --output build/native-triangle-4.1
python3 scripts/feedback.py reduce tests/upstream/comaps/libs/shaders/Metal/screen_quad.metal --native-only \
  --tools build/local/bin --xcode build/feedback/xcode --gpu-report "$GPU_REPORT" \
  --runtime comaps-screen --modes 2.4 3.0 3.1 3.2 4.0 4.1
python3 scripts/feedback.py reduce tests/MatrixProducts.metal --native-only \
  --tools build/local/bin --xcode build/feedback/xcode --gpu-report "$GPU_REPORT" \
  --runtime compute --modes 2.4 3.0 3.1 3.2 4.0 4.1
python3 scripts/feedback.py reduce tests/AddressSpaceMethods.metal --native-only \
  --tools build/local/bin --xcode build/feedback/xcode --gpu-report "$GPU_REPORT" \
  --runtime compute --modes 2.4 3.0 3.1 3.2 4.0 4.1
python3 scripts/feedback.py reduce tests/RasterOutputs.metal --native-only \
  --tools build/local/bin --xcode build/feedback/xcode --gpu-report "$GPU_REPORT" \
  --runtime raster-outputs --modes 2.4 3.0 3.1 3.2 4.0 4.1
python3 scripts/feedback.py probe --native-only --tools build/local/bin \
  --llvm-dis "$LLVM_TOOLS/llvm-dis" --path '*' --modes 2.4 3.0 3.1 3.2 4.0 4.1 \
  --report build/native-corpus.json --failures-only
```

Set `GPU_REPORT` to the `gpu` directory from a passing local comparison and `LLVM_TOOLS` to the directory containing the bundle's LLVM tools. For a Linux-hosted compiler on a shared checkout, give the project or reduction command the same `--executor` arguments used by the local feedback loop. The strict project check compares every stage input and output, the public export records, Metal's buffer reflection and the complete framebuffer. The reduction also compares complete stage registrations.

The strict CoMaps check builds all 12 translation units from the pinned checkout. It compares the linked libraries, pipeline reflection, full frames and transit scenes. Pass `--units` to reduce an individual regression. The half-texture probe uses the same GPU inputs as the float-texture gather test.

```bash
python3 tests/native_comaps.py --tools build/local/bin --xcode build/parity/xcode \
  --work build/parity --report build/parity/native-comaps.json
python3 scripts/feedback.py reduce tests/HalfTextureSampling.metal --native-only \
  --tools build/local/bin --work build/parity --xcode build/parity/xcode \
  --gpu-report build/parity/gpu --runtime texture-sampling --modes 2.4 3.0 3.1 3.2 4.0 4.1
```

## What is measured

Every rejected Khronos input has a pinned build phase and diagnostic for its language mode. The local suite checks both compilers against the rejected feature, including the texture atomic method, memory order, or address-space restriction. Updating the oracle requires reviewing any newly rejected source. [Rejection controls](rejections.json)

The six MSL modes are 2.4, 3.0, 3.1, 3.2, 4.0 and 4.1. The SPIRV-Cross snapshot has 451 files and 443 distinct source texts. The test compiles every distinct text in each mode, links each accepted unit, reads the export table, and loads every jointly built library on Metal. The independent binding comparison disassembles the linked libraries, follows the argument registrations of each exported stage, and compares resource kinds, slots, counts, access, names, nested argument-buffer layouts, sizes, alignment and activity. The release report records accepted and rejected cases by upstream path. [Khronos corpus](https://github.com/KhronosGroup/SPIRV-Cross/tree/78b75e2d99ccf038fd525ba1effad3ebe7b6aeb4/reference/shaders-msl)

| Function kind | Apple GPU observation |
| --- | --- |
| Vertex | A triangle covers all 256 pixels. |
| Fragment | An interpolated varying determines the color. |
| Kernel | Distinct buffer elements receive the expected values. |
| Visible | A visible-function table calls the function for four inputs. |
| Stitchable | A stitching graph composes the function twice. |
| Intersection | Two rays produce a hit and a miss. |
| Object | A payload drives a reference mesh stage and a draw. |
| Mesh | Vertices, indices, varyings and primitive count determine the framebuffer. |
| Tile | A second tile shader reads every imageblock value. |

MSL 2.4 must reject object and mesh functions. Dedicated tests exercise version macros, placement construction, function specialization, textures and depth sampling, fragment lanes, typed and untyped buffers, and inactive arguments. Selected original Khronos shaders run with distinct inputs and independent expected results. The other Khronos shaders receive the compilation, linking, export and binding checks above.

CoMaps uses its unmodified Xcode target's 12 translation units. All 89 exported functions and 59 program-table rows are checked in each language mode. The GPU suite compares frames byte for byte, including the preserved clear color of the depth-only pass. The HelloTriangle adoption test builds the same upstream macOS project in two clean DerivedData directories and verifies the actual compile and link commands before comparing the application's buffers and 32×32 framebuffer. [CoMaps target](https://github.com/comaps/comaps/tree/27ea5a9b92b266abe6d1b690e02ad5c89bf95217/xcode/shaders) · [HelloTriangle project](https://github.com/Swift-Education/UsingARenderPipelineToRenderPrimitives/tree/867b0a622d53cdd6454298c774ed87cc20d65817)

## Deployment targets and buffer reflection

The deployment regression compares a kernel with direct constant and device buffers and a kernel with a pointer inside an argument buffer. Xcode 27.2 build `27B5019j` omits `air.address_space` in AIR 2.4 and records it for both kinds of buffer starting at AIR 2.5. On macOS 12 and iOS 15.6 the default is AIR 2.4. An explicit newer MSL standard raises the minimum deployment target. Selecting MSL 2.4 on macOS 27 or iOS 27 retains AIR 2.9 and its address-space metadata. [Probe source](DeploymentBuffers.metal) · [Portable regression](test_driver.py)

To inspect the iOS 15.6 control with the pinned Xcode, run these commands from the repository root. Add `-std=metal3.0` to the compile command to inspect the promoted iOS 16 target and AIR 2.5 registration.

```sh
xcrun --sdk iphonesimulator metal -c -target air64-apple-ios15.6-simulator tests/DeploymentBuffers.metal -o /tmp/deployment-buffers.air
xcrun --sdk iphonesimulator metallib /tmp/deployment-buffers.air -o /tmp/deployment-buffers.metallib
xcrun --sdk iphonesimulator metal-objdump -d /tmp/deployment-buffers.metallib
```
