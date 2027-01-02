#!/usr/bin/env python3
"""Run inside the UniXNU-iceland checkout before the archive-11
build-iceland-legacy-display.py step.

Run 76 exposed the third face of the c51e631 merge debt (after the
scan_done(int) signature and the phantom nw_wifi_trigger_recovery,
both fixed in fix-iceland-wifi-nwabi.py): the legacy-display builder's
new _move_text_const_to_data_const pass (upstream 97758fa, 2026-12-30)
hard-codes out/wifi/IcelandWifiProbe.o in its object list, but
IcelandWifiProbe.cpp was deleted back in cf1ca4e (2026-12-05) --
build_wifi.py compiles and returns only IcelandWifiRuntime.o,
IcelandWifiNet.o and the Ath12kWifi objects. Upstream main therefore
crashes in archive-11 with FileNotFoundError and, as with the wifi
ABI, the author has never run this path against the tree they merged:

  FileNotFoundError: .../tree/build/native-legacy-display/wifi/
  IcelandWifiProbe.o
    build-iceland-legacy-display.py:717 in main
    -> _move_text_const_to_data_const(_obj)

The archive itself already uses *wifi_objs (the builder's own return
list), so only the hard-coded move list is stale. This script drops
the dead entry from it; the move helper tolerates every remaining
object because each is produced earlier in the same run().
"""
import sys
from pathlib import Path

pkg = Path(sys.argv[1]) / "package"
builder = pkg / "build-iceland-legacy-display.py"
s = builder.read_text()

old = "out / 'usb/IcelandDwc3.late.o', out / 'wifi/IcelandWifiProbe.o',\n"
new = "out / 'usb/IcelandDwc3.late.o',\n"
assert old in s, "legacy-display: hard-coded IcelandWifiProbe.o entry not found; layout changed?"
s = s.replace(old, new, 1)
assert "IcelandWifiProbe" not in s, "legacy-display: an IcelandWifiProbe reference survived"
builder.write_text(s)

print("legacy-display: dropped dead IcelandWifiProbe.o from the "
      "_move_text_const_to_data_const list (upstream 97758fa vs cf1ca4e debt)")
