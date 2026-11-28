# sweetpad-metal

Offline Metal compiler and library linker for Linux and macOS. The Python reference lowers Metal source to typed AIR and links `.metallib` files with LLVM 14.

The pinned suite covers six MSL modes, nine function kinds, all 59 CoMaps shader pipelines and 443 distinct Khronos sources. Coverage updates include Apple GPU values, resource registration comparisons and an identical-source HelloTriangle build. [Current coverage](coverage/current.json) · [Remaining gaps](coverage/gaps.json) · [Xcode and SDK](tests/oracle.json)

```sh
python3 scripts/feedback.py rank --mode 4.1 --exact
python3 scripts/feedback.py probe --tools build/local/bin --path 'comp/*atomic*' --modes 3.1 4.1
```

On a Mac with the pinned Xcode, one command runs the full GPU, binding, and macOS project comparison. The same command accepts a Linux VM executor for a local Linux build. [Build the tools and run the feedback loop](tests/README.md#local-feedback-loop)

```sh
python3 scripts/check-local.py --tools build/local/bin
```
