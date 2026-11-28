# sweetpad-metal

Offline Metal compiler and library linker for Linux and macOS. The Python reference lowers Metal source to typed AIR and links `.metallib` files with LLVM 14.

The pinned [coverage baseline](tests/coverage.json) and [Xcode oracle](tests/oracle.json) cover six MSL modes, nine function kinds, the CoMaps shader target and 443 distinct Khronos source texts. Both upstream fixture snapshots include their original licenses.

```sh
python3 tests/test_driver.py
python3 tests/verify.py build --compiler linux --output build/linux
python3 tests/verify.py build --compiler xcode --output build/xcode
python3 tests/verify.py compare --linux build/linux --xcode build/xcode --output build/report
```
