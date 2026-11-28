# Experimental Linux Metal compiler

SweetPad can compile Metal source into AIR and link a Metal library on Linux. The CLI embeds the Python frontend and linker. Stock Clang and LLVM 14 compile the shader bodies and assemble typed AIR bitcode. An Apple SDK and GPU are used by the reference tests. The Linux shader compiler uses its own Metal declarations.

Install Python 3, `clang-14`, and `llvm-14` on the Linux build host. Enable the compiler for a SweetPad build with `SWEETPAD_NATIVE_METAL=1`. The switch selects a separate Swift Build tools directory so an incremental build picks up the change.

```sh
sudo apt-get install python3 clang-14 llvm-14
SWEETPAD_NATIVE_METAL=1 sweetpad build --project Example.xcodeproj --scheme Example
```

The packaged `sweetpad` executable also accepts the tool names `metal` and `metallib` through symlinks. To compile a standalone Metal source in MSL 4.1, use the following commands on Linux.

```sh
mkdir -p tools
ln -s "$(command -v sweetpad)" tools/metal
ln -s "$(command -v sweetpad)" tools/metallib
tools/metal -c -target air64-apple-macosx27.0 -std=metal4.1 Shader.metal -o Shader.air
tools/metallib Shader.air -o Shader.metallib
```

## What the GPU tests cover

The probes use the same MSL source for both compilers. A macOS process loads the resulting libraries on one GPU. It tests each candidate stage with Xcode-built companions and checks the result against both Xcode and an independent expected value.

| Kind | Observable result |
| --- | --- |
| Vertex | Vertex IDs generate a triangle covering all 256 pixels of a render target. |
| Fragment | An interpolated input controls the red channel of all 256 pixels. |
| Compute | Four distinct buffer elements increase by three. |
| Visible | A visible-function table applies the candidate function to four inputs. |
| Stitchable | A Metal stitching graph composes the candidate twice, then a compute shader calls it through a function table. |
| Intersection | A triangle intersection callback accepts one ray and rejects a second ray that hits the same triangle. |
| Object | An object shader launches a mesh threadgroup and supplies the value observed in the framebuffer. |
| Mesh | A mesh shader emits vertex positions, a varying, indices and a primitive count. |
| Tile | A second tile shader reads back all 256 imageblock values produced by the candidate. |

The suite selects MSL 2.4, 3.0, 3.1, 3.2, 4.0 and 4.1. Object and mesh functions require MSL 3.0. A separate language probe checks the version macro, a C++17 `if constexpr` specialization in 4.0, and placement construction of a thread-local object in 4.1. The implemented placement form discards the returned pointer. [Metal Shading Language Specification](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf)

## Khronos coverage

The pinned SPIRV-Cross corpus contains 451 vertex, fragment and compute files with 443 distinct source texts. For each language mode the suite builds every text with both compilers. It compares exports, AIR and MSL versions, vertex attributes and function constants. It also asks Metal to load every jointly built library and reflect its functions on the GPU. [Khronos source corpus](https://github.com/KhronosGroup/SPIRV-Cross/tree/78b75e2d99ccf038fd525ba1effad3ebe7b6aeb4/reference/shaders-msl)

The runtime cases execute original Khronos shaders for vertex attributes, fragment loops, vector shifts, padded vectors, atomic increments, clip planes, argument buffers, specialization, shadow sampling, and storage-buffer copies. The storage cases check every byte in 20- and 56-byte structs, packed field offsets, 3×3 matrix stores, and a 4×4 matrix product against an independent CPU calculation. Additional probes read and write texture slices and mip levels, sample and gather from depth textures, and specialize two kernel entry points independently.

The per-source baseline in `coverage.json` records every matched source, Xcode's rejections in each mode, and checksums of the Khronos and CoMaps public interfaces. Linux CI reads those interfaces directly from the compiled libraries. The hardware comparison also checks pixels, compute values and runtime reflection. Pass `--require-full-corpus` to fail on every remaining Xcode-accepted case that Linux rejects.

Measured on an Apple M3 Pro with Xcode 27.2 build 27B5019j and a native Ubuntu 24.04 build. The denominator for each column is 443 distinct Khronos sources.

| MSL | Xcode compiled and linked | Linux compiled, linked and matched public GPU reflection |
| --- | ---: | ---: |
| 2.4 | 432 | 251 |
| 3.0 | 433 | 251 |
| 3.1 | 440 | 251 |
| 3.2 | 443 | 251 |
| 4.0 | 443 | 252 |
| 4.1 | 442 | 252 |

## Reproduce the comparison

Use a Linux host and a Mac with Xcode 27.2, the Metal toolchain component and a GPU supporting ray tracing, mesh shaders, stitching and tile shaders. Run the commands from the repository root. Both hosts need the pinned Khronos archive and CoMaps checkout. Transfer the Linux output directory to the Mac, preserving its layout.

```sh
rev=78b75e2d99ccf038fd525ba1effad3ebe7b6aeb4
curl -fL "https://codeload.github.com/KhronosGroup/SPIRV-Cross/tar.gz/$rev" -o corpus.tar.gz
git clone --filter=blob:none --no-checkout https://github.com/comaps/comaps.git comaps
git -C comaps sparse-checkout set libs/shaders xcode/shaders/shaders.xcodeproj
git -C comaps checkout --detach 27ea5a9b92b266abe6d1b690e02ad5c89bf95217
```

On Linux, the default command runs the compiler source directly. Pass `--tools /absolute/path/to/tools` to test the packaged multicall binary instead.

```sh
python3 sweetpad-cli/fixtures/metal/test_driver.py
python3 sweetpad-cli/fixtures/metal/verify.py build --compiler linux --corpus corpus.tar.gz --comaps comaps --output linux
```

On the Mac, select the intended Xcode with `DEVELOPER_DIR` or `xcode-select`.

```sh
python3 sweetpad-cli/fixtures/metal/verify.py build --compiler xcode --corpus corpus.tar.gz --comaps comaps --output xcode
python3 sweetpad-cli/fixtures/metal/verify.py compare --linux linux --xcode xcode --output report
```

The report includes per-version counts, GPU observations, public reflection and paths for remaining gaps. GitHub Actions runs the Linux regressions on changes to the compiler. The workflow's manual hardware job needs a self-hosted Apple Silicon runner labeled `metal-gpu`.

## CoMaps coverage

Both builds take the 12 Metal translation units from the pinned Xcode project and link them as one library. The suite checks a digest of the project, shaders, shared header and application program table. The target exports 47 vertex and 42 fragment functions. The app table contains 59 rows for those exports, with 51 distinct vertex/fragment pairs. The table also names ImGui, whose shaders are outside this target. [CoMaps shader sources](https://github.com/comaps/comaps/tree/27ea5a9b92b266abe6d1b690e02ad5c89bf95217/libs/shaders/Metal)

In each language mode the Apple GPU builds all 59 pipelines and compares their vertex layouts, buffers, uniform offsets, textures and samplers. Each row renders with known inputs. The 58 color-producing rows must draw onto the framebuffer. The depth-only row must preserve color and write a depth of 1.0. The screen quad also runs four 8×8 pixel tests for nearest sampling, opacity and vertical flip, linear filtering, and repeat addressing. Two more frames exercise SMAA's pass-through and blended paths. Three 64×64 Transit scenes check solid color, interpolation, and displacement through the 224-byte uniform buffer. The report retains full readbacks and per-program pixel differences.

## Current boundaries

The Linux compiler implements selected scalar and vector operations, column-major matrix arithmetic, packed uniform fields, 2D color and depth textures and their arrays, relaxed 32-bit integer atomics, and flat argument buffers containing typed buffer pointers, textures and samplers. It resolves shared functions across translation units. Each registered stage receives a separate AIR module in the linked library.

Scalar function constants retain their name, index, type and required flag for each entry point that uses them. The runtime cases exercise optional defaults, explicit overrides and both values of a required Boolean. An exploratory call that omitted the required Boolean produced different results on the two libraries. Metal requires callers to set every required function constant. [Apple specialization contract](https://developer.apple.com/documentation/metal/mtlfunctiondescriptor/constantvalues)

In MSL 3.2, Xcode accepts all 443 Khronos sources and Linux rejects 192. Eight stop on an unsupported `void` type, including untyped buffer bindings. Seven stop on argument-buffer arrays or implicit field IDs, and seven on `simd_is_helper_thread`. Other first errors include multisample and cube texture types. The comparison report records the phase, source paths and first diagnostic for each gap. Fixing one diagnostic can expose another in the same shader.

Source-level Metal debugging, Metal archives, and MSL 4.1 integer interleaving remain open. Device, simulator and macOS libraries carry distinct target identities. The six-mode hardware comparison targets macOS 27.
