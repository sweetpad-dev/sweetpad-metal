#!/usr/bin/env python3
"""Apply the ordered series to an unmodified checkout of the pinned upstream tree."""

from pathlib import Path
import subprocess
import sys

here = Path(__file__).resolve().parent
source = Path(sys.argv[1]).resolve()


def git(*args, **kw):
    return subprocess.run(["git", "-C", str(source), *args], check=True, **kw)


head = git("rev-parse", "HEAD", capture_output=True, text=True).stdout.strip()
if (
    head != (here / "REVISION").read_text().strip()
    or git("status", "--porcelain", capture_output=True).stdout
):
    sys.exit("expected a clean checkout of the exact llvm/REVISION")
names = (here / "series").read_text().splitlines()
if (
    not names
    or len(set(names)) != len(names)
    or set(names) != {p.name for p in (here / "patches").glob("*.patch")}
):
    sys.exit("llvm/series must list every patch exactly once")
patches = [str(here / "patches" / name) for name in names]
git("apply", "--check", "--index", *patches)
git("apply", "--index", *patches)
