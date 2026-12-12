#!/usr/bin/env python3
"""Assemble the PyCoral wheel from a staged package tree.

The native extension is cross-built by CMake, so setuptools is not involved;
this writes the wheel archive and its dist-info directly.
Usage: make_wheel.py <stage_dir> <dist_dir> --litert-version X --requires REQ
"""
import argparse
import base64
import hashlib
import pathlib
import re
import zipfile

TAG = "cp313-cp313-linux_aarch64"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("stage", type=pathlib.Path)
    ap.add_argument("dist", type=pathlib.Path)
    ap.add_argument("--litert-version", required=True)
    ap.add_argument("--requires", action="append", default=[])
    ap.add_argument("--variant", required=True, choices=["std", "max"],
                    help="bundled libedgetpu variant, recorded in the version")
    args = ap.parse_args()

    init = (args.stage / "pycoral" / "__init__.py").read_text()
    base = re.search(r"^__version__\s*=\s*['\"](.*)['\"]", init, re.M).group(1)
    version = f"{base}+litert{args.litert_version}.{args.variant}"
    dist_info = f"pycoral-{version}.dist-info"

    metadata = [
        "Metadata-Version: 2.1",
        "Name: pycoral",
        f"Version: {version}",
        f"Summary: Coral Python API (built against LiteRT, bundles libedgetpu {args.variant})",
        "Home-page: https://github.com/feranick/pycoral",
        "License: Apache 2",
        "Requires-Python: >=3.13,<3.14",
        "Requires-Dist: numpy>=1.24.4",
        "Requires-Dist: Pillow>=10.0.0",
    ] + [f"Requires-Dist: {r}" for r in args.requires]
    wheel = [
        "Wheel-Version: 1.0",
        "Generator: coral-dev edgetpu/cmake/make_wheel.py",
        "Root-Is-Purelib: false",
        f"Tag: {TAG}",
    ]
    files = {
        str(p.relative_to(args.stage)): p.read_bytes()
        for p in sorted(args.stage.rglob("*")) if p.is_file()
    }
    files[f"{dist_info}/METADATA"] = ("\n".join(metadata) + "\n").encode()
    files[f"{dist_info}/WHEEL"] = ("\n".join(wheel) + "\n").encode()
    files[f"{dist_info}/top_level.txt"] = b"pycoral\n"

    record = []
    for name, data in files.items():
        digest = base64.urlsafe_b64encode(
            hashlib.sha256(data).digest()).rstrip(b"=").decode()
        record.append(f"{name},sha256={digest},{len(data)}")
    record.append(f"{dist_info}/RECORD,,")
    files[f"{dist_info}/RECORD"] = ("\n".join(record) + "\n").encode()

    out = args.dist / f"pycoral-{version}-{TAG}.whl"
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, data in files.items():
            info = zipfile.ZipInfo(name, date_time=(2026, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = (0o755 if name.endswith(".so") or ".so." in name
                                  else 0o644) << 16
            zf.writestr(info, data)
    print(out)


if __name__ == "__main__":
    main()
