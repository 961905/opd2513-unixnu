#!/usr/bin/env python3
"""Run inside the UniXNU-sheng checkout before build-ath12k-wifi.py.

The wrapper hardcodes Homebrew as its source of the llvm binutils:

    llvm = Path(subprocess.run(['brew', '--prefix', 'llvm'], ...) / 'bin')

and then invokes llvm-nm / llvm-objcopy from that directory. That is a
macOS-only assumption: the ubuntu runner has no brew (Runs 28 "FileNotFoundError:
'brew'"), and the toolchain LLVM built by setup-toolchain.py compiles only the
clang project, so /opt/unixnu-linux/llvm/bin carries no llvm-nm either.

Fix: resolve the llvm bin directory from UNIXNU_LLVM_BIN when set, else probe
the standard Linux llvm toolchain locations (version-sorted, newest wins),
falling back to the original brew call last. Each candidate must contain both
llvm-nm and llvm-objcopy.
"""
import re
import sys
from pathlib import Path

wrapper = Path(sys.argv[1]) / "scripts" / "build-ath12k-wifi.py"
s = wrapper.read_text()

old = ("llvm = Path(subprocess.run(['brew', '--prefix', 'llvm'], check=True, "
       "capture_output=True, text=True).stdout.strip()) / 'bin'")
assert old in s, "brew llvm line not found; wrapper layout changed?"

new = '''import os
_llvm_bin = os.environ.get("UNIXNU_LLVM_BIN")
if not _llvm_bin:
    import glob
    _cands = sorted(glob.glob("/usr/lib/llvm-*/bin")) + ["/opt/unixnu-linux/llvm/bin"]
    _cands.sort(key=lambda p: [int(x) if x.isdigit() else 0 for x in re.findall(r"llvm-(\\d+)", p)], reverse=True)
    _llvm_bin = next((c for c in _cands if os.path.exists(os.path.join(c, "llvm-nm"))
                      and os.path.exists(os.path.join(c, "llvm-objcopy"))), None)
    if _llvm_bin is None:
        _llvm_bin = subprocess.run(["brew", "--prefix", "llvm"], check=True,
                                   capture_output=True, text=True).stdout.strip()
llvm = Path(_llvm_bin)'''
s = s.replace(old, new, 1)

if "import re" not in s.split("def ")[0]:
    s = s.replace("import hashlib", "import hashlib\nimport re", 1)
wrapper.write_text(s)
print(f"build-ath12k-wifi.py: llvm bin dir now env/probe-resolved (no brew dependency)")
