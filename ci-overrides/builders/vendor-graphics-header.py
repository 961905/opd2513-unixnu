#!/usr/bin/env python3
"""Run inside the UniXNU-iceland device checkout before `unixnu build kernel`.

build_touch.py stages the pinned IOHIDFamily hidsystem headers into the touch
include dir, but those headers #include <IOKit/graphics/IOGraphicsTypes.h>
(IOHIDTypes.h:41, IOHIDShared.h:39). zhang copies that header out of his local
MacOSX26.1.sdk Kernel.framework (`~/droidvm-build/...`), which does not exist on
the ubuntu CI runner, so the `if gfx_hdr.is_file():` guard silently skips the
copy. The include then fails ("file not found"), Sema marks the affected decls
invalid, and our +assertions cross clang aborts in
ASTRecordLayoutBuilder ("Cannot get layout of invalid decl!") — Runs 17-20 all
died there while the log tail looked like a compiler bug.

Fix: point the header lookup at the vendored copy from our private firmware
repo (staged by the workflow at <workspace>/inputs/headers/IOGraphicsTypes.h,
reached via the same ws_root = pkg.parents[2] anchor build_touch.py already
uses for checkouts/ and inputs/touch-fw/), keeping zhang's SDK path as the
first choice. The header itself only includes <IOKit/IOTypes.h> and
<IOKit/IOKitKeys.h>, both present in the fakeroot Kernel.framework headers
already on the -idirafter path, so nothing else is missing.

Run 21 lesson: the first version of this fixer used Path.home() instead of
ws_root; on the runner Path.home() is /home/runner, the header is not there,
the fallback silently missed again, and the run died at the exact same
include. The fallback anchor must be ws_root.
"""
import sys
from pathlib import Path

device = Path(sys.argv[1]) if len(sys.argv) > 1 else Path.cwd()
target = device / "package" / "touch" / "build_touch.py"

s = target.read_text()

old = """    gfx_hdr = macos_sdk_kernel_hdr / 'IOKit/graphics/IOGraphicsTypes.h'
    if gfx_hdr.is_file():"""
new = """    gfx_hdr = macos_sdk_kernel_hdr / 'IOKit/graphics/IOGraphicsTypes.h'
    if not gfx_hdr.is_file():
        # CI fallback: header vendored from the private firmware repo and staged
        # by the workflow at <workspace>/inputs/headers/ (no local MacOSX SDK).
        # ws_root = pkg.parents[2] is the workspace root, same anchor this file
        # already uses for checkouts/ and inputs/touch-fw/.
        gfx_hdr = ws_root / 'inputs/headers/IOGraphicsTypes.h'
        require(gfx_hdr.is_file(), f'Missing vendored IOGraphicsTypes.h at {gfx_hdr}')
    if gfx_hdr.is_file():"""

if old not in s:
    if new in s:
        print("build_touch.py already falls back to the vendored IOGraphicsTypes.h")
        sys.exit(0)
    sys.exit("build_touch.py gfx_hdr block drifted; re-check IOGraphicsTypes fallback")

target.write_text(s.replace(old, new))
print("build_touch.py: IOGraphicsTypes.h now falls back to inputs/headers (vendored copy)")
