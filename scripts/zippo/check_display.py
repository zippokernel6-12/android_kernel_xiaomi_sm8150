#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Compare Zippo DTB display data with Lenovo's panel profiles."""

import hashlib
import subprocess
import sys

# Original seven-byte headers and payloads, excluding DTS comments.
# LineageOS/android_kernel_lenovo_sm8150 at 5ec6f5cefe75eb3983a8413cb63a2718f64f4c20
SOURCE = {
    "smd639-on": "6a6b62800d492faa66f3f7a5fc3e98938276d33ad8a70280e5da58e6ce0977e3",
    "smd639-off": "ba5b871899d0a3fbe9aa2e9ce54eb51618d8d934c02f49a556d3782ca8c496ce",
    "nt37700-on": "3ea5972a2ac432fdb13451c9b3654b88d380f97830f3bf20f21009207b9169e9",
    "nt37700-off": "21e6e9bd29526b1cbca9826713c64609dde31c03a70eacd05684378f03531148"
}
BATCH = 1 << 6
PANEL_MAX = {"smd639": 1023, "nt37700": 2047}
FOD_LUT = [
    0, 0xff, 1, 0xee, 2, 0xe8, 3, 0xe6,
    4, 0xe5, 6, 0xe4, 10, 0xe0, 20, 0xd5,
    30, 0xce, 45, 0xc6, 70, 0xb7, 100, 0xad,
    150, 0xa0, 227, 0x8a, 300, 0x80, 400, 0x6e,
    500, 0x5b, 600, 0x50, 800, 0x38, 1023, 0x18,
]


def legacy_bytes(data):
    """Reverse only the subset used by the two command-mode profiles."""
    result = bytearray()
    pos = 0
    while pos < len(data):
        header = data[pos:pos + 7]
        if len(header) != 7:
            raise ValueError("truncated DSI header")
        kind, ctrl, channel, flags, wait, hi, lo = header
        if ctrl or channel or flags not in (0, BATCH):
            raise ValueError("unexpected DSI routing or flags")
        size = (hi << 8) | lo
        end = pos + 7 + size
        if kind not in (0x05, 0x15, 0x39) or not size or end > len(data):
            raise ValueError("invalid DCS packet")
        if end == len(data) and flags == BATCH:
            raise ValueError("unterminated batch")
        result.extend((kind, int(flags == 0), channel, 0, wait, hi, lo))
        result.extend(data[pos + 7:end])
        pos = end
    return bytes(result)


def check_backlight(dtb):
    for variant, maximum in PANEL_MAX.items():
        node = f"/soc/display-subsystem@ae00000/zippo-{variant}"
        expected = {
            "qcom,mdss-pan-physical-width-dimension": [68],
            "qcom,mdss-pan-physical-height-dimension": [147],
            "qcom,mdss-dsi-bl-min-level": [1],
            "qcom,mdss-dsi-bl-max-level": [maximum],
            "qcom,mdss-brightness-max-level": [maximum],
            "qcom,disp-fod-dim-lut": FOD_LUT,
        }
        for prop, values in expected.items():
            raw = subprocess.check_output(
                ["fdtget", "-t", "u", dtb, node, prop], text=True)
            if [int(x) for x in raw.split()] != values:
                raise ValueError(f"{variant}: Lenovo {prop} mismatch")

        props = subprocess.check_output(
            ["fdtget", "-p", dtb, node], text=True).splitlines()
        if "qcom,mdss-dsi-bl-inverted-dbv" not in props:
            raise ValueError(f"{variant}: missing high-byte-first DBV")
        print(f"{variant}: verified brightness, dimensions and FOD LUT")


def check(dtb):
    check_backlight(dtb)
    for key, expected in SOURCE.items():
        variant, action = key.split("-")
        node = (f"/soc/display-subsystem@ae00000/zippo-{variant}"
                "/qcom,mdss-dsi-display-timings/timing")
        prop = f"qcom,mdss-dsi-{action}-command"
        state = subprocess.check_output(
            ["fdtget", "-t", "s", dtb, node, prop + "-state"], text=True)
        if state.strip() != "dsi_lp_mode":
            raise ValueError(f"{key}: expected low-power mode")
        raw = subprocess.check_output(
            ["fdtget", "-t", "bx", dtb, node, prop], text=True)
        data = bytes(int(x, 16) for x in raw.split())
        if hashlib.sha256(legacy_bytes(data)).hexdigest() != expected:
            raise ValueError(f"{key}: Lenovo packet mismatch")
        print(f"{key}: verified {len(data)} bytes")


if __name__ == "__main__":
    check(sys.argv[1])
