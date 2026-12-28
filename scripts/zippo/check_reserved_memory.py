#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Check fixed Zippo reserved-memory coverage in a compiled DTB using fdtget."""

import argparse
import subprocess
from pathlib import Path

# Fixed intervals from the Lenovo SM8150 v2 downstream DTB. They may be
# split into several reservations by Linux 6.12. Dynamic DMA pools are
# intentionally not included: their allocation policy needs a separate review.
# (name, address, length, require no-map)
REQUIRED = (
    ("hyp", 0x85700000, 0x600000, True),
    ("xbl-aop", 0x85e00000, 0x140000, True),
    ("smem", 0x86000000, 0x200000, True),
    ("removed", 0x86200000, 0x5500000, True),
    ("camera", 0x8b700000, 0x500000, True),
    ("wlan", 0x8bc00000, 0x180000, True),
    ("npu", 0x8bd80000, 0x80000, True),
    ("adsp", 0x8be00000, 0x1e00000, True),
    ("modem", 0x8dc00000, 0x9600000, True),
    ("video", 0x97200000, 0x500000, True),
    ("slpi", 0x97700000, 0x1400000, True),
    ("ipa-fw", 0x98b00000, 0x10000, True),
    ("ipa-gsi", 0x98b10000, 0x5000, True),
    ("gpu", 0x98b15000, 0x2000, True),
    ("spss", 0x98c00000, 0x100000, True),
    ("cdsp", 0x98d00000, 0x1400000, True),
    ("splash", 0x9c000000, 0x2400000, False),
    ("qseecom", 0x9e400000, 0x1400000, True),
    ("cdsp-sec", 0xa4c00000, 0x3c00000, True),
    ("pstore", 0xaff00000, 0x100000, False),
)


def audit(ranges):
    """Return all errors for (name, start, end-exclusive, no-map) intervals."""
    ranges = sorted(ranges, key=lambda x: (x[1], x[2]))
    errors = []
    previous = None
    for name, start, end, no_map in ranges:
        if start >= end:
            errors.append(f"{name}: invalid or empty interval")
            continue
        if previous is not None and start < previous[2]:
            errors.append(f"{previous[0]} overlaps {name} at {start:#x}")
        if previous is None or end > previous[2]:
            previous = (name, start, end)
    for name, start, length, need_no_map in REQUIRED:
        cursor = start
        target = start + length
        for _, lo, hi, no_map in ranges:
            if hi <= cursor or (need_no_map and not no_map):
                continue
            if lo > cursor:
                break
            cursor = max(cursor, hi)
            if cursor >= target:
                break
        if cursor < target:
            errors.append(f"{name}: missing {'no-map ' if need_no_map else ''}coverage at {cursor:#x} through {target:#x}")
    return errors


def from_dtb(path):
    def fdtget(*args):
        return subprocess.check_output(
            ["fdtget", *map(str, args)], text=True, stderr=subprocess.PIPE
        ).strip()

    root = "/reserved-memory"
    for prop in ("#address-cells", "#size-cells"):
        if fdtget("-t", "x", path, root, prop) != "2":
            raise ValueError(f"expected two cells for {prop}")
    ranges = []
    for child in fdtget("-l", path, root).splitlines():
        node = f"{root}/{child}"
        props = fdtget("-p", path, node).splitlines()
        if "status" in props and fdtget("-t", "s", path, node, "status") not in ("okay", "ok"):
            continue
        if "reg" not in props:
            continue
        cells = [int(x, 16) for x in fdtget("-t", "x", path, node, "reg").split()]
        if not cells or len(cells) % 4:
            raise ValueError(f"invalid reg property: {node}")
        for i in range(0, len(cells), 4):
            addr = (cells[i] << 32) | cells[i + 1]
            size = (cells[i + 2] << 32) | cells[i + 3]
            ranges.append((node, addr, addr + size, "no-map" in props))
    return ranges


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dtb", type=Path)
    args = parser.parse_args()
    try:
        ranges = from_dtb(args.dtb)
        errors = audit(ranges)
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        parser.exit(2, f"error: {error}\n")
    for name, start, end, no_map in sorted(ranges, key=lambda x: x[1]):
        print(f"{start:#010x}-{end:#010x} {'no-map' if no_map else 'mapped':6} {name}")
    if errors:
        parser.exit(1, "\n".join(errors) + "\n")
    print(f"PASS: {len(REQUIRED)} original fixed intervals covered; no overlaps")


if __name__ == "__main__":
    main()
