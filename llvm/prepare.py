#!/usr/bin/env python3
"""Apply the ordered series to an unmodified checkout of the pinned upstream tree."""

from pathlib import Path
import os
import subprocess
import sys
import tempfile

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
# Later patches may change lines introduced by earlier patches. Validate the
# complete series on a private index before writing anything to the checkout.
with tempfile.TemporaryDirectory() as temp:
    env = {**os.environ, "GIT_INDEX_FILE": str(Path(temp) / "index")}
    git("read-tree", "HEAD", env=env)
    for patch in patches:
        git("apply", "--cached", patch, env=env)
for patch in patches:
    git("apply", "--index", patch)
