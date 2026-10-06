from pathlib import Path
import re
src = Path("PyQt5_sip-12.15.0")
setup_py = src / "setup.py"
text = setup_py.read_text(encoding="utf-8")
patched, n = re.subn(r"Extension\(([^,]+),\s*module_src\)", r"Extension(\1, module_src, py_limited_api=True)", text, count=1)
if n != 1:
    raise SystemExit(f"Expected exactly one generated Extension declaration, found {n}")
setup_py.write_text(patched, encoding="utf-8")
(src / "setup.cfg").write_text("[bdist_wheel]\npy-limited-api = cp311\n", encoding="utf-8")
print("Patched", setup_py)
