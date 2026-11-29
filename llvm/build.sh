#!/usr/bin/env bash
set -euo pipefail
src=$1
out=$2
stage=$3
args=(-G Ninja -DCMAKE_BUILD_TYPE=Release '-DCMAKE_CXX_FLAGS_RELEASE=-O1 -DNDEBUG' '-DCMAKE_C_FLAGS_RELEASE=-O1 -DNDEBUG'
  -DCLANG_RESOURCE_DIR=resources
  -DLLVM_ENABLE_PROJECTS=clang -DLLVM_TARGETS_TO_BUILD=NVPTX -DLLVM_INCLUDE_TESTS=OFF -DLLVM_INCLUDE_EXAMPLES=OFF
  -DLLVM_INCLUDE_BENCHMARKS=OFF -DLLVM_ENABLE_BINDINGS=OFF -DLLVM_ENABLE_TERMINFO=OFF -DLLVM_ENABLE_LIBXML2=OFF
  -DLLVM_ENABLE_ZLIB=OFF -DLLVM_ENABLE_ZSTD=OFF -DLLVM_ENABLE_LIBEDIT=OFF -DCLANG_ENABLE_STATIC_ANALYZER=OFF
  -DCLANG_ENABLE_ARCMT=OFF -DLLVM_PARALLEL_LINK_JOBS=1 -DLLVM_ENABLE_ASSERTIONS=OFF)
if [[ $(uname -s) == Darwin ]]; then args+=(-DCMAKE_OSX_DEPLOYMENT_TARGET=14.0); fi
if [[ ${METAL_CCACHE:-0} == 1 ]]; then
  args+=(-DCMAKE_C_COMPILER_LAUNCHER=ccache -DCMAKE_CXX_COMPILER_LAUNCHER=ccache)
fi
cmake -S "$src/llvm" -B "$out" "${args[@]}"
cmake --build "$out" --parallel "${BUILD_JOBS:-4}" --target clang opt llvm-as llvm-dis llvm-link llvm-config
mkdir -p "$stage"
for tool in clang opt llvm-as llvm-dis llvm-link; do
  cp -L "$out/bin/$tool" "$stage/$tool"
  strip "$stage/$tool"
done
ln -sf clang "$stage/clang++"
mkdir -p "$stage/resources/include"
cp -R "$(dirname "$0")"/../native/include/. "$stage/resources/include/"
bash "$(dirname "$0")/../native/build.sh" "$out/bin/llvm-config" "$stage/metal-air-opt"
bash "$(dirname "$0")/../native/build.sh" "$out/bin/llvm-config" "$stage/metal-air" metal-air
bash "$(dirname "$0")/../native/build.sh" "$out/bin/llvm-config" "$stage/metal-lib" metal-lib
strip "$stage/metal-air-opt" "$stage/metal-air" "$stage/metal-lib"
cp "$src/llvm/LICENSE.TXT" "$stage/LLVM-LICENSE.txt"
