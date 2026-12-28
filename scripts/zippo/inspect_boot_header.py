#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Inspect an existing Android boot header v1 without extracting or writing it."""

import argparse
import json
import struct
from pathlib import Path

HEADER_SIZE = 1648
ZIPPO_PAGE_SIZE = 4096
ZIPPO_BOOT_PARTITION_SIZE = 100663296


def aligned(size, page):
    return (size + page - 1) // page * page


def inspect(path):
    with path.open("rb") as f:
        header = f.read(HEADER_SIZE)
        f.seek(0, 2)
        file_size = f.tell()
        if len(header) != HEADER_SIZE or header[:8] != b"ANDROID!":
            raise ValueError("not a complete Android boot header")
        (kernel_size, kernel_addr, ramdisk_size, ramdisk_addr,
         second_size, second_addr, tags_addr, page, version,
         os_version) = struct.unpack_from("<10I", header, 8)
        if version != 1:
            raise ValueError(f"unsupported header version {version}; expected v1")
        dtbo_size, dtbo_offset, header_size = struct.unpack_from("<IQI", header, 1632)
        if header_size != HEADER_SIZE:
            raise ValueError(f"unexpected v1 header size {header_size}")
        if page < HEADER_SIZE or page & (page - 1):
            raise ValueError(f"invalid page size {page}")
        if not kernel_size:
            raise ValueError("empty kernel payload")
        kernel_offset = page
        ramdisk_offset = kernel_offset + aligned(kernel_size, page)
        second_offset = ramdisk_offset + aligned(ramdisk_size, page)
        end = second_offset + aligned(second_size, page)
        if end > file_size:
            raise ValueError("truncated kernel/ramdisk/second-stage payload")
        if dtbo_size:
            if dtbo_offset != end or dtbo_offset + dtbo_size > file_size:
                raise ValueError("invalid or truncated recovery DTBO payload")
            end += aligned(dtbo_size, page)
            if end > file_size:
                raise ValueError("truncated recovery DTBO padding")
        f.seek(kernel_offset)
        kernel_header = f.read(min(64, kernel_size))
        if kernel_header[56:60] == bytes.fromhex("41524d64"):
            kernel_format = "arm64 Image"
        elif kernel_header[:2] == bytes.fromhex("1f8b"):
            kernel_format = "gzip"
        else:
            kernel_format = "unknown"
        f.seek(-64, 2)
        footer_present = f.read(4) == b"AVBf"

    return {
        "file_size": file_size,
        "header_version": version,
        "header_size": header_size,
        "page_size": page,
        "zippo_expected_page_size": ZIPPO_PAGE_SIZE,
        "page_size_matches": page == ZIPPO_PAGE_SIZE,
        "zippo_boot_partition_size": ZIPPO_BOOT_PARTITION_SIZE,
        "fits_boot_partition": file_size <= ZIPPO_BOOT_PARTITION_SIZE,
        "kernel": {"size": kernel_size, "offset": kernel_offset,
                   "load_address": hex(kernel_addr), "format": kernel_format},
        "ramdisk": {"size": ramdisk_size, "offset": ramdisk_offset,
                    "load_address": hex(ramdisk_addr)},
        "second": {"size": second_size, "offset": second_offset,
                   "load_address": hex(second_addr)},
        "tags_address": hex(tags_addr),
        "recovery_dtbo": {"size": dtbo_size, "offset": dtbo_offset},
        "payload_end": end,
        "avb_footer_magic_present": footer_present,
        "note": "Header inspection only; DTB selection, AVB verification and bootability are not established."
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("boot_image", type=Path)
    args = parser.parse_args()
    try:
        result = inspect(args.boot_image)
    except (OSError, ValueError) as error:
        parser.exit(2, f"error: {error}\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
