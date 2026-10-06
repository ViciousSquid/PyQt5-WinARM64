import hashlib
import os
import platform
import sys
from importlib.machinery import EXTENSION_SUFFIXES
from pathlib import Path

root = os.environ.get("PYQT_TEST_ROOT")
if not root:
    raise SystemExit("PYQT_TEST_ROOT is required")
sys.path.insert(0, root)

pyqt_root = Path(root) / "PyQt5"
qt_bin = pyqt_root / "Qt5" / "bin"
qt_plugins = pyqt_root / "Qt5" / "plugins"
dll_handles = []
for dll_dir in (pyqt_root, qt_bin):
    if dll_dir.is_dir() and hasattr(os, "add_dll_directory"):
        dll_handles.append(os.add_dll_directory(str(dll_dir)))
if qt_plugins.is_dir():
    os.environ["QT_PLUGIN_PATH"] = str(qt_plugins)
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import PyQt5
import PyQt5.sip as sip

pyd = Path(sip.__file__).resolve()
assert pyd.name.lower().endswith(".pyd"), pyd

print("PYTHON", sys.version.replace("\n", " "))
print("MACHINE", platform.machine())
print("EXTENSION_SUFFIXES", EXTENSION_SUFFIXES)
print("SIP_FILE", pyd)
print("SIP_PYD_SHA256", hashlib.sha256(pyd.read_bytes()).hexdigest())
print("SIP_IMPORT_OK", sip.__name__)

from PyQt5.QtCore import QObject, QCoreApplication
from PyQt5.QtWidgets import QApplication, QWidget

app_core = QCoreApplication.instance() or QCoreApplication([])
obj = QObject()
assert obj.metaObject().className() == "QObject"

app = QApplication.instance() or QApplication([])
widget = QWidget()
assert widget.metaObject().className() == "QWidget"

print("QOBJECT_OK", obj.metaObject().className())
print("QWIDGET_OK", widget.metaObject().className())
