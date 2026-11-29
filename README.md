# sweetpad-metal

sweetpad-metal is a standalone experimental Metal compiler and library linker for offline builds on Linux and macOS. Each binary distribution includes patched Clang, LLVM 14 and the Python runtime. The default driver uses native Clang and the Python reference frontend to produce `.metallib` files. Use `--native-only` on both `metal` and `metallib` to select patched Clang, the native AIR finalizer and the native library linker. The pinned suite exercises all nine Metal function kinds. [Native compiler coverage](coverage/native.md)

Extract the archive for your host and add its `bin` directory to `PATH`. Both commands work with the tools in that archive. [Linux and macOS downloads](https://github.com/sweetpad-dev/sweetpad-metal/releases)

```sh
metal -target air64-apple-macosx27.0 -std=metal4.1 -c Shader.metal -o Shader.air
metallib Shader.air -o default.metallib
```

## Pinned coverage

The suite checks 443 distinct Khronos sources in each of six modes against Xcode 27.2 build `27B5019j`, macOS SDK 27.2 build `26B5086k`, and target `air64-apple-macosx27.0`. Both toolchains built and linked 2,633 source-and-mode combinations and rejected the same 25 at compilation. Linked libraries matched on public exports and resource registrations. [Measured coverage](coverage/current.json) · [Per-source baseline](tests/coverage.json) · [Rejection diagnostics](tests/rejections.json)

The Apple M3 Pro suite covers all nine function kinds and the 59 CoMaps pipelines. The identical-source HelloTriangle project matched all 1,024 pixels. Three Khronos originals are checked through pipeline creation because their operations lack defined runtime inputs. Reduced shaders exercise their ray queries and legal resource bindings on the GPU. The MSL specification checklist tracks coverage beyond this corpus. [Runtime coverage](tests/README.md#what-is-measured) · [Corpus gaps](coverage/gaps.json) · [Texture specification checklist](coverage/spec/msl-4.1/textures/CHECKLIST.md)

## Run locally

```sh
python3 scripts/feedback.py rank --mode 4.1 --exact
python3 scripts/feedback.py probe --tools build/local/bin --path 'comp/*atomic*' --modes 3.1 4.1
```

On a Mac with the pinned Xcode, one command runs the full GPU, binding, and macOS project comparison. The same command accepts a Linux VM executor for a local Linux build. [Build the tools and run the feedback loop](tests/README.md#local-feedback-loop)

```sh
python3 scripts/check-local.py --tools build/local/bin --strict
```
