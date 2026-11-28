# MSL 4.1 texture checklist

The denominator counts each distinct published overload and each indexed restriction once. A GPU match covers the linked call with its tested inputs. An acceptance match covers the specified allow/reject cases. Tested includes recorded differences and compile-only results. Each engine has its own evidence. [Scope, oracle and reproduction](README.md)

| Engine | Inventory | Matched | Tested | Differences | Compile only | Untested |
|---|---|---:|---:|---:|---:|---:|
| Python reference | Overloads | 63/668 (9.43%) | 63/668 (9.43%) | 0 | 0 | 605 |
| Python reference | Restrictions | 25/147 (17.01%) | 25/147 (17.01%) | 0 | 0 | 122 |
| Python reference | All entries | 88/815 (10.80%) | 88/815 (10.80%) | 0 | 0 | 727 |
| Native Clang | Overloads | 12/668 (1.80%) | 13/668 (1.95%) | 0 | 1 | 655 |
| Native Clang | Restrictions | 16/147 (10.88%) | 16/147 (10.88%) | 0 | 0 | 131 |
| Native Clang | All entries | 28/815 (3.44%) | 29/815 (3.56%) | 0 | 1 | 786 |

## Restrictions and specified behavior

| Rule | § and PDF page | Requirement | Python reference | Native Clang |
|---|---|---|---|---|
| `texture-header` | 6.13 [p. 237](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=237) | The texture API is available through the metal_texture header. | [Acceptance match](header.metal#L1) | [Acceptance match](header.metal#L1) |
| `read-return` | 6.13 [p. 237, 241](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=237) | A color read returns four components of the texture element type. A depth read returns a scalar. | Untested | Untested |
| `sample-access` | 6.13 [p. 238](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=238) | Sampling requires sample access. | [Acceptance match](probe.metal#L13) | [Acceptance match](probe.metal#L13) |
| `sample-compare-access` | 6.13 [p. 238](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=238) | Comparison sampling requires sample access. | Untested | Untested |
| `gather-access` | 6.13 [p. 238](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=238) | Gathering requires sample access. | [Acceptance match](probe.metal#L19) | [Acceptance match](probe.metal#L19) |
| `gather-compare-access` | 6.13 [p. 238](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=238) | Comparison gathering requires sample access. | Untested | Untested |
| `read-access` | 6.13 [p. 238](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=238) | Read accepts sample, read and read_write access. Write-only access excludes reading. | [Acceptance match](probe.metal#L15) | [Acceptance match](probe.metal#L15) |
| `write-access` | 6.13 [p. 238](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=238) | Write accepts write and read_write access. Sample-only and read-only access exclude writing. | [Acceptance match](probe.metal#L17) | [Acceptance match](probe.metal#L17) |
| `sample-compare-depth` | 6.13 [p. 238](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=238) | Comparison sampling takes a depth texture. | Untested | Untested |
| `gather-compare-depth` | 6.13 [p. 238](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=238) | Comparison gathering takes a depth texture. | Untested | Untested |
| `compare-sampler` | 6.13 [p. 238](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=238) | The sampler's compare_func selects the comparison for sample_compare and gather_compare. | Untested | Untested |
| `width-result` | 6.13 [p. 238](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=238) | The width query gives the selected mip's width. | [GPU match](../../../../tests/Textures.metal#L11) | [GPU match](../../../../tests/Multisample.metal#L8) |
| `height-result` | 6.13 [p. 238](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=238) | The height query gives the selected mip's height. | [GPU match](../../../../tests/Textures.metal#L11) | [GPU match](../../../../tests/Multisample.metal#L9) |
| `mip-count-result` | 6.13 [p. 238](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=238) | The mip-count query reports the texture's number of mip levels, subject to the documented 1D exceptions. | [GPU match](../../../../tests/Textures.metal#L11) | Untested |
| `array-count-result` | 6.13 [p. 238](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=238) | The array-size query reports the number of array slices. | [GPU match](../../../../tests/Textures.metal#L17) | [GPU match](../../../../tests/Multisample.metal#L10) |
| `texture-coherence` | 6.13 [p. 238](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=238) | Texture coherence begins in MSL 3.2. Section 2.9 defines the coherence modes. | Untested | Untested |
| `sample-offset-shapes` | 6.13 [p. 238](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=238) | Sampling, gather and their depth-comparison variants admit offsets on the listed 2D, 2D-array and 3D shapes. The receiver-specific signatures specify which operations exist. | Untested | Untested |
| `sample-offset-order` | 6.13 [p. 238](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=238) | Sampling adds the integer texel offset before each fetch. | Untested | Untested |
| `sample-offset-limits` | 6.13 [p. 238](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=238) | Each sampling or gather offset component lies in the inclusive interval [-8, 7]. | Untested | Untested |
| `sample-offset-default` | 6.13 [p. 238](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=238) | Omitting the texture sampling or gather offset selects zero displacement. | [GPU match](../../../../tests/TextureSampling.metal#L6) | [GPU match](../../../../tests/TextureSampling.metal#L6) |
| `lod-option-shapes` | 6.13 [p. 238, 239](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=238) | LOD options apply to 2D, 2D array, 3D, cube and cube array sampling, and their listed depth counterparts. The dimensional gradient constructor follows the receiver. | Untested | Untested |
| `lod-level` | 6.13 [p. 238](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=238) | An explicit level selects the requested mip level. | [GPU match](../../../../tests/Textures.metal#L15) | Untested |
| `lod-bias` | 6.13 [p. 239](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=239) | Bias modifies the mip level the sampler would otherwise choose. | Untested | Untested |
| `lod-gradient` | 6.13 [p. 239](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=239) | Explicit x and y coordinate derivatives supply the sampling gradients. | Untested | Untested |
| `lod-min-version` | 6.13 [p. 239](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=239) | The minimum-LOD option starts at MSL 2.2. | Untested | Untested |
| `lod-min-clamp` | 6.13 [p. 239](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=239) | A minimum LOD restricts the lowest accessible mip during sampling. | [GPU match](../../../../tests/TextureMipClamp.metal#L8) | Untested |
| `lod-range` | 6.13 [p. 239](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=239) | From MSL 2.2 the sampler can clamp against both endpoints, or only a lower endpoint with min_lod_clamp. | Untested | Untested |
| `legacy-compare-options` | 6.13, 6.13.10, 6.13.11, 6.13.14, 6.13.15 [p. 239, 271, 275, 280, 283](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=239) | The general paragraph limits comparison sampling, bias and gradients through macOS MSL 2.2 and requires a constant-zero LOD. The individual depth sections qualify this wording. Apple silicon lifts the historical restrictions from 2.3. | Untested | Untested |
| `implicit-lod-fragment` | 6.13 [p. 239](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=239) | A fragment sample or comparison sample with implicit LOD uses texture-coordinate derivatives. | Untested | Untested |
| `implicit-lod-other-stage` | 6.13 [p. 239](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=239) | Outside fragment execution, a sample or comparison sample without explicit LOD or gradients uses level zero. | Untested | Untested |
| `gather-lod-other-stage` | 6.13 [p. 239](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=239) | Outside fragment execution, gather and gather_compare use level zero. | [GPU match](../../../../tests/TextureSampling.metal#L6) | [GPU match](../../../../tests/TextureSampling.metal#L6) |
| `gather-footprint` | 6.13 [p. 239](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=239) | Gather returns the four contributing bilinear texels at half-texel displacements around the query. | [GPU match](../../../../tests/TextureSampling.metal#L6) | [GPU match](../../../../tests/TextureSampling.metal#L6) |
| `gather-order` | 6.13 [p. 239](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=239) | Gather and gather_compare map the four neighbors counterclockwise into x, y, z, w, starting lower-left. | [GPU match](../../../../tests/TextureSampling.metal#L6) | [GPU match](../../../../tests/TextureSampling.metal#L6) |
| `gather-channel` | 6.13.3, 6.13.4, 6.13.6, 6.13.7 [p. 249, 254, 262, 265](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=249) | Color gather selects x, y, z or w. The default selected component is x. | [GPU match](../../../../tests/TextureSampling.metal#L7) | [GPU match](../../../../tests/TextureSampling.metal#L7) |
| `oob-coordinate` | 6.13 [p. 239](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=239) | Coordinates outside the texture qualify an access as out of bounds. | Untested | Untested |
| `oob-level` | 6.13 [p. 239](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=239) | A mip level outside the texture qualifies the access as out of bounds. | Untested | Untested |
| `oob-slice` | 6.13 [p. 239](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=239) | An invalid array index qualifies the access as out of bounds. | Untested | Untested |
| `oob-face` | 6.13 [p. 239](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=239) | An invalid cube face qualifies the access as out of bounds. | Untested | Untested |
| `oob-sample` | 6.13 [p. 239](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=239) | An invalid multisample index qualifies the access as out of bounds. | Untested | Untested |
| `oob-write` | 6.13 [p. 239](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=239) | An out-of-bounds texture write has no effect. | Untested | Untested |
| `oob-read-present` | 6.13 [p. 239](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=239) | An out-of-bounds read yields zero for components present in the format. | Untested | Untested |
| `oob-read-absent` | 6.13 [p. 240](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=240) | An out-of-bounds read uses the format defaults for missing components. | Untested | Untested |
| `missing-nonalpha` | 6.13 [p. 240](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=240) | A missing color component other than alpha defaults to zero. | Untested | Untested |
| `missing-alpha-integer` | 6.13 [p. 240](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=240) | A missing alpha channel in an integer format defaults to integer one. | Untested | Untested |
| `missing-alpha-float` | 6.13 [p. 240](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=240) | A missing alpha channel in a floating-point or normalized format defaults to floating-point one. | Untested | Untested |
| `depth-stencil-unspecified` | 6.13 [p. 240](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=240) | Unspecified channels of depth or stencil formats have undefined defaults. No exact value can serve as an oracle. | Untested | Untested |
| `legacy-write-lod` | 6.13, 6.13.3, 6.13.4, 6.13.5, 6.13.6, 6.13.7 [p. 240, 248, 253, 258, 262, 266](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=240) | Through MSL 2.2 on macOS, texture writes require zero LOD. The dimensional subsections specify a constant. Apple silicon permits other levels from 2.3. | Untested | Untested |
| `edge-availability` | 6.13 [p. 238, 240](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=238) | MSL 4.1 introduces sampler-based edge clamping, integer-coordinate offset reads and multipixel reads. | Untested | Untested |
| `edge-order` | 6.13 [p. 240](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=240) | For read, sparse_read, block_read and sparse_block_read, add any offset before clamping an out-of-bounds coordinate to the edge. | Untested | Untested |
| `edge-targets` | 6.13 [p. 240](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=240) | The edge mode applies to texture coordinates across texture shapes. Face, array slice and mip inputs retain their own bounds. | Untested | Untested |
| `read-offset-shapes` | 6.13 [p. 240](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=240) | Offsets on reads are available for 2D, 2D array, 3D, depth 2D and depth 2D array. Other receiver signatures omit this parameter. | Untested | Untested |
| `read-offset-limits` | 6.13 [p. 240](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=240) | The inclusive range per integer read offset component is [-8, 7]. | Untested | Untested |
| `read-offset-default` | 6.13 [p. 240](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=240) | The default offset of a sampler-based integer-coordinate read is zero. | Untested | Untested |
| `atomic-offset` | 6.13, 6.13.3, 6.13.4, 6.13.5 [p. 240, 250, 251, 252, 255, 256, 257, 259, 260](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=240) | The listed offset atomics add the integer offset to the addressed texel. Their explicit offset parameter is required as printed. | Untested | Untested |
| `sparse-macos` | 6.13 [p. 240](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=240) | The macOS language floor for sparse texture operations is 2.3. | Untested | Untested |
| `sparse-ios` | 6.13 [p. 240](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=240) | The iOS language floor for sparse texture operations is 2.2. | Untested | Untested |
| `sparse-ipad-vision` | 6.13 [p. 240](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=240) | Section 6.13 lists sparse texture support for iPadOS and visionOS. Receiver availability may further constrain it. | Untested | Untested |
| `sparse-value` | 6.13 [p. 240, 241](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=240) | Sparse color operations return a value together with residency. value() retrieves the color or depth payload. | Untested | Untested |
| `sparse-residency` | 6.13 [p. 240, 241](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=240) | Residency is false if any texel touched by the operation is unmapped. resident() exposes this flag. | Untested | Untested |
| `sparse-min-lod` | 6.13 [p. 241](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=241) | A sparse sampler can set its minimum accessible mip with min_lod_clamp. | Untested | Untested |
| `sparse-result-shape` | 6.13 [p. 241](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=241) | A sparse color return carries a four-lane vector for color or a single element for a scalar depth return, as indicated by the overload. | Untested | Untested |
| `ulong-vector-since` | 6.13 [p. 241](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=241) | The four-lane unsigned-long texture value is specified from MSL 3.1. | Untested | Untested |
| `ulong-sampling` | 6.13 [p. 241](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=241) | A texture with unsigned-long elements cannot be sampled. | Untested | Untested |
| `atomic-version` | 6.13 [p. 238, 241](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=238) | MSL 3.1 introduces atomics on 1D, 1D array, 2D, 2D array, 3D and texture-buffer receivers. | Untested | Untested |
| `atomic-cube-version` | 6.13, 6.13.6, 6.13.7 [p. 238, 264, 267, 268](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=238) | Cube and cube-array atomics start at MSL 4.0. | Untested | Untested |
| `atomic-hardware` | 6.13 [p. 238](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=238) | Texture atomic availability also depends on the GPU family in Apple's Metal Feature Set Tables. | Untested | Untested |
| `atomic-integer-family` | 6.13 [p. 238, 241](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=238) | For int and uint texels the operation families include load, store, exchange, weak compare-exchange and the seven fetch operations. | Untested | Untested |
| `atomic-ulong-family` | 6.13 [p. 238, 241](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=238) | For ulong texels the listed operations are non-fetching min and max. | Untested | Untested |
| `atomic-format-int` | 6.13 [p. 241](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=241) | 32-bit integer texture atomics require one of the R32 integer formats, with the signedness appropriate to the element type. | Untested | Untested |
| `atomic-format-ulong` | 6.13 [p. 241](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=241) | Unsigned-long texture atomics require the two-channel RG32Uint pixel format. | Untested | Untested |
| `atomic-semantics` | 6.13 [p. 241](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=241) | Section 6.16 supplies the atomic semantics referenced by the texture functions. Testing one operation demonstrates only that instance. | Untested | Untested |
| `lod-query-availability` | 6.13, 6.13.3, 6.13.4, 6.13.5, 6.13.6, 6.13.7, 6.13.10, 6.13.11, 6.13.14, 6.13.15 [p. 242, 250, 255, 259, 263, 267, 274, 278, 282, 286](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=242) | LOD simulation begins in macOS MSL 2.2 and iOS/iPadOS MSL 2.3. It is also listed for visionOS. The dimensional sections identify the methods. | Untested | Untested |
| `lod-query-unclamped` | 6.13 [p. 242](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=242) | The unclamped LOD calculation ignores sampler parameters. | Untested | Untested |
| `lod-query-fraction` | 6.13 [p. 242](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=242) | The fractional LOD gives mip blending weights even with nearest mip selection. | Untested | Untested |
| `lod-query-mip-count` | 6.13 [p. 242](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=242) | The clamped LOD remains inside the texture mip range. | Untested | Untested |
| `lod-query-sampler-clamp` | 6.13 [p. 242](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=242) | The clamped LOD respects the sampler's minimum and maximum LOD. | Untested | Untested |
| `lod-query-anisotropy` | 6.13 [p. 242](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=242) | The clamped result does not exceed the sampler's maximum anisotropy value as specified. | Untested | Untested |
| `lod-query-stage` | 6.13 [p. 242](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=242) | LOD simulation is defined in a fragment function or a function it calls. Other call paths have undefined behavior. | Untested | Untested |
| `block-version` | 6.13 [p. 242](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=242) | Multipixel reads begin in MSL 4.1 on all listed platforms. | Untested | Untested |
| `block-template` | 6.13 [p. 242](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=242) | W and H are compile-time integer template parameters of the ordinary and sparse block reads. | Untested | Untested |
| `block-payload` | 6.13 [p. 242](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=242) | A block read returns W times H colors. The value accessor selects a pixel using compile-time X and Y. | Untested | Untested |
| `block-sparse-payload` | 6.13 [p. 242, 243](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=242) | A sparse block exposes a color and an independent residency flag for each selected pixel. | Untested | Untested |
| `block-sparse-residency` | 6.13 [p. 242](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=242) | The sparse block's resident<X,Y>() returns false for an unmapped pixel at that position. | Untested | Untested |
| `block-shape-exclusions` | 6.13 [p. 243](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=243) | Table 6.22 excludes 3D and multisampled receivers and limits legal W/H pairs for the receivers it lists. | Untested | Untested |
| `one-no-mips` | 6.13.1 [p. 243, 244](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=243) | The 1D texture has no mipmap chain. | Untested | Untested |
| `one-read-lod` | 6.13.1 [p. 243, 244](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=243) | The unfiltered 1D read and sparse read require LOD zero. | Untested | Untested |
| `one-write-lod` | 6.13.1 [p. 243](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=243) | A 1D texture write requires LOD zero. | Untested | Untested |
| `one-width-lod` | 6.13.1 [p. 244](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=244) | The 1D width query requires level zero. | Untested | Untested |
| `one-mip-count` | 6.13.1 [p. 244](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=244) | The specification gives zero as the 1D get_num_mip_levels result. | Untested | Untested |
| `one-sparse-apple` | 6.13.1 [p. 244](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=244) | Apple silicon does not support sparse 1D textures. | Untested | Untested |
| `one-array-no-mips` | 6.13.2 [p. 245, 246](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=245) | The 1D array texture has no mipmap chain. | Untested | Untested |
| `one-array-read-lod` | 6.13.2 [p. 245, 246](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=245) | The ordinary unfiltered and sparse 1D-array reads require a constant zero LOD. | Untested | Untested |
| `one-array-write-lod` | 6.13.2 [p. 246](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=246) | A 1D-array write requires a constant zero LOD. | Untested | Untested |
| `one-array-width-lod` | 6.13.2 [p. 246](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=246) | The width query for a 1D array requires a constant zero LOD. | Untested | Untested |
| `one-array-mip-count` | 6.13.2 [p. 246](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=246) | The specification gives zero as the 1D-array get_num_mip_levels result. | Untested | Untested |
| `one-array-sparse-apple` | 6.13.2 [p. 246](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=246) | Apple silicon does not support sparse 1D texture arrays. | Untested | Untested |
| `ms-programmed-positions` | 6.13.8 [p. 269](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=269) | A read with a sample index returns the sample at its programmed sample position when the render pass uses custom sample positions. | Untested | Untested |
| `ms-array-platform` | 6.13.9, 6.13.13 [p. 270, 279](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=270) | Color and depth 2D multisample arrays require macOS MSL 2.0 or iOS/iPadOS MSL 2.3. The specification also lists visionOS. | Untested | Untested |
| `depth-compare-type` | 6.13.10, 6.13.11, 6.13.14, 6.13.15 [p. 271, 272, 275, 280, 281, 283, 284](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=271) | The element type for depth comparison sampling and gathering must be float. | Untested | Untested |
| `depth-compare-outcome` | 6.13.10 [p. 271, 272](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=271) | A passing per-texel comparison yields one. A failing comparison yields zero. | [GPU match](../../../../tests/Depth.metal#L11) | Untested |
| `depth-compare-filter` | 6.13.10 [p. 271](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=271) | Sampling blends per-texel comparison outcomes using the selected filtering, yielding a value in [0, 1]. | Untested | Untested |
| `depth-gather-comparisons` | 6.13.10, 6.13.11, 6.13.14, 6.13.15 [p. 272, 275, 281, 284](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=272) | A comparison gather returns the individual comparison outcomes of four neighbors as a float vector. | Untested | Untested |
| `legacy-depth2d-lod` | 6.13.10 [p. 271](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=271) | The 2D depth subsection excludes the level and minimum-clamp options and requires constant-zero LOD through macOS MSL 2.2. Apple silicon lifts the restriction from 2.3. The cube-depth text lists a different historical rule. | Untested | Untested |
| `depth-array-compare-level` | 6.13.11 [p. 275](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=275) | The 2D depth-array comparison list includes the level option. | Untested | Untested |
| `depth-array-compare-bias` | 6.13.11 [p. 275](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=275) | Comparison bias is listed for all iOS versions and Apple-silicon macOS from MSL 2.3. | Untested | Untested |
| `depth-array-compare-gradient` | 6.13.11 [p. 275](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=275) | Comparison gradients are listed for all iOS versions and Apple-silicon macOS from MSL 2.3. | Untested | Untested |
| `depth-array-min-clamp` | 6.13.11 [p. 275](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=275) | The MSL 2.2 minimum-clamp entry lists both a zero constraint and an any-value allowance for iOS and Apple-silicon macOS from 2.3. Preserve the platform qualification when testing. | Untested | Untested |
| `legacy-depthcube-lod` | 6.13.14, 6.13.15 [p. 280, 283](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=280) | The cube depth sections list level and minimum clamp through macOS MSL 2.2, with level fixed at constant zero. Apple silicon lifts this LOD restriction from 2.3. | Untested | Untested |
| `buffer-version` | 6.13.16 [p. 286](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=286) | Texture buffers and their base methods start in MSL 2.1 on all listed platforms. | Untested | Untested |
| `buffer-size` | 6.13.16 [p. 288](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=288) | get_width on a texture buffer returns its element count. | Untested | Untested |
| `fence-version` | 6.13.17 [p. 288](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=288) | The texture fence is available from MSL 1.2. | Untested | Untested |
| `fence-access` | 6.13.17 [p. 288](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=288) | Fence is available on texture types capable of read_write access, including texture buffers. | Untested | Untested |
| `fence-visibility` | 6.13.17 [p. 288](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=288) | A thread's fence makes its preceding texture writes visible to its own later reads of that texture. | [GPU match](../../../../tests/TextureSampling.metal#L11) | [GPU match](../../../../tests/TextureSampling.metal#L11) |
| `null-version` | 6.13.18 [p. 288, 289](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=288) | Base null-texture predicates begin in MSL 1.2. | Untested | Untested |
| `null-ms-array-platform` | 6.13.18 [p. 289](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=289) | For the color multisample array the null predicate requires macOS MSL 2.0 or iOS MSL 2.3. | Untested | Untested |
| `null-depth-ms-array-platform` | 6.13.13, 6.13.18 [p. 279, 289](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=279) | The null-overload comment limits the multisampled depth array predicate to macOS from MSL 2.0, while the receiver subsection also lists iOS/iPadOS and visionOS. Track receiver and predicate availability separately. | Untested | Untested |
| `null-predicate-true` | 6.13.18 [p. 289](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=289) | The predicate returns true for a null texture. | Untested | Untested |
| `null-predicate-false` | 6.13.18 [p. 289](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=289) | The predicate returns false for a bound non-null texture. | Untested | Untested |
| `null-member-undefined` | 6.13.18 [p. 289](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=289) | Member calls on a null texture have undefined behavior. The free null predicate has defined results. | Untested | Untested |
| `vector-float` | 6.13 [p. 241](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=241) | With float elements the Tv shorthand denotes float4. | Untested | Untested |
| `vector-half` | 6.13 [p. 241](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=241) | With half elements the Tv shorthand denotes half4. | Untested | Untested |
| `vector-int` | 6.13 [p. 241](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=241) | With int elements the Tv shorthand denotes int4. | Untested | Untested |
| `vector-uint` | 6.13 [p. 241](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=241) | With uint elements the Tv shorthand denotes uint4. | [GPU match](../../../../tests/Textures.metal#L12) | [GPU match](../../../../tests/Multisample.metal#L13) |
| `vector-short` | 6.13 [p. 241](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=241) | With short elements the Tv shorthand denotes short4. | Untested | Untested |
| `vector-ushort` | 6.13 [p. 241](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=241) | With ushort elements the Tv shorthand denotes ushort4. | Untested | Untested |
| `vector-ulong` | 6.13 [p. 241](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=241) | With ulong elements the Tv shorthand denotes ulong4 from MSL 3.1. | Untested | Untested |
| `block-dimensions-texture1d` | 6.13 [p. 243](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=243) | Table 6.22 permits only 2 by 1 for texture1d block reads. | Untested | Untested |
| `block-dimensions-texture1d_array` | 6.13 [p. 243](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=243) | Table 6.22 permits only 2 by 1 for texture1d_array block reads. | Untested | Untested |
| `block-dimensions-texture2d` | 6.13 [p. 243](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=243) | Table 6.22 permits 2 by 1 or 1 by 2 for texture2d block reads. | Untested | Untested |
| `block-dimensions-texture2d_array` | 6.13 [p. 243](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=243) | Table 6.22 permits 2 by 1 or 1 by 2 for texture2d_array block reads. | Untested | Untested |
| `block-dimensions-texturecube` | 6.13 [p. 243](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=243) | Table 6.22 permits 2 by 1 or 1 by 2 for texturecube block reads. | Untested | Untested |
| `block-dimensions-texturecube_array` | 6.13 [p. 243](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=243) | Table 6.22 permits 2 by 1 or 1 by 2 for texturecube_array block reads. | Untested | Untested |
| `block-dimensions-depth2d` | 6.13 [p. 243](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=243) | Table 6.22 permits 2 by 1 or 1 by 2 for depth2d block reads. | Untested | Untested |
| `block-dimensions-depth2d_array` | 6.13 [p. 243](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=243) | Table 6.22 permits 2 by 1 or 1 by 2 for depth2d_array block reads. | Untested | Untested |
| `block-dimensions-depthcube` | 6.13 [p. 243](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=243) | Table 6.22 permits 2 by 1 or 1 by 2 for depthcube block reads. | Untested | Untested |
| `block-dimensions-depthcube_array` | 6.13 [p. 243](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=243) | Table 6.22 permits 2 by 1 or 1 by 2 for depthcube_array block reads. | Untested | Untested |
| `block-dimensions-texture_buffer` | 6.13 [p. 243](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=243) | Table 6.22 permits only 2 by 1 for texture_buffer block reads. The receiver subsection does not print a corresponding prototype. | Untested | Untested |
| `cube-face-0` | 6.13.6 [p. 261](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=261) | Face index 0 selects the +X side of the cube in Table 6.23. | Untested | Untested |
| `cube-face-1` | 6.13.6 [p. 262](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=262) | Face index 1 selects the -X side of the cube in Table 6.23. | [GPU match](../../../../tests/TextureShapes.metal#L17) | Untested |
| `cube-face-2` | 6.13.6 [p. 262](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=262) | Face index 2 selects the +Y side of the cube in Table 6.23. | [GPU match](../../../../tests/TextureShapes.metal#L18) | Untested |
| `cube-face-3` | 6.13.6 [p. 262](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=262) | Face index 3 selects the -Y side of the cube in Table 6.23. | Untested | Untested |
| `cube-face-4` | 6.13.6 [p. 262](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=262) | Face index 4 selects the +Z side of the cube in Table 6.23. | [GPU match](../../../../tests/DepthCube.metal#L10) | Untested |
| `cube-face-5` | 6.13.6 [p. 262](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=262) | Face index 5 selects the -Z side of the cube in Table 6.23. | [GPU match](../../../../tests/TextureShapes.metal#L21) | Untested |
| `oob-classification` | 6.13 [p. 239](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=239) | Any one of the coordinate, mip, slice, face or sample bounds violations is sufficient for an out-of-bounds access, and these are the section's complete criteria. | Untested | Untested |
| `depth-result` | 6.13.5 [p. 258](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=258) | The 3D depth query reports the selected mip's depth in texels. | [GPU match](../../../../tests/TextureShapes.metal#L12) | Untested |
| `sample-count-result` | 6.13.8, 6.13.9, 6.13.12 [p. 269, 270, 278](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=269) | The sample-count query reports the number of samples in a multisampled texture where the receiver lists this query. | [GPU match](../../../../tests/Multisample.metal#L11) | [GPU match](../../../../tests/Multisample.metal#L11) |
| `atomic-offset-range` | 6.13 [p. 240](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=240) | The offset rule extends the per-component range of minus eight through seven to integer-coordinate texture atomic operations with offsets. | Untested | Untested |

## Overloads

Types, argument order, defaults, return types and qualifiers are recorded in [overloads.tsv](overloads.tsv). The availability column gives the language floor stated in §6.13. A base entry has no additional floor stated for that declaration. Receiver, platform and access restrictions above also apply.

### sparse_color

| Signature | § and PDF page | Availability | Python reference | Native Clang |
|---|---|---|---|---|
| `sparse_color.sparse_color(T,bool)` | 6.13 [p. 240](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=240) | macOS 2.3 / iOS 2.2 | Untested | Untested |
| `sparse_color.resident()` | 6.13 [p. 241](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=241) | macOS 2.3 / iOS 2.2 | Untested | Untested |
| `sparse_color.value()` | 6.13 [p. 241](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=241) | macOS 2.3 / iOS 2.2 | Untested | Untested |

### block_color

| Signature | § and PDF page | Availability | Python reference | Native Clang |
|---|---|---|---|---|
| `block_color.value()` | 6.13 [p. 242](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=242) | 4.1 | Untested | Untested |

### sparse_block_color

| Signature | § and PDF page | Availability | Python reference | Native Clang |
|---|---|---|---|---|
| `sparse_block_color.resident()` | 6.13 [p. 242](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=242) | 4.1 | Untested | Untested |
| `sparse_block_color.value()` | 6.13 [p. 243](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=243) | 4.1 | Untested | Untested |

### texture1d

| Signature | § and PDF page | Availability | Python reference | Native Clang |
|---|---|---|---|---|
| `texture1d.sample(sampler,float)` | 6.13.1 [p. 243](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=243) | base | [GPU match](../../../../tests/TextureShapes.metal#L11) | Untested |
| `texture1d.read(uint,uint)` | 6.13.1 [p. 243](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=243) | base | Untested | Untested |
| `texture1d.read(ushort,ushort)` | 6.13.1 [p. 243](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=243) | 1.2 | [GPU match](../../../../tests/TextureShapes.metal#L10) | Untested |
| `texture1d.read(sampler,int,uint)` | 6.13.1 [p. 243](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=243) | 4.1 | Untested | Untested |
| `texture1d.write(vec4<T>,uint,uint)` | 6.13.1 [p. 243](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=243) | base | Untested | Untested |
| `texture1d.write(vec4<T>,ushort,ushort)` | 6.13.1 [p. 243](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=243) | 1.2 | Untested | Untested |
| `texture1d.get_width(uint)` | 6.13.1 [p. 244](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=244) | base | [GPU match](../../../../tests/TextureShapes.metal#L9) | Untested |
| `texture1d.get_num_mip_levels()` | 6.13.1 [p. 244](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=244) | base | Untested | Untested |
| `texture1d.sparse_sample(sampler,float)` | 6.13.1 [p. 244](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=244) | macOS 2.3 / iOS 2.2 (sparse 1D unavailable on Apple silicon) | Untested | Untested |
| `texture1d.sparse_read(ushort,ushort)` | 6.13.1 [p. 244](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=244) | macOS 2.3 / iOS 2.2 (sparse 1D unavailable on Apple silicon) | Untested | Untested |
| `texture1d.sparse_read(uint,uint)` | 6.13.1 [p. 244](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=244) | macOS 2.3 / iOS 2.2 (sparse 1D unavailable on Apple silicon) | Untested | Untested |
| `texture1d.atomic_load(uint)` | 6.13.1 [p. 244](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=244) | 3.1 | Untested | Untested |
| `texture1d.atomic_load(ushort)` | 6.13.1 [p. 244](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=244) | 3.1 | Untested | Untested |
| `texture1d.atomic_store(vec4<T>,uint)` | 6.13.1 [p. 244](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=244) | 3.1 | Untested | Untested |
| `texture1d.atomic_store(vec4<T>,ushort)` | 6.13.1 [p. 244](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=244) | 3.1 | Untested | Untested |
| `texture1d.atomic_compare_exchange_weak(uint,thread:vec4<T>*,vec4<T>)` | 6.13.1 [p. 244](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=244) | 3.1 | Untested | Untested |
| `texture1d.atomic_compare_exchange_weak(ushort,thread:vec4<T>*,vec4<T>)` | 6.13.1 [p. 244](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=244) | 3.1 | Untested | Untested |
| `texture1d.atomic_exchange(uint,vec4<T>)` | 6.13.1 [p. 245](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=245) | 3.1 | Untested | Untested |
| `texture1d.atomic_exchange(ushort,vec4<T>)` | 6.13.1 [p. 245](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=245) | 3.1 | Untested | Untested |
| `texture1d.atomic_fetch_add(uint,vec4<T>)` | 6.13.1 [p. 245](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=245) | 3.1 | Untested | Untested |
| `texture1d.atomic_fetch_and(uint,vec4<T>)` | 6.13.1 [p. 245](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=245) | 3.1 | Untested | Untested |
| `texture1d.atomic_fetch_max(uint,vec4<T>)` | 6.13.1 [p. 245](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=245) | 3.1 | Untested | Untested |
| `texture1d.atomic_fetch_min(uint,vec4<T>)` | 6.13.1 [p. 245](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=245) | 3.1 | Untested | Untested |
| `texture1d.atomic_fetch_or(uint,vec4<T>)` | 6.13.1 [p. 245](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=245) | 3.1 | Untested | Untested |
| `texture1d.atomic_fetch_sub(uint,vec4<T>)` | 6.13.1 [p. 245](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=245) | 3.1 | Untested | Untested |
| `texture1d.atomic_fetch_xor(uint,vec4<T>)` | 6.13.1 [p. 245](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=245) | 3.1 | Untested | Untested |
| `texture1d.atomic_fetch_add(ushort,vec4<T>)` | 6.13.1 [p. 245](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=245) | 3.1 | Untested | Untested |
| `texture1d.atomic_fetch_and(ushort,vec4<T>)` | 6.13.1 [p. 245](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=245) | 3.1 | Untested | Untested |
| `texture1d.atomic_fetch_max(ushort,vec4<T>)` | 6.13.1 [p. 245](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=245) | 3.1 | Untested | Untested |
| `texture1d.atomic_fetch_min(ushort,vec4<T>)` | 6.13.1 [p. 245](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=245) | 3.1 | Untested | Untested |
| `texture1d.atomic_fetch_or(ushort,vec4<T>)` | 6.13.1 [p. 245](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=245) | 3.1 | Untested | Untested |
| `texture1d.atomic_fetch_sub(ushort,vec4<T>)` | 6.13.1 [p. 245](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=245) | 3.1 | Untested | Untested |
| `texture1d.atomic_fetch_xor(ushort,vec4<T>)` | 6.13.1 [p. 245](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=245) | 3.1 | Untested | Untested |
| `texture1d.atomic_min(uint,ulong4)` | 6.13.1 [p. 245](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=245) | 3.1 | Untested | Untested |
| `texture1d.atomic_min(ushort,ulong4)` | 6.13.1 [p. 245](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=245) | 3.1 | Untested | Untested |
| `texture1d.atomic_max(uint,ulong4)` | 6.13.1 [p. 245](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=245) | 3.1 | Untested | Untested |
| `texture1d.atomic_max(ushort,ulong4)` | 6.13.1 [p. 245](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=245) | 3.1 | Untested | Untested |
| `texture1d.block_read(sampler,int,uint)` | 6.13.1 [p. 245](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=245) | 4.1 | Untested | Untested |

### texture1d_array

| Signature | § and PDF page | Availability | Python reference | Native Clang |
|---|---|---|---|---|
| `texture1d_array.sample(sampler,float,uint)` | 6.13.2 [p. 245](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=245) | base | Untested | Untested |
| `texture1d_array.read(uint,uint,uint)` | 6.13.2 [p. 245](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=245) | base | Untested | Untested |
| `texture1d_array.read(ushort,ushort,ushort)` | 6.13.2 [p. 245](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=245) | 1.2 | Untested | Untested |
| `texture1d_array.read(sampler,int,uint,uint)` | 6.13.2 [p. 246](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=246) | 4.1 | Untested | Untested |
| `texture1d_array.write(vec4<T>,uint,uint,uint)` | 6.13.2 [p. 246](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=246) | base | Untested | Untested |
| `texture1d_array.write(vec4<T>,ushort,ushort,ushort)` | 6.13.2 [p. 246](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=246) | 1.2 | Untested | Untested |
| `texture1d_array.get_width(uint)` | 6.13.2 [p. 246](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=246) | base | Untested | Untested |
| `texture1d_array.get_array_size()` | 6.13.2 [p. 246](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=246) | base | Untested | Untested |
| `texture1d_array.get_num_mip_levels()` | 6.13.2 [p. 246](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=246) | base | Untested | Untested |
| `texture1d_array.sparse_sample(sampler,float,uint)` | 6.13.2 [p. 246](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=246) | macOS 2.3 / iOS 2.2 (sparse 1D unavailable on Apple silicon) | Untested | Untested |
| `texture1d_array.sparse_read(ushort,ushort,ushort)` | 6.13.2 [p. 246](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=246) | macOS 2.3 / iOS 2.2 (sparse 1D unavailable on Apple silicon) | Untested | Untested |
| `texture1d_array.sparse_read(uint,uint,uint)` | 6.13.2 [p. 246](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=246) | macOS 2.3 / iOS 2.2 (sparse 1D unavailable on Apple silicon) | Untested | Untested |
| `texture1d_array.atomic_load(uint,uint)` | 6.13.2 [p. 247](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=247) | 3.1 | Untested | Untested |
| `texture1d_array.atomic_load(ushort,ushort)` | 6.13.2 [p. 247](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=247) | 3.1 | Untested | Untested |
| `texture1d_array.atomic_store(vec4<T>,uint,uint)` | 6.13.2 [p. 247](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=247) | 3.1 | Untested | Untested |
| `texture1d_array.atomic_store(vec4<T>,ushort,ushort)` | 6.13.2 [p. 247](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=247) | 3.1 | Untested | Untested |
| `texture1d_array.atomic_compare_exchange_weak(uint,uint,thread:vec4<T>*,vec4<T>)` | 6.13.2 [p. 247](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=247) | 3.1 | Untested | Untested |
| `texture1d_array.atomic_compare_exchange_weak(ushort,ushort,thread:vec4<T>*,vec4<T>)` | 6.13.2 [p. 247](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=247) | 3.1 | Untested | Untested |
| `texture1d_array.atomic_exchange(uint,uint,vec4<T>)` | 6.13.2 [p. 247](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=247) | 3.1 | Untested | Untested |
| `texture1d_array.atomic_exchange(ushort,ushort,vec4<T>)` | 6.13.2 [p. 247](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=247) | 3.1 | Untested | Untested |
| `texture1d_array.atomic_fetch_add(uint,uint,vec4<T>)` | 6.13.2 [p. 247](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=247) | 3.1 | Untested | Untested |
| `texture1d_array.atomic_fetch_and(uint,uint,vec4<T>)` | 6.13.2 [p. 247](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=247) | 3.1 | Untested | Untested |
| `texture1d_array.atomic_fetch_max(uint,uint,vec4<T>)` | 6.13.2 [p. 247](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=247) | 3.1 | Untested | Untested |
| `texture1d_array.atomic_fetch_min(uint,uint,vec4<T>)` | 6.13.2 [p. 247](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=247) | 3.1 | Untested | Untested |
| `texture1d_array.atomic_fetch_or(uint,uint,vec4<T>)` | 6.13.2 [p. 247](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=247) | 3.1 | Untested | Untested |
| `texture1d_array.atomic_fetch_sub(uint,uint,vec4<T>)` | 6.13.2 [p. 247](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=247) | 3.1 | Untested | Untested |
| `texture1d_array.atomic_fetch_xor(uint,uint,vec4<T>)` | 6.13.2 [p. 247](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=247) | 3.1 | Untested | Untested |
| `texture1d_array.atomic_fetch_add(ushort,ushort,vec4<T>)` | 6.13.2 [p. 247](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=247) | 3.1 | Untested | Untested |
| `texture1d_array.atomic_fetch_and(ushort,ushort,vec4<T>)` | 6.13.2 [p. 247](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=247) | 3.1 | Untested | Untested |
| `texture1d_array.atomic_fetch_max(ushort,ushort,vec4<T>)` | 6.13.2 [p. 247](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=247) | 3.1 | Untested | Untested |
| `texture1d_array.atomic_fetch_min(ushort,ushort,vec4<T>)` | 6.13.2 [p. 247](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=247) | 3.1 | Untested | Untested |
| `texture1d_array.atomic_fetch_or(ushort,ushort,vec4<T>)` | 6.13.2 [p. 247](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=247) | 3.1 | Untested | Untested |
| `texture1d_array.atomic_fetch_sub(ushort,ushort,vec4<T>)` | 6.13.2 [p. 247](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=247) | 3.1 | Untested | Untested |
| `texture1d_array.atomic_fetch_xor(ushort,ushort,vec4<T>)` | 6.13.2 [p. 247](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=247) | 3.1 | Untested | Untested |
| `texture1d_array.atomic_min(uint,uint,ulong4)` | 6.13.2 [p. 247](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=247) | 3.1 | Untested | Untested |
| `texture1d_array.atomic_min(ushort,ushort,ulong4)` | 6.13.2 [p. 247](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=247) | 3.1 | Untested | Untested |
| `texture1d_array.atomic_max(uint,uint,ulong4)` | 6.13.2 [p. 247](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=247) | 3.1 | Untested | Untested |
| `texture1d_array.atomic_max(ushort,ushort,ulong4)` | 6.13.2 [p. 247](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=247) | 3.1 | Untested | Untested |
| `texture1d_array.block_read(sampler,int,uint,uint)` | 6.13.2 [p. 247](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=247) | 4.1 | Untested | Untested |

### sampling option

| Signature | § and PDF page | Availability | Python reference | Native Clang |
|---|---|---|---|---|
| `sampling option.bias(float)` | 6.13.3, 6.13.4, 6.13.5, 6.13.6, 6.13.7, 6.13.10, 6.13.11, 6.13.14, 6.13.15 [p. 248, 253, 257, 261, 265, 270, 274, 280, 283](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=248) | base | [GPU match](../../../../tests/TextureMipClamp.metal#L9) | Untested |
| `sampling option.level(float)` | 6.13.3, 6.13.4, 6.13.5, 6.13.6, 6.13.7, 6.13.10, 6.13.11, 6.13.14, 6.13.15 [p. 248, 253, 257, 261, 265, 270, 274, 280, 283](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=248) | base | [GPU match](../../../../tests/Textures.metal#L15) | Untested |
| `sampling option.gradient2d(float2,float2)` | 6.13.3, 6.13.4, 6.13.10, 6.13.11 [p. 248, 253, 271, 274](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=248) | base | [GPU match](../../../../tests/Depth.metal#L9) | Untested |
| `sampling option.min_lod_clamp(float)` | 6.13.3, 6.13.4, 6.13.5, 6.13.6, 6.13.7, 6.13.10, 6.13.11, 6.13.14, 6.13.15 [p. 248, 253, 257, 261, 265, 271, 274, 280, 283](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=248) | 2.2 | [GPU match](../../../../tests/TextureMipClamp.metal#L8) | Untested |
| `sampling option.gradient3d(float3,float3)` | 6.13.5 [p. 257](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=257) | base | [GPU match](../../../../tests/TextureShapes.metal#L15) | Untested |
| `sampling option.gradientcube(float3,float3)` | 6.13.6, 6.13.7, 6.13.14, 6.13.15 [p. 261, 265, 280, 283](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=261) | base | [GPU match](../../../../tests/TextureShapes.metal#L18) | Untested |

### texture2d

| Signature | § and PDF page | Availability | Python reference | Native Clang |
|---|---|---|---|---|
| `texture2d.sample(sampler,float2,int2)` | 6.13.3 [p. 248](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=248) | base | [GPU match](../../../../tests/upstream/spirv-cross/reference/shaders-msl/frag/sample-depth-separate-image-sampler.frag#L46) | [Compile only](probe.metal#L13) |
| `texture2d.sample(sampler,float2,bias,int2)` | 6.13.3 [p. 248](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=248) | base | Untested | Untested |
| `texture2d.sample(sampler,float2,level,int2)` | 6.13.3 [p. 248](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=248) | base | [GPU match](../../../../tests/ResourceArrays.metal#L14) | Untested |
| `texture2d.sample(sampler,float2,gradient2d,int2)` | 6.13.3 [p. 248](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=248) | base | Untested | Untested |
| `texture2d.sample(sampler,float2,min_lod_clamp,int2)` | 6.13.3 [p. 248](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=248) | 2.2 | [GPU match](../../../../tests/TextureMipClamp.metal#L8) | Untested |
| `texture2d.sample(sampler,float2,bias,min_lod_clamp,int2)` | 6.13.3 [p. 248](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=248) | 2.2 | [GPU match](../../../../tests/TextureMipClamp.metal#L9) | Untested |
| `texture2d.sample(sampler,float2,gradient2d,min_lod_clamp,int2)` | 6.13.3 [p. 248](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=248) | 2.2 | [GPU match](../../../../tests/TextureMipClamp.metal#L10) | Untested |
| `texture2d.read(uint2,uint)` | 6.13.3 [p. 248](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=248) | base | [GPU match](../../../../tests/Textures.metal#L12) | [GPU match](../../../../tests/TextureSampling.metal#L11) |
| `texture2d.read(ushort2,ushort)` | 6.13.3 [p. 248](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=248) | 1.2 | Untested | Untested |
| `texture2d.read(sampler,int2,int2,uint)` | 6.13.3 [p. 248](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=248) | 4.1 | Untested | Untested |
| `texture2d.write(vec4<T>,uint2,uint)` | 6.13.3 [p. 248](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=248) | base | [GPU match](../../../../tests/Textures.metal#L13) | [GPU match](../../../../tests/TextureSampling.metal#L9) |
| `texture2d.write(vec4<T>,ushort2,ushort)` | 6.13.3 [p. 248](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=248) | 1.2 | Untested | Untested |
| `texture2d.gather(sampler,float2,int2,component)` | 6.13.3 [p. 249](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=249) | base | [GPU match](../../../../tests/TextureSampling.metal#L6) | [GPU match](../../../../tests/TextureSampling.metal#L6) |
| `texture2d.get_width(uint)` | 6.13.3 [p. 249](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=249) | base | [GPU match](../../../../tests/Textures.metal#L11) | Untested |
| `texture2d.get_height(uint)` | 6.13.3 [p. 249](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=249) | base | [GPU match](../../../../tests/Textures.metal#L11) | Untested |
| `texture2d.get_num_mip_levels()` | 6.13.3 [p. 249](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=249) | base | [GPU match](../../../../tests/Textures.metal#L11) | Untested |
| `texture2d.sparse_sample(sampler,float2,int2)` | 6.13.3 [p. 249](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=249) | macOS 2.3 / iOS 2.2 | Untested | Untested |
| `texture2d.sparse_sample(sampler,float2,bias,int2)` | 6.13.3 [p. 249](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=249) | macOS 2.3 / iOS 2.2 | Untested | Untested |
| `texture2d.sparse_sample(sampler,float2,level,int2)` | 6.13.3 [p. 249](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=249) | macOS 2.3 / iOS 2.2 | Untested | Untested |
| `texture2d.sparse_sample(sampler,float2,min_lod_clamp,int2)` | 6.13.3 [p. 249](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=249) | macOS 2.3 / iOS 2.2 | Untested | Untested |
| `texture2d.sparse_sample(sampler,float2,bias,min_lod_clamp,int2)` | 6.13.3 [p. 249](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=249) | macOS 2.3 / iOS 2.2 | Untested | Untested |
| `texture2d.sparse_sample(sampler,float2,gradient2d,int2)` | 6.13.3 [p. 249](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=249) | macOS 2.3 / iOS 2.2 | Untested | Untested |
| `texture2d.sparse_sample(sampler,float2,gradient2d,min_lod_clamp,int2)` | 6.13.3 [p. 249](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=249) | macOS 2.3 / iOS 2.2 | Untested | Untested |
| `texture2d.sparse_read(ushort2,ushort)` | 6.13.3 [p. 250](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=250) | macOS 2.3 / iOS 2.2 | Untested | Untested |
| `texture2d.sparse_read(uint2,uint)` | 6.13.3 [p. 250](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=250) | macOS 2.3 / iOS 2.2 | Untested | Untested |
| `texture2d.sparse_read(sampler,int2,int2,uint)` | 6.13.3 [p. 250](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=250) | 4.1 | Untested | Untested |
| `texture2d.sparse_gather(sampler,float2,int2,component)` | 6.13.3 [p. 250](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=250) | macOS 2.3 / iOS 2.2 | Untested | Untested |
| `texture2d.calculate_clamped_lod(sampler,float2)` | 6.13.3 [p. 250](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=250) | macOS 2.2 / iOS 2.3 | Untested | Untested |
| `texture2d.calculate_unclamped_lod(sampler,float2)` | 6.13.3 [p. 250](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=250) | macOS 2.2 / iOS 2.3 | Untested | Untested |
| `texture2d.atomic_load(uint2)` | 6.13.3 [p. 250](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=250) | 3.1 | Untested | Untested |
| `texture2d.atomic_load(ushort2)` | 6.13.3 [p. 250](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=250) | 3.1 | Untested | Untested |
| `texture2d.atomic_load(int2,int2)` | 6.13.3 [p. 250](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=250) | 4.1 | Untested | Untested |
| `texture2d.atomic_store(vec4<T>,uint2)` | 6.13.3 [p. 250](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=250) | 3.1 | Untested | Untested |
| `texture2d.atomic_store(vec4<T>,ushort2)` | 6.13.3 [p. 250](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=250) | 3.1 | Untested | Untested |
| `texture2d.atomic_store(vec4<T>,int2,int2)` | 6.13.3 [p. 251](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=251) | 4.1 | Untested | Untested |
| `texture2d.atomic_compare_exchange_weak(uint2,thread:vec4<T>*,vec4<T>)` | 6.13.3 [p. 251](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=251) | 3.1 | [GPU match](../../../../tests/TextureAtomics.metal#L12) | Untested |
| `texture2d.atomic_compare_exchange_weak(ushort2,thread:vec4<T>*,vec4<T>)` | 6.13.3 [p. 251](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=251) | 3.1 | Untested | Untested |
| `texture2d.atomic_compare_exchange_weak(int2,int2,thread:vec4<T>*,vec4<T>)` | 6.13.3 [p. 251](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=251) | 4.1 | Untested | Untested |
| `texture2d.atomic_exchange(uint2,vec4<T>)` | 6.13.3 [p. 251](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=251) | 3.1 | Untested | Untested |
| `texture2d.atomic_exchange(ushort2,vec4<T>)` | 6.13.3 [p. 251](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=251) | 3.1 | Untested | Untested |
| `texture2d.atomic_exchange(int2,int2,vec4<T>)` | 6.13.3 [p. 251](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=251) | 4.1 | Untested | Untested |
| `texture2d.atomic_fetch_add(uint2,vec4<T>)` | 6.13.3 [p. 251](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=251) | 3.1 | [GPU match](../../../../tests/TextureAtomics.metal#L9) | Untested |
| `texture2d.atomic_fetch_and(uint2,vec4<T>)` | 6.13.3 [p. 251](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=251) | 3.1 | Untested | Untested |
| `texture2d.atomic_fetch_max(uint2,vec4<T>)` | 6.13.3 [p. 251](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=251) | 3.1 | [GPU match](../../../../tests/TextureAtomics.metal#L15) | Untested |
| `texture2d.atomic_fetch_min(uint2,vec4<T>)` | 6.13.3 [p. 251](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=251) | 3.1 | Untested | Untested |
| `texture2d.atomic_fetch_or(uint2,vec4<T>)` | 6.13.3 [p. 251](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=251) | 3.1 | [GPU match](../../../../tests/TextureAtomics.metal#L10) | Untested |
| `texture2d.atomic_fetch_sub(uint2,vec4<T>)` | 6.13.3 [p. 251](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=251) | 3.1 | Untested | Untested |
| `texture2d.atomic_fetch_xor(uint2,vec4<T>)` | 6.13.3 [p. 251](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=251) | 3.1 | Untested | Untested |
| `texture2d.atomic_fetch_add(ushort2,vec4<T>)` | 6.13.3 [p. 251](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=251) | 3.1 | Untested | Untested |
| `texture2d.atomic_fetch_and(ushort2,vec4<T>)` | 6.13.3 [p. 251](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=251) | 3.1 | Untested | Untested |
| `texture2d.atomic_fetch_max(ushort2,vec4<T>)` | 6.13.3 [p. 251](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=251) | 3.1 | Untested | Untested |
| `texture2d.atomic_fetch_min(ushort2,vec4<T>)` | 6.13.3 [p. 251](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=251) | 3.1 | Untested | Untested |
| `texture2d.atomic_fetch_or(ushort2,vec4<T>)` | 6.13.3 [p. 251](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=251) | 3.1 | Untested | Untested |
| `texture2d.atomic_fetch_sub(ushort2,vec4<T>)` | 6.13.3 [p. 251](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=251) | 3.1 | Untested | Untested |
| `texture2d.atomic_fetch_xor(ushort2,vec4<T>)` | 6.13.3 [p. 251](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=251) | 3.1 | Untested | Untested |
| `texture2d.atomic_fetch_add(int2,int2,vec4<T>)` | 6.13.3 [p. 251](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=251) | 4.1 | Untested | Untested |
| `texture2d.atomic_fetch_and(int2,int2,vec4<T>)` | 6.13.3 [p. 251](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=251) | 4.1 | Untested | Untested |
| `texture2d.atomic_fetch_max(int2,int2,vec4<T>)` | 6.13.3 [p. 251](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=251) | 4.1 | Untested | Untested |
| `texture2d.atomic_fetch_min(int2,int2,vec4<T>)` | 6.13.3 [p. 251](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=251) | 4.1 | Untested | Untested |
| `texture2d.atomic_fetch_or(int2,int2,vec4<T>)` | 6.13.3 [p. 251](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=251) | 4.1 | Untested | Untested |
| `texture2d.atomic_fetch_sub(int2,int2,vec4<T>)` | 6.13.3 [p. 251](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=251) | 4.1 | Untested | Untested |
| `texture2d.atomic_fetch_xor(int2,int2,vec4<T>)` | 6.13.3 [p. 251](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=251) | 4.1 | Untested | Untested |
| `texture2d.atomic_min(uint2,ulong4)` | 6.13.3 [p. 251](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=251) | 3.1 | Untested | Untested |
| `texture2d.atomic_min(ushort2,ulong4)` | 6.13.3 [p. 251](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=251) | 3.1 | Untested | Untested |
| `texture2d.atomic_max(uint2,ulong4)` | 6.13.3 [p. 251](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=251) | 3.1 | Untested | Untested |
| `texture2d.atomic_max(ushort2,ulong4)` | 6.13.3 [p. 252](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=252) | 3.1 | Untested | Untested |
| `texture2d.atomic_min(int2,int2,ulong4)` | 6.13.3 [p. 252](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=252) | 4.1 | Untested | Untested |
| `texture2d.atomic_max(int2,int2,ulong4)` | 6.13.3 [p. 252](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=252) | 4.1 | Untested | Untested |
| `texture2d.block_read(sampler,int2,int2,uint)` | 6.13.3 [p. 252](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=252) | 4.1 | Untested | Untested |
| `texture2d.sparse_block_read(sampler,int2,int2,uint)` | 6.13.3 [p. 252](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=252) | 4.1 | Untested | Untested |

### texture2d_array

| Signature | § and PDF page | Availability | Python reference | Native Clang |
|---|---|---|---|---|
| `texture2d_array.sample(sampler,float2,uint,int2)` | 6.13.4 [p. 253](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=253) | base | Untested | Untested |
| `texture2d_array.sample(sampler,float2,uint,bias,int2)` | 6.13.4 [p. 253](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=253) | base | Untested | Untested |
| `texture2d_array.sample(sampler,float2,uint,level,int2)` | 6.13.4 [p. 253](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=253) | base | [GPU match](../../../../tests/Textures.metal#L15) | Untested |
| `texture2d_array.sample(sampler,float2,uint,gradient2d,int2)` | 6.13.4 [p. 253](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=253) | base | Untested | Untested |
| `texture2d_array.sample(sampler,float2,uint,min_lod_clamp,int2)` | 6.13.4 [p. 253](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=253) | 2.2 | Untested | Untested |
| `texture2d_array.sample(sampler,float2,uint,bias,min_lod_clamp,int2)` | 6.13.4 [p. 253](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=253) | 2.2 | Untested | Untested |
| `texture2d_array.sample(sampler,float2,uint,gradient2d,min_lod_clamp,int2)` | 6.13.4 [p. 253](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=253) | 2.2 | Untested | Untested |
| `texture2d_array.read(uint2,uint,uint)` | 6.13.4 [p. 253](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=253) | base | [GPU match](../../../../tests/Textures.metal#L16) | Untested |
| `texture2d_array.read(ushort2,ushort,ushort)` | 6.13.4 [p. 253](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=253) | 1.2 | Untested | Untested |
| `texture2d_array.read(sampler,int2,uint,int2,uint)` | 6.13.4 [p. 253](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=253) | 4.1 | Untested | Untested |
| `texture2d_array.write(vec4<T>,uint2,uint,uint)` | 6.13.4 [p. 253](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=253) | base | [GPU match](../../../../tests/Textures.metal#L17) | Untested |
| `texture2d_array.write(vec4<T>,ushort2,ushort,ushort)` | 6.13.4 [p. 253](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=253) | 1.2 | Untested | Untested |
| `texture2d_array.gather(sampler,float2,uint,int2,component)` | 6.13.4 [p. 254](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=254) | base | [GPU match](../../../../tests/upstream/spirv-cross/reference/shaders-msl/frag/gather-const-offsets.frag#L115) | Untested |
| `texture2d_array.get_width(uint)` | 6.13.4 [p. 254](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=254) | base | Untested | Untested |
| `texture2d_array.get_height(uint)` | 6.13.4 [p. 254](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=254) | base | Untested | Untested |
| `texture2d_array.get_array_size()` | 6.13.4 [p. 254](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=254) | base | [GPU match](../../../../tests/Textures.metal#L17) | Untested |
| `texture2d_array.get_num_mip_levels()` | 6.13.4 [p. 254](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=254) | base | Untested | Untested |
| `texture2d_array.sparse_sample(sampler,float2,uint,int2)` | 6.13.4 [p. 254](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=254) | macOS 2.3 / iOS 2.2 | Untested | Untested |
| `texture2d_array.sparse_sample(sampler,float2,uint,bias,int2)` | 6.13.4 [p. 254](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=254) | macOS 2.3 / iOS 2.2 | Untested | Untested |
| `texture2d_array.sparse_sample(sampler,float2,uint,level,int2)` | 6.13.4 [p. 254](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=254) | macOS 2.3 / iOS 2.2 | Untested | Untested |
| `texture2d_array.sparse_sample(sampler,float2,uint,min_lod_clamp,int2)` | 6.13.4 [p. 254](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=254) | macOS 2.3 / iOS 2.2 | Untested | Untested |
| `texture2d_array.sparse_sample(sampler,float2,uint,bias,min_lod_clamp,int2)` | 6.13.4 [p. 254](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=254) | macOS 2.3 / iOS 2.2 | Untested | Untested |
| `texture2d_array.sparse_sample(sampler,float2,uint,gradient2d,int2)` | 6.13.4 [p. 254](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=254) | macOS 2.3 / iOS 2.2 | Untested | Untested |
| `texture2d_array.sparse_sample(sampler,float2,uint,gradient2d,min_lod_clamp,int2)` | 6.13.4 [p. 254](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=254) | macOS 2.3 / iOS 2.2 | Untested | Untested |
| `texture2d_array.sparse_read(ushort2,ushort,ushort)` | 6.13.4 [p. 255](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=255) | macOS 2.3 / iOS 2.2 | Untested | Untested |
| `texture2d_array.sparse_read(uint2,uint,uint)` | 6.13.4 [p. 255](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=255) | macOS 2.3 / iOS 2.2 | Untested | Untested |
| `texture2d_array.sparse_read(sampler,int2,uint,int2,uint)` | 6.13.4 [p. 255](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=255) | 4.1 | Untested | Untested |
| `texture2d_array.sparse_gather(sampler,float2,uint,int2,component)` | 6.13.4 [p. 255](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=255) | macOS 2.3 / iOS 2.2 | Untested | Untested |
| `texture2d_array.calculate_clamped_lod(sampler,float2)` | 6.13.4 [p. 255](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=255) | macOS 2.2 / iOS 2.3 | Untested | Untested |
| `texture2d_array.calculate_unclamped_lod(sampler,float2)` | 6.13.4 [p. 255](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=255) | macOS 2.2 / iOS 2.3 | Untested | Untested |
| `texture2d_array.atomic_load(uint2,uint)` | 6.13.4 [p. 255](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=255) | 3.1 | Untested | Untested |
| `texture2d_array.atomic_load(ushort2,ushort)` | 6.13.4 [p. 255](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=255) | 3.1 | Untested | Untested |
| `texture2d_array.atomic_load(int2,uint,int2)` | 6.13.4 [p. 255](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=255) | 4.1 | Untested | Untested |
| `texture2d_array.atomic_store(vec4<T>,uint2,uint)` | 6.13.4 [p. 255](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=255) | 3.1 | Untested | Untested |
| `texture2d_array.atomic_store(vec4<T>,ushort2,ushort)` | 6.13.4 [p. 255](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=255) | 3.1 | Untested | Untested |
| `texture2d_array.atomic_store(vec4<T>,int2,uint,int2)` | 6.13.4 [p. 255](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=255) | 4.1 | Untested | Untested |
| `texture2d_array.atomic_compare_exchange_weak(uint2,uint,thread:vec4<T>*,vec4<T>)` | 6.13.4 [p. 256](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=256) | 3.1 | Untested | Untested |
| `texture2d_array.atomic_compare_exchange_weak(ushort2,ushort,thread:vec4<T>*,vec4<T>)` | 6.13.4 [p. 256](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=256) | 3.1 | Untested | Untested |
| `texture2d_array.atomic_compare_exchange_weak(int2,uint,int2,thread:vec4<T>*,vec4<T>)` | 6.13.4 [p. 256](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=256) | 4.1 | Untested | Untested |
| `texture2d_array.atomic_exchange(uint2,uint,vec4<T>)` | 6.13.4 [p. 256](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=256) | 3.1 | Untested | Untested |
| `texture2d_array.atomic_exchange(ushort2,ushort,vec4<T>)` | 6.13.4 [p. 256](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=256) | 3.1 | Untested | Untested |
| `texture2d_array.atomic_exchange(int2,uint,int2,vec4<T>)` | 6.13.4 [p. 256](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=256) | 4.1 | Untested | Untested |
| `texture2d_array.atomic_fetch_add(uint2,uint,vec4<T>)` | 6.13.4 [p. 256](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=256) | 3.1 | [GPU match](../../../../tests/TextureAtomics.metal#L17) | Untested |
| `texture2d_array.atomic_fetch_and(uint2,uint,vec4<T>)` | 6.13.4 [p. 256](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=256) | 3.1 | Untested | Untested |
| `texture2d_array.atomic_fetch_max(uint2,uint,vec4<T>)` | 6.13.4 [p. 256](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=256) | 3.1 | Untested | Untested |
| `texture2d_array.atomic_fetch_min(uint2,uint,vec4<T>)` | 6.13.4 [p. 256](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=256) | 3.1 | [GPU match](../../../../tests/TextureAtomics.metal#L16) | Untested |
| `texture2d_array.atomic_fetch_or(uint2,uint,vec4<T>)` | 6.13.4 [p. 256](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=256) | 3.1 | Untested | Untested |
| `texture2d_array.atomic_fetch_sub(uint2,uint,vec4<T>)` | 6.13.4 [p. 256](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=256) | 3.1 | Untested | Untested |
| `texture2d_array.atomic_fetch_xor(uint2,uint,vec4<T>)` | 6.13.4 [p. 256](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=256) | 3.1 | Untested | Untested |
| `texture2d_array.atomic_fetch_add(ushort2,ushort,vec4<T>)` | 6.13.4 [p. 256](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=256) | 3.1 | Untested | Untested |
| `texture2d_array.atomic_fetch_and(ushort2,ushort,vec4<T>)` | 6.13.4 [p. 256](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=256) | 3.1 | Untested | Untested |
| `texture2d_array.atomic_fetch_max(ushort2,ushort,vec4<T>)` | 6.13.4 [p. 256](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=256) | 3.1 | Untested | Untested |
| `texture2d_array.atomic_fetch_min(ushort2,ushort,vec4<T>)` | 6.13.4 [p. 256](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=256) | 3.1 | Untested | Untested |
| `texture2d_array.atomic_fetch_or(ushort2,ushort,vec4<T>)` | 6.13.4 [p. 256](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=256) | 3.1 | Untested | Untested |
| `texture2d_array.atomic_fetch_sub(ushort2,ushort,vec4<T>)` | 6.13.4 [p. 256](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=256) | 3.1 | Untested | Untested |
| `texture2d_array.atomic_fetch_xor(ushort2,ushort,vec4<T>)` | 6.13.4 [p. 256](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=256) | 3.1 | Untested | Untested |
| `texture2d_array.atomic_fetch_add(int2,uint,int2,vec4<T>)` | 6.13.4 [p. 256](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=256) | 4.1 | Untested | Untested |
| `texture2d_array.atomic_fetch_and(int2,uint,int2,vec4<T>)` | 6.13.4 [p. 256](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=256) | 4.1 | Untested | Untested |
| `texture2d_array.atomic_fetch_max(int2,uint,int2,vec4<T>)` | 6.13.4 [p. 256](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=256) | 4.1 | Untested | Untested |
| `texture2d_array.atomic_fetch_min(int2,uint,int2,vec4<T>)` | 6.13.4 [p. 256](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=256) | 4.1 | Untested | Untested |
| `texture2d_array.atomic_fetch_or(int2,uint,int2,vec4<T>)` | 6.13.4 [p. 256](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=256) | 4.1 | Untested | Untested |
| `texture2d_array.atomic_fetch_sub(int2,uint,int2,vec4<T>)` | 6.13.4 [p. 256](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=256) | 4.1 | Untested | Untested |
| `texture2d_array.atomic_fetch_xor(int2,uint,int2,vec4<T>)` | 6.13.4 [p. 256](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=256) | 4.1 | Untested | Untested |
| `texture2d_array.atomic_min(uint2,uint,ulong4)` | 6.13.4 [p. 257](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=257) | 3.1 | Untested | Untested |
| `texture2d_array.atomic_min(ushort2,ushort,ulong4)` | 6.13.4 [p. 257](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=257) | 3.1 | Untested | Untested |
| `texture2d_array.atomic_max(uint2,uint,ulong4)` | 6.13.4 [p. 257](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=257) | 3.1 | Untested | Untested |
| `texture2d_array.atomic_max(ushort2,ushort,ulong4)` | 6.13.4 [p. 257](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=257) | 3.1 | Untested | Untested |
| `texture2d_array.atomic_min(int2,uint,int2,ulong4)` | 6.13.4 [p. 257](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=257) | 4.1 | Untested | Untested |
| `texture2d_array.atomic_max(int2,uint,int2,ulong4)` | 6.13.4 [p. 257](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=257) | 4.1 | Untested | Untested |
| `texture2d_array.block_read(sampler,int2,uint,int2,uint)` | 6.13.4 [p. 257](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=257) | 4.1 | Untested | Untested |
| `texture2d_array.sparse_block_read(sampler,int2,uint,int2,uint)` | 6.13.4 [p. 257](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=257) | 4.1 | Untested | Untested |

### texture3d

| Signature | § and PDF page | Availability | Python reference | Native Clang |
|---|---|---|---|---|
| `texture3d.sample(sampler,float3,int3)` | 6.13.5 [p. 257](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=257) | base | Untested | Untested |
| `texture3d.sample(sampler,float3,bias,int3)` | 6.13.5 [p. 258](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=258) | base | Untested | Untested |
| `texture3d.sample(sampler,float3,level,int3)` | 6.13.5 [p. 258](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=258) | base | [GPU match](../../../../tests/TextureShapes.metal#L14) | Untested |
| `texture3d.sample(sampler,float3,gradient3d,int3)` | 6.13.5 [p. 258](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=258) | base | [GPU match](../../../../tests/TextureShapes.metal#L15) | Untested |
| `texture3d.sample(sampler,float3,min_lod_clamp,int3)` | 6.13.5 [p. 258](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=258) | 2.2 | Untested | Untested |
| `texture3d.sample(sampler,float3,bias,min_lod_clamp,int3)` | 6.13.5 [p. 258](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=258) | 2.2 | Untested | Untested |
| `texture3d.sample(sampler,float3,gradient3d,min_lod_clamp,int3)` | 6.13.5 [p. 258](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=258) | 2.2 | Untested | Untested |
| `texture3d.read(uint3,uint)` | 6.13.5 [p. 258](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=258) | base | [GPU match](../../../../tests/TextureShapes.metal#L13) | Untested |
| `texture3d.read(ushort3,ushort)` | 6.13.5 [p. 258](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=258) | 1.2 | Untested | Untested |
| `texture3d.read(sampler,int3,int3,uint)` | 6.13.5 [p. 258](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=258) | 4.1 | Untested | Untested |
| `texture3d.write(vec4<T>,uint3,uint)` | 6.13.5 [p. 258](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=258) | base | Untested | Untested |
| `texture3d.write(vec4<T>,ushort3,ushort)` | 6.13.5 [p. 258](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=258) | 1.2 | Untested | Untested |
| `texture3d.get_width(uint)` | 6.13.5 [p. 258](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=258) | base | Untested | Untested |
| `texture3d.get_height(uint)` | 6.13.5 [p. 258](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=258) | base | Untested | Untested |
| `texture3d.get_depth(uint)` | 6.13.5 [p. 258](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=258) | base | [GPU match](../../../../tests/TextureShapes.metal#L12) | Untested |
| `texture3d.get_num_mip_levels()` | 6.13.5 [p. 258](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=258) | base | Untested | Untested |
| `texture3d.sparse_sample(sampler,float3,int3)` | 6.13.5 [p. 258](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=258) | macOS 2.3 / iOS 2.2 | Untested | Untested |
| `texture3d.sparse_sample(sampler,float3,bias,int3)` | 6.13.5 [p. 258](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=258) | macOS 2.3 / iOS 2.2 | Untested | Untested |
| `texture3d.sparse_sample(sampler,float3,level,int3)` | 6.13.5 [p. 258](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=258) | macOS 2.3 / iOS 2.2 | Untested | Untested |
| `texture3d.sparse_sample(sampler,float3,min_lod_clamp,int3)` | 6.13.5 [p. 259](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=259) | macOS 2.3 / iOS 2.2 | Untested | Untested |
| `texture3d.sparse_sample(sampler,float3,bias,min_lod_clamp,int3)` | 6.13.5 [p. 259](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=259) | macOS 2.3 / iOS 2.2 | Untested | Untested |
| `texture3d.sparse_sample(sampler,float3,gradient3d,int3)` | 6.13.5 [p. 259](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=259) | macOS 2.3 / iOS 2.2 | Untested | Untested |
| `texture3d.sparse_sample(sampler,float3,gradient3d,min_lod_clamp,int3)` | 6.13.5 [p. 259](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=259) | macOS 2.3 / iOS 2.2 | Untested | Untested |
| `texture3d.sparse_read(uint3,uint)` | 6.13.5 [p. 259](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=259) | macOS 2.3 / iOS 2.2 | Untested | Untested |
| `texture3d.sparse_read(ushort3,ushort)` | 6.13.5 [p. 259](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=259) | macOS 2.3 / iOS 2.2 | Untested | Untested |
| `texture3d.sparse_read(sampler,int3,int3,uint)` | 6.13.5 [p. 259](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=259) | 4.1 | Untested | Untested |
| `texture3d.calculate_clamped_lod(sampler,float3)` | 6.13.5 [p. 259](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=259) | macOS 2.2 / iOS 2.3 | Untested | Untested |
| `texture3d.calculate_unclamped_lod(sampler,float3)` | 6.13.5 [p. 259](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=259) | macOS 2.2 / iOS 2.3 | Untested | Untested |
| `texture3d.atomic_load(uint3)` | 6.13.5 [p. 259](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=259) | 3.1 | Untested | Untested |
| `texture3d.atomic_load(ushort3)` | 6.13.5 [p. 259](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=259) | 3.1 | Untested | Untested |
| `texture3d.atomic_load(int3,int3)` | 6.13.5 [p. 260](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=260) | 4.1 | Untested | Untested |
| `texture3d.atomic_store(vec4<T>,uint3)` | 6.13.5 [p. 260](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=260) | 3.1 | Untested | Untested |
| `texture3d.atomic_store(vec4<T>,ushort3)` | 6.13.5 [p. 260](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=260) | 3.1 | Untested | Untested |
| `texture3d.atomic_store(vec4<T>,int3,int3)` | 6.13.5 [p. 260](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=260) | 4.1 | Untested | Untested |
| `texture3d.atomic_compare_exchange_weak(uint3,thread:vec4<T>*,vec4<T>)` | 6.13.5 [p. 260](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=260) | 3.1 | Untested | Untested |
| `texture3d.atomic_compare_exchange_weak(ushort3,thread:vec4<T>*,vec4<T>)` | 6.13.5 [p. 260](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=260) | 3.1 | Untested | Untested |
| `texture3d.atomic_compare_exchange_weak(int3,int3,thread:vec4<T>*,vec4<T>)` | 6.13.5 [p. 260](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=260) | 4.1 | Untested | Untested |
| `texture3d.atomic_exchange(uint3,vec4<T>)` | 6.13.5 [p. 260](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=260) | 3.1 | Untested | Untested |
| `texture3d.atomic_exchange(ushort3,vec4<T>)` | 6.13.5 [p. 260](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=260) | 3.1 | Untested | Untested |
| `texture3d.atomic_exchange(int3,int3,vec4<T>)` | 6.13.5 [p. 260](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=260) | 4.1 | Untested | Untested |
| `texture3d.atomic_fetch_add(uint3,vec4<T>)` | 6.13.5 [p. 260](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=260) | 3.1 | Untested | Untested |
| `texture3d.atomic_fetch_and(uint3,vec4<T>)` | 6.13.5 [p. 260](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=260) | 3.1 | Untested | Untested |
| `texture3d.atomic_fetch_max(uint3,vec4<T>)` | 6.13.5 [p. 260](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=260) | 3.1 | Untested | Untested |
| `texture3d.atomic_fetch_min(uint3,vec4<T>)` | 6.13.5 [p. 260](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=260) | 3.1 | Untested | Untested |
| `texture3d.atomic_fetch_or(uint3,vec4<T>)` | 6.13.5 [p. 260](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=260) | 3.1 | Untested | Untested |
| `texture3d.atomic_fetch_sub(uint3,vec4<T>)` | 6.13.5 [p. 260](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=260) | 3.1 | Untested | Untested |
| `texture3d.atomic_fetch_xor(uint3,vec4<T>)` | 6.13.5 [p. 260](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=260) | 3.1 | Untested | Untested |
| `texture3d.atomic_fetch_add(ushort3,vec4<T>)` | 6.13.5 [p. 260](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=260) | 3.1 | Untested | Untested |
| `texture3d.atomic_fetch_and(ushort3,vec4<T>)` | 6.13.5 [p. 260](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=260) | 3.1 | Untested | Untested |
| `texture3d.atomic_fetch_max(ushort3,vec4<T>)` | 6.13.5 [p. 260](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=260) | 3.1 | Untested | Untested |
| `texture3d.atomic_fetch_min(ushort3,vec4<T>)` | 6.13.5 [p. 260](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=260) | 3.1 | Untested | Untested |
| `texture3d.atomic_fetch_or(ushort3,vec4<T>)` | 6.13.5 [p. 260](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=260) | 3.1 | Untested | Untested |
| `texture3d.atomic_fetch_sub(ushort3,vec4<T>)` | 6.13.5 [p. 260](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=260) | 3.1 | Untested | Untested |
| `texture3d.atomic_fetch_xor(ushort3,vec4<T>)` | 6.13.5 [p. 260](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=260) | 3.1 | Untested | Untested |
| `texture3d.atomic_fetch_add(int3,int3,vec4<T>)` | 6.13.5 [p. 261](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=261) | 4.1 | Untested | Untested |
| `texture3d.atomic_fetch_and(int3,int3,vec4<T>)` | 6.13.5 [p. 261](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=261) | 4.1 | Untested | Untested |
| `texture3d.atomic_fetch_max(int3,int3,vec4<T>)` | 6.13.5 [p. 261](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=261) | 4.1 | Untested | Untested |
| `texture3d.atomic_fetch_min(int3,int3,vec4<T>)` | 6.13.5 [p. 261](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=261) | 4.1 | Untested | Untested |
| `texture3d.atomic_fetch_or(int3,int3,vec4<T>)` | 6.13.5 [p. 261](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=261) | 4.1 | Untested | Untested |
| `texture3d.atomic_fetch_sub(int3,int3,vec4<T>)` | 6.13.5 [p. 261](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=261) | 4.1 | Untested | Untested |
| `texture3d.atomic_fetch_xor(int3,int3,vec4<T>)` | 6.13.5 [p. 261](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=261) | 4.1 | Untested | Untested |
| `texture3d.atomic_min(uint3,ulong4)` | 6.13.5 [p. 261](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=261) | 3.1 | Untested | Untested |
| `texture3d.atomic_min(ushort3,ulong4)` | 6.13.5 [p. 261](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=261) | 3.1 | Untested | Untested |
| `texture3d.atomic_max(uint3,ulong4)` | 6.13.5 [p. 261](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=261) | 3.1 | Untested | Untested |
| `texture3d.atomic_max(ushort3,ulong4)` | 6.13.5 [p. 261](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=261) | 3.1 | Untested | Untested |
| `texture3d.atomic_min(int3,int3,ulong4)` | 6.13.5 [p. 261](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=261) | 4.1 | Untested | Untested |
| `texture3d.atomic_max(int3,int3,ulong4)` | 6.13.5 [p. 261](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=261) | 4.1 | Untested | Untested |

### texturecube

| Signature | § and PDF page | Availability | Python reference | Native Clang |
|---|---|---|---|---|
| `texturecube.sample(sampler,float3)` | 6.13.6 [p. 261](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=261) | base | Untested | Untested |
| `texturecube.sample(sampler,float3,bias)` | 6.13.6 [p. 261](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=261) | base | Untested | Untested |
| `texturecube.sample(sampler,float3,level)` | 6.13.6 [p. 261](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=261) | base | [GPU match](../../../../tests/TextureShapes.metal#L17) | Untested |
| `texturecube.sample(sampler,float3,gradientcube)` | 6.13.6 [p. 261](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=261) | base | [GPU match](../../../../tests/TextureShapes.metal#L18) | Untested |
| `texturecube.sample(sampler,float3,min_lod_clamp)` | 6.13.6 [p. 261](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=261) | 2.2 | Untested | Untested |
| `texturecube.sample(sampler,float3,bias,min_lod_clamp)` | 6.13.6 [p. 261](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=261) | 2.2 | Untested | Untested |
| `texturecube.sample(sampler,float3,gradientcube,min_lod_clamp)` | 6.13.6 [p. 261](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=261) | 2.2 | Untested | Untested |
| `texturecube.gather(sampler,float3,component)` | 6.13.6 [p. 262](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=262) | base | Untested | Untested |
| `texturecube.read(uint2,uint,uint)` | 6.13.6 [p. 262](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=262) | base | Untested | Untested |
| `texturecube.read(ushort2,ushort,ushort)` | 6.13.6 [p. 262](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=262) | 1.2 | Untested | Untested |
| `texturecube.read(sampler,int2,uint,uint)` | 6.13.6 [p. 262](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=262) | 4.1 | Untested | Untested |
| `texturecube.write(vec4<T>,uint2,uint,uint)` | 6.13.6 [p. 262](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=262) | base | Untested | Untested |
| `texturecube.write(vec4<T>,ushort2,ushort,ushort)` | 6.13.6 [p. 262](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=262) | 1.2 | Untested | Untested |
| `texturecube.get_width(uint)` | 6.13.6 [p. 262](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=262) | base | [GPU match](../../../../tests/TextureShapes.metal#L16) | Untested |
| `texturecube.get_height(uint)` | 6.13.6 [p. 262](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=262) | base | Untested | Untested |
| `texturecube.get_num_mip_levels()` | 6.13.6 [p. 262](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=262) | base | Untested | Untested |
| `texturecube.sparse_sample(sampler,float3)` | 6.13.6 [p. 263](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=263) | macOS 2.3 / iOS 2.2 | Untested | Untested |
| `texturecube.sparse_sample(sampler,float3,bias)` | 6.13.6 [p. 263](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=263) | macOS 2.3 / iOS 2.2 | Untested | Untested |
| `texturecube.sparse_sample(sampler,float3,level)` | 6.13.6 [p. 263](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=263) | macOS 2.3 / iOS 2.2 | Untested | Untested |
| `texturecube.sparse_sample(sampler,float3,min_lod_clamp)` | 6.13.6 [p. 263](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=263) | macOS 2.3 / iOS 2.2 | Untested | Untested |
| `texturecube.sparse_sample(sampler,float3,bias,min_lod_clamp)` | 6.13.6 [p. 263](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=263) | macOS 2.3 / iOS 2.2 | Untested | Untested |
| `texturecube.sparse_sample(sampler,float3,gradientcube)` | 6.13.6 [p. 263](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=263) | macOS 2.3 / iOS 2.2 | Untested | Untested |
| `texturecube.sparse_sample(sampler,float3,gradientcube,min_lod_clamp)` | 6.13.6 [p. 263](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=263) | macOS 2.3 / iOS 2.2 | Untested | Untested |
| `texturecube.sparse_read(ushort2,ushort,ushort)` | 6.13.6 [p. 263](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=263) | macOS 2.3 / iOS 2.2 | Untested | Untested |
| `texturecube.sparse_read(uint2,uint,uint)` | 6.13.6 [p. 263](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=263) | macOS 2.3 / iOS 2.2 | Untested | Untested |
| `texturecube.sparse_read(sampler,int2,uint,uint)` | 6.13.6 [p. 263](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=263) | 4.1 | Untested | Untested |
| `texturecube.sparse_gather(sampler,float3,component)` | 6.13.6 [p. 263](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=263) | macOS 2.3 / iOS 2.2 | Untested | Untested |
| `texturecube.calculate_clamped_lod(sampler,float3)` | 6.13.6 [p. 263](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=263) | macOS 2.2 / iOS 2.3 | Untested | Untested |
| `texturecube.calculate_unclamped_lod(sampler,float3)` | 6.13.6 [p. 263](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=263) | macOS 2.2 / iOS 2.3 | Untested | Untested |
| `texturecube.atomic_load(uint2,uint)` | 6.13.6 [p. 264](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=264) | 4.0 | Untested | Untested |
| `texturecube.atomic_load(ushort2,ushort)` | 6.13.6 [p. 264](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=264) | 4.0 | Untested | Untested |
| `texturecube.atomic_store(vec4<T>,uint2,uint)` | 6.13.6 [p. 264](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=264) | 4.0 | Untested | Untested |
| `texturecube.atomic_store(vec4<T>,ushort2,ushort)` | 6.13.6 [p. 264](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=264) | 4.0 | Untested | Untested |
| `texturecube.atomic_compare_exchange_weak(uint2,uint,thread:vec4<T>*,vec4<T>)` | 6.13.6 [p. 264](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=264) | 4.0 | Untested | Untested |
| `texturecube.atomic_compare_exchange_weak(ushort2,ushort,thread:vec4<T>*,vec4<T>)` | 6.13.6 [p. 264](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=264) | 4.0 | Untested | Untested |
| `texturecube.atomic_exchange(uint2,uint,vec4<T>)` | 6.13.6 [p. 264](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=264) | 4.0 | Untested | Untested |
| `texturecube.atomic_exchange(ushort2,ushort,vec4<T>)` | 6.13.6 [p. 264](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=264) | 4.0 | Untested | Untested |
| `texturecube.atomic_fetch_add(uint2,uint,vec4<T>)` | 6.13.6 [p. 264](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=264) | 4.0 | Untested | Untested |
| `texturecube.atomic_fetch_and(uint2,uint,vec4<T>)` | 6.13.6 [p. 264](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=264) | 4.0 | Untested | Untested |
| `texturecube.atomic_fetch_max(uint2,uint,vec4<T>)` | 6.13.6 [p. 264](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=264) | 4.0 | Untested | Untested |
| `texturecube.atomic_fetch_min(uint2,uint,vec4<T>)` | 6.13.6 [p. 264](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=264) | 4.0 | Untested | Untested |
| `texturecube.atomic_fetch_or(uint2,uint,vec4<T>)` | 6.13.6 [p. 264](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=264) | 4.0 | Untested | Untested |
| `texturecube.atomic_fetch_sub(uint2,uint,vec4<T>)` | 6.13.6 [p. 264](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=264) | 4.0 | Untested | Untested |
| `texturecube.atomic_fetch_xor(uint2,uint,vec4<T>)` | 6.13.6 [p. 264](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=264) | 4.0 | Untested | Untested |
| `texturecube.atomic_fetch_add(ushort2,ushort,vec4<T>)` | 6.13.6 [p. 264](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=264) | 4.0 | Untested | Untested |
| `texturecube.atomic_fetch_and(ushort2,ushort,vec4<T>)` | 6.13.6 [p. 264](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=264) | 4.0 | Untested | Untested |
| `texturecube.atomic_fetch_max(ushort2,ushort,vec4<T>)` | 6.13.6 [p. 264](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=264) | 4.0 | Untested | Untested |
| `texturecube.atomic_fetch_min(ushort2,ushort,vec4<T>)` | 6.13.6 [p. 264](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=264) | 4.0 | Untested | Untested |
| `texturecube.atomic_fetch_or(ushort2,ushort,vec4<T>)` | 6.13.6 [p. 264](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=264) | 4.0 | Untested | Untested |
| `texturecube.atomic_fetch_sub(ushort2,ushort,vec4<T>)` | 6.13.6 [p. 264](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=264) | 4.0 | Untested | Untested |
| `texturecube.atomic_fetch_xor(ushort2,ushort,vec4<T>)` | 6.13.6 [p. 264](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=264) | 4.0 | Untested | Untested |
| `texturecube.atomic_min(uint2,uint,ulong4)` | 6.13.6 [p. 264](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=264) | 4.0 | Untested | Untested |
| `texturecube.atomic_min(ushort2,ushort,ulong4)` | 6.13.6 [p. 264](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=264) | 4.0 | Untested | Untested |
| `texturecube.atomic_max(uint2,uint,ulong4)` | 6.13.6 [p. 264](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=264) | 4.0 | Untested | Untested |
| `texturecube.atomic_max(ushort2,ushort,ulong4)` | 6.13.6 [p. 264](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=264) | 4.0 | Untested | Untested |
| `texturecube.block_read(sampler,int2,uint,uint)` | 6.13.6 [p. 265](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=265) | 4.1 | Untested | Untested |
| `texturecube.sparse_block_read(sampler,int2,uint,uint)` | 6.13.6 [p. 265](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=265) | 4.1 | Untested | Untested |

### texturecube_array

| Signature | § and PDF page | Availability | Python reference | Native Clang |
|---|---|---|---|---|
| `texturecube_array.sample(sampler,float3,uint)` | 6.13.7 [p. 265](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=265) | base | Untested | Untested |
| `texturecube_array.sample(sampler,float3,uint,bias)` | 6.13.7 [p. 265](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=265) | base | Untested | Untested |
| `texturecube_array.sample(sampler,float3,uint,level)` | 6.13.7 [p. 265](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=265) | base | [GPU match](../../../../tests/TextureShapes.metal#L21) | Untested |
| `texturecube_array.sample(sampler,float3,uint,gradientcube)` | 6.13.7 [p. 265](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=265) | base | Untested | Untested |
| `texturecube_array.sample(sampler,float3,uint,min_lod_clamp)` | 6.13.7 [p. 265](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=265) | 2.2 | Untested | Untested |
| `texturecube_array.sample(sampler,float3,uint,bias,min_lod_clamp)` | 6.13.7 [p. 265](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=265) | 2.2 | Untested | Untested |
| `texturecube_array.sample(sampler,float3,uint,gradientcube,min_lod_clamp)` | 6.13.7 [p. 265](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=265) | 2.2 | Untested | Untested |
| `texturecube_array.gather(sampler,float3,uint,component)` | 6.13.7 [p. 265](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=265) | base | Untested | Untested |
| `texturecube_array.read(uint2,uint,uint,uint)` | 6.13.7 [p. 265](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=265) | base | [GPU match](../../../../tests/TextureShapes.metal#L20) | Untested |
| `texturecube_array.read(ushort2,ushort,ushort,ushort)` | 6.13.7 [p. 265](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=265) | 1.2 | Untested | Untested |
| `texturecube_array.read(sampler,int2,uint,uint,uint)` | 6.13.7 [p. 266](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=266) | 4.1 | Untested | Untested |
| `texturecube_array.write(vec4<T>,uint2,uint,uint,uint)` | 6.13.7 [p. 266](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=266) | base | [GPU match](../../../../tests/upstream/spirv-cross/reference/shaders-msl/comp/image-cube-array-load-store.comp#L12) | Untested |
| `texturecube_array.write(vec4<T>,ushort2,ushort,ushort,ushort)` | 6.13.7 [p. 266](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=266) | 1.2 | Untested | Untested |
| `texturecube_array.get_width(uint)` | 6.13.7 [p. 266](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=266) | base | Untested | Untested |
| `texturecube_array.get_height(uint)` | 6.13.7 [p. 266](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=266) | base | Untested | Untested |
| `texturecube_array.get_array_size()` | 6.13.7 [p. 266](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=266) | base | [GPU match](../../../../tests/TextureShapes.metal#L19) | Untested |
| `texturecube_array.get_num_mip_levels()` | 6.13.7 [p. 266](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=266) | base | Untested | Untested |
| `texturecube_array.sparse_sample(sampler,float3,uint)` | 6.13.7 [p. 266](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=266) | macOS 2.3 / iOS 2.2 | Untested | Untested |
| `texturecube_array.sparse_sample(sampler,float3,uint,bias)` | 6.13.7 [p. 266](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=266) | macOS 2.3 / iOS 2.2 | Untested | Untested |
| `texturecube_array.sparse_sample(sampler,float3,uint,level)` | 6.13.7 [p. 266](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=266) | macOS 2.3 / iOS 2.2 | Untested | Untested |
| `texturecube_array.sparse_sample(sampler,float3,uint,min_lod_clamp)` | 6.13.7 [p. 266](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=266) | macOS 2.3 / iOS 2.2 | Untested | Untested |
| `texturecube_array.sparse_sample(sampler,float3,uint,bias,min_lod_clamp)` | 6.13.7 [p. 266](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=266) | macOS 2.3 / iOS 2.2 | Untested | Untested |
| `texturecube_array.sparse_sample(sampler,float3,uint,gradientcube)` | 6.13.7 [p. 266](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=266) | macOS 2.3 / iOS 2.2 | Untested | Untested |
| `texturecube_array.sparse_sample(sampler,float3,uint,gradientcube,min_lod_clamp)` | 6.13.7 [p. 266](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=266) | macOS 2.3 / iOS 2.2 | Untested | Untested |
| `texturecube_array.sparse_read(ushort2,ushort,ushort,ushort)` | 6.13.7 [p. 267](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=267) | macOS 2.3 / iOS 2.2 | Untested | Untested |
| `texturecube_array.sparse_read(uint2,uint,uint,uint)` | 6.13.7 [p. 267](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=267) | macOS 2.3 / iOS 2.2 | Untested | Untested |
| `texturecube_array.sparse_read(sampler,int2,uint,uint,uint)` | 6.13.7 [p. 267](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=267) | 4.1 | Untested | Untested |
| `texturecube_array.sparse_gather(sampler,float3,uint,component)` | 6.13.7 [p. 267](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=267) | macOS 2.3 / iOS 2.2 | Untested | Untested |
| `texturecube_array.calculate_clamped_lod(sampler,float3)` | 6.13.7 [p. 267](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=267) | macOS 2.2 / iOS 2.3 | Untested | Untested |
| `texturecube_array.calculate_unclamped_lod(sampler,float3)` | 6.13.7 [p. 267](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=267) | macOS 2.2 / iOS 2.3 | Untested | Untested |
| `texturecube_array.atomic_load(uint2,uint,uint)` | 6.13.7 [p. 267](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=267) | 4.0 | Untested | Untested |
| `texturecube_array.atomic_load(ushort2,ushort,ushort)` | 6.13.7 [p. 267](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=267) | 4.0 | Untested | Untested |
| `texturecube_array.atomic_store(vec4<T>,uint2,uint,uint)` | 6.13.7 [p. 267](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=267) | 4.0 | Untested | Untested |
| `texturecube_array.atomic_store(vec4<T>,ushort2,ushort,ushort)` | 6.13.7 [p. 267](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=267) | 4.0 | Untested | Untested |
| `texturecube_array.atomic_compare_exchange_weak(uint2,uint,uint,thread:vec4<T>*,vec4<T>)` | 6.13.7 [p. 268](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=268) | 4.0 | Untested | Untested |
| `texturecube_array.atomic_compare_exchange_weak(ushort2,ushort,ushort,thread:vec4<T>*,vec4<T>)` | 6.13.7 [p. 268](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=268) | 4.0 | Untested | Untested |
| `texturecube_array.atomic_exchange(uint2,uint,uint,vec4<T>)` | 6.13.7 [p. 268](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=268) | 4.0 | Untested | Untested |
| `texturecube_array.atomic_exchange(ushort2,ushort,ushort,vec4<T>)` | 6.13.7 [p. 268](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=268) | 4.0 | Untested | Untested |
| `texturecube_array.atomic_fetch_add(uint2,uint,uint,vec4<T>)` | 6.13.7 [p. 268](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=268) | 4.0 | Untested | Untested |
| `texturecube_array.atomic_fetch_and(uint2,uint,uint,vec4<T>)` | 6.13.7 [p. 268](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=268) | 4.0 | Untested | Untested |
| `texturecube_array.atomic_fetch_max(uint2,uint,uint,vec4<T>)` | 6.13.7 [p. 268](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=268) | 4.0 | Untested | Untested |
| `texturecube_array.atomic_fetch_min(uint2,uint,uint,vec4<T>)` | 6.13.7 [p. 268](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=268) | 4.0 | Untested | Untested |
| `texturecube_array.atomic_fetch_or(uint2,uint,uint,vec4<T>)` | 6.13.7 [p. 268](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=268) | 4.0 | Untested | Untested |
| `texturecube_array.atomic_fetch_sub(uint2,uint,uint,vec4<T>)` | 6.13.7 [p. 268](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=268) | 4.0 | Untested | Untested |
| `texturecube_array.atomic_fetch_xor(uint2,uint,uint,vec4<T>)` | 6.13.7 [p. 268](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=268) | 4.0 | Untested | Untested |
| `texturecube_array.atomic_fetch_add(ushort2,ushort,ushort,vec4<T>)` | 6.13.7 [p. 268](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=268) | 4.0 | Untested | Untested |
| `texturecube_array.atomic_fetch_and(ushort2,ushort,ushort,vec4<T>)` | 6.13.7 [p. 268](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=268) | 4.0 | Untested | Untested |
| `texturecube_array.atomic_fetch_max(ushort2,ushort,ushort,vec4<T>)` | 6.13.7 [p. 268](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=268) | 4.0 | Untested | Untested |
| `texturecube_array.atomic_fetch_min(ushort2,ushort,ushort,vec4<T>)` | 6.13.7 [p. 268](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=268) | 4.0 | Untested | Untested |
| `texturecube_array.atomic_fetch_or(ushort2,ushort,ushort,vec4<T>)` | 6.13.7 [p. 268](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=268) | 4.0 | Untested | Untested |
| `texturecube_array.atomic_fetch_sub(ushort2,ushort,ushort,vec4<T>)` | 6.13.7 [p. 268](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=268) | 4.0 | Untested | Untested |
| `texturecube_array.atomic_fetch_xor(ushort2,ushort,ushort,vec4<T>)` | 6.13.7 [p. 268](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=268) | 4.0 | Untested | Untested |
| `texturecube_array.atomic_min(uint2,uint,uint,ulong4)` | 6.13.7 [p. 268](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=268) | 4.0 | Untested | Untested |
| `texturecube_array.atomic_min(ushort2,ushort,ushort,ulong4)` | 6.13.7 [p. 268](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=268) | 4.0 | Untested | Untested |
| `texturecube_array.atomic_max(uint2,uint,uint,ulong4)` | 6.13.7 [p. 268](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=268) | 4.0 | Untested | Untested |
| `texturecube_array.atomic_max(ushort2,ushort,ushort,ulong4)` | 6.13.7 [p. 268](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=268) | 4.0 | Untested | Untested |
| `texturecube_array.block_read(sampler,int2,uint,uint,uint)` | 6.13.7 [p. 268](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=268) | 4.1 | Untested | Untested |
| `texturecube_array.sparse_block_read(sampler,int2,uint,uint,uint)` | 6.13.7 [p. 269](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=269) | 4.1 | Untested | Untested |

### texture2d_ms

| Signature | § and PDF page | Availability | Python reference | Native Clang |
|---|---|---|---|---|
| `texture2d_ms.read(uint2,uint)` | 6.13.8 [p. 269](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=269) | base | [GPU match](../../../../tests/Multisample.metal#L13) | [GPU match](../../../../tests/Multisample.metal#L13) |
| `texture2d_ms.read(ushort2,ushort)` | 6.13.8 [p. 269](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=269) | 1.2 | Untested | Untested |
| `texture2d_ms.read(sampler,int2,uint)` | 6.13.8 [p. 269](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=269) | 4.1 | [GPU match](../../../../tests/MultisampleSampler.metal#L8) | [GPU match](../../../../tests/MultisampleSampler.metal#L8) |
| `texture2d_ms.get_width()` | 6.13.8 [p. 269](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=269) | base | [GPU match](../../../../tests/Multisample.metal#L8) | [GPU match](../../../../tests/Multisample.metal#L8) |
| `texture2d_ms.get_height()` | 6.13.8 [p. 269](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=269) | base | [GPU match](../../../../tests/Multisample.metal#L9) | [GPU match](../../../../tests/Multisample.metal#L9) |
| `texture2d_ms.get_num_samples()` | 6.13.8 [p. 269](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=269) | base | Untested | Untested |
| `texture2d_ms.sparse_read(ushort2,ushort)` | 6.13.8 [p. 269](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=269) | macOS 2.3 / iOS 2.2 | Untested | Untested |
| `texture2d_ms.sparse_read(uint2,uint)` | 6.13.8 [p. 269](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=269) | macOS 2.3 / iOS 2.2 | Untested | Untested |
| `texture2d_ms.sparse_read(sampler,int2,uint)` | 6.13.8 [p. 269](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=269) | 4.1 | Untested | Untested |

### texture2d_ms_array

| Signature | § and PDF page | Availability | Python reference | Native Clang |
|---|---|---|---|---|
| `texture2d_ms_array.read(uint2,uint,uint)` | 6.13.9 [p. 270](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=270) | macOS 2.0 / iOS 2.3 | [GPU match](../../../../tests/Multisample.metal#L14) | [GPU match](../../../../tests/Multisample.metal#L14) |
| `texture2d_ms_array.read(ushort2,ushort,ushort)` | 6.13.9 [p. 270](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=270) | macOS 2.0 / iOS 2.3 | Untested | Untested |
| `texture2d_ms_array.read(sampler,int2,uint,uint)` | 6.13.9 [p. 270](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=270) | 4.1 | [GPU match](../../../../tests/MultisampleSampler.metal#L10) | [GPU match](../../../../tests/MultisampleSampler.metal#L10) |
| `texture2d_ms_array.get_width()` | 6.13.9 [p. 270](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=270) | macOS 2.0 / iOS 2.3 | Untested | Untested |
| `texture2d_ms_array.get_height()` | 6.13.9 [p. 270](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=270) | macOS 2.0 / iOS 2.3 | Untested | Untested |
| `texture2d_ms_array.get_num_samples()` | 6.13.9 [p. 270](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=270) | macOS 2.0 / iOS 2.3 | [GPU match](../../../../tests/Multisample.metal#L11) | [GPU match](../../../../tests/Multisample.metal#L11) |
| `texture2d_ms_array.get_array_size()` | 6.13.9 [p. 270](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=270) | macOS 2.0 / iOS 2.3 | [GPU match](../../../../tests/Multisample.metal#L10) | [GPU match](../../../../tests/Multisample.metal#L10) |
| `texture2d_ms_array.sparse_read(ushort2,ushort,ushort)` | 6.13.9 [p. 270](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=270) | macOS 2.3 / iOS 2.3 (receiver floor) | Untested | Untested |
| `texture2d_ms_array.sparse_read(uint2,uint,uint)` | 6.13.9 [p. 270](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=270) | macOS 2.3 / iOS 2.3 (receiver floor) | Untested | Untested |
| `texture2d_ms_array.sparse_read(sampler,int2,uint,uint)` | 6.13.9 [p. 270](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=270) | 4.1 | Untested | Untested |

### depth2d

| Signature | § and PDF page | Availability | Python reference | Native Clang |
|---|---|---|---|---|
| `depth2d.sample(sampler,float2,int2)` | 6.13.10 [p. 271](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=271) | base | Untested | Untested |
| `depth2d.sample(sampler,float2,bias,int2)` | 6.13.10 [p. 271](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=271) | base | Untested | Untested |
| `depth2d.sample(sampler,float2,level,int2)` | 6.13.10 [p. 271](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=271) | base | Untested | Untested |
| `depth2d.sample(sampler,float2,gradient2d,int2)` | 6.13.10 [p. 271](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=271) | base | [GPU match](../../../../tests/Depth.metal#L10) | Untested |
| `depth2d.sample(sampler,float2,min_lod_clamp,int2)` | 6.13.10 [p. 271](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=271) | 2.2 | Untested | Untested |
| `depth2d.sample(sampler,float2,bias,min_lod_clamp,int2)` | 6.13.10 [p. 271](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=271) | 2.2 | Untested | Untested |
| `depth2d.sample(sampler,float2,gradient2d,min_lod_clamp,int2)` | 6.13.10 [p. 271](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=271) | 2.2 | Untested | Untested |
| `depth2d.sample_compare(sampler,float2,float,int2)` | 6.13.10 [p. 271](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=271) | base | [GPU match](../../../../tests/upstream/spirv-cross/reference/shaders-msl/frag/sample-depth-separate-image-sampler.frag#L40) | Untested |
| `depth2d.sample_compare(sampler,float2,float,bias,int2)` | 6.13.10 [p. 271](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=271) | base | Untested | Untested |
| `depth2d.sample_compare(sampler,float2,float,level,int2)` | 6.13.10 [p. 271](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=271) | base | [GPU match](../../../../tests/Depth.metal#L11) | Untested |
| `depth2d.sample_compare(sampler,float2,float,gradient2d,int2)` | 6.13.10 [p. 271](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=271) | base | Untested | Untested |
| `depth2d.sample_compare(sampler,float2,float,min_lod_clamp,int2)` | 6.13.10 [p. 271](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=271) | 2.2 | Untested | Untested |
| `depth2d.read(uint2,uint)` | 6.13.10 [p. 271](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=271) | base | Untested | Untested |
| `depth2d.read(ushort2,ushort)` | 6.13.10 [p. 271](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=271) | 1.2 | Untested | Untested |
| `depth2d.read(sampler,int2,int2,uint)` | 6.13.10 [p. 271](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=271) | 4.1 | Untested | Untested |
| `depth2d.gather(sampler,float2,int2)` | 6.13.10 [p. 271](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=271) | base | Untested | Untested |
| `depth2d.gather_compare(sampler,float2,float,int2)` | 6.13.10 [p. 272](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=272) | base | Untested | Untested |
| `depth2d.get_width(uint)` | 6.13.10 [p. 272](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=272) | base | Untested | Untested |
| `depth2d.get_height(uint)` | 6.13.10 [p. 272](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=272) | base | Untested | Untested |
| `depth2d.get_num_mip_levels()` | 6.13.10 [p. 272](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=272) | base | Untested | Untested |
| `depth2d.sparse_sample(sampler,float2,int2)` | 6.13.10 [p. 272](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=272) | macOS 2.3 / iOS 2.2 | Untested | Untested |
| `depth2d.sparse_sample(sampler,float2,bias,int2)` | 6.13.10 [p. 272](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=272) | macOS 2.3 / iOS 2.2 | Untested | Untested |
| `depth2d.sparse_sample(sampler,float2,level,int2)` | 6.13.10 [p. 272](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=272) | macOS 2.3 / iOS 2.2 | Untested | Untested |
| `depth2d.sparse_sample(sampler,float2,min_lod_clamp,int2)` | 6.13.10 [p. 272](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=272) | macOS 2.3 / iOS 2.2 | Untested | Untested |
| `depth2d.sparse_sample(sampler,float2,bias,min_lod_clamp,int2)` | 6.13.10 [p. 272](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=272) | macOS 2.3 / iOS 2.2 | Untested | Untested |
| `depth2d.sparse_sample(sampler,float2,gradient2d,int2)` | 6.13.10 [p. 272](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=272) | macOS 2.3 / iOS 2.2 | Untested | Untested |
| `depth2d.sparse_sample(sampler,float2,gradient2d,min_lod_clamp,int2)` | 6.13.10 [p. 272](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=272) | macOS 2.3 / iOS 2.2 | Untested | Untested |
| `depth2d.sparse_sample_compare(sampler,float2,float,int2)` | 6.13.10 [p. 273](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=273) | macOS 2.3 / iOS 2.2 | Untested | Untested |
| `depth2d.sparse_sample_compare(sampler,float2,float,bias,int2)` | 6.13.10 [p. 273](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=273) | macOS 2.3 / iOS 2.2 | Untested | Untested |
| `depth2d.sparse_sample_compare(sampler,float2,float,level,int2)` | 6.13.10 [p. 273](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=273) | macOS 2.3 / iOS 2.2 | Untested | Untested |
| `depth2d.sparse_sample_compare(sampler,float2,float,min_lod_clamp,int2)` | 6.13.10 [p. 273](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=273) | macOS 2.3 / iOS 2.2 | Untested | Untested |
| `depth2d.sparse_sample_compare(sampler,float2,float,bias,min_lod_clamp,int2)` | 6.13.10 [p. 273](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=273) | macOS 2.3 / iOS 2.2 | Untested | Untested |
| `depth2d.sparse_sample_compare(sampler,float2,float,gradient2d,int2)` | 6.13.10 [p. 273](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=273) | macOS 2.3 / iOS 2.2 | Untested | Untested |
| `depth2d.sparse_sample_compare(sampler,float2,float,gradient2d,min_lod_clamp,int2)` | 6.13.10 [p. 273](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=273) | macOS 2.3 / iOS 2.2 | Untested | Untested |
| `depth2d.sparse_read(ushort2,ushort)` | 6.13.10 [p. 273](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=273) | macOS 2.3 / iOS 2.2 | Untested | Untested |
| `depth2d.sparse_read(uint2,uint)` | 6.13.10 [p. 273](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=273) | macOS 2.3 / iOS 2.2 | Untested | Untested |
| `depth2d.sparse_read(sampler,int2,int2,uint)` | 6.13.10 [p. 273](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=273) | 4.1 | Untested | Untested |
| `depth2d.sparse_gather(sampler,float2,int2,component)` | 6.13.10 [p. 273](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=273) | macOS 2.3 / iOS 2.2 | Untested | Untested |
| `depth2d.sparse_gather_compare(sampler,float2,float,int2)` | 6.13.10 [p. 274](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=274) | macOS 2.3 / iOS 2.2 | Untested | Untested |
| `depth2d.calculate_clamped_lod(sampler,float2)` | 6.13.10 [p. 274](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=274) | macOS 2.2 / iOS 2.3 | Untested | Untested |
| `depth2d.calculate_unclamped_lod(sampler,float2)` | 6.13.10 [p. 274](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=274) | macOS 2.2 / iOS 2.3 | Untested | Untested |
| `depth2d.block_read(sampler,int2,int2,uint)` | 6.13.10 [p. 274](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=274) | 4.1 | Untested | Untested |
| `depth2d.sparse_block_read(sampler,int2,int2,uint)` | 6.13.10 [p. 274](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=274) | 4.1 | Untested | Untested |

### depth2d_array

| Signature | § and PDF page | Availability | Python reference | Native Clang |
|---|---|---|---|---|
| `depth2d_array.sample(sampler,float2,uint,int2)` | 6.13.11 [p. 274](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=274) | base | Untested | Untested |
| `depth2d_array.sample(sampler,float2,uint,bias,int2)` | 6.13.11 [p. 274](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=274) | base | Untested | Untested |
| `depth2d_array.sample(sampler,float2,uint,level,int2)` | 6.13.11 [p. 274](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=274) | base | Untested | Untested |
| `depth2d_array.sample(sampler,float2,uint,gradient2d,int2)` | 6.13.11 [p. 274](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=274) | base | Untested | Untested |
| `depth2d_array.sample(sampler,float2,uint,min_lod_clamp,int2)` | 6.13.11 [p. 274](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=274) | 2.2 | Untested | Untested |
| `depth2d_array.sample(sampler,float2,uint,bias,min_lod_clamp,int2)` | 6.13.11 [p. 274](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=274) | 2.2 | Untested | Untested |
| `depth2d_array.sample(sampler,float2,uint,gradient2d,min_lod_clamp,int2)` | 6.13.11 [p. 275](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=275) | 2.2 | Untested | Untested |
| `depth2d_array.sample_compare(sampler,float2,uint,float,int2)` | 6.13.11 [p. 275](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=275) | base | Untested | Untested |
| `depth2d_array.sample_compare(sampler,float2,uint,float,bias,int2)` | 6.13.11 [p. 275](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=275) | base | Untested | Untested |
| `depth2d_array.sample_compare(sampler,float2,uint,float,level,int2)` | 6.13.11 [p. 275](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=275) | base | Untested | Untested |
| `depth2d_array.sample_compare(sampler,float2,uint,float,gradient2d,int2)` | 6.13.11 [p. 275](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=275) | base | [GPU match](../../../../tests/Depth.metal#L12) | Untested |
| `depth2d_array.sample_compare(sampler,float2,uint,float,min_lod_clamp,int2)` | 6.13.11 [p. 275](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=275) | 2.2 | Untested | Untested |
| `depth2d_array.read(uint2,uint,uint)` | 6.13.11 [p. 275](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=275) | base | Untested | Untested |
| `depth2d_array.read(ushort2,ushort,ushort)` | 6.13.11 [p. 275](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=275) | 1.2 | Untested | Untested |
| `depth2d_array.read(sampler,int2,uint,int2,uint)` | 6.13.11 [p. 275](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=275) | 4.1 | Untested | Untested |
| `depth2d_array.gather(sampler,float2,uint,int2)` | 6.13.11 [p. 275](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=275) | base | Untested | Untested |
| `depth2d_array.gather_compare(sampler,float2,uint,float,int2)` | 6.13.11 [p. 275](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=275) | base | [GPU match](../../../../tests/Depth.metal#L13) | Untested |
| `depth2d_array.get_width(uint)` | 6.13.11 [p. 276](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=276) | base | Untested | Untested |
| `depth2d_array.get_height(uint)` | 6.13.11 [p. 276](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=276) | base | Untested | Untested |
| `depth2d_array.get_array_size()` | 6.13.11 [p. 276](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=276) | base | Untested | Untested |
| `depth2d_array.get_num_mip_levels()` | 6.13.11 [p. 276](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=276) | base | Untested | Untested |
| `depth2d_array.sparse_sample(sampler,float2,uint,int2)` | 6.13.11 [p. 276](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=276) | macOS 2.3 / iOS 2.2 | Untested | Untested |
| `depth2d_array.sparse_sample(sampler,float2,uint,bias,int2)` | 6.13.11 [p. 276](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=276) | macOS 2.3 / iOS 2.2 | Untested | Untested |
| `depth2d_array.sparse_sample(sampler,float2,uint,level,int2)` | 6.13.11 [p. 276](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=276) | macOS 2.3 / iOS 2.2 | Untested | Untested |
| `depth2d_array.sparse_sample(sampler,float2,uint,min_lod_clamp,int2)` | 6.13.11 [p. 276](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=276) | macOS 2.3 / iOS 2.2 | Untested | Untested |
| `depth2d_array.sparse_sample(sampler,float2,uint,bias,min_lod_clamp,int2)` | 6.13.11 [p. 276](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=276) | macOS 2.3 / iOS 2.2 | Untested | Untested |
| `depth2d_array.sparse_sample(sampler,float2,uint,gradient2d,int2)` | 6.13.11 [p. 276](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=276) | macOS 2.3 / iOS 2.2 | Untested | Untested |
| `depth2d_array.sparse_sample(sampler,float2,uint,gradient2d,min_lod_clamp,int2)` | 6.13.11 [p. 276](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=276) | macOS 2.3 / iOS 2.2 | Untested | Untested |
| `depth2d_array.sparse_sample_compare(sampler,float2,uint,float,int2)` | 6.13.11 [p. 276](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=276) | macOS 2.3 / iOS 2.2 | Untested | Untested |
| `depth2d_array.sparse_sample_compare(sampler,float2,uint,float,bias,int2)` | 6.13.11 [p. 276](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=276) | macOS 2.3 / iOS 2.2 | Untested | Untested |
| `depth2d_array.sparse_sample_compare(sampler,float2,uint,float,level,int2)` | 6.13.11 [p. 277](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=277) | macOS 2.3 / iOS 2.2 | Untested | Untested |
| `depth2d_array.sparse_sample_compare(sampler,float2,uint,float,min_lod_clamp,int2)` | 6.13.11 [p. 277](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=277) | macOS 2.3 / iOS 2.2 | Untested | Untested |
| `depth2d_array.sparse_sample_compare(sampler,float2,uint,float,bias,min_lod_clamp,int2)` | 6.13.11 [p. 277](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=277) | macOS 2.3 / iOS 2.2 | Untested | Untested |
| `depth2d_array.sparse_sample_compare(sampler,float2,uint,float,gradient2d,int2)` | 6.13.11 [p. 277](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=277) | macOS 2.3 / iOS 2.2 | Untested | Untested |
| `depth2d_array.sparse_sample_compare(sampler,float2,uint,float,gradient2d,min_lod_clamp,int2)` | 6.13.11 [p. 277](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=277) | macOS 2.3 / iOS 2.2 | Untested | Untested |
| `depth2d_array.sparse_read(ushort2,uint,ushort)` | 6.13.11 [p. 277](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=277) | macOS 2.3 / iOS 2.2 | Untested | Untested |
| `depth2d_array.sparse_read(uint2,uint,uint)` | 6.13.11 [p. 277](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=277) | macOS 2.3 / iOS 2.2 | Untested | Untested |
| `depth2d_array.sparse_gather(sampler,float2,uint,int2,component)` | 6.13.11 [p. 277](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=277) | macOS 2.3 / iOS 2.2 | Untested | Untested |
| `depth2d_array.sparse_gather_compare(sampler,float2,uint,float,int2)` | 6.13.11 [p. 277](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=277) | macOS 2.3 / iOS 2.2 | Untested | Untested |
| `depth2d_array.calculate_clamped_lod(sampler,float2)` | 6.13.11 [p. 278](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=278) | macOS 2.2 / iOS 2.3 | Untested | Untested |
| `depth2d_array.calculate_unclamped_lod(sampler,float2)` | 6.13.11 [p. 278](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=278) | macOS 2.2 / iOS 2.3 | Untested | Untested |
| `depth2d_array.block_read(sampler,int2,uint,int2,uint)` | 6.13.11 [p. 278](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=278) | 4.1 | Untested | Untested |
| `depth2d_array.sparse_block_read(sampler,int2,uint,int2,uint)` | 6.13.11 [p. 278](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=278) | 4.1 | Untested | Untested |

### depth2d_ms

| Signature | § and PDF page | Availability | Python reference | Native Clang |
|---|---|---|---|---|
| `depth2d_ms.read(uint2,uint)` | 6.13.12 [p. 278](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=278) | base | Untested | Untested |
| `depth2d_ms.read(ushort2,ushort)` | 6.13.12 [p. 278](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=278) | 1.2 | Untested | Untested |
| `depth2d_ms.read(sampler,int2,uint)` | 6.13.12 [p. 278](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=278) | 4.1 | Untested | Untested |
| `depth2d_ms.get_width()` | 6.13.12 [p. 278](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=278) | base | Untested | Untested |
| `depth2d_ms.get_height()` | 6.13.12 [p. 278](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=278) | base | Untested | Untested |
| `depth2d_ms.get_num_samples()` | 6.13.12 [p. 278](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=278) | base | Untested | Untested |
| `depth2d_ms.sparse_read(ushort2,ushort)` | 6.13.12 [p. 279](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=279) | macOS 2.3 / iOS 2.2 | Untested | Untested |
| `depth2d_ms.sparse_read(uint2,uint)` | 6.13.12 [p. 279](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=279) | macOS 2.3 / iOS 2.2 | Untested | Untested |
| `depth2d_ms.sparse_read(sampler,int2,uint)` | 6.13.12 [p. 279](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=279) | 4.1 | Untested | Untested |

### depth2d_ms_array

| Signature | § and PDF page | Availability | Python reference | Native Clang |
|---|---|---|---|---|
| `depth2d_ms_array.read(uint2,uint,uint)` | 6.13.13 [p. 279](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=279) | macOS 2.0 / iOS 2.3 | Untested | Untested |
| `depth2d_ms_array.read(ushort2,ushort,ushort)` | 6.13.13 [p. 279](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=279) | macOS 2.0 / iOS 2.3 | Untested | Untested |
| `depth2d_ms_array.read(sampler,int2,uint,uint)` | 6.13.13 [p. 279](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=279) | 4.1 | Untested | Untested |
| `depth2d_ms_array.get_width(uint)` | 6.13.13 [p. 279](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=279) | macOS 2.0 / iOS 2.3 | Untested | Untested |
| `depth2d_ms_array.get_height(uint)` | 6.13.13 [p. 279](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=279) | macOS 2.0 / iOS 2.3 | Untested | Untested |
| `depth2d_ms_array.get_array_size()` | 6.13.13 [p. 279](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=279) | macOS 2.0 / iOS 2.3 | Untested | Untested |
| `depth2d_ms_array.sparse_read(ushort2,ushort,ushort)` | 6.13.13 [p. 279](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=279) | macOS 2.3 / iOS 2.3 (receiver floor) | Untested | Untested |
| `depth2d_ms_array.sparse_read(uint2,uint,uint)` | 6.13.13 [p. 279](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=279) | macOS 2.3 / iOS 2.3 (receiver floor) | Untested | Untested |
| `depth2d_ms_array.sparse_read(sampler,int2,uint,uint)` | 6.13.13 [p. 279](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=279) | 4.1 | Untested | Untested |

### depthcube

| Signature | § and PDF page | Availability | Python reference | Native Clang |
|---|---|---|---|---|
| `depthcube.sample(sampler,float3)` | 6.13.14 [p. 280](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=280) | base | Untested | Untested |
| `depthcube.sample(sampler,float3,bias)` | 6.13.14 [p. 280](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=280) | base | Untested | Untested |
| `depthcube.sample(sampler,float3,level)` | 6.13.14 [p. 280](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=280) | base | [GPU match](../../../../tests/DepthCube.metal#L9) | Untested |
| `depthcube.sample(sampler,float3,gradientcube)` | 6.13.14 [p. 280](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=280) | base | Untested | Untested |
| `depthcube.sample(sampler,float3,min_lod_clamp)` | 6.13.14 [p. 280](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=280) | 2.2 | Untested | Untested |
| `depthcube.sample(sampler,float3,bias,min_lod_clamp)` | 6.13.14 [p. 280](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=280) | 2.2 | Untested | Untested |
| `depthcube.sample(sampler,float3,gradientcube,min_lod_clamp)` | 6.13.14 [p. 280](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=280) | 2.2 | Untested | Untested |
| `depthcube.sample_compare(sampler,float3,float)` | 6.13.14 [p. 280](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=280) | base | Untested | Untested |
| `depthcube.sample_compare(sampler,float3,float,bias)` | 6.13.14 [p. 280](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=280) | base | Untested | Untested |
| `depthcube.sample_compare(sampler,float3,float,level)` | 6.13.14 [p. 280](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=280) | base | Untested | Untested |
| `depthcube.sample_compare(sampler,float3,float,gradientcube)` | 6.13.14 [p. 280](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=280) | base | Untested | Untested |
| `depthcube.sample_compare(sampler,float3,float,min_lod_clamp)` | 6.13.14 [p. 280](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=280) | 2.2 | Untested | Untested |
| `depthcube.read(uint2,uint,uint)` | 6.13.14 [p. 280](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=280) | base | Untested | Untested |
| `depthcube.read(ushort2,ushort,ushort)` | 6.13.14 [p. 280](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=280) | 1.2 | Untested | Untested |
| `depthcube.read(sampler,int2,uint,uint)` | 6.13.14 [p. 280](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=280) | 4.1 | Untested | Untested |
| `depthcube.gather(sampler,float3)` | 6.13.14 [p. 280](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=280) | base | Untested | Untested |
| `depthcube.gather_compare(sampler,float3,float)` | 6.13.14 [p. 281](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=281) | base | [GPU match](../../../../tests/DepthCube.metal#L13) | Untested |
| `depthcube.get_width(uint)` | 6.13.14 [p. 281](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=281) | base | Untested | Untested |
| `depthcube.get_height(uint)` | 6.13.14 [p. 281](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=281) | base | Untested | Untested |
| `depthcube.get_num_mip_levels()` | 6.13.14 [p. 281](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=281) | base | Untested | Untested |
| `depthcube.sparse_sample(sampler,float3)` | 6.13.14 [p. 281](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=281) | macOS 2.3 / iOS 2.2 | Untested | Untested |
| `depthcube.sparse_sample(sampler,float3,bias)` | 6.13.14 [p. 281](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=281) | macOS 2.3 / iOS 2.2 | Untested | Untested |
| `depthcube.sparse_sample(sampler,float3,level)` | 6.13.14 [p. 281](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=281) | macOS 2.3 / iOS 2.2 | Untested | Untested |
| `depthcube.sparse_sample(sampler,float3,min_lod_clamp)` | 6.13.14 [p. 281](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=281) | macOS 2.3 / iOS 2.2 | Untested | Untested |
| `depthcube.sparse_sample(sampler,float3,bias,min_lod_clamp)` | 6.13.14 [p. 281](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=281) | macOS 2.3 / iOS 2.2 | Untested | Untested |
| `depthcube.sparse_sample(sampler,float3,gradientcube)` | 6.13.14 [p. 281](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=281) | macOS 2.3 / iOS 2.2 | Untested | Untested |
| `depthcube.sparse_sample(sampler,float3,gradientcube,min_lod_clamp)` | 6.13.14 [p. 281](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=281) | macOS 2.3 / iOS 2.2 | Untested | Untested |
| `depthcube.sparse_sample_compare(sampler,float3,float)` | 6.13.14 [p. 281](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=281) | macOS 2.3 / iOS 2.2 | Untested | Untested |
| `depthcube.sparse_sample_compare(sampler,float3,float,bias)` | 6.13.14 [p. 281](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=281) | macOS 2.3 / iOS 2.2 | Untested | Untested |
| `depthcube.sparse_sample_compare(sampler,float3,float,level)` | 6.13.14 [p. 281](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=281) | macOS 2.3 / iOS 2.2 | Untested | Untested |
| `depthcube.sparse_sample_compare(sampler,float3,float,min_lod_clamp)` | 6.13.14 [p. 281](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=281) | macOS 2.3 / iOS 2.2 | Untested | Untested |
| `depthcube.sparse_sample_compare(sampler,float3,float,bias,min_lod_clamp)` | 6.13.14 [p. 282](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=282) | macOS 2.3 / iOS 2.2 | Untested | Untested |
| `depthcube.sparse_sample_compare(sampler,float3,float,gradient2d)` | 6.13.14 [p. 282](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=282) | macOS 2.3 / iOS 2.2 | Untested | Untested |
| `depthcube.sparse_sample_compare(sampler,float3,float,gradient2d,min_lod_clamp)` | 6.13.14 [p. 282](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=282) | macOS 2.3 / iOS 2.2 | Untested | Untested |
| `depthcube.sparse_read(ushort2,ushort,ushort)` | 6.13.14 [p. 282](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=282) | macOS 2.3 / iOS 2.2 | Untested | Untested |
| `depthcube.sparse_read(uint2,uint,uint)` | 6.13.14 [p. 282](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=282) | macOS 2.3 / iOS 2.2 | Untested | Untested |
| `depthcube.sparse_read(sampler,int2,uint,uint)` | 6.13.14 [p. 282](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=282) | 4.1 | Untested | Untested |
| `depthcube.sparse_gather(sampler,float3)` | 6.13.14 [p. 282](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=282) | macOS 2.3 / iOS 2.2 | Untested | Untested |
| `depthcube.sparse_gather_compare(sampler,float3,float)` | 6.13.14 [p. 282](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=282) | macOS 2.3 / iOS 2.2 | Untested | Untested |
| `depthcube.calculate_clamped_lod(sampler,float3)` | 6.13.14 [p. 282](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=282) | macOS 2.2 / iOS 2.3 | Untested | Untested |
| `depthcube.calculate_unclamped_lod(sampler,float3)` | 6.13.14 [p. 282](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=282) | macOS 2.2 / iOS 2.3 | Untested | Untested |
| `depthcube.block_read(sampler,int2,uint,uint)` | 6.13.14 [p. 283](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=283) | 4.1 | Untested | Untested |
| `depthcube.sparse_block_read(sampler,int2,uint,uint)` | 6.13.14 [p. 283](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=283) | 4.1 | Untested | Untested |

### depthcube_array

| Signature | § and PDF page | Availability | Python reference | Native Clang |
|---|---|---|---|---|
| `depthcube_array.sample(sampler,float3,uint)` | 6.13.15 [p. 283](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=283) | base | Untested | Untested |
| `depthcube_array.sample(sampler,float3,uint,bias)` | 6.13.15 [p. 283](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=283) | base | Untested | Untested |
| `depthcube_array.sample(sampler,float3,uint,level)` | 6.13.15 [p. 283](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=283) | base | Untested | Untested |
| `depthcube_array.sample(sampler,float3,uint,gradientcube)` | 6.13.15 [p. 283](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=283) | base | [GPU match](../../../../tests/DepthCube.metal#L10) | Untested |
| `depthcube_array.sample(sampler,float3,uint,min_lod_clamp)` | 6.13.15 [p. 283](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=283) | 2.2 | Untested | Untested |
| `depthcube_array.sample(sampler,float3,uint,bias,min_lod_clamp)` | 6.13.15 [p. 283](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=283) | 2.2 | Untested | Untested |
| `depthcube_array.sample(sampler,float3,uint,gradientcube,min_lod_clamp)` | 6.13.15 [p. 283](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=283) | 2.2 | Untested | Untested |
| `depthcube_array.sample_compare(sampler,float3,uint,float)` | 6.13.15 [p. 283](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=283) | base | Untested | Untested |
| `depthcube_array.sample_compare(sampler,float3,uint,float,bias)` | 6.13.15 [p. 283](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=283) | base | Untested | Untested |
| `depthcube_array.sample_compare(sampler,float3,uint,float,level)` | 6.13.15 [p. 283](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=283) | base | [GPU match](../../../../tests/DepthCube.metal#L11) | Untested |
| `depthcube_array.sample_compare(sampler,float3,uint,float,gradientcube)` | 6.13.15 [p. 283](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=283) | base | [GPU match](../../../../tests/DepthCube.metal#L12) | Untested |
| `depthcube_array.sample_compare(sampler,float3,uint,float,min_lod_clamp)` | 6.13.15 [p. 283](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=283) | 2.2 | Untested | Untested |
| `depthcube_array.read(uint2,uint,uint,uint)` | 6.13.15 [p. 284](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=284) | base | Untested | Untested |
| `depthcube_array.read(ushort2,ushort,ushort,ushort)` | 6.13.15 [p. 284](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=284) | 1.2 | Untested | Untested |
| `depthcube_array.read(sampler,int2,uint,uint,uint)` | 6.13.15 [p. 284](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=284) | 4.1 | Untested | Untested |
| `depthcube_array.gather(sampler,float3,uint)` | 6.13.15 [p. 284](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=284) | base | Untested | Untested |
| `depthcube_array.gather_compare(sampler,float3,uint,float)` | 6.13.15 [p. 284](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=284) | base | Untested | Untested |
| `depthcube_array.get_width(uint)` | 6.13.15 [p. 284](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=284) | base | Untested | Untested |
| `depthcube_array.get_height(uint)` | 6.13.15 [p. 284](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=284) | base | Untested | Untested |
| `depthcube_array.get_array_size()` | 6.13.15 [p. 284](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=284) | base | Untested | Untested |
| `depthcube_array.get_num_mip_levels()` | 6.13.15 [p. 284](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=284) | base | Untested | Untested |
| `depthcube_array.sparse_sample(sampler,float3,uint)` | 6.13.15 [p. 284](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=284) | macOS 2.3 / iOS 2.2 | Untested | Untested |
| `depthcube_array.sparse_sample(sampler,float3,uint,bias)` | 6.13.15 [p. 284](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=284) | macOS 2.3 / iOS 2.2 | Untested | Untested |
| `depthcube_array.sparse_sample(sampler,float3,uint,level)` | 6.13.15 [p. 284](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=284) | macOS 2.3 / iOS 2.2 | Untested | Untested |
| `depthcube_array.sparse_sample(sampler,float3,uint,min_lod_clamp)` | 6.13.15 [p. 284](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=284) | macOS 2.3 / iOS 2.2 | Untested | Untested |
| `depthcube_array.sparse_sample(sampler,float3,uint,bias,min_lod_clamp)` | 6.13.15 [p. 284](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=284) | macOS 2.3 / iOS 2.2 | Untested | Untested |
| `depthcube_array.sparse_sample(sampler,float3,uint,gradientcube)` | 6.13.15 [p. 285](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=285) | macOS 2.3 / iOS 2.2 | Untested | Untested |
| `depthcube_array.sparse_sample(sampler,float3,uint,gradientcube,min_lod_clamp)` | 6.13.15 [p. 285](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=285) | macOS 2.3 / iOS 2.2 | Untested | Untested |
| `depthcube_array.sparse_sample_compare(sampler,float3,uint,float)` | 6.13.15 [p. 285](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=285) | macOS 2.3 / iOS 2.2 | Untested | Untested |
| `depthcube_array.sparse_sample_compare(sampler,float3,uint,float,bias)` | 6.13.15 [p. 285](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=285) | macOS 2.3 / iOS 2.2 | Untested | Untested |
| `depthcube_array.sparse_sample_compare(sampler,float3,uint,float,level)` | 6.13.15 [p. 285](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=285) | macOS 2.3 / iOS 2.2 | Untested | Untested |
| `depthcube_array.sparse_sample_compare(sampler,float3,uint,float,min_lod_clamp)` | 6.13.15 [p. 285](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=285) | macOS 2.3 / iOS 2.2 | Untested | Untested |
| `depthcube_array.sparse_sample_compare(sampler,float3,uint,float,bias,min_lod_clamp)` | 6.13.15 [p. 285](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=285) | macOS 2.3 / iOS 2.2 | Untested | Untested |
| `depthcube_array.sparse_sample_compare(sampler,float3,uint,float,gradient2d)` | 6.13.15 [p. 285](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=285) | macOS 2.3 / iOS 2.2 | Untested | Untested |
| `depthcube_array.sparse_sample_compare(sampler,float3,uint,float,gradient2d,min_lod_clamp)` | 6.13.15 [p. 285](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=285) | macOS 2.3 / iOS 2.2 | Untested | Untested |
| `depthcube_array.sparse_read(ushort2,ushort,ushort,ushort)` | 6.13.15 [p. 285](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=285) | macOS 2.3 / iOS 2.2 | Untested | Untested |
| `depthcube_array.sparse_read(uint2,uint,uint,uint)` | 6.13.15 [p. 285](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=285) | macOS 2.3 / iOS 2.2 | Untested | Untested |
| `depthcube_array.sparse_read(sampler,int2,uint,uint,uint)` | 6.13.15 [p. 286](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=286) | 4.1 | Untested | Untested |
| `depthcube_array.sparse_gather(sampler,float3,uint)` | 6.13.15 [p. 286](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=286) | macOS 2.3 / iOS 2.2 | Untested | Untested |
| `depthcube_array.sparse_gather_compare(sampler,float3,uint,float)` | 6.13.15 [p. 286](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=286) | macOS 2.3 / iOS 2.2 | Untested | Untested |
| `depthcube_array.calculate_clamped_lod(sampler,float3)` | 6.13.15 [p. 286](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=286) | macOS 2.2 / iOS 2.3 | Untested | Untested |
| `depthcube_array.calculate_unclamped_lod(sampler,float3)` | 6.13.15 [p. 286](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=286) | macOS 2.2 / iOS 2.3 | Untested | Untested |
| `depthcube_array.block_read(sampler,int2,uint,uint,uint)` | 6.13.15 [p. 286](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=286) | 4.1 | Untested | Untested |
| `depthcube_array.sparse_block_read(sampler,int2,uint,uint,uint)` | 6.13.15 [p. 286](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=286) | 4.1 | Untested | Untested |

### texture_buffer

| Signature | § and PDF page | Availability | Python reference | Native Clang |
|---|---|---|---|---|
| `texture_buffer.read(uint)` | 6.13.16 [p. 287](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=287) | 2.1 | [GPU match](../../../../tests/upstream/spirv-cross/reference/shaders-msl/frag/buffer-read-write.texture-buffer-native.msl21.frag#L14) | Untested |
| `texture_buffer.write(vec4<T>,uint)` | 6.13.16 [p. 287](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=287) | 2.1 | [GPU match](../../../../tests/upstream/spirv-cross/reference/shaders-msl/frag/buffer-read-write.texture-buffer-native.msl21.frag#L15) | Untested |
| `texture_buffer.read(sampler,int)` | 6.13.16 [p. 287](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=287) | 4.1 | Untested | Untested |
| `texture_buffer.atomic_load(uint)` | 6.13.16 [p. 287](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=287) | 3.1 | Untested | Untested |
| `texture_buffer.atomic_load(ushort)` | 6.13.16 [p. 287](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=287) | 3.1 | Untested | Untested |
| `texture_buffer.atomic_store(vec4<T>,uint)` | 6.13.16 [p. 287](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=287) | 3.1 | Untested | Untested |
| `texture_buffer.atomic_store(vec4<T>,ushort)` | 6.13.16 [p. 287](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=287) | 3.1 | Untested | Untested |
| `texture_buffer.atomic_compare_exchange_weak(uint,thread:vec4<T>*,vec4<T>)` | 6.13.16 [p. 287](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=287) | 3.1 | Untested | Untested |
| `texture_buffer.atomic_compare_exchange_weak(ushort,thread:vec4<T>*,vec4<T>)` | 6.13.16 [p. 287](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=287) | 3.1 | Untested | Untested |
| `texture_buffer.atomic_exchange(uint,vec4<T>)` | 6.13.16 [p. 287](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=287) | 3.1 | Untested | Untested |
| `texture_buffer.atomic_exchange(ushort,vec4<T>)` | 6.13.16 [p. 287](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=287) | 3.1 | Untested | Untested |
| `texture_buffer.atomic_fetch_add(uint,vec4<T>)` | 6.13.16 [p. 287](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=287) | 3.1 | Untested | Untested |
| `texture_buffer.atomic_fetch_and(uint,vec4<T>)` | 6.13.16 [p. 287](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=287) | 3.1 | Untested | Untested |
| `texture_buffer.atomic_fetch_max(uint,vec4<T>)` | 6.13.16 [p. 287](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=287) | 3.1 | Untested | Untested |
| `texture_buffer.atomic_fetch_min(uint,vec4<T>)` | 6.13.16 [p. 287](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=287) | 3.1 | Untested | Untested |
| `texture_buffer.atomic_fetch_or(uint,vec4<T>)` | 6.13.16 [p. 287](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=287) | 3.1 | Untested | Untested |
| `texture_buffer.atomic_fetch_sub(uint,vec4<T>)` | 6.13.16 [p. 287](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=287) | 3.1 | Untested | Untested |
| `texture_buffer.atomic_fetch_xor(uint,vec4<T>)` | 6.13.16 [p. 287](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=287) | 3.1 | Untested | Untested |
| `texture_buffer.atomic_fetch_add(ushort,vec4<T>)` | 6.13.16 [p. 287](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=287) | 3.1 | Untested | Untested |
| `texture_buffer.atomic_fetch_and(ushort,vec4<T>)` | 6.13.16 [p. 287](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=287) | 3.1 | Untested | Untested |
| `texture_buffer.atomic_fetch_max(ushort,vec4<T>)` | 6.13.16 [p. 287](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=287) | 3.1 | Untested | Untested |
| `texture_buffer.atomic_fetch_min(ushort,vec4<T>)` | 6.13.16 [p. 287](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=287) | 3.1 | Untested | Untested |
| `texture_buffer.atomic_fetch_or(ushort,vec4<T>)` | 6.13.16 [p. 287](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=287) | 3.1 | Untested | Untested |
| `texture_buffer.atomic_fetch_sub(ushort,vec4<T>)` | 6.13.16 [p. 287](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=287) | 3.1 | Untested | Untested |
| `texture_buffer.atomic_fetch_xor(ushort,vec4<T>)` | 6.13.16 [p. 287](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=287) | 3.1 | Untested | Untested |
| `texture_buffer.atomic_min(uint,ulong4)` | 6.13.16 [p. 287](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=287) | 3.1 | Untested | Untested |
| `texture_buffer.atomic_min(ushort,ulong4)` | 6.13.16 [p. 287](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=287) | 3.1 | Untested | Untested |
| `texture_buffer.atomic_max(uint,ulong4)` | 6.13.16 [p. 287](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=287) | 3.1 | Untested | Untested |
| `texture_buffer.atomic_max(ushort,ulong4)` | 6.13.16 [p. 287](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=287) | 3.1 | Untested | Untested |
| `texture_buffer.get_width()` | 6.13.16 [p. 288](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=288) | 2.1 | Untested | Untested |

### read_write texture

| Signature | § and PDF page | Availability | Python reference | Native Clang |
|---|---|---|---|---|
| `read_write texture.fence()` | 6.13.17 [p. 288](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=288) | 1.2 | [GPU match](../../../../tests/TextureSampling.metal#L10) | [GPU match](../../../../tests/TextureSampling.metal#L10) |

### free function

| Signature | § and PDF page | Availability | Python reference | Native Clang |
|---|---|---|---|---|
| `free function.is_null_texture(texture1d<T,access>)` | 6.13.18 [p. 289](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=289) | 1.2 | Untested | Untested |
| `free function.is_null_texture(texture1d_array<T,access>)` | 6.13.18 [p. 289](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=289) | 1.2 | Untested | Untested |
| `free function.is_null_texture(texture2d<T,access>)` | 6.13.18 [p. 289](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=289) | 1.2 | Untested | Untested |
| `free function.is_null_texture(texture2d_array<T,access>)` | 6.13.18 [p. 289](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=289) | 1.2 | Untested | Untested |
| `free function.is_null_texture(texture3d<T,access>)` | 6.13.18 [p. 289](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=289) | 1.2 | Untested | Untested |
| `free function.is_null_texture(texturecube<T,access>)` | 6.13.18 [p. 289](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=289) | 1.2 | Untested | Untested |
| `free function.is_null_texture(texturecube_array<T,access>)` | 6.13.18 [p. 289](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=289) | 1.2 | Untested | Untested |
| `free function.is_null_texture(texture2d_ms<T,access>)` | 6.13.18 [p. 289](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=289) | 1.2 | Untested | Untested |
| `free function.is_null_texture(texture2d_ms_array<T,access>)` | 6.13.18 [p. 289](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=289) | macOS 2.0 / iOS 2.3 | Untested | Untested |
| `free function.is_null_texture(depth2d<T,access>)` | 6.13.18 [p. 289](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=289) | 1.2 | Untested | Untested |
| `free function.is_null_texture(depth2d_array<T,access>)` | 6.13.18 [p. 289](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=289) | 1.2 | Untested | Untested |
| `free function.is_null_texture(depthcube<T,access>)` | 6.13.18 [p. 289](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=289) | 1.2 | Untested | Untested |
| `free function.is_null_texture(depthcube_array<T,access>)` | 6.13.18 [p. 289](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=289) | 1.2 | Untested | Untested |
| `free function.is_null_texture(depth2d_ms<T,access>)` | 6.13.18 [p. 289](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=289) | 1.2 | Untested | Untested |
| `free function.is_null_texture(depth2d_ms_array<T,access>)` | 6.13.18 [p. 289](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf#page=289) | macOS 2.0 (see null-depth-ms-array-platform) | Untested | Untested |
