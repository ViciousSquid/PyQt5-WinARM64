from __future__ import annotations

import base64
import csv
import hashlib
import io
import shutil
import zipfile
from pathlib import Path

ROOT = Path("PyQt5_sip-12.15.0")
DIST = Path("dist")
DIST.mkdir(exist_ok=True)
wheel_name = "PyQt5_sip-12.15.0-cp311-abi3-win_arm64.whl"
wheel_path = DIST / wheel_name

pkg = ROOT / "PyQt5"
pyds = sorted(pkg.glob("sip*.pyd"))
if len(pyds) != 1:
    raise SystemExit(f"Expected one SIP extension, found: {pyds}")

src_pyd = pyds[0]
dst_pyd = pkg / "sip.abi3-win_arm64.pyd"
if src_pyd != dst_pyd:
    if dst_pyd.exists():
        dst_pyd.unlink()
    src_pyd.rename(dst_pyd)

egg = next(ROOT.glob("*.egg-info"))
metadata = egg / "PKG-INFO"
top_level = egg / "top_level.txt"
license_file = ROOT / "LICENSE"
for required in (metadata, top_level, license_file, dst_pyd):
    if not required.exists():
        raise SystemExit(f"Missing required wheel input: {required}")

dist_info = ROOT / "PyQt5_sip-12.15.0.dist-info"
if dist_info.exists():
    shutil.rmtree(dist_info)
dist_info.mkdir()

(dist_info / "METADATA").write_bytes(metadata.read_bytes())
(dist_info / "top_level.txt").write_bytes(top_level.read_bytes())
(dist_info / "LICENSE").write_bytes(license_file.read_bytes())
(dist_info / "WHEEL").write_text(
    "Wheel-Version: 1.0\n"
    "Generator: Fio/SIP ABI3 audit packager\n"
    "Root-Is-Purelib: false\n"
    "Tag: cp311-abi3-win_arm64\n",
    encoding="utf-8",
)

files = [dst_pyd, dist_info / "METADATA", dist_info / "top_level.txt", dist_info / "LICENSE", dist_info / "WHEEL"]
rows: list[tuple[str, str, int]] = []
for path in files:
    rel = path.as_posix()
    data = path.read_bytes()
    digest = base64.urlsafe_b64encode(hashlib.sha256(data).digest()).rstrip(b"=").decode("ascii")
    rows.append((rel, "sha256=" + digest, len(data)))
rows.append(("PyQt5_sip-12.15.0.dist-info/RECORD", "", 0))

record_buf = io.StringIO(newline="")
writer = csv.writer(record_buf, lineterminator="\n")
writer.writerows(rows)
(dist_info / "RECORD").write_text(record_buf.getvalue(), encoding="utf-8")

with zipfile.ZipFile(wheel_path, "w", compression=zipfile.ZIP_DEFLATED) as z:
    for path in files + [dist_info / "RECORD"]:
        z.write(path, path.relative_to(ROOT).as_posix())

print("WHEEL", wheel_path)
print("PYD", dst_pyd)
print("PYD_SHA256", hashlib.sha256(dst_pyd.read_bytes()).hexdigest())
print("WHEEL_SHA256", hashlib.sha256(wheel_path.read_bytes()).hexdigest())
