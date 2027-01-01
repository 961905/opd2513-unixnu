#!/usr/bin/env python3
"""Wire the iceland board-hooks archive into the device repo (Run 35 follow-up).

Run 35 reached the final kernel link for the first time and died on 21
undefined symbols: the framework components the CI fetches at main HEAD grew
new weak_import references after the sibling bring-up's green run (UniXNU
main bumped GopFramebuffer/AppleKeyStoreState on 2026-12-28, Adreno740 on
2026-12-27), and the device probes' own weak_imports (armcpu_* counters)
never had a definer anywhere. The m2468 precedent fixes exactly this class of
failure: a board-hooks archive with strong inert definitions, listed as a
device: archive so the kernel driver builds it BEFORE the bootstrap and final
link passes, and linked through CONFIG_XNU_EXTRA_LD_ARCHIVES (the defconfig
value flows through xnu_env into build-xnu-4k-baseline.sh's KERNEL_EXTRA_
ARCHIVES at line 815).

This script makes the three m2468-shaped edits in the UniXNU-iceland
checkout, all assert-guarded so a layout change fails loudly instead of
silently skipping the fix:

  1. copies ci-overrides' build-board-hooks-iceland.py into
     <device>/scripts/build-board-hooks-iceland.py (archive plan "device:"
     scripts run from the assembled tree's scripts/ directory);
  2. appends `"device:scripts/build-board-hooks-iceland.py"` to board.toml's
     [kernel] archives (after build-iceland-adreno840.py, before the "]" —
     the position only decides the archive label; the link uses the defconfig
     flag below);
  3. appends CONFIG_XNU_EXTRA_LD_ARCHIVES to configs/iceland_macos_defconfig
     with the -Wl,-force_load form m2468 uses (force_load so ld64 keeps the
     hook objects despite the archive being scanned after the members that
     reference them are already resolved — ld scans archives left to right
     and would otherwise drop the still-unreferenced members).
"""
import shutil
import sys
from pathlib import Path

device = Path(sys.argv[1])

builder_src = Path(__file__).resolve().parent / "build-board-hooks-iceland.py"
builder_dst = device / "scripts" / "build-board-hooks-iceland.py"
shutil.copy2(builder_src, builder_dst)
print(f"copied builder -> {builder_dst.relative_to(device)}")

board = device / "board.toml"
s = board.read_text()
entry = '"device:scripts/build-board-hooks-iceland.py",'
if entry not in s:
    anchor = '  "build-iceland-adreno840.py",\n]'
    assert anchor in s, "board.toml archives block layout changed; no adreno840 tail"
    s = s.replace(
        anchor,
        '  "build-iceland-adreno840.py",\n'
        "  # Inert definitions of the board hooks the drifted driver mains and the\n"
        "  # device probes reference (ld64 refuses weak undefined symbols in a\n"
        "  # -kernel link; Run 35's final-link failure); linked through\n"
        "  # CONFIG_XNU_EXTRA_LD_ARCHIVES. m2468's device:scripts/build-board-hooks.py\n"
        "  # pattern.\n"
        f"  {entry}\n]",
        1,
    )
    board.write_text(s)
    print("board.toml: archives += device:scripts/build-board-hooks-iceland.py")
else:
    print("board.toml: archives entry already present")

defconfig = device / "configs" / "iceland_macos_defconfig"
s = defconfig.read_text()
line = 'CONFIG_XNU_EXTRA_LD_ARCHIVES="-Wl,-force_load,{tree}/build/board-hooks/libBoardHooks.a"'
if line not in s:
    if not s.endswith("\n"):
        s += "\n"
    s += (
        "# Run 35 follow-up: the final link's 21 undefined board hooks (framework\n"
        "# submodule drift + unsatisfied probe weak_imports); build-board-hooks-\n"
        "# iceland.py (device: archive above) builds the archive this force-loads.\n"
        f"{line}\n"
    )
    defconfig.write_text(s)
    print("iceland_macos_defconfig: += CONFIG_XNU_EXTRA_LD_ARCHIVES (force_load board hooks)")
else:
    print("iceland_macos_defconfig: CONFIG_XNU_EXTRA_LD_ARCHIVES already present")
