"""Distribution entry point for the metal and metallib driver personalities."""

import json
import os
import sys
from pathlib import Path
import driver


def main():
    name = Path(sys.argv[0]).name
    args = sys.argv[1:]
    if name in ("metal", "metallib"):
        args = [name, *args]
    if args in (["--version"], ["-v"]) or (len(args) == 2 and args[1] in ("--version", "-v", "-version")):
        development = os.environ.get("SWEETPAD_METAL_DEV_MANIFEST")
        if development and not getattr(sys, "frozen", False):
            build = json.loads(Path(development).read_text())
            print(f"sweetpad-metal {build['version']} ({build['engine']})")
            return
        root = Path(sys.executable).resolve().parent.parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parents[1]
        print(f"sweetpad-metal {(root / 'VERSION').read_text().strip()} (LLVM {(root / 'llvm/REVISION').read_text().strip()})")
        return
    driver.main(args)


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError) as error:
        sys.exit(f"sweetpad-metal: {error}")
