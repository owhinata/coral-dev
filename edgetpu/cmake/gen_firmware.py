#!/usr/bin/env python3
"""Generate usb_latest_firmware.h from the Edge TPU USB firmware blobs.

Equivalent to the `firmware` target of libedgetpu/makefile_build/Makefile.
Usage: gen_firmware.py <output.h> <firmware.bin>...
"""
import pathlib
import sys

out, *blobs = sys.argv[1:]
lines = ["namespace {"]
for blob in blobs:
    path = pathlib.Path(blob)
    name = path.stem
    data = path.read_bytes()
    lines.append(f"const unsigned char {name} [] = {{")
    for i in range(0, len(data), 12):
        lines.append("  " + ", ".join(f"0x{b:02x}" for b in data[i:i + 12]) + ",")
    lines.append("};")
    lines.append(f"constexpr unsigned int {name}_len = "
                 f"sizeof({name})/sizeof(unsigned char);")
    lines.append("")
lines.append("} // namespace")
pathlib.Path(out).parent.mkdir(parents=True, exist_ok=True)
pathlib.Path(out).write_text("\n".join(lines) + "\n")
