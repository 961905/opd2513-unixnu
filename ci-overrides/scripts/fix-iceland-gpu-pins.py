#!/usr/bin/env python3
"""Run inside the UniXNU-iceland checkout before build-iceland-adreno840.py.

Run 33 died at the first GPU archive step:

  FATAL: Missing GPU firmware: .../inputs/gpu-fw/gen80200_gmu.bin

build-iceland-adreno840.py embeds four gen80200 blobs from
ICELAND_GPU_FW_DIR (default <workspace>/inputs/gpu-fw, staged by the
checkout step from the private firmware repo 961905/opd2513-firmware)
and verifies each against hard-coded SHA-256 pins.

Those pins are from the author's unit at stock 11.A.38. Two of the four
are not device-specific and match ours byte for byte:

  gen80200_aqe.fw  ed7916ca...  (generic gen8_2_1 AQE microcode; also in
                  Lenovo/Legion and Xiaomi/myron manifests)
  gen80200_sqe.fw  1f1c7bae...  (SQE 0x103, stock 11.A.38; also in
                  mzakamin-hub/iceland-firmware iceland-gpu-stock)

The other two are firmware builds that ship per OTA and per device
family, and ours differ:

  gen80200_gmu.bin  pin 7e2f9381 (112570 B, GMU v5.3.39, kind=2 word
                  0x50030027) vs this device 95c6774e (112510 B, GMU
                  v5.3.38, kind=2 word 0x50030026, OTA 11.A.37)
  gen80200_zap.mbn  pin 36ed0f27 (no public source anywhere - the Pad 4
                  11.A.38 zap is d185bfc9, our 11.A.37 zap is 5f403a0b)

No public copy of the pinned gmu/zap exists (checked linux-firmware,
iceland-firmware, iceland-mainline, myron, Zaviya, and every repo
GitHub code search returns for the pin hashes: manifest text only).
The blobs this kernel will actually run against are the ones on the
target device, so the pins are moved to this unit's 11.A.37 extraction
(gpu-fw/ in the same private repo). The GMU header layout is identical
across all three variants seen (23 blocks, same base addresses), and
the iceland driver carries no firmware-version-dependent logic, so the
11.A.37 GMU/SQE pair - one self-consistent OTA - is the safe set.
"""
import sys
from pathlib import Path

builder = Path(sys.argv[1]) / "package" / "build-iceland-adreno840.py"
s = builder.read_text()

# OTA 11.A.37 extraction from the target unit (private repo gpu-fw/)
OLD = {
    "'iceland_gmu_firmware': ('gen80200_gmu.bin', "
    "'7e2f9381dbae6ba3eda632e51e07377a90a9549e2e164a033255ab4ecd431ba8')":
    "'iceland_gmu_firmware': ('gen80200_gmu.bin', "
    "'95c6774eb42e883a45da2f07192d86cb2ba1aefc7839df3657ab151b67e7cdb1')",
    "'iceland_zap_firmware': ('gen80200_zap.mbn', "
    "'36ed0f27e04909bc961286041ae918fbf9f81e7d88381b6b87a1a3ccf12cb862')":
    "'iceland_zap_firmware': ('gen80200_zap.mbn', "
    "'5f403a0b169bead5daae695bef72daa1a95485f9123c2678d36c974b1c92f1f3')",
}
for old, new in OLD.items():
    assert old in s, f"pin line not found: {old[:60]}...; builder layout changed?"
    s = s.replace(old, new, 1)
assert "7e2f9381" not in s and "36ed0f27" not in s, "an 11.A.38 pin survived"
builder.write_text(s)

print("build-iceland-adreno840.py: gmu/zap re-pinned to OPD2513 11.A.37 "
      "extraction (aqe/sqe pins unchanged, already match)")
