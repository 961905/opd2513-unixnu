#!/usr/bin/env python3
"""Run inside the UniXNU framework checkout before `unixnu build kernel`.

linux_env() hardcodes the cross-compiler target (DARWIN_TRIPLE=arm64-apple-ios17.0)
and the SDK version (UNIXNU_SDK_VERSION=17.0) that the framework's own arm64/iOS-17
baseline uses. The iceland board builds an arm64e kernel at iOS deployment 27.0
(profile os.arch=arm64e, os.ios_version=27.0): make passes -arch arm64e and
-miphoneos-version-min=27.0, and the scripts/linux/clang wrapper prepends
-target $DARWIN_TRIPLE. With the hardcoded 17.0 arm64 triple the driver ends up
with BOTH -mios-version-min=27.0 (from the make flags, canonicalized) and
--target=arm64e-apple-ios17.0.0 (from the shim), conflicting. The kernel build
itself tolerates the resulting -Woverriding-option warning (BUILD_WERROR=0), but
the archive builders (build-arm-driver.py & friends) replay the clang -MJ compile
records with -Werror appended, which turns it into a fatal error. The conflicting
record also freezes the replayed objects at deployment 17.0, which
kernel_target.check_object would then reject (it expects os.ios_version, 27.0).

Fix: let the environment (set by the workflow from the os profile) override both
values, so the shim target (-target arm64e-apple-ios27.0) agrees with the make
flags (-arch arm64e -miphoneos-version-min=27.0). Verified locally: an agreeing
pair yields no -Woverriding-option anywhere and objects carry LC 27.0.
"""
import sys
from pathlib import Path

framework = Path(sys.argv[1]) if len(sys.argv) > 1 else Path.cwd()
target = framework / "scripts" / "unixnu" / "kernel.py"

s = target.read_text()

old_sdk = "'UNIXNU_SDK_VERSION': '17.0'"
new_sdk = "'UNIXNU_SDK_VERSION': os.environ.get('UNIXNU_SDK_VERSION_OVERRIDE', '17.0')"
old_triple = "'DARWIN_TRIPLE': 'arm64-apple-ios17.0'"
new_triple = "'DARWIN_TRIPLE': os.environ.get('UNIXNU_DARWIN_TRIPLE_OVERRIDE', 'arm64-apple-ios17.0')"

# Upstream 2026-12+ linux_env() derives both values natively from the board
# profile: arch/version come from UNIXNU_XNU_ARCH / UNIXNU_IOS_VERSION (filled
# from os.ios_version=27.0 and the arm64e arch profile), and arm64e additionally
# gets -fptrauth-function-pointer-type-discrimination via CROSS_EXTRA_FLAGS.
# Accept that form unchanged — no patching needed.
if "env.get('UNIXNU_XNU_ARCH'" in s and "env.get('UNIXNU_IOS_VERSION'" in s:
    print("kernel.py: upstream derives DARWIN_TRIPLE/SDK from the board profile — override patch not needed")
    sys.exit(0)

if old_sdk not in s or old_triple not in s:
    if new_sdk in s and new_triple in s:
        print("kernel.py already reads the target overrides from the environment")
        sys.exit(0)
    sys.exit("kernel.py linux_env hardcoded values drifted; re-check target-env override")

target.write_text(s.replace(old_sdk, new_sdk).replace(old_triple, new_triple))
print("kernel.py: DARWIN_TRIPLE/UNIXNU_SDK_VERSION now env-overridable (UNIXNU_DARWIN_TRIPLE_OVERRIDE / UNIXNU_SDK_VERSION_OVERRIDE)")
