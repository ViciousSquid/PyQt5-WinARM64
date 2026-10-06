from __future__ import annotations

import hashlib
import shutil
import zipfile
from pathlib import Path

root = Path("_pyqt_test_tree")
pyqt_wheel = Path("pyqt5_winarm64-5.15.11-cp38-abi3-win_arm64.whl")
sip_wheel = Path("PyQt5_sip-12.15.0-cp311-abi3-win_arm64.whl")

shutil.rmtree(root, ignore_errors=True)
root.mkdir()

with zipfile.ZipFile(pyqt_wheel) as z:
    z.extractall(root)

with zipfile.ZipFile(sip_wheel) as z:
    candidates = [n for n in z.namelist() if n.startswith("PyQt5/") and n.endswith(".pyd") and "sip" in Path(n).name]
    if len(candidates) != 1:
        raise SystemExit(f"Expected one SIP .pyd in SIP wheel, found {candidates}")
    pyd_name = candidates[0]
    data = z.read(pyd_name)

dst = root / "PyQt5" / "sip.pyd"
dst.write_bytes(data)

print("PYQT_TEST_ROOT", root.resolve())
print("SIP_SOURCE", pyd_name)
print("SIP_PYD", dst)
print("SIP_PYD_SHA256", hashlib.sha256(data).hexdigest())
if not dst.exists():
    raise SystemExit("SIP .pyd was not assembled")
