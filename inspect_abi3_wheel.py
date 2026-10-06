import hashlib
import zipfile
from pathlib import Path

wheel = Path("dist/PyQt5_sip-12.15.0-cp311-abi3-win_arm64.whl")
with zipfile.ZipFile(wheel) as z:
    pyds = [n for n in z.namelist() if n.lower().endswith(".pyd")]
    if len(pyds) != 1:
        raise SystemExit(f"Expected one .pyd, found {pyds}")
    pyd = pyds[0]
    data = z.read(pyd)
    Path("pyd.bin").write_bytes(data)
    print("PYD", pyd)
    print("PYD_SHA256", hashlib.sha256(data).hexdigest())
