# SPDX-License-Identifier: GPL-2.0-only
"""Exercise the inspector using synthetic in-memory header fields."""
import io
import struct
import unittest
from unittest.mock import Mock

from inspect_boot_header import inspect, ramdisk_format


class RamdiskTests(unittest.TestCase):
    def test_signatures(self):
        for prefix, expected in (
            ("1f8b08", "gzip"), ("02214c18", "lz4-legacy"),
            ("04224d18", "lz4-frame"), ("28b52ffd", "zstd"),
            ("303730373031", "cpio-newc"), ("303730373032", "cpio-crc"),
            ("1f8b", "unknown"), ("", "absent"),
        ):
            with self.subTest(prefix=prefix):
                self.assertEqual(ramdisk_format(bytes.fromhex(prefix)), expected)

    def test_size_and_alignment(self):
        page = 4096
        for size, expected in ((0, "absent"), (2, "unknown"), (3, "gzip")):
            with self.subTest(size=size):
                data = bytearray(page * 4)
                struct.pack_into("<8s10I", data, 0, b"ANDROID!", page + 1,
                                 0, size, 0, 0, 0, 0, page, 1, 0)
                struct.pack_into("<I", data, 1644, 1648)
                data[3 * page:3 * page + 3] = bytes.fromhex("1f8b08")
                path = Mock()
                path.open.return_value = io.BytesIO(data)
                result = inspect(path)["ramdisk"]
                self.assertEqual(result["offset"], 3 * page)
                self.assertEqual(result["format"], expected)
                path.open.assert_called_once_with("rb")


if __name__ == "__main__":
    unittest.main()
