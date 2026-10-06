from __future__ import annotations

import base64
import csv
import hashlib
import io
import re
import shutil
import zipfile
from pathlib import Path

src = Path("PyQt5_sip-12.15.0-cp311-cp311-win_arm64.whl")
out = Path("PyQt5_sip-12.15.0-cp311-abi3-win_arm64.whl")
root = Path("_sip_repack")
shutil.rmtree(root, ignore_errors=True)
root.mkdir()

with zipfile.ZipFile(src) as z:
    z.extractall(root)

pyd = next(root.glob("PyQt5/sip*.pyd"))
pyd.rename(root / "PyQt5/sip.abi3-win_arm64.pyd")

dist_info = next(root.glob("*.dist-info"))
wheel = dist_info / "WHEEL"
wheel.write_text(
    re.sub(r"^Tag:.*$", "Tag: cp311-abi3-win_arm64", wheel.read_text(), flags=re.M),
    encoding="utf-8",
)

record = dist_info / "RECORD"
files = [p for p in root.rglob("*") if p.is_file() and p != record]
rows = []
for path in files:
    data = path.read_bytes()
    digest = base64.urlsafe_b64encode(hashlib.sha256(data).digest()).rstrip(b"=").decode()
    rows.append((path.relative_to(root).as_posix(), f"sha256={digest}", str(len(data))))
rows.append((record.relative_to(root).as_posix(), "", ""))

buf = io.StringIO(newline="")
csv.writer(buf, lineterminator="\n").writerows(rows)
record.write_text(buf.getvalue(), encoding="utf-8")

out.unlink(missing_ok=True)
with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
    for path in files + [record]:
        z.write(path, path.relative_to(root).as_posix())

print(f"WHEEL={out}")
print(f"PYD_SHA256={hashlib.sha256((root / 'PyQt5/sip.abi3-win_arm64.pyd').read_bytes()).hexdigest()}")
print(f"WHEEL_SHA256={hashlib.sha256(out.read_bytes()).hexdigest()}")
