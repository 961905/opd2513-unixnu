#!/usr/bin/env python3
"""Extract and AEA-decrypt the OS.dmg from the board's IPSW (macOS runners only).

The payload job cannot run `./unixnu ipsw` (the command needs an action argument)
and `ipsw fetch` pulls only the small profile components, never OS.dmg. This
helper drives the framework's own Context + Ipsw against the already-fetched
build tree, so extraction goes through the exact production path: HTTP-range
streaming, BuildManifest identity validation, sha256 pins, then /usr/bin/aea +
`ipsw fw aea --key` decryption cached under out/ipsw/<build>/.

Usage:
  extract-os-dmg.py <framework-dir> <device-dir> <out-root>

<framework-dir> is the UniXNU checkout, <device-dir> the UniXNU-iceland checkout
with board.toml, <out-root> the same UNIXNU_OUT the configure step used (feeds
cache and ipsw cache live under it). Prints the plain OS.dmg path on stdout.
"""
import argparse
import sys
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('framework', type=Path)
    parser.add_argument('device', type=Path)
    parser.add_argument('out_root', type=Path)
    parser.add_argument('--os', default=None, help='OS profile name when board.toml does not pin one')
    args = parser.parse_args()

    framework = args.framework.resolve()
    device = args.device.resolve()
    out_root = args.out_root.resolve()
    for label, path in (('framework', framework), ('device', device)):
        if not path.is_dir():
            print(f'extract-os-dmg: {label} not a directory: {path}', file=sys.stderr)
            return 2
    if not (device / 'board.toml').is_file():
        print(f'extract-os-dmg: {device} has no board.toml', file=sys.stderr)
        return 2

    sys.path.insert(0, str(framework / 'scripts'))
    from unixnu import config
    from unixnu.ipsw import Ipsw

    # Context needs a command namespace; the fields profiles.load/feeds read are
    # command, os, local*, jobs. Real command 'tree' keeps allow_fetch=False: the
    # payload job has already run unixnu fetch, so the SoC module is cached.
    # load_build_options (upstream 2027-01: unconditionally args.target) touches
    # the build-option fields too — seed every one it can read so upstream drift
    # cannot AttributeError the helper again.
    ns = argparse.Namespace(
        command='tree', os=args.os, out=str(out_root), device=str(device),
        jobs=0, local=None, local_module=[],
        local_drivers=None, local_kits=None, local_patches=None,
        local_scripts=None, local_package=None,
        # build-option fields read by config.load_build_options
        config=None, target=None, build_config=None, kernel_arg=[],
        ipsw=None, ramdisk=None, unique_chip_id=None,
        boot_menu_theme=None, gpu_backend=None,
    )
    ctx = config.Context(ns)
    source = Ipsw(ctx)
    image = source.disk_image('OS')
    print(image)
    return 0


if __name__ == '__main__':
    sys.exit(main())
