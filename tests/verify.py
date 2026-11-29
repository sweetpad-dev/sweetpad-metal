#!/usr/bin/env python3
"""Two independent builds and a GPU comparison. See README.md for invocations."""

import argparse
import time
import build_cache
import gpu
import concurrent.futures
import hashlib
import json
from pathlib import Path
import platform
import re
import struct
import subprocess
import sys
import comaps

HERE = Path(__file__).resolve().parent
DRIVER = HERE.parent / "reference/driver.py"
REVISION = "78b75e2d99ccf038fd525ba1effad3ebe7b6aeb4"
VERSIONS = ("2.4", "3.0", "3.1", "3.2", "4.0", "4.1")
STAGES = (
    "vertex",
    "fragment",
    "compute",
    "visible",
    "stitchable",
    "intersection",
    "object",
    "mesh",
    "tile",
)
ENTRIES = {
    "vertex": ("origin", 0),
    "fragment": ("shade", 1),
    "compute": ("increment", 2),
    "visible": ("twice", 4),
    "stitchable": ("addFive", 4),
    "intersection": ("acceptTriangle", 6),
    "object": ("makePayload", 8),
    "mesh": ("emitTriangle", 7),
    "tile": ("fillTile", 2),
    "language": ("language", 2),
    "texture-io": ("transfer", 2),
    "depth-sampling": ("shadow", 1),
    "untyped": ("copy_word", 2),
    "inactive": ("inactive", 2),
    "multisample": ("samples", 2),
    "multisample-sampler": ("readAddressedSamples", 2),
    "depth-cube": ("depthFaces", 2),
    "resource-arrays": ("readArrays", 2),
    "threadgroup": ("neighbors", 2),
    "texture-atomics": ("updateTexels", 2),
    "packed-vectors": ("readPackedRows", 2),
    "fast-math": ("fastFunctions", 2),
    "high-multiply": ("highMultiply", 2),
    "float-classification": ("classify", 2),
    "relations": ("relations", 2),
    "matrix-scale": ("scaleMatrices", 2),
    "texture-sampling": ("sampleChannels", 2),
    "texture-mip-clamp": ("sampleClamped", 1),
    "numeric-integers": ("integerOps", 2),
    "numeric-float": ("finiteMath", 2),
    "constant-dimensions": ("gridAt", 2),
    "specialized-storage": ("readSettings", 2),
    "ray-query": ("traceInstances", 2),
    "raster-outputs": ("rasterOutputs", 1),
    "float-atomics": ("floatAtomics", 2),
    "coherent-memory": ("coherentTransfer", 2),
    "binding-views": ("readViews", 2),
    "vector-construct": ("convertVectors", 2),
    "dispatch-region": ("dispatchRegion", 2),
    "texture-shapes": ("textureShapes", 2),
    "bool-vectors": ("booleanLanes", 2),
    "initializer-list": ("listValues", 2),
    "fractional-parts": ("parts", 2),
    "fixed-buffer": ("fixed", 2),
    "subgroup": ("votes", 2),
    "gpu-address": ("walk", 2),
    "descriptor-record": ("testDescriptors", 2),
    "helper": ("helper", 1),
}
PROBES = {
    "language": "Language.metal",
    "texture-io": "Textures.metal",
    "depth-sampling": "Depth.metal",
    "untyped": "Untyped.metal",
    "inactive": "Inactive.metal",
    "multisample": "Multisample.metal",
    "multisample-sampler": "MultisampleSampler.metal",
    "depth-cube": "DepthCube.metal",
    "resource-arrays": "ResourceArrays.metal",
    "threadgroup": "Threadgroup.metal",
    "texture-atomics": "TextureAtomics.metal",
    "packed-vectors": "PackedVectors.metal",
    "fast-math": "FastMath.metal",
    "high-multiply": "HighMultiply.metal",
    "float-classification": "FloatClassification.metal",
    "relations": "Relations.metal",
    "matrix-scale": "MatrixScale.metal",
    "texture-sampling": "TextureSampling.metal",
    "texture-mip-clamp": "TextureMipClamp.metal",
    "numeric-integers": "NumericIntegers.metal",
    "numeric-float": "NumericFloat.metal",
    "constant-dimensions": "ConstantDimensions.metal",
    "specialized-storage": "SpecializedStorage.metal",
    "ray-query": "RayQuery.metal",
    "raster-outputs": "RasterOutputs.metal",
    "float-atomics": "FloatAtomics.metal",
    "coherent-memory": "CoherentMemory.metal",
    "binding-views": "BindingViews.metal",
    "vector-construct": "VectorConstruct.metal",
    "dispatch-region": "DispatchRegion.metal",
    "texture-shapes": "TextureShapes.metal",
    "bool-vectors": "BoolVectors.metal",
    "initializer-list": "Initializers.metal",
    "fractional-parts": "FractionalParts.metal",
    "fixed-buffer": "FixedBuffer.metal",
    "subgroup": "Subgroup.metal",
    "gpu-address": "GpuAddress.metal",
    "descriptor-record": "DescriptorRecord.metal",
    "helper": "Helper.metal",
    "specialization": "Specialization.metal",
}
RAY_TRIANGLE = [0.125,2.25,-1,1,0,0,37,-1,2,-2,1,0.25,0.25,1,1,0,37,0.25,2,-2,0,-7]
RAY_BOX = [0.125,3.5,-1,2,1,0,53,-1,2,-2,1,-7,-7,2,0.875,0,53,1.5,2,-2,-7,-7]
# Unvisited candidates and the unused trailing word keep their initial sentinel.
RAY_MISSES = [value for x in (8,2.25) for value in [0.125,x,-1,*([-7]*10),0,*([-7]*8)]]
EXPECTED = {
    "multisample-sampler": [1,2,3,4,0,0,0,0,21,22,23,24,0xffffffff],
    "depth-cube": [2,11,0,1,15,777],
    "vertex": [128, 0, 0, 255, 256],
    "fragment": [128, 0, 0, 255, 256],
    "compute": [3, 4, 10, 22],
    "visible": [0, 2, 14, 38],
    "stitchable": [10, 11, 17, 29],
    "intersection": [1, 0],
    "object": [191, 0, 0, 255, 256],
    "mesh": [191, 0, 0, 255, 256],
    "tile": [0.25, 256],
    "texture-io": [12, 22, 33, 41, 52, 62, 73, 81, 17, 61, 44, 50],
    "specialization": [6, 17, 10, 6, 17],
    "depth-sampling": [1, 0, 0, 4, 3, 4, 0, 4],
    "untyped": [999, 9, 13, 21, 52, 777],
    "inactive": [13, 777],
    "multisample": [3, 2, 2, 4, 1, 2, 3, 4, 21, 22, 23, 24],
    "resource-arrays": [29, 158, 777],
    "threadgroup": [5, 8, 11, 2, 17, 20, 23, 14, 777],
    "texture-atomics": [5, 9, 0, 11, 42, 6, 4294967289, 777, 42, 12, 21],
    "packed-vectors": [31, 34, 42, 154, 24, 30, 36, 152, 777],
    "fast-math": [60, 80, 6, 8, 79, 52, 113, 46, 777],
    "high-multiply": [2, 4294967295, 2, 2, 2, 4294967295, 777],
    "float-classification": [1067450368, 3214934016, 13, 32768, 13, 80, 80, 0, 4294967292, 777],
    "relations": [9,6,10,5,3,21,9,6,9,6,777],
    "matrix-scale": [2,4,6,8,10,12,3,6,9,12,15,18,777],
    "texture-sampling": [36,37,29,28,336,337,329,328,26,136,236,777,1,101,201,301],
    "texture-mip-clamp": [267,367,467,567,165,265,365,465,388,488,588,688],
    "numeric-integers": [
        0xffffffff,0x7fffffff,0x80000000,0xffffffff,0,0x80000000,0x7fffffff,7,7,7,7,0x80000000,0xffffffff,0,777,
        8,0xfffffff9,5,0xffffffff,0xffffffff,0xfffffffb,3,0xfffffffe,0xfffffffe,0xfffffffe,0xfffffffe,3,0xfffffffe,3,777],
    "numeric-float": [14431,14384,15408,14187,14259,15685,14437,15784,0,50240,50240,0xbf000000,0x40000000,0x3f000000,777],
    "vector-construct": [0x3c01, 0xc080, 0x7bff, 0x3f802000, 0xc0100000, 3, 4, 65, 3, 4, 65, 4, 3, 4, 65, 65, 777],
    "dispatch-region": [2, 3, 4, 5, 6, 7, 777],
    "texture-shapes": [4,33,55,2,58,106,23,2,29,37,2,112,140,777],
    "bool-vectors": [2,4,4,4,0,1,11,50,777,1,0,1,0,1,1,0,1,1,85],
    "initializer-list": [0,13,85,777],
    "fixed-buffer": [3,91,0x40400000,91,91,91,91,91,17,7,91,0x40e00000,91,91,91,91,91,17,777],
    "fractional-parts": [0xbf400000,0x80000000,0,0x80000000,0xbf800000,0x80000000,
                         0x7f800000,0xc0400000,0xba00,0x8000,0x80000000,0x80000000,777],
    "helper": [128, 128],
    "subgroup": [0,777,255,777,208,777,175,777],
    "gpu-address": [14,31,34,777],
    "descriptor-record": [14,25,36,47,777],
    "constant-dimensions": [18,26,777],
    "specialized-storage": [14,0x10000000a,13,7,777,0x100000017,0x200000009,19,37,777],
    "ray-query": RAY_TRIANGLE + RAY_BOX + RAY_MISSES + RAY_TRIANGLE,
    "raster-outputs": [0.625,0.375,2.5,1.25,0.25,0.5,0.75,1,42,19],
    "float-atomics": [0,0,10,16,30,22,6,9,14,24,777],
    "coherent-memory": [1,777,0,91,2,4,8,777,3,6,11,777,3,6,11,0.25],
    "binding-views": [9,13,17,777,47,31,37,777],
}
KHRONOS_RUNTIME = {
    "comp/type-alias.comp": "khronos-type-alias",
    "comp/coherent.msl32.comp": "khronos-coherent-direct",
    "comp/coherent.msl32.argument.comp": "khronos-coherent-indirect",
    "frag/overlapping-combined-image-samplers.msl3.argument.resource-binding.frag": "khronos-overlap-fragment",
    "comp/overlapping-bindings.msl31.argument.argument-tier-1.decoration-binding.device-argument-buffer.texture-buffer-native.comp": "khronos-overlap-compute",
    "comp/atomic-float.msl3.comp": "khronos-atomic-float",
    "comp/coherent-image-atomic.msl2.argument.comp": "khronos-argument-atomic",
    "frag/dual-source-blending.frag": "khronos-dual-source",
    "frag/stencil-export.msl21.frag": "khronos-stencil",
    "asm/vert/copy-memory-interface.asm.vert": "khronos-vertex",
    "frag/false-loop-init.frag": "khronos-fragment",
    "asm/comp/bitcast_sar.asm.comp": "khronos-compute",
    "comp/storage-buffer-std140-vector-array.comp": "khronos-array",
    "asm/comp/atomic-increment.asm.comp": "khronos-atomic",
    "asm/vert/clip-distance-plain-variable.no-user-varying.asm.vert": "khronos-clip",
    "comp/argument-buffers-image-load-store.msl2.argument.comp": "khronos-arguments-textures",
    "comp/argument-buffers-discrete.msl2.argument.discrete.comp": "khronos-arguments-pointers",
    "asm/comp/duplicate-spec-id.asm.comp": "khronos-specialization",
    "frag/spec-constant-block-size.frag": "khronos-block-size",
    "comp/spec-constant-op-member-array.comp": "khronos-member-array",
    "asm/comp/undefined-spec-constant-composite.asm.comp": "khronos-spec-composite",
    "comp/type_casting_i64.msl22.comp": "khronos-long-casts",
    "comp/composite-array-initialization.force-native-array.comp": "khronos-composite-array",
    "vert/return-array.force-native-array.vert": "khronos-native-return-array",
    "comp/ray-query.spv14.vk.ios.msl24..invalid.comp": "khronos-ray-pipeline",
    "frag/ray-query-object-in-function.spv14.vk.msl24.frag": "khronos-ray-fragment",
    "frag/runtime_array_as_argument_buffer.msl3.argument-tier-1.rich-descriptor.frag": "khronos-ray-descriptors",
    "asm/frag/ord-not-equal.asm.frag": "khronos-rel-ordered",
    "asm/frag/unord-relational-op.asm.frag": "khronos-rel-unordered",
    "asm/frag/unord-relational-op.relax-nan.asm.frag": "khronos-rel-unordered-relaxed",
    "asm/frag/undef-variable-store.asm.frag": "khronos-rel-undef",
    "comp/inverse.comp": "khronos-inverse-compute",
    "vert/functions.vert": "khronos-inverse-vertex",
    "frag/gather-offset.frag": "khronos-color-gather",
    "frag/gather-const-offsets.frag": "khronos-color-gather-array",
    "asm/frag/min-lod.msl22.asm.frag": "khronos-color-minlod",
    "asm/comp/image-load-store-short-vector.invalid.asm.comp": "khronos-fence-compute",
    "desktop-only/frag/image-ms.desktop.frag": "khronos-fence-fragment",
    "comp/metal3_1_regression_patch.replace-recursive-inputs.msl3.argument.comp": "khronos-indirect-write",
    "vert/sign-int-types.vert": "khronos-sign-vertex",
    "comp/scalar-std450-distance-length-normalize.comp": "khronos-scalar-sign",
    "intel/shader-integer-functions2.asm.comp": "khronos-integer-ops",
    "amd/shader_trinary_minmax.msl21.comp": "khronos-trinary",
    "frag/binary-unpack-pack-arguments.frag": "khronos-cross",
    "asm/frag/bitcast-ptr-vec.argument-tier-1.msl23.asm.frag": "khronos-powr",
    "frag/fp16-trancendentals.frag": "khronos-half-math",
    "frag/control-dependent-in-branch.desktop.frag": "khronos-derivatives",
    "frag/sample-depth-separate-image-sampler.frag": "khronos-depth",
    "asm/comp/copy-object-ssbo-to-ssbo.asm.comp": "khronos-copy-device",
    "asm/comp/copy-object-ubo-to-ssbo.asm.comp": "khronos-copy-constant",
    "comp/mat3.comp": "khronos-matrix-store",
    "asm/comp/relaxed-block-layout.asm.comp": "khronos-packed-store",
    "comp/rmw-matrix.comp": "khronos-matrix-product",
    "comp/force-recompile-hooks.swizzle.comp": "khronos-swizzle",
    "frag/interpolation-qualifiers.frag": "khronos-interpolation",
    "frag/barycentric-nv.msl22.frag": "khronos-barycentric",
    "frag/barycentric-nv-nopersp.msl22.frag": "khronos-barycentric-linear",
    "asm/frag/interpolate-at-chained-access-chain.msl23.asm.frag": "khronos-pull",
    "comp/image-cube-array-load-store.comp": "khronos-cube-copy",
    "comp/shared-struct-bool-cast.comp": "khronos-shared-bool",
    "comp/shared-matrix-array-of-array.comp": "khronos-shared-matrix-array",
    "comp/shared-matrix-cast.comp": "khronos-shared-matrix-cast",
    "comp/shared-matrix-nested-struct.comp": "khronos-shared-matrix-struct",
    "comp/shared-matrix-nested-struct-array.comp": "khronos-shared-matrix-struct-array",
    "comp/threadgroup-boolean-workaround.comp": "khronos-boolean-neighbors",
    "frag/buffer-read-write.texture-buffer-native.msl21.frag": "khronos-texture-buffer",
    "comp/modf.comp": "khronos-modf",
    "frag/modf-access-tracking-function.frag": "khronos-modf-attachments",
    "comp/copy-array-of-arrays.comp": "khronos-copy-array",
    "frag/constant-array.frag": "khronos-constant-array",
    "frag/gather-compare-const-offsets.frag": "khronos-gather-offsets",
    "vert/return-array.vert": "khronos-return-array",
    "masking/write-outputs.mask-location-0.for-tess.vert": "khronos-mask-location0",
    "masking/write-outputs.mask-location-1.for-tess.vert": "khronos-mask-location1",
    "masking/write-outputs.mask-point-size.for-tess.vert": "khronos-mask-point",
    "vert/basic.for-tess.vert": "khronos-capture-basic-compute",
    "vert/leaf-function.for-tess.vert": "khronos-capture-leaf-compute",
    "vert/basic.capture.vert": "khronos-capture-basic-vertex",
    "vert/leaf-function.capture.vert": "khronos-capture-leaf-vertex",
    "vert/no_stage_out.for-tess.vert": "khronos-stage-copy",
    "vert/block-io-component-store.for-tess.vert": "khronos-stage-block",
    "vert/array-component-io.for-tess.invalid.vert": "khronos-stage-components",
    "vert/clip-copy.for-tess.vert": "khronos-mask-clip",
    "asm/comp/block-name-alias-global.asm.comp": "khronos-padded-aliases",
    "comp/struct-packing.comp": "khronos-padded-structs",
    "frag/struct-array-stride-padded-element.frag": "khronos-padded-lights",
    "comp/extended-shuffle-types.msl23.comp": "khronos-simd-shuffle",
    "comp/shader_ballot.msl22.comp": "khronos-simd-ballot",
    "comp/shader_group_vote.msl21.comp": "khronos-simd-vote",
    "frag/subgroup-builtins.msl22.frag": "khronos-simd-lanes",
    "frag/subgroup-globals-extract.msl22.frag": "khronos-simd-count",
    "frag/full-quads.msl21.frag": "khronos-simd-quad",
    "asm/comp/bda-ptr-access-chain-loaded-pointer-array.spv16.msl23.asm.comp": "khronos-address-table-array",
    "asm/comp/bda-ptr-access-chain-loaded-pointer.spv16.msl23.asm.comp": "khronos-address-table",
    "vert/buffer_device_address.msl2.vert": "khronos-address-vertex",
    "comp/buffer_device_address.msl2.comp": "khronos-address-position",
    "comp/buffer_device_address-recursive-struct-pointers.msl23.comp": "khronos-address-recursive",
    "comp/argument-buffers-runtime-array-buffer.rich-descriptor.argument.device-argument-buffer.argument-tier-1.msl2.comp": "khronos-descriptor-rich",
    "comp/argument-buffers-runtime-array-buffer.argument.device-argument-buffer.argument-tier-1.msl2.comp": "khronos-descriptor-buffers",
    "comp/basic.inline-block.msl2.comp": "khronos-inline-descriptors",
    "comp/argument-buffers-runtime-array.argument.device-argument-buffer.argument-tier-1.msl2.comp": "khronos-texture-descriptors",
    "frag/ubo_layout.frag": "khronos-matrix-address-fragment",
    "vert/read-from-row-major-array.vert": "khronos-matrix-address-vertex",
}
EXPECTED.update(
    {
        "khronos-vertex": [0, 255, 255, 255, 256],
        "khronos-fragment": [64, 128, 191, 255, 256],
        "khronos-compute": [0, 0, 0, 0, 3, 4, 3, 3],
        "khronos-array": [6, 4, 10, 11, 17, 18, 19, 20, 21, 20, 28, 29, 30, 31, 28, 63],
        "khronos-atomic": [6, 99, 99, 0, 1, 2, 3, 99, 99],
        "khronos-clip": [64, 192],
        "khronos-arguments-pointers": [12, 24, 36, 48],
        "khronos-arguments-textures": [3, 11, 19, 47, 71, 89, 101, 127],
        "khronos-specialization": [3, 5],
        "khronos-block-size": [2,3,5,7,11,13,17,19],
        "khronos-member-array": [414,418,424,777,777,31,35,41,777,777],
        "khronos-spec-composite": [203,195,211,777,220,212,228,777],
        "khronos-long-casts": [11,777,95,777,32,777],
        "khronos-composite-array": [5,4,777,9.5,4,777],
        "khronos-native-return-array": [255,0,0,255,256],
        "khronos-ray-pipeline": ["pipeline-created"],
        "khronos-dual-source": [1.5,2,2.5,3,0.25,0.5,0.75,1],
        "khronos-atomic-float": [19.5,777],
        "khronos-argument-atomic": [21,777],
        "khronos-type-alias": [11,22,33,44,777],
        "khronos-coherent-direct": [19,777,41,11.5,777] + [0.25]*4 + [1]*4 + [4]*4 + [0.25]*4 + [8]*4,
        "khronos-coherent-indirect": [19,777,41,11.5,777] + [0.25]*4 + [1]*4 + [4]*4 + [0.25]*4 + [8]*4,
        "khronos-overlap-fragment": ["pipeline-created"],
        "khronos-overlap-compute": ["pipeline-created"],
        "khronos-stencil": [1,1,1,1,0.25,0.5,0.75,1,1,0,1,1,0.25,0.5,0.75,1,110,19],
        "khronos-ray-fragment": [1.0625,0.5625,0.25,1,-1,-1,-1,-1],
        "khronos-ray-descriptors": [1,0],
        "khronos-rel-ordered": [0,4,0,4],
        "khronos-rel-unordered": [3,3,3,3,5,5,5,5],
        "khronos-rel-unordered-relaxed": [3,3,3,3,5,5,5,5],
        "khronos-rel-undef": [1,1,0,1],
        "khronos-inverse-compute": [
            0.5,0,-0.125,0.25, 0.5,0,0,-0.125,0.25,0,0.015625,-0.03125,0.125,
            0.5,0,0,0,-0.125,0.25,0,0,0.015625,-0.03125,0.125,0,-0.0078125,0.015625,-0.0625,0.5,777,
            0,0,1,4, 0,0,0,1,4,0,0,1,8, 0,0,0,0,1,4,0,0,0,1,8,0,0,0,1,2,777],
        "khronos-inverse-vertex": [0,0,0,0,6,90,157,25,6,90,157,25,0,0,0,0],
        "khronos-color-gather": [436,437,421,420],
        "khronos-color-gather-array": [2380,2860,2395,2875],
        "khronos-color-minlod": [513,613,713,813],
        "khronos-fence-compute": [2,102,102,102,1,101,201,301],
        "khronos-fence-fragment": [23,0,0,255,8202,8302,8402,8502,8202,8302,8402,8502,1,101,201,301],
        "khronos-indirect-write": [29,0,0,1,101,102,103,104],
        "khronos-sign-vertex": [57,141,23,524]*4,
        "khronos-scalar-sign": [0x41000000,0x40400000,0xbf800000,0x40e00000,777,
                               0x40c00000,0x40800000,0x3f800000,0x40e00000,777,
                               0x40000000,0,0,0x3f800000,777,0x40400000,0,0,0x40800000,777],
        "khronos-integer-ops": [1114044,17,0,0x7fffffff,777,0,0xffffffff,0xffffffe4,7,777,720720,11,0xfffffd4f,53,777],
        "khronos-trinary": [],
        "khronos-cross": [896,896,0,0,0,448],
        "khronos-powr": [2,81,4,19,0,0,0,0],
        "khronos-half-math": [15360,20022,1984,1984,992],
        "khronos-derivatives": [0.5,1,0,0,4.5,113,225,313],
        "khronos-depth": [1, 5],
        "khronos-copy-device": [20, 16],
        "khronos-copy-constant": [56, 52],
        "khronos-matrix-store": [48, 10, 20, 40],
        "khronos-packed-store": [28, 4, 16, 17, 22],
        "khronos-matrix-product": [192, 6, 21, 5, 1, 4],
        "khronos-swizzle": [13, 47, 89, 175, 175, 89, 47, 13, 13, 0, 255, 175],
        "khronos-cube-copy": [1, 8, 3071],
        "khronos-shared-bool": [18,777],
        "khronos-shared-matrix-array": [18,777],
        "khronos-shared-matrix-cast": [18,777],
        "khronos-shared-matrix-struct": [18,777],
        "khronos-shared-matrix-struct-array": [18,777],
        "khronos-boolean-neighbors": [30,30,30,40,30,30,40,30,30,40,30,30,40,30,30,30,777],
        "khronos-texture-buffer": [4,11,53,129,255,90],
        "khronos-modf": [0xbf400000,0x80000000,0,0x80000000,777],
        "khronos-modf-attachments": [64,128,191,0,0,0,0,255],
        "khronos-copy-array": [4,0x40f00000,0x40f00000,777],
        "khronos-constant-array": [83,83,83,83],
        "khronos-gather-offsets": [0,1,1,1,0,0,1,1,0,0,0,1],
        "khronos-return-array": [255,0,0,255,256],
        "khronos-mask-location0": ([2]*4 + [3]*4 + [4,1,0.5])*4 + [777],
        "khronos-mask-location1": ([1]*4 + [3]*4 + [4,1,0.5])*4 + [777],
        "khronos-mask-point": ([1]*4 + [2]*4 + [3]*4 + [1,0.5])*4 + [777],
        "khronos-mask-clip": ([1,2,-1,-2]*2 + [1,2,3,4,1,2,-1,-2])*4 + [777],
        "khronos-stage-copy": [1,2,3,4,101,102,103,104,777],
        "khronos-stage-block": [1,2,3,1,11,12,13,14,1,2,3,4,101,102,103,1,111,112,113,114,101,102,103,104,777],
        "khronos-stage-components": [2,4,11,12,13,14,21,22,23,24,41,42,43,44,
                                     102,104,111,112,113,114,121,122,123,124,141,142,143,144,777],
        "khronos-padded-aliases": [12,54,777,39,91,777],
        "khronos-simd-shuffle": [520,4],
        "khronos-simd-ballot": [999,777,0x40a00000,777],
        "khronos-simd-vote": [0xbf800000,777,0x40a00000,777],
        "khronos-simd-quad": [40,8],
        "khronos-address-table": [0x40e00000,777],
        "khronos-address-table-array": [0x40e00000,777],
        "khronos-address-position": [3201092845,3201351348,777],
        "khronos-address-vertex": [36,26,26,38,255],
        "khronos-address-recursive": [1,0,0,1,0,0,0,0],
        "khronos-descriptor-buffers": [31,42,53,64,777],
        "khronos-descriptor-rich": [31,42,53,64,777],
        "khronos-inline-descriptors": [7,30,777]*3,
        "khronos-texture-descriptors": [7,11,13,17,777],
        "khronos-matrix-address-fragment": [11,22,33,44],
        "khronos-matrix-address-vertex": [255,0,0,255,0,0,0,255],
        "khronos-simd-count": [2] + [3]*15,
        "khronos-simd-lanes": [v for lane in (0,1,4,5,2,3,6,7,8,9,12,13,10,11,14,15) for v in (32,lane)],
        "khronos-padded-lights": [3,7,0,1,3,7,5,1,3,7,10,1],
        "khronos-padded-structs": [1,2,5,9,10,11,12,13,14,15,17,21,22,25,125,291,457,32,33,34,35,37,
                                   41,42,43,45,49,50,77,78,-1,777],
        "khronos-barycentric": [
            0x0b9f, 0x20b5, 0, 0, 0x0b75, 0x208a, 0x359f, 0,
            0x0b4a, 0x2060, 0x3575, 0x4a8a, 0x0b20, 0x2035, 0x354a, 0x4a60],
        "khronos-barycentric-linear": [
            0x1595, 0x4095, 0, 0, 0x156a, 0x406a, 0x6a6a, 0,
            0x1540, 0x4040, 0x6a40, 0x9540, 0x1515, 0x4015, 0x6a15, 0x9515],
        "khronos-interpolation": [
            0x27261300, 0x4a5b2d05, 0x3a442207, 0, 0x1f1b0d00, 0x3e442202, 0x62733a0d, 0x46592d0c,
            0x17130900, 0x35341a01, 0x555f2f08, 0x788d4714, 0x110d0700, 0x2d291400, 0x4a4b2505, 0x6a753b0f],
        "khronos-pull": [
            0x4068852b, 0x475f703a, 0x2f1f3421, 0, 0x4262812e, 0x49577339, 0x52485f47, 0x3216262a,
            0x435e7f30, 0x48557239, 0x4f496345, 0x59394e53, 0x445a7d31, 0x49537239, 0x4e496543, 0x553c554f],
    }
)

for captured in ("basic-compute", "leaf-compute", "basic-vertex", "leaf-vertex"):
    EXPECTED["khronos-capture-" + captured] = [
        4,5,6,3,4,15,1, -1,-2,-3,15,22,39,1, 11,12,13,-3,7,23,1] * 2 + [777]


def check(*args):
    return subprocess.check_output(args, text=True).strip()


def record_tags(data, pos, limit, *, public_metadata=False):
    if not 0 <= pos <= limit - 4 or limit > len(data):
        raise ValueError("invalid Metal library record bounds")
    (length,) = struct.unpack_from("<I", data, pos)
    end = pos + length
    # Apple's standalone metallib omits the size field from public-record
    # lengths. Its metal link driver includes it in the same section.
    if public_metadata and data[end - 4 : end] != b"ENDT" and data[end : end + 4] == b"ENDT":
        end += 4
    if end < pos + 8 or end > limit or data[end - 4 : end] != b"ENDT":
        raise ValueError("invalid Metal library record bounds")
    tags = {}
    pos += 4
    while pos < end - 4:
        name, size = struct.unpack_from("<4sH", data, pos)
        tags[name] = data[pos + 6 : pos + 6 + size]
        pos += 6 + size
    if pos != end - 4:
        raise ValueError("invalid Metal library tag length")
    return tags, end


def public_fields(tags):
    attributes, constants = {}, {}
    if b"VATT" in tags:
        slots, types = tags[b"VATT"], tags[b"VATY"]
        (count,) = struct.unpack_from("<H", slots)
        if types[:2] != slots[:2] or len(types) != 2 + count:
            raise ValueError("invalid Metal vertex attribute types")
        pos = 2
        for dtype in types[2:]:
            end = slots.index(0, pos)
            (flags,) = struct.unpack_from("<H", slots, end + 1)
            attributes[slots[pos:end].decode()] = [flags & 0x7FFF, dtype, bool(flags & 0x8000)]
            pos = end + 3
    if b"CNST" in tags:
        table = tags[b"CNST"]
        (count,) = struct.unpack_from("<H", table)
        pos = 2
        for _ in range(count):
            end = table.index(0, pos)
            dtype, index, required = struct.unpack_from("<BHB", table, end + 1)
            constants[table[pos:end].decode()] = [index, dtype, bool(required)]
            pos = end + 5
    return {"attributes": attributes, "constants": constants}


def exports(path, public=False):
    data = path.read_bytes()
    if data[:4] != b"MTLB":
        raise ValueError("missing Metal library header")
    start, size, public_start, public_size = struct.unpack_from("<4Q", data, 24)
    (count,) = struct.unpack_from("<I", data, start)
    pos, end = start + 4, start + 4 + size
    entries = {}
    for _ in range(count):
        tags, pos = record_tags(data, pos, end)
        name = tags[b"NAME"][:-1].decode()
        if name in entries:
            raise ValueError("duplicate named entry")
        entry = {"type": tags[b"TYPE"][0], "version": list(struct.unpack("<4H", tags[b"VERS"]))}
        if public:
            (offset,) = struct.unpack_from("<Q", tags[b"OFFT"])
            fields, _ = record_tags(data, public_start + offset, public_start + public_size, public_metadata=True)
            entry.update(public_fields(fields))
        entries[name] = entry
    if pos != end:
        raise ValueError("unexpected function record count")
    return entries


def supported_sources(baseline, version):
    return set(baseline["matchingSources"]) | set(
        baseline.get("additionalMatchingSources", {}).get(version, ())
    )


def checksum(value):
    data = json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(data).hexdigest()


def public_digests(root, report, baseline):
    digests = {}
    for version in report["versions"]:
        supported = supported_sources(baseline, version)
        signatures = {}
        for digest, paths in report["corpus"].items():
            name = min(paths)
            if name in supported:
                signatures[name] = exports(
                    root / "khronos" / f"{version}-{digest}.metallib", public=True
                )
        digests[version] = checksum(signatures)
    return digests


def corpus(folder, dest):
    rows = {}
    for source in sorted(folder.rglob("*")):
        if source.suffix not in {".vert", ".frag", ".comp"} or not source.is_file():
            continue
        data = source.read_bytes()
        key = hashlib.sha256(data).hexdigest()
        if key not in rows:
            (dest / (key + ".metal")).write_bytes(data)
        rows.setdefault(key, []).append(source.relative_to(folder).as_posix())
    if len(rows) != 443 or sum(map(len, rows.values())) != 451:
        raise ValueError("unexpected pinned Khronos corpus inventory")
    return rows


def result_of(cmd):
    return subprocess.run(cmd, text=True, capture_output=True)


def probe_inputs():
    files = {**dict.fromkeys(STAGES, "Kinds.metal"), **PROBES}
    hashes = {name: build_cache.source_key(HERE / name) for name in set(files.values())}
    return {"stages/" + name: hashes[file] for name, file in files.items()}


def build_evidence(report):
    return checksum({key: value for key, value in report.items() if key != "cache"})


def gpu_harness(runner, consumer):
    return {name: build_cache.digest(path) for name, path in (
        ("runtimeSource", HERE / "Runtime.m"), ("consumerSource", HERE / "Consumer.metal"),
        ("runtimeBinary", runner), ("consumerLibrary", consumer))}


def excerpt(stderr):
    # Clang may print thousands of bytes of warnings before the first error.
    first = re.search(r"^.*?\b(?:fatal )?error: ", stderr, re.M)
    return stderr[first.start() if first else 0:].strip()[:1800]


def rejection(row):
    diagnostic = row.get("diagnostic", "")
    error = re.search(r"\berror: ([^\n]+)", diagnostic)
    if error:
        return error[1]
    return diagnostic.removeprefix("sweetpad-metal: ").removeprefix("sweetpad metal: ").splitlines()[0] if diagnostic else ""


def check_rejections(report, baseline):
    controls = {name: rule for rule in json.loads((HERE / "rejections.json").read_text())
                for name in rule["paths"]}
    expected = set().union(*baseline["xcodeRejected"].values())
    if controls.keys() != expected:
        raise ValueError(f"unclassified or stale Xcode rejection controls: {sorted(controls.keys() ^ expected)}")
    for version in report["versions"]:
        rejected = set(baseline["xcodeRejected"][version])
        for digest, paths in report["corpus"].items():
            name = min(paths)
            if name not in rejected:
                continue
            row = report["cases"][version + "-" + digest]
            control = controls[name]
            if row["status"] != control["phase"] or not re.search(control["diagnostic"], rejection(row)):
                raise ValueError(f"{report['compiler']} {version} {name}: expected {control['phase']} "
                                 f"with /{control['diagnostic']}/, observed {row['status']} {rejection(row)}")


def check_baseline(report, root):
    baseline = json.loads((HERE / "coverage.json").read_text())
    if any(report[key] != baseline[key] for key in ("revision", "target")):
        raise ValueError("no Khronos baseline for this revision and deployment target")
    groups = report["corpus"]
    if checksum(groups) != baseline["inventorySha256"]:
        raise ValueError("the pinned Khronos source inventory changed")
    check_rejections(report, baseline)
    missing = []
    for v in report["versions"]:
        supported = supported_sources(baseline, v)
        reference_failures = set(baseline["xcodeRejected"][v])
        for digest, paths in groups.items():
            key = v + "-" + digest
            built = report["cases"][key]["status"] == "built"
            name = min(paths)
            if report["compiler"] == "xcode":
                if built == (name in reference_failures):
                    missing.append(f"Xcode {v} {name}")
            elif name in supported and not built:
                missing.append(f"{report['compiler']} {v} {name}")
            elif built and name in reference_failures:
                missing.append(f"{report['compiler']} accepted Xcode rejection {v} {name}")
    if missing:
        raise ValueError("Khronos coverage changed: " + ", ".join(missing))

    for v, digest in public_digests(root, report, baseline).items():
        if digest != baseline["publicInterfaceSha256"][v]:
            raise ValueError(f"{report['compiler']} MSL {v} public interface differs from Xcode")
    if "comapsRevision" in report:
        if report["comapsRevision"] != baseline["comaps"]["revision"]:
            raise ValueError("no CoMaps baseline for this revision")
        for v in report["versions"]:
            interface = exports(root / "comaps" / f"{v}-default.metallib", public=True)
            if checksum(interface) != baseline["comaps"]["publicInterfaceSha256"][v]:
                raise ValueError(
                    f"{report['compiler']} MSL {v} CoMaps public interface differs from Xcode"
                )


PROBE_REJECTION_DIAGNOSTICS = {
    "object": r"unknown type name 'object_data'|'object' attribute requires Metal",
    "mesh": r"no template named 'mesh'|'mesh' attribute requires Metal",
    "multisample-sampler": r"no matching member function for call to 'read'",
    "float-atomics": r"unknown type name '(?:__sp_msl_)?atomic_float'",
    "coherent-memory": r"unknown type name 'coherent'|device coherence requires MSL 3\.2",
}


def gated_probe(kind, version):
    return (version == "2.4" and kind in {"mesh", "object", "float-atomics", "khronos-atomic-float"}
            or version in ("2.4", "3.0", "3.1") and kind in
            {"coherent-memory", "khronos-coherent-direct", "khronos-coherent-indirect"}
            or version != "4.1" and kind == "multisample-sampler")


def check_stages(report):
    for version in report["versions"]:
        major, minor = map(int, version.split("."))
        expected = {fn: {"type": 2, "version": [2, 9, major, minor]} for fn in ("required", "optional")}
        if report["cases"][version + "-specialization"].get("exports") != expected:
            raise ValueError(f"{report['compiler']} {version}: incomplete specialization library")
        for kind, (name, tag) in ENTRIES.items():
            key = version + "-" + kind
            row = report["cases"][key]
            if gated_probe(kind, version):
                ok = row["status"] == "compile-rejected"
            else:
                major, minor = map(int, version.split("."))
                ok = row.get("exports") == {name: {"type": tag, "version": [2, 9, major, minor]}}
            if not ok:
                raise ValueError(f"{report['compiler']} {key}: {row}")


def build(args):
    started = time.monotonic()
    root = args.output.resolve()
    root.mkdir(parents=True, exist_ok=True)
    src = root / "sources"
    src.mkdir(exist_ok=True)
    groups = corpus(args.corpus, src) if args.corpus else {}
    modes = args.versions.split(",")
    if not modes or any(v not in VERSIONS for v in modes):
        raise ValueError("unknown MSL version")
    if args.native_only and (args.compiler == "xcode" or not args.tools):
        raise ValueError("--native-only requires a candidate tool bundle")
    if args.compiler == "xcode":
        if platform.system() != "Darwin":
            raise ValueError("build the Xcode control on macOS")
        sdk = check("xcrun", "--sdk", "macosx", "--show-sdk-path")
        metal = check("xcrun", "--sdk", "iphoneos", "--find", "metal")
        prefix = [metal, "-isysroot", sdk, "-fmodules-cache-path=" + str((root / "modules").resolve())]
        linker = [metal, "-isysroot", sdk, "-target", args.target]
        compiler_version = check("xcodebuild", "-version")
        actual = {
            "xcode": compiler_version,
            "sdkVersion": check("xcrun", "--sdk", "macosx", "--show-sdk-version"),
            "sdkBuild": check("xcrun", "--sdk", "macosx", "--show-sdk-build-version"),
            "target": args.target,
        }
        if actual != json.loads((HERE / "oracle.json").read_text()):
            raise ValueError(f"Xcode reference differs from tests/oracle.json: {actual}")
    else:
        host = {"Linux": "linux", "Darwin": "macos"}.get(platform.system())
        if args.compiler != host:
            raise ValueError(f"requested {args.compiler} candidate on {host}")
        compiler_version = check(str(args.tools.resolve() / "metal") if args.tools else "clang++-14", "--version").splitlines()[0]
        prefix = (
            [sys.executable, str(DRIVER), "metal"]
            if not args.tools
            else [str(args.tools.resolve() / "metal")]
        )
        linker = (
            [sys.executable, str(DRIVER), "metallib"]
            if not args.tools
            else [str(args.tools.resolve() / "metallib")]
        )

    if args.native_only:
        prefix.append("--native-only")
        linker.append("--native-only")
    target_id = build_cache.fingerprint(args, prefix, linker, compiler_version, HERE)
    stage_sources = probe_inputs()
    cache = build_cache.Cache(root, target_id, args.fresh)

    def job(item):
        v, key, source = item
        work = root / ("khronos" if key in groups else "stages")
        work.mkdir(exist_ok=True)
        stem = v + "-" + key
        air, lib = work / (stem + ".air"), work / (stem + ".metallib")
        language = ("macos-" if v == "2.4" else "") + "metal" + v
        opts = ["-D" + key.upper()] if key in STAGES else []
        options = ["-target", args.target, "-std=" + language, *opts]
        signature = build_cache.key([sources[source], options, "compile-and-link-v1"])
        outputs = [air, lib]
        cached = cache.get(stem, signature, outputs)
        if cached is not None:
            return stem, cached
        compile_run = result_of([*prefix, *options, "-c", source, "-o", air])
        if compile_run.returncode:
            result = {"status": "compile-rejected", "diagnostic": excerpt(compile_run.stderr)}
        else:
            link_run = result_of([*linker, air, "-o", lib])
            result = ({"status": "link-rejected", "diagnostic": excerpt(link_run.stderr)} if link_run.returncode
                      else {"status": "built", "exports": exports(lib)})
        return stem, cache.put(stem, signature, result, outputs)

    items = [(v, k, HERE / "Kinds.metal") for v in modes for k in STAGES]
    items += [(v, key, HERE / file) for v in modes for key, file in PROBES.items()]
    items += [(v, k, src / (k + ".metal")) for v in modes for k in sorted(groups)]
    sources = {path: build_cache.source_key(path) for path in {item[2] for item in items}}
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.jobs) as pool:
        rows = dict(pool.map(job, items))
    report = {
        "compiler": args.compiler,
        "compilerIdentity": target_id,
        "probeInputs": stage_sources,
        "toolchain": compiler_version,
        "oracle": json.loads((HERE / "oracle.json").read_text()),
        "target": args.target,
        "versions": modes,
        "revision": REVISION,
        "corpus": groups,
        "cases": rows,
    }
    if args.native_only:
        report["nativeOnly"] = True
    if args.comaps:
        report["comapsRevision"] = comaps.build(args, root, modes, prefix, linker, exports, cache)["revision"]
    if build_cache.fingerprint(args, prefix, linker, compiler_version, HERE) != target_id or stage_sources != probe_inputs():
        raise ValueError("compiler or probe changed during the build; rerun against one revision")
    cache.save()
    report["cache"] = {"reused": cache.hits, "executed": cache.misses, "seconds": round(time.monotonic() - started, 2)}
    build_cache.atomic_json(root / "results.json", report)
    print(f"Cache reused {cache.hits} tasks, executed {cache.misses} in {report['cache']['seconds']}s")
    check_stages(report)
    if args.corpus:
        check_baseline(report, root)
    print(f"{args.compiler}: {sum(r['status'] == 'built' for r in rows.values())}/{len(rows)} built")


def compare(args):
    candidate_root, xcode = args.candidate.resolve(), args.xcode.resolve()
    a, b = [json.loads((p / "results.json").read_text()) for p in (candidate_root, xcode)]
    host = a["compiler"]
    for k in ("target", "versions", "revision", "corpus", "probeInputs"):
        if a[k] != b[k]:
            raise ValueError(f"build reports disagree on {k}")
    if a["compiler"] not in ("linux", "macos") or b["compiler"] != "xcode" or a["cases"].keys() != b["cases"].keys():
        raise ValueError("mismatched compiler inventories")
    if args.require_full_corpus and not a["corpus"]:
        raise ValueError("--require-full-corpus requires both builds to include the Khronos archive")
    for root, build_report in ((candidate_root, a), (xcode, b)):
        check_stages(build_report)
        if build_report["corpus"]:
            check_baseline(build_report, root)
    dest = args.output.resolve()
    dest.mkdir(parents=True, exist_ok=True)
    runner, helpers = dest / "Runtime", dest / "Consumer.metallib"
    sdk = check("xcrun", "--sdk", "macosx", "--show-sdk-path")
    metal = check("xcrun", "--sdk", "iphoneos", "--find", "metal")
    subprocess.run(
        [
            "xcrun",
            "--sdk",
            "macosx",
            "clang",
            "-fobjc-arc",
            "-framework",
            "Foundation",
            "-framework",
            "Metal",
            HERE / "Runtime.m",
            "-o",
            runner,
        ],
        check=True,
    )
    subprocess.run(
        [
            metal,
            "-isysroot",
            sdk,
            "-target",
            a["target"],
            "-std=metal4.1",
            "-fmodules-cache-path=" + str((xcode / "modules").resolve()),
            HERE / "Consumer.metal",
            "-o",
            helpers,
        ],
        check=True,
    )
    runtime, counts, discrepancies, failures = {}, {}, {}, []
    if a.get("comapsRevision") != b.get("comapsRevision"):
        raise ValueError("build reports disagree on CoMaps revision")
    applications = (
        comaps.compare((candidate_root, xcode), a["versions"], dest, runner, host) if a.get("comapsRevision") else {}
    )
    failures.extend("CoMaps " + v for v, row in applications.items() if not row["match"])
    common = [
        k
        for k, row in a["cases"].items()
        if k.split("-", 1)[1] in a["corpus"] and row["status"] == b["cases"][k]["status"] == "built"
    ]
    reflection = {}
    for name, root in ((host, candidate_root), ("xcode", xcode)):
        reflection[name] = {}
        for start in range(0, len(common), 256):
            files = [root / "khronos" / (k + ".metallib") for k in common[start : start + 256]]
            reflection[name].update(json.loads(check(runner, "reflect", *files)))

    requests, observations = {}, {}
    for key, source in b["cases"].items():
        version, shader = key.split("-", 1)
        if shader in ENTRIES or shader == "specialization":
            probes = [shader]
            folder = "stages"
        else:
            probes = [KHRONOS_RUNTIME[path] for path in b["corpus"][shader] if path in KHRONOS_RUNTIME]
            folder = "khronos"
        for label, root, status in (("xcode", xcode, source), (host, candidate_root, a["cases"][key])):
            for probe in probes:
                identifier = f"{label}/{key}/{probe}"
                if status["status"] == "built":
                    requests[identifier] = [probe, root / folder / (key + ".metallib"), xcode / "stages", version, helpers]
                else:
                    observations[identifier] = {"error": status["status"]}
    observations.update(gpu.batch(runner, requests))

    def observe(probe, key):
        return {label: observations[f"{label}/{key}/{probe}"] for label in ("xcode", host)}

    for key, source in b["cases"].items():
        v, shader = key.split("-", 1)
        candidate = a["cases"][key]
        left, right = candidate["status"], source["status"]
        equal = left == right == "built" and candidate["exports"] == source["exports"]
        if shader in ENTRIES or shader == "specialization":
            if gated_probe(shader, v):
                if shader == "coherent-memory":
                    diagnosed = all("coheren" in row.get("diagnostic", "") for row in (candidate, source))
                elif shader in {"float-atomics", "multisample-sampler"}:
                    marker = "atomic_float" if shader == "float-atomics" else "read"
                    diagnosed = all(marker in row.get("diagnostic", "") for row in (candidate, source))
                else:
                    diagnosed = "3.0" in candidate.get("diagnostic", "")
                ok = left == right == "compile-rejected" and diagnosed
                runtime[key] = {"version-gated": ok}
            else:
                row = runtime[key] = observe(shader, key)
                if shader == "language":
                    if v == "4.1":
                        expected = [65, 64, 70, 82]
                    else:
                        add = 40 if v == "4.0" else int(v.replace(".", "")) * 10
                        expected = [x + add for x in (0, 1, 7, 19)]
                elif shader == "texture-atomics" and v in ("2.4", "3.0"):
                    expected = [5, 6, 0, 0, 0, 0, 0, 777, 5, 6, 21]
                elif shader == "float-atomics" and v != "4.1":
                    expected = EXPECTED[shader][:6] + [777] * 5
                else:
                    expected = EXPECTED[shader]
                ok = equal and all(row[n].get("values") == expected for n in ("xcode", host))
                row["match"] = ok
            if not ok:
                failures.append(key)
        else:
            if equal:
                x = reflection["xcode"][key]
                y = reflection[host][key]
                equal = "error" not in x and x == y
            for path in b["corpus"][shader]:
                if path in KHRONOS_RUNTIME:
                    probe = KHRONOS_RUNTIME[path]
                    row = runtime[v + "-" + probe] = observe(probe, key)
                    row["path"] = path
                    if gated_probe(probe, v):
                        row["version-gated"] = row["match"] = left == right == "compile-rejected"
                        if not row["match"]:
                            failures.append(v + "-" + probe)
                        continue
                    if probe == "khronos-ray-pipeline":
                        row["pipelineOnly"] = "The original aborts a query before reset and commits without a valid candidate."
                    elif probe == "khronos-overlap-fragment":
                        row["pipelineOnly"] = "One ID is sampled as simultaneous color 2D, depth 2D and cube textures."
                    elif probe == "khronos-overlap-compute":
                        row["pipelineOnly"] = "Set 4 uses one ID as a buffer address, sampler, 2D texture and writable texture buffer."
                    row["match"] = equal and all(
                        row[n].get("values") == EXPECTED[probe] for n in ("xcode", host)
                    )
                    if not row["match"]:
                        failures.append(v + "-" + probe)
            status = (
                "matching-interface"
                if equal
                else "different-interface"
                if left == right == "built"
                else "candidate-rejected"
                if right == "built"
                else "candidate-only"
                if left == "built"
                else "both-rejected"
            )
            version_counts = counts.setdefault(v, {})
            version_counts[status] = version_counts.get(status, 0) + 1
            if status not in {"matching-interface", "both-rejected"}:
                discrepancies[key] = {"status": status, "paths": b["corpus"][shader]}
                if status in {"candidate-rejected", "candidate-only"}:
                    row = candidate if status == "candidate-rejected" else source
                    discrepancies[key].update(phase=row["status"], diagnostic=rejection(row))
                if status != "candidate-rejected" or args.require_full_corpus:
                    failures.append(key)
    report = {
        "target": a["target"],
        "xcode": b["toolchain"],
        "gpuHarness": gpu_harness(runner, helpers),
        "probeInputs": b["probeInputs"],
        "builds": {"candidate": build_evidence(a), "xcode": build_evidence(b)},
        "candidateHost": host,
        "candidateToolchain": a["toolchain"],
        "khronosRevision": REVISION,
        "runtime": runtime,
        "comaps": applications,
        "corpusCounts": counts,
        "corpusGaps": discrepancies,
        "failures": failures,
        "gpuReflection": reflection,
    }
    (dest / "comparison.json").write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
    print(json.dumps(counts, indent=2))
    print(
        f"{len(runtime)} stage cases, {len(failures)} failures; full evidence in {dest / 'comparison.json'}"
    )
    return bool(failures)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    b = commands.add_parser("build")
    b.add_argument("--compiler", choices=["linux", "macos", "xcode"], required=True)
    b.add_argument("--output", type=Path, required=True)
    b.add_argument("--versions", default=",".join(VERSIONS))
    b.add_argument(
        "--corpus",
        type=Path,
        default=HERE / "upstream/spirv-cross/reference/shaders-msl",
        help="pinned reference/shaders-msl directory",
    )
    b.add_argument(
        "--comaps", type=Path, default=HERE / "upstream/comaps", help="pinned CoMaps source directory"
    )
    b.add_argument("--fresh", action="store_true", help="execute every compile and link even for verified cache hits")
    b.add_argument("--native-only", action="store_true", help="require native compilation, AIR generation and linking")
    b.add_argument("--jobs", type=int, default=4)
    b.add_argument("--target", default="air64-apple-macosx27.0", choices=["air64-apple-macosx27.0"])
    b.add_argument(
        "--tools", type=Path, help="directory containing SweetPad metal and metallib executables"
    )
    c = commands.add_parser("compare")
    c.add_argument("--candidate", "--linux", dest="candidate", type=Path, required=True)
    for name in ("xcode", "output"):
        c.add_argument("--" + name, type=Path, required=True)
    c.add_argument("--require-full-corpus", action="store_true")
    args = parser.parse_args()
    if args.command == "build":
        with build_cache.build_lock(args.output.resolve()):
            return build(args)
    return compare(args)


if __name__ == "__main__":
    sys.exit(main())
