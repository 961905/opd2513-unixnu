#!/usr/bin/env python3
"""Populate UniXNU-sheng/drivers/QcomIris/deps/linux before build_video.py runs.

Run 32 died at the last package component:

  FATAL: Missing .../checkouts/UniXNU-sheng/drivers/QcomIris/deps/linux/
         drivers/media/platform/qcom/iris/iris_vpu_buffer.c

build_video.py requires those pinned Linux sources, and QcomIris ships
tools/fetch-sources.py to fetch them — but nothing in the workflow invokes
it (the analogous Ath12kWifi step runs only because that module additionally
ships a fetch-sources.sh wrapper the ath12k segment calls).

The stock fetcher cannot run on CI: it pulls each file from the kernel.org
gitweb /plain/ endpoint, which an Anubis anti-bot gate answers with HTTP 403
to every non-browser client (verified from both a Mac and the shape of the
runner network). This override fetches the same paths at the same pinned ref
from the gregkh/linux GitHub mirror of the stable tree, verifies each file
against the SHA-256 digests in tools/source-lock.json (so a drift or a
tampered mirror fails loudly), and then runs the stock fetch-sources.py in
--offline mode as the final authority: it re-hashes everything and exits 0
only if the tree matches the pin exactly.
"""
import hashlib
import json
import sys
import urllib.request
from pathlib import Path

iris = Path(sys.argv[1]) / "drivers" / "QcomIris"
lock = json.loads((iris / "tools" / "source-lock.json").read_text())["linux"]
deps = iris / "deps" / "linux"
MIRROR = "https://raw.githubusercontent.com/gregkh/linux/{}/{}"

ref = lock["ref"]
for path, digest in lock["files"].items():
    target = deps / path
    if target.exists() and hashlib.sha256(target.read_bytes()).hexdigest() == digest:
        print(f"ok (cached): {path}")
        continue
    with urllib.request.urlopen(MIRROR.format(ref, path), timeout=60) as response:
        data = response.read()
    actual = hashlib.sha256(data).hexdigest()
    if actual != digest:
        raise SystemExit(f"{path}: mirror sha256 {actual}, pinned {digest}")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)
    print(f"fetched+verified: {path}")

# The stock fetcher re-hashes everything in --offline mode; nonzero here
# means the tree still deviates from source-lock.json.
sub = __import__("subprocess")
sub.run([sys.executable, str(iris / "tools" / "fetch-sources.py"), "--offline"],
        check=True, cwd=str(iris))
print(f"QcomIris deps/linux: {len(lock['files'])} pinned files verified")
