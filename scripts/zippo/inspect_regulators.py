#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Summarize Zippo rails in an existing downstream regulator_summary."""
import argparse
import json
import re
from pathlib import Path

RAILS = ("pm8150_s6", "pm8150l_s8", "pm8150l_bob", "pm8150_l5",
         "pm8150l_l3", "pm8150_l9", "pm8150_l10", "pm8150_l2")
# Downstream core.c prints one leading space plus three per supply level.
ROW = re.compile(r"^( +)(.+?)\s+(\d+)\s+(\d+)\s+(\d+)\s+"
                 r"(-?\d+)mV\s+-?\d+mA(?:\s+-?\d+m[VA]\s+-?\d+m[VA])?\s*$")
CONSUMER = re.compile(r"^( +)(\S+)\s+-?\d+mV\s+-?\d+mV\s*$")


def inspect(lines):
    stack = []
    rails = {}
    for number, line in enumerate(lines, 1):
        row = ROW.fullmatch(line)
        consumer = CONSUMER.fullmatch(line) if not row else None
        if not (row or consumer):
            if "mA" in line and "mV" in line:
                raise ValueError(f"unrecognized regulator at line {number}")
            continue
        indent, name = (row or consumer).group(1, 2)
        depth, rem = divmod(len(indent) - 1, 3)
        if rem or depth > len(stack):
            raise ValueError(f"invalid regulator nesting at line {number}")
        del stack[depth:]
        if consumer:
            if stack and stack[-1] in rails:
                rails[stack[-1]]["consumers"].append(name)
            continue
        if name in RAILS:
            if name in rails:
                raise ValueError(f"ambiguous regulator {name}")
            rails[name] = dict(parent=stack[-1] if stack else None,
                               use_count=int(row[3]), reported_mV=int(row[6]),
                               consumers=[])
        stack.append(name)
    if not rails:
        raise ValueError("no Zippo rails in downstream regulator_summary format")
    return {"rails": rails, "missing": sorted(set(RAILS) - rails.keys())}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("summary", type=Path)
    args = parser.parse_args()
    try:
        with args.summary.open(encoding="utf-8") as source:
            print(json.dumps(inspect(source), indent=2, sort_keys=True))
    except (OSError, ValueError) as error:
        parser.error(str(error))
