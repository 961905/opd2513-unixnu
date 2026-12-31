#!/usr/bin/env python3
"""Run inside the UniXNU-iceland device checkout before `unixnu build kernel`.

The device package builder's run() helper keeps only the last 5000 characters of
a failed command's output: `res.stdout[-5000:]`. When the cross clang crashes
while compiling the sheng touch driver (NativeHidInput.cpp), the echoed command
line alone (~200 -D flags, several KB) eats that budget, so the assertion
message and stack frames #0-#39 that identify the compiler bug are cut off —
Runs 17/18/19 all show the crash starting mid-line at frame #40. Keep the full
output instead; it flows into the framework's out/**/logs/*.log and the CI
iceland-build-logs artifact.
"""
import sys
from pathlib import Path

device = Path(sys.argv[1]) if len(sys.argv) > 1 else Path.cwd()
target = device / "package" / "build-iceland-legacy-display.py"

s = target.read_text()

old = "res.stdout[-5000:]"
new = "res.stdout"

if old not in s:
    if "{cmd}\\n{res.stdout}" in s:
        print("build-iceland-legacy-display.py already keeps the full failure output")
        sys.exit(0)
    sys.exit("build-iceland-legacy-display.py run() tail truncation drifted; re-check output capture")

target.write_text(s.replace(old, new))
print("build-iceland-legacy-display.py: run() now keeps the full failure output (no -5000 tail)")
