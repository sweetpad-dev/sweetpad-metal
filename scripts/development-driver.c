/* Local development uses the working source tree so compiler edits are visible on the next invocation. */
#include <Python.h>
#include <stdio.h>
#include <stdlib.h>

int main(int argc, char **argv) {
    static char dispatch[] =
        "import sys\n"
        "sys.path.insert(0, sys.argv.pop(1))\n"
        "del sys.argv[0]\n"
        "import entry\n"
        "try: entry.main()\n"
        "except (OSError, ValueError) as error: sys.exit(f'sweetpad-metal: {error}')\n";
    char **python = calloc((size_t)argc + 7, sizeof(*python));
    if (!python) return 1;
    if (setenv("SWEETPAD_METAL_DEV_MANIFEST", METAL_MANIFEST, 1) != 0) return 1;
    if (setenv("SWEETPAD_AIR_OPT", METAL_AIR_OPT, 1) != 0) return 1;
#ifdef METAL_LLVM
    if (setenv("SWEETPAD_METAL_LLVM", METAL_LLVM, 1) != 0) return 1;
#endif
    char *bootstrap[] = {argv[0], "-I", "-B", "-c", dispatch, METAL_REFERENCE};
    for (size_t i = 0; i < sizeof(bootstrap) / sizeof(*bootstrap); ++i) python[i] = bootstrap[i];
    for (int i = 0; i < argc; ++i) python[6+i] = argv[i];
    int result = Py_BytesMain(argc + 6, python);
    free(python);
    return result;
}
