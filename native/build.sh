#!/usr/bin/env bash
# Bash 3.2 on macOS treats a declared empty array as unset under nounset.
# llvm-config may legitimately return no system libraries or linker flags.
set -eo pipefail
config=${1:?expected llvm-config}
output=${2:?expected output path}
target=${3:-metal-air-opt}
case "$target" in
  metal-air-opt) components=(core irreader scalaropts analysis) ;;
  metal-air) components=(core irreader bitwriter scalaropts analysis) ;;
  metal-lib) components=(core bitreader bitwriter linker ipo transformutils) ;;
  *) echo "unknown native tool $target" >&2; exit 2 ;;
esac
source_dir=$(cd "$(dirname "$0")" && pwd)
mkdir -p "$(dirname "$output")"
extra=()
if [[ -n ${LLVM_HEADERS:-} ]]; then extra+=("-I$LLVM_HEADERS/llvm-14" "-I$LLVM_HEADERS/llvm-c-14"); fi
# llvm-config prints argument lists for the matching target libraries and their system dependencies.
read -r -a cxx_flags <<< "$("$config" --cxxflags)"
if [[ -n ${LLVM_SHARED_LIB:-} ]]; then
  libs=("$LLVM_SHARED_LIB")
else
  lib_list=$("$config" --libs "${components[@]}")
  read -r -a libs <<< "$lib_list"
fi
read -r -a ldflags <<< "$("$config" --ldflags)"
if [[ -n ${LLVM_SHARED_LIB:-} ]]; then syslibs=(); else
  sys_list=$("$config" --system-libs "${components[@]}")
  read -r -a syslibs <<< "$sys_list"
fi
"${CXX:-c++}" "${extra[@]}" "${cxx_flags[@]}" -O2 "$source_dir/$target.cpp" \
  "${ldflags[@]}" "${libs[@]}" "${syslibs[@]}" -o "$output"
