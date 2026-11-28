#!/usr/bin/env bash
set -euo pipefail
config=$1
output=$2
source_dir=$(cd "$(dirname "$0")" && pwd)
mkdir -p "$(dirname "$output")"
extra=()
if [[ -n ${LLVM_HEADERS:-} ]]; then extra+=("-I$LLVM_HEADERS/llvm-14" "-I$LLVM_HEADERS/llvm-c-14"); fi
# llvm-config prints argument lists for the matching target libraries and their system dependencies.
read -r -a cxx_flags <<< "$("$config" --cxxflags)"
if [[ -n ${LLVM_SHARED_LIB:-} ]]; then
  libs=("$LLVM_SHARED_LIB")
else
  lib_list=$("$config" --libs core irreader scalaropts analysis)
  read -r -a libs <<< "$lib_list"
fi
read -r -a ldflags <<< "$("$config" --ldflags)"
if [[ -n ${LLVM_SHARED_LIB:-} ]]; then syslibs=(); else
  sys_list=$("$config" --system-libs core irreader scalaropts analysis)
  read -r -a syslibs <<< "$sys_list"
fi
"${CXX:-c++}" "${extra[@]}" "${cxx_flags[@]}" -O2 "$source_dir/metal-air-opt.cpp" \
  "${ldflags[@]}" "${libs[@]}" "${syslibs[@]}" -o "$output"
