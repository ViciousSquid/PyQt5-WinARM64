import hashlib
import os
import platform
import sys
from pathlib import Path

root = os.environ.get("PYQT_TEST_ROOT")
if root:
    sys.path.insert(0, root)

import PyQt5
import PyQt5.sip as sip
from PyQt5.QtCore import QObject, QCoreApplication
from PyQt5.QtWidgets import QApplication, QWidget

pyd = Path(sip.__file__).resolve()
assert pyd.name.lower().endswith(".abi3.pyd"), pyd

QCoreApplication.instance() or QCoreApplication([])
obj = QObject()
assert obj.metaObject().className() == "QObject"

QApplication.instance() or QApplication([])
widget = QWidget()
assert widget.metaObject().className() == "QWidget"

print("PYTHON", sys.version.replace("\n", " "))
from importlib.machinery import EXTENSION_SUFFIXES
print("MACHINE", platform.machine())
print("EXTENSION_SUFFIXES", EXTENSION_SUFFIXES)
print("SIP_FILE", pyd)
print("SIP_PYD_SHA256", hashlib.sha256(pyd.read_bytes()).hexdigest())
print("SIP_IMPORT_OK", "PyQt5.sip")
print("QOBJECT_OK", obj.metaObject().className())
print("QWIDGET_OK", widget.metaObject().className())
