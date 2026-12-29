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


def fdt_summary(data):
    """Read the root identifiers of one flattened device tree."""
    if len(data) < 40:
        raise ValueError("truncated FDT header")
    magic, size, st, ss, rsv, ver, last, cpu, str_size, st_size = struct.unpack_from(">10I", data)
    if (magic != 0xd00dfeed or ver != 17 or not 40 <= size <= len(data)
            or not 40 <= st <= size or not 40 <= ss <= size
            or st + st_size > size or ss + str_size > size
            or not 40 <= rsv < size or st_size < 8):
        raise ValueError("invalid FDT header")
    strings = data[ss:ss + str_size]
    if struct.unpack_from(">I", data, st)[0] != 1 or data[st + 4] != 0:
        raise ValueError("invalid FDT root")
    pos = st + 8
    props = {}
    while pos + 4 <= st + st_size:
        token = struct.unpack_from(">I", data, pos)[0]
        pos += 4
        if token == 4:
            continue
        if token in (1, 2):
            break
        if token != 3 or pos + 8 > st + st_size:
            raise ValueError("invalid FDT root property")
        length, name_off = struct.unpack_from(">II", data, pos)
        pos += 8
        if pos + length > st + st_size or name_off >= len(strings):
            raise ValueError("FDT property out of bounds")
        end = strings.find(b"\0", name_off)
        if end < 0:
            raise ValueError("unterminated FDT property name")
        name = strings[name_off:end].decode("ascii")
        props[name] = data[pos:pos + length]
        pos = aligned(pos + length, 4)
    result = {"size": size}
    for key in ("model", "compatible"):
        if key in props:
            result[key] = props[key].rstrip(b"\0").decode("ascii", "replace").split("\0")
    for key in ("qcom,msm-id", "qcom,board-id"):
        if key in props and len(props[key]) % 4 == 0:
            result[key] = list(struct.unpack(">" + "I" * (len(props[key]) // 4), props[key]))
    return result


def inspect_dtbo(path):
    with path.open("rb") as f:
        header = f.read(32)
        f.seek(0, 2)
        file_size = f.tell()
        if len(header) != 32:
            raise ValueError("truncated DTBO header")
        magic, total, hdr, entry_size, count, offset, page, version = struct.unpack(">8I", header)
        if (magic != 0xd7b7ab1e or version != 0 or hdr != 32 or entry_size != 32
                or not hdr <= offset <= total <= file_size
                or count > (total - offset) // entry_size):
            raise ValueError("invalid or unsupported DTBO table")
        entries = []
        for i in range(count):
            f.seek(offset + i * entry_size)
            size, start, ident, rev, *custom = struct.unpack(">8I", f.read(entry_size))
            if start < offset + count * entry_size or not 40 <= size <= total - start:
                raise ValueError("DTBO entry out of bounds")
            f.seek(start)
            root = fdt_summary(f.read(size))
            if root["size"] != size:
                raise ValueError("DTBO FDT size mismatch")
            entries.append({"offset": start, "size": size, "id": ident,
                            "revision": rev, "custom": custom, "root": root})
    return {"file_size": file_size, "table_size": total, "page_size": page,
            "version": version, "entries": entries}


def ramdisk_format(prefix):
    """Classify the initial signature only, without unpacking any data."""
    if not prefix:
        return "absent"
    for magic, name in (
        (bytes.fromhex("1f8b08"), "gzip"),
        (bytes.fromhex("02214c18"), "lz4-legacy"),
        (bytes.fromhex("04224d18"), "lz4-frame"),
        (bytes.fromhex("28b52ffd"), "zstd"),
        (b"070701", "cpio-newc"),
        (b"070702", "cpio-crc"),
    ):
        if prefix.startswith(magic):
            return name
    return "unknown"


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
        f.seek(ramdisk_offset)
        ramdisk_kind = ramdisk_format(f.read(min(6, ramdisk_size)))
        f.seek(kernel_offset)
        kernel_header = f.read(min(84, kernel_size))
        wrapper = None
        dtbs = []
        if kernel_header[:16] == b"UNCOMPRESSED_IMG":
            if len(kernel_header) < 84:
                raise ValueError("truncated Lenovo kernel wrapper")
            image_size = struct.unpack_from("<I", kernel_header, 16)[0]
            if not 64 <= image_size <= kernel_size - 20:
                raise ValueError("invalid Lenovo wrapper image size")
            if kernel_header[76:80] != bytes.fromhex("41524d64"):
                raise ValueError("missing ARM64 magic inside Lenovo wrapper")
            wrapper = {"header_size": 20, "image_size": image_size}
            kernel_format = "Lenovo UNCOMPRESSED_IMG"
            position = 20 + image_size
            while position < kernel_size:
                f.seek(kernel_offset + position)
                dtb_header = f.read(min(40, kernel_size - position))
                if len(dtb_header) < 40 or dtb_header[:4] != bytes.fromhex("d00dfeed"):
                    raise ValueError("unexpected payload after wrapped Image")
                size = struct.unpack_from(">I", dtb_header, 4)[0]
                if not 40 <= size <= kernel_size - position:
                    raise ValueError("appended DTB out of bounds")
                f.seek(kernel_offset + position)
                root = fdt_summary(f.read(size))
                dtbs.append({"kernel_offset": position, "root": root})
                position += size
        elif kernel_header[56:60] == bytes.fromhex("41524d64"):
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
                   "load_address": hex(kernel_addr), "format": kernel_format,
                   "wrapper": wrapper, "appended_dtbs": dtbs},
        "ramdisk": {"size": ramdisk_size, "offset": ramdisk_offset,
                    "format": ramdisk_kind, "load_address": hex(ramdisk_addr)},
        "second": {"size": second_size, "offset": second_offset,
                   "load_address": hex(second_addr)},
        "tags_address": hex(tags_addr),
        "recovery_dtbo": {"size": dtbo_size, "offset": dtbo_offset},
        "payload_end": end,
        "avb_footer_magic_present": footer_present,
        "note": "Header and FDT root inspection only; DTB selection, AVB verification and bootability are not established."
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("boot_image", type=Path)
    parser.add_argument("--dtbo", type=Path, help="optionally inspect a v0 DTBO table")
    args = parser.parse_args()
    try:
        result = inspect(args.boot_image)
        if args.dtbo:
            result["dtbo"] = inspect_dtbo(args.dtbo)
    except (OSError, ValueError) as error:
        parser.exit(2, f"error: {error}\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
