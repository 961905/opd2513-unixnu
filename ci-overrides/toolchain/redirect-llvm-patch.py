#!/usr/bin/env python3
"""Run inside the UniXNU framework checkout before setup-toolchain.py.

Redirects the LLVM patch source from the framework's llvm-xnu-builtin-type.patch
to ci-overrides/toolchain/llvm-pad.patch (via $UNIXNU_LLVM_PATCH). The pad patch
teaches the pinned LLVM 58c46bae clang the Apple 4th __ptrauth argument
("authenticates-null-values") that xnu-12377's libkern/os/base.h emits; without
it the 4k-baseline bootstrap dies in sys/ucred.h:164.
"""
import os
import sys
from pathlib import Path

framework = Path(sys.argv[1]) if len(sys.argv) > 1 else Path.cwd()
target = framework / "scripts" / "linux" / "setup-toolchain.py"

patch_path = os.environ.get("UNIXNU_LLVM_PATCH")
if not patch_path:
    sys.exit("UNIXNU_LLVM_PATCH is not set; refusing to redirect llvm patch source")
if not Path(patch_path).exists():
    sys.exit(f"UNIXNU_LLVM_PATCH points at missing file: {patch_path}")

s = target.read_text()
old = "run(['git', '-C', src, 'apply', HERE / 'llvm-xnu-builtin-type.patch'])"
new = "run(['git', '-C', src, 'apply', Path(os.environ['UNIXNU_LLVM_PATCH'])])"
if old not in s:
    if new in s:
        print("setup-toolchain.py already redirected to $UNIXNU_LLVM_PATCH")
        sys.exit(0)
    sys.exit("setup-toolchain.py patch-application line drifted; re-check llvm-pad override")

target.write_text(s.replace(old, new))
print(f"setup-toolchain.py: llvm patch source redirected to {patch_path}")
