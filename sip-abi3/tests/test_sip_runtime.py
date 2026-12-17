"""Runtime behaviour tests for the PyQt5.sip module.

These tests exercise the sip runtime through the real PyQt5 5.15.11 bindings
(which are built with the limited API against sip ABI 12) and must pass
unchanged with both the official PyQt5-sip 12.15.0 binary (the behavioural
baseline) and the converted cp312-abi3 runtime.

Run with ``python -m unittest -v test_sip_runtime`` with QT_QPA_PLATFORM set
to ``offscreen``.  The harness in ``run_runtime_tests.py`` arranges for a
specific sip extension module to be imported as ``PyQt5.sip``.
"""

import copy
import gc
import os
import pickle
import sys
import unittest
import weakref

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


def _add_windows_qt_paths():
    """Make the Qt DLLs and plugins bundled with a PyQt5 wheel findable on
    Windows (as abi3_smoke_test.py does).
    """

    import importlib.util

    spec = importlib.util.find_spec("PyQt5")

    for pkg_dir in spec.submodule_search_locations or []:
        qt_dir = os.path.join(pkg_dir, "Qt5")

        for dll_dir in (pkg_dir, os.path.join(qt_dir, "bin")):
            if os.path.isdir(dll_dir):
                _dll_dirs.append(os.add_dll_directory(dll_dir))

        plugins = os.path.join(qt_dir, "plugins")
        if os.path.isdir(plugins):
            os.environ.setdefault("QT_PLUGIN_PATH", plugins)


_dll_dirs = []

if sys.platform == "win32":
    _add_windows_qt_paths()

from PyQt5 import sip
from PyQt5.QtCore import (QByteArray, QCoreApplication, QEvent, QLineF,
        QObject, QPoint, QPointF, QRect, QSize, QSizeF, Qt, QTimer, QUrl,
        QVariant, QDate, QDateTime, QTime, pyqtProperty, pyqtSignal,
        pyqtSlot, Q_ARG, Q_ENUM, QMetaObject, QStringListModel, QModelIndex)
from PyQt5.QtGui import QColor, QImage, QPolygon, QTransform, QMatrix4x4
from PyQt5.QtWidgets import (QApplication, QGraphicsObject, QGraphicsItem,
        QGraphicsRectItem, QPushButton, QStyleOption, QStyleOptionButton,
        QWidget)


app = QApplication.instance() or QApplication([])

# Collect as often as possible to expose reference counting and traversal
# errors in the runtime.
if os.environ.get("SIP_TEST_GC_STRESS"):
    gc.set_threshold(1, 1, 1)


class TestModule(unittest.TestCase):

    def test_expected_binary(self):
        expected = os.environ.get("SIP_EXPECTED_FILE")
        if expected is not None:
            self.assertEqual(os.path.realpath(sip.__file__),
                    os.path.realpath(expected))

    def test_version(self):
        version = (sip.SIP_VERSION, sip.SIP_VERSION_STR)
        self.assertIn(version, ((0x060806, "6.8.6"),
                (0x060A00, "6.10.0")))

        if sip.SIP_VERSION_STR == "6.10.0":
            self.assertEqual(sip.SIP_ABI_VERSION, 0x0C1100)
        else:
            self.assertFalse(hasattr(sip, "SIP_ABI_VERSION"))

    def test_public_types(self):
        self.assertTrue(issubclass(sip.wrappertype, type))
        self.assertTrue(issubclass(sip.wrapper, sip.simplewrapper))
        self.assertIs(type(sip.simplewrapper), sip.wrappertype)
        self.assertIs(type(sip.wrapper), sip.wrappertype)
        self.assertIs(type(QObject), sip.wrappertype)
        self.assertTrue(issubclass(QObject, sip.wrapper))
        for t in (sip.wrappertype, sip.simplewrapper, sip.wrapper,
                sip.voidptr, sip.array):
            self.assertEqual(t.__module__, "sip")
        self.assertEqual(sip.wrapper.__name__, "wrapper")
        self.assertEqual(sip.voidptr.__qualname__, "voidptr")

    def test_base_types_not_instantiable(self):
        with self.assertRaises(TypeError):
            sip.simplewrapper()
        with self.assertRaises(TypeError):
            sip.wrapper()

    def test_functions_present(self):
        for name in ("assign", "cast", "delete", "dump",
                "enableautoconversion", "enableoverflowchecking", "getapi",
                "isdeleted", "ispycreated", "ispyowned", "setapi",
                "setdeleted", "setdestroyonexit", "settracemask",
                "transferback", "transferto", "wrapinstance",
                "unwrapinstance", "_unpickle_enum", "_unpickle_type"):
            self.assertTrue(callable(getattr(sip, name)), name)


class TestGeneratedTypes(unittest.TestCase):

    def test_names(self):
        self.assertEqual(QObject.__name__, "QObject")
        self.assertEqual(QObject.__qualname__, "QObject")
        self.assertEqual(QObject.__module__, "PyQt5.QtCore")
        self.assertEqual(QEvent.Type.__qualname__, "QEvent.Type")
        self.assertEqual(QEvent.Type.__module__, "PyQt5.QtCore")
        self.assertEqual(QStyleOptionButton.ButtonFeature.__qualname__,
                "QStyleOptionButton.ButtonFeature")

    def test_repr_and_error_names(self):
        o = QObject()
        self.assertTrue(repr(o).startswith("<PyQt5.QtCore.QObject object at "))
        with self.assertRaises(TypeError) as cm:
            QPoint(1, 2) + "x"
        self.assertIn("'QPoint'", str(cm.exception))

    def test_docstrings(self):
        self.assertIn("QObject(parent: Optional[QObject] = None)",
                QObject.__doc__)
        self.assertTrue(QPoint.x.__doc__.startswith("x(self) -> int"))

    def test_weakref(self):
        o = QObject()
        r = weakref.ref(o)
        self.assertIs(r(), o)
        del o
        gc.collect()
        self.assertIsNone(r())
        p = QPoint(1, 2)
        r = weakref.ref(p)
        del p
        self.assertIsNone(r())

    def test_weakref_attribute_and_callback(self):
        o = QObject()
        self.assertIsNone(o.__weakref__)
        called = []
        r = weakref.ref(o, lambda ref: called.append(ref))
        self.assertIs(o.__weakref__, r)
        del o
        gc.collect()
        self.assertEqual(called, [r])

    def test_instance_dict(self):
        o = QObject()
        o.extra = 42
        self.assertEqual(o.__dict__, {"extra": 42})
        o.__dict__ = {"a": 1}
        self.assertEqual(o.a, 1)
        with self.assertRaises(TypeError):
            o.__dict__ = 1

    def test_lazy_attributes(self):
        self.assertIn("setObjectName", dir(QObject))
        self.assertTrue(callable(QObject.setObjectName))
        self.assertIn("setObjectName", QObject.__dict__)
        self.assertEqual(Qt.AlignLeft, 1)

    def test_abstract_and_namespace(self):
        with self.assertRaises(TypeError):
            Qt()
        with self.assertRaises(TypeError):
            QGraphicsItem()

    def test_multiple_inheritance_layout(self):
        self.assertIn(QGraphicsItem, QGraphicsObject.__mro__)
        self.assertIn(QObject, QGraphicsObject.__mro__)

        class Item(QGraphicsObject):
            def boundingRect(self):
                from PyQt5.QtCore import QRectF
                return QRectF(0, 0, 1, 1)

            def paint(self, painter, option, widget=None):
                pass

        i = Item()
        self.assertTrue(isinstance(i, QGraphicsItem))
        self.assertEqual(i.boundingRect().width(), 1.0)
        r = weakref.ref(i)
        del i
        gc.collect()
        self.assertIsNone(r())


class TestSlots(unittest.TestCase):

    def test_number_slots(self):
        self.assertEqual(QPoint(1, 2) + QPoint(3, 4), QPoint(4, 6))
        self.assertEqual(QPoint(5, 5) - QPoint(1, 2), QPoint(4, 3))
        self.assertEqual(QPoint(1, 2) * 3, QPoint(3, 6))
        self.assertEqual(3 * QPoint(1, 2), QPoint(3, 6))
        self.assertEqual(-QPoint(1, 2), QPoint(-1, -2))
        self.assertEqual(+QPoint(1, 2), QPoint(1, 2))
        self.assertEqual(QPointF(3.0, 3.0) / 2, QPointF(1.5, 1.5))
        p = QPoint(1, 1)
        p += QPoint(1, 1)
        self.assertEqual(p, QPoint(2, 2))
        p *= 2
        self.assertEqual(p, QPoint(4, 4))
        self.assertEqual(QTransform().translate(1, 2) * QTransform(),
                QTransform().translate(1, 2))
        self.assertEqual(QMatrix4x4() @ QMatrix4x4() if hasattr(
                QMatrix4x4, "__matmul__") else QMatrix4x4() * QMatrix4x4(),
                QMatrix4x4())

    def test_reflected_binary_returns_notimplemented(self):
        with self.assertRaises(TypeError):
            "x" - QPoint(1, 1)

    def test_bool_and_hash(self):
        self.assertFalse(bool(QPoint()))
        self.assertTrue(bool(QPoint(1, 0)))
        # QPoint defines __eq__ but not __hash__ so it is unhashable.
        self.assertIsNone(QPoint.__hash__)
        with self.assertRaises(TypeError):
            hash(QPoint(1, 2))
        self.assertEqual(hash(QByteArray(b"a")), hash(QByteArray(b"a")))
        self.assertFalse(QPoint(0, 0))

    def test_richcompare(self):
        self.assertTrue(QPoint(1, 2) == QPoint(1, 2))
        self.assertTrue(QPoint(1, 2) != QPoint(2, 2))
        self.assertTrue(QDate(2020, 1, 1) < QDate(2021, 1, 1))
        self.assertTrue(QDate(2020, 1, 1) <= QDate(2020, 1, 1))
        self.assertFalse(QPoint(1, 2) == "x")

    def test_sequence_and_mapping(self):
        b = QByteArray(b"abc")
        self.assertEqual(len(b), 3)
        self.assertEqual(b[1], b"b")
        self.assertIn(b"b", b)
        self.assertEqual(b + QByteArray(b"d"), QByteArray(b"abcd"))
        self.assertEqual(b * 2, QByteArray(b"abcabc"))
        poly = QPolygon([QPoint(1, 1), QPoint(2, 2)])
        self.assertEqual(len(poly), 2)
        self.assertEqual(poly[1], QPoint(2, 2))
        poly[0] = QPoint(9, 9)
        self.assertEqual(poly[0], QPoint(9, 9))
        del poly[0]
        self.assertEqual(len(poly), 1)
        self.assertEqual(list(poly), [QPoint(2, 2)])
        self.assertTrue(QRect(0, 0, 10, 10).contains(QPoint(1, 1)))
        self.assertIn(QPoint(1, 1), QRect(0, 0, 10, 10))

    def test_repr_str_int_float_index(self):
        self.assertEqual(repr(QPoint(1, 2)), "PyQt5.QtCore.QPoint(1, 2)")
        self.assertEqual(str(QByteArray(b"x")), "b'x'")
        self.assertEqual(int(Qt.AlignLeft), 1)
        self.assertEqual(float(QVariant(1.5).value()), 1.5)
        self.assertEqual([0, 1, 2][Qt.AlignLeft], 1)

    def test_iteration(self):
        m = QStringListModel(["a", "b"])
        self.assertEqual(m.stringList(), ["a", "b"])

    def test_call_slot(self):
        timer_fired = []
        QTimer.singleShot(0, lambda: timer_fired.append(1))
        QCoreApplication.processEvents()
        self.assertEqual(timer_fired, [1])

    def test_pickle_and_copy(self):
        for v in (QPoint(1, 2), QSize(3, 4), QSizeF(1.5, 2.5),
                QRect(1, 2, 3, 4), QLineF(1, 2, 3, 4), QColor(1, 2, 3),
                QByteArray(b"x"), QDate(2020, 2, 3)):
            self.assertEqual(pickle.loads(pickle.dumps(v)), v)
            self.assertEqual(copy.copy(v), v)
            self.assertEqual(copy.deepcopy(v), v)


class TestTypeCreation(unittest.TestCase):

    def test_enum_cannot_be_subclassed(self):
        with self.assertRaises(TypeError) as cm:
            class E(QEvent.Type):
                pass
        self.assertEqual(str(cm.exception), "enums cannot be sub-classed")

    def test_nonlazy_methods_in_type_dict(self):
        self.assertIn("__getattr__", QObject.__dict__)
        self.assertEqual(QObject.__dict__["__module__"], "PyQt5.QtCore")

    def test_nested_type_attributes(self):
        self.assertEqual(QStyleOptionButton.ButtonFeature.__module__,
                "PyQt5.QtWidgets")
        self.assertIs(QStyleOptionButton.ButtonFeature,
                QStyleOptionButton.__dict__["ButtonFeature"])

    def test_inplace_operators_in_subclass(self):

        class Bytes(QByteArray):
            pass

        b = Bytes(b"ab")
        b += QByteArray(b"c")
        self.assertEqual(bytes(b), b"abc")
        b += b"d"
        self.assertEqual(bytes(b), b"abcd")

        class Point(QPoint):
            pass

        p = Point(1, 1)
        p += QPoint(2, 2)
        self.assertEqual(p, QPoint(3, 3))
        self.assertIsInstance(p + QPoint(1, 1), QPoint)

    def test_heap_types(self):
        heap = 1 << 9
        # The sip.* types themselves are static upstream and heap types in the
        # abi3 runtime so only the generated types are checked.
        for t in (QObject, QEvent.Type, QStyleOptionButton.ButtonFeature):
            self.assertTrue(t.__flags__ & heap, t)

    def test_wrapper_type_identity(self):
        self.assertIs(type(QStyleOptionButton), sip.wrappertype)
        self.assertEqual(QObject.__mro__[-3:], (sip.wrapper,
                sip.simplewrapper, object))


class TestEnums(unittest.TestCase):

    def test_unscoped_enum(self):
        self.assertIs(type(QEvent.Type), type(Qt.AlignmentFlag))
        self.assertEqual(type(QEvent.Type).__name__, "enumtype")
        self.assertTrue(issubclass(QEvent.Type, int))
        self.assertIsInstance(QEvent.Timer, QEvent.Type)
        self.assertEqual(QEvent.Timer, 1)
        self.assertEqual(QEvent.Type(1), QEvent.Timer)
        self.assertEqual(pickle.loads(pickle.dumps(QEvent.Timer)),
                QEvent.Timer)
        # Upstream unpickles by the unqualified enum name and so resolves to
        # the first enum called "Type" in the module.
        self.assertEqual(
                type(pickle.loads(pickle.dumps(QEvent.Timer))).__qualname__,
                "QCborStreamReader.Type")

    def test_enum_operators(self):
        flags = Qt.AlignLeft | Qt.AlignTop
        self.assertEqual(int(flags), 0x21)
        self.assertTrue(flags & Qt.AlignLeft)
        self.assertEqual(int(~Qt.AlignmentFlag(0)) & 0xff, 0xff)

    def test_enum_arguments(self):
        b = QPushButton()
        b.setAttribute(Qt.WA_DeleteOnClose, False)
        self.assertFalse(b.testAttribute(Qt.WA_DeleteOnClose))
        with self.assertRaises(TypeError):
            b.setAttribute("x")


class TestUserTypes(unittest.TestCase):

    def test_signals_slots_properties(self):

        class Emitter(QObject):
            changed = pyqtSignal(int)
            named = pyqtSignal([str], [int])

            def __init__(self, **kwds):
                super().__init__(**kwds)
                self._v = 0

            def getv(self):
                return self._v

            def setv(self, v):
                self._v = v
                self.changed.emit(v)

            v = pyqtProperty(int, getv, setv)

            @pyqtSlot(int)
            def on_value(self, v):
                self.got = v

        e = Emitter(objectName="emitter")
        self.assertEqual(e.objectName(), "emitter")
        received = []
        e.changed.connect(received.append)
        e.changed.connect(e.on_value)
        e.v = 5
        self.assertEqual(received, [5])
        self.assertEqual(e.got, 5)
        mo = e.metaObject()
        self.assertEqual(mo.className(), "Emitter")
        self.assertGreaterEqual(mo.indexOfSignal("changed(int)"), 0)
        self.assertGreaterEqual(mo.indexOfSlot("on_value(int)"), 0)
        self.assertGreaterEqual(mo.indexOfProperty("v"), 0)
        self.assertEqual(e.property("v"), 5)
        QMetaObject.invokeMethod(e, "on_value", Qt.DirectConnection,
                Q_ARG(int, 7))
        self.assertEqual(e.got, 7)

    def test_q_enum_trawls_type_dict(self):

        class Holder(QObject):
            class Colour:
                Red = 1
                Green = 2

            Q_ENUM(Colour)

        mo = Holder.staticMetaObject
        idx = mo.indexOfEnumerator("Colour")
        self.assertGreaterEqual(idx, 0)
        en = mo.enumerator(idx)
        # Python v3.13+ adds __firstlineno__ to the class dict, so only
        # consider the non-dunder names.
        keys = [en.key(i) for i in range(en.keyCount())]
        self.assertEqual(sorted(k for k in keys if not k.startswith("__")),
                ["Green", "Red"])

    def test_virtual_reimplementation(self):
        events = []

        class Obj(QObject):
            def event(self, ev):
                events.append(ev.type())
                return super().event(ev)

        o = Obj()
        QCoreApplication.sendEvent(o, QEvent(QEvent.User))
        self.assertEqual(events, [QEvent.User])

    def test_virtual_exception_is_reported(self):
        class Bad(QObject):
            def event(self, ev):
                raise ValueError("boom")

        o = Bad()
        hook_calls = []
        old_hook = sys.excepthook
        sys.excepthook = lambda *a: hook_calls.append(a[0])
        try:
            QCoreApplication.sendEvent(o, QEvent(QEvent.User))
        finally:
            sys.excepthook = old_hook
        self.assertEqual(hook_calls, [ValueError])

    def test_widget_subclass_and_signal(self):
        clicks = []

        class Button(QPushButton):
            def __init__(self):
                super().__init__("text")
                self.clicked.connect(lambda checked: clicks.append(checked))

        b = Button()
        b.click()
        self.assertEqual(clicks, [False])
        self.assertEqual(b.text(), "text")

    def test_cooperative_mixin(self):

        class Mixin:
            def __init__(self, extra=None, **kwds):
                super().__init__(**kwds)
                self.extra = extra

        class Combined(QObject, Mixin):
            pass

        c = Combined(extra=3, objectName="c")
        self.assertEqual(c.extra, 3)
        self.assertEqual(c.objectName(), "c")

    def test_unknown_keyword(self):
        with self.assertRaises(TypeError) as cm:
            QObject(nosuchkeyword=1)
        self.assertIn("nosuchkeyword", str(cm.exception))

    def test_user_type_metaclass(self):

        class Meta(sip.wrappertype):
            pass

        class WithMeta(QObject, metaclass=Meta):
            pass

        w = WithMeta()
        self.assertIsInstance(w, QObject)
        self.assertIs(type(WithMeta), Meta)


class TestOwnership(unittest.TestCase):

    def test_parent_child(self):
        parent = QObject()
        child = QObject(parent)
        self.assertFalse(sip.ispyowned(child))
        self.assertTrue(sip.ispyowned(parent))
        self.assertTrue(sip.ispycreated(child))
        r = weakref.ref(child)
        del child
        gc.collect()
        self.assertIsNotNone(r())
        del parent
        gc.collect()
        self.assertIsNone(r())

    def test_delete_isdeleted(self):
        o = QObject()
        sip.delete(o)
        self.assertTrue(sip.isdeleted(o))
        with self.assertRaises(RuntimeError):
            o.objectName()

    def test_transfer(self):
        o = QObject()
        sip.transferto(o, None)
        self.assertFalse(sip.ispyowned(o))
        sip.transferback(o)
        self.assertTrue(sip.ispyowned(o))

    def test_wrap_unwrap_cast(self):
        w = QWidget()
        addr = sip.unwrapinstance(w)
        self.assertIsInstance(addr, int)
        self.assertIs(sip.wrapinstance(addr, QWidget), w)
        self.assertIs(sip.wrapinstance(addr, QObject), w)
        o = sip.cast(w, QObject)
        self.assertEqual(sip.unwrapinstance(o), addr)

    def test_dump(self):
        import io
        import contextlib
        f = io.StringIO()
        with contextlib.redirect_stdout(f):
            sip.dump(QObject())
        # sip.dump writes to C stdout, so only check it did not fail.

    def test_gc_cycle(self):
        class Holder(QObject):
            pass

        h = Holder()
        h.self_ref = h
        r = weakref.ref(h)
        del h
        gc.collect()
        self.assertIsNone(r())

    def test_assign(self):
        a = QPoint(1, 2)
        b = QPoint()
        sip.assign(b, a)
        self.assertEqual(b, QPoint(1, 2))


class TestVoidPtrAndArray(unittest.TestCase):

    def test_voidptr(self):
        v = sip.voidptr(0x1234)
        self.assertEqual(int(v), 0x1234)
        self.assertTrue(bool(v))
        self.assertFalse(bool(sip.voidptr(0)))
        self.assertEqual(v.__int__(), 0x1234)
        self.assertEqual(type(v.ascapsule()).__name__, "PyCapsule")
        self.assertEqual(int(sip.voidptr(v.ascapsule())), 0x1234)
        with self.assertRaises(TypeError):
            v + 1

    def test_voidptr_buffer(self):
        img = QImage(4, 4, QImage.Format_ARGB32)
        img.fill(0x11223344)
        bits = img.bits()
        self.assertIsInstance(bits, sip.voidptr)
        bits.setsize(img.sizeInBytes())
        self.assertEqual(len(bits), 64)
        data = bytes(memoryview(bits))
        self.assertEqual(len(data), 64)
        self.assertIsInstance(bits[0:4], sip.voidptr)
        self.assertEqual(bits[0:4].asstring(), data[0:4])
        self.assertEqual(bits[0], data[0:1])
        bits[0:4] = b"\x00\x00\x00\x00"
        self.assertEqual(img.pixel(0, 0), 0)
        self.assertEqual(bits.asstring(4), b"\x00\x00\x00\x00")
        b = bytearray(b"hello")
        v = sip.voidptr(b)
        self.assertEqual(v.getsize(), 5)
        self.assertTrue(v.getwriteable())

    def test_array(self):
        img = QImage(2, 2, QImage.Format_Indexed8)
        self.assertEqual(sip.array.__name__, "array")


class TestHelperTypes(unittest.TestCase):

    def test_descriptor_types_not_instantiable(self):
        mdescr = type(QObject.__dict__["objectName"])
        self.assertEqual(mdescr.__name__, "methoddescriptor")
        self.assertEqual(mdescr.__module__, "sip")
        with self.assertRaises(TypeError):
            mdescr()
        dir(QStyleOption)  # Force the lazy attributes to be loaded.
        vdescr = type(QStyleOption.__dict__["rect"])
        self.assertEqual(vdescr.__name__, "variabledescriptor")
        with self.assertRaises(TypeError):
            vdescr()

    def test_voidptr_subclass_and_errors(self):
        class VP(sip.voidptr):
            pass

        v = VP(16, 4)
        self.assertIsInstance(v, sip.voidptr)
        self.assertEqual(int(v), 16)
        self.assertEqual(len(v), 4)
        with self.assertRaises(TypeError) as cm:
            sip.voidptr(1, 1)["x"]
        self.assertIn("'str'", str(cm.exception))

    def test_array_constructor_errors(self):
        with self.assertRaises(TypeError):
            sip.array(int, 2)
        with self.assertRaises(ValueError):
            sip.array(QPoint, -1)

    def test_array_of_wrapped_type(self):
        a = sip.array(QPoint, 3)
        self.assertEqual(len(a), 3)
        self.assertEqual(repr(a), "sip.array(QPoint, 3)")
        self.assertEqual(a[1], QPoint())
        a[1] = QPoint(5, 6)
        self.assertEqual(a[1], QPoint(5, 6))
        del a
        gc.collect()


class TestImmutability(unittest.TestCase):

    def test_sip_implementation_types_are_immutable(self):
        mdescr = type(QObject.__dict__["objectName"])
        dir(QStyleOption)
        vdescr = type(QStyleOption.__dict__["rect"])
        for t in (sip.wrappertype, sip.simplewrapper, sip.wrapper,
                type(QEvent.Type), sip.voidptr, sip.array, mdescr, vdescr):
            with self.assertRaises(TypeError, msg=t):
                t.new_attribute = 1
            with self.assertRaises(TypeError, msg=t):
                t.__name__ = "renamed"
            with self.assertRaises((TypeError, AttributeError), msg=t):
                del t.__doc__

    def test_sip_implementation_type_names(self):
        self.assertEqual(sip.wrappertype.__name__, "wrappertype")
        self.assertEqual(sip.simplewrapper.__name__, "simplewrapper")
        self.assertEqual(sip.voidptr.__name__, "voidptr")
        for t in (sip.wrappertype, sip.simplewrapper, sip.wrapper,
                sip.voidptr, sip.array):
            self.assertEqual(t.__module__, "sip")
        with self.assertRaises(TypeError) as cm:
            QObject().setObjectName(sip.voidptr(0x10))
        self.assertIn("'sip.voidptr'", str(cm.exception))

    def test_generated_classes_are_mutable(self):
        QPoint.test_attribute = 42
        try:
            self.assertEqual(QPoint(1, 2).test_attribute, 42)
        finally:
            del QPoint.test_attribute
        self.assertFalse(hasattr(QPoint, "test_attribute"))
        QEvent.Type.test_attribute = 1
        del QEvent.Type.test_attribute


class TestUnicode(unittest.TestCase):

    SAMPLES = (
        "", "a", "ab", "hello world" * 10,                  # ASCII
        "\xe9", "\xe9a", "caf\xe9" * 7, "\x7f\x80\xff",          # Latin-1
        "\u4e2d", "\u4e2da", "\u4e2d\u6587\u00e9x" * 5, "\uffff",   # UCS-2
        "\U0001f600", "\U0001f600a", "x\U0001f600\u4e2d\xe9" * 4,  # UCS-4
        "\U0010ffff", "\x00", "a\x00b",
    )

    def round_trip(self, s):
        o = QObject()
        o.setObjectName(s)
        return o.objectName()

    @staticmethod
    def pep393_size(s):
        """Return the size of a compact str without a cached UTF-8 copy."""

        # Measure the headers using freshly created strings (which have no
        # cached UTF-8 representation).
        ascii_header = sys.getsizeof("".join(["a", "b"])) - 3
        compact_header = sys.getsizeof("".join(["\xe9", "\xe9"])) - 3

        maxchar = max(map(ord, s), default=0)
        kind = 1 if maxchar < 0x100 else (2 if maxchar < 0x10000 else 4)
        header = ascii_header if maxchar < 0x80 else compact_header

        return header + (len(s) + 1) * kind

    def test_round_trip_and_representation(self):
        for s in self.SAMPLES:
            r = self.round_trip(s)
            self.assertIs(type(r), str)
            self.assertEqual(r, s)
            self.assertEqual(hash(r), hash(s))
            self.assertEqual(len(r), len(s))
            # The size reflects the PEP 393 representation (kind/compactness).
            self.assertEqual(sys.getsizeof(r), self.pep393_size(s), ascii(s))
            self.assertEqual(r.isascii(), s.isascii())
            self.assertEqual({r: 1}[s], 1)

    def test_surrogates(self):
        # Lone surrogates survive the round trip through a (UTF-16) QString
        # but a surrogate pair becomes the character it encodes.
        for s, expected in (("\ud800", "\ud800"), ("a\udfff", "a\udfff"),
                ("\udc00\ud800", "\udc00\ud800"),
                ("\ud800\udc00x", "\U00010000x")):
            r = self.round_trip(s)
            self.assertEqual(r, expected)
            self.assertEqual(sys.getsizeof(r), self.pep393_size(expected))

    def test_strings_are_independent(self):
        r1 = self.round_trip("\xe9")
        r2 = self.round_trip("\xe9")
        self.assertEqual(r1, r2)
        self.assertEqual(r1 + "x", "\xe9x")
        d = {}
        for i in range(200):
            d[self.round_trip(chr(0x41 + i % 26) * (i % 3 + 1))] = i
        self.assertEqual(len(d), 26 * 3)

    def test_qstring_from_python(self):
        from PyQt5.QtCore import QByteArray
        for s in self.SAMPLES:
            self.assertEqual(QByteArray(s.encode("utf-8")).data().decode(), s)


class TestBuiltinMethodSlots(unittest.TestCase):

    def test_connect_emit_disconnect_builtin_method(self):
        sender = QObject()
        receiver = QObject()
        sender.objectNameChanged.connect(receiver.setObjectName)
        sender.setObjectName("one")
        self.assertEqual(receiver.objectName(), "one")
        sender.objectNameChanged.disconnect(receiver.setObjectName)
        sender.setObjectName("two")
        self.assertEqual(receiver.objectName(), "one")

    def test_connect_python_bound_method(self):
        class Receiver(QObject):
            def __init__(self):
                super().__init__()
                self.got = []

            def on_name(self, name):
                self.got.append(name)

        sender = QObject()
        receiver = Receiver()
        sender.objectNameChanged.connect(receiver.on_name)
        sender.setObjectName("x")
        sender.objectNameChanged.disconnect(receiver.on_name)
        sender.setObjectName("y")
        self.assertEqual(receiver.got, ["x"])


class TestTypeDictLifetime(unittest.TestCase):

    def test_repeated_class_creation_and_deletion(self):
        for i in range(100):
            calls = []

            class Obj(QObject):
                def event(self, ev):
                    calls.append(ev.type())
                    return super().event(ev)

            o = Obj()
            for _ in range(3):
                QCoreApplication.sendEvent(o, QEvent(QEvent.User))
            self.assertEqual(len(calls), 3)
            r = weakref.ref(Obj)
            del o, Obj
            gc.collect()
            self.assertIsNone(r())


class TestFrames(unittest.TestCase):

    def test_q_classinfo(self):
        from PyQt5.QtCore import Q_CLASSINFO

        class Info(QObject):
            Q_CLASSINFO("author", "sip")

        mo = Info.staticMetaObject
        idx = mo.indexOfClassInfo("author")
        self.assertGreaterEqual(idx, 0)
        self.assertEqual(mo.classInfo(idx).value(), "sip")


class TestDescriptors(unittest.TestCase):

    def test_variable_descriptor(self):
        opt = QStyleOptionButton()
        opt.rect = QRect(1, 2, 3, 4)
        self.assertEqual(opt.rect, QRect(1, 2, 3, 4))
        opt.text = "x"
        self.assertEqual(opt.text, "x")
        self.assertIsInstance(QStyleOptionButton.Type, int)

    def test_method_descriptor(self):
        m = QObject.objectName
        self.assertTrue(callable(m))
        o = QObject()
        o.setObjectName("n")
        self.assertEqual(m(o), "n")
        self.assertEqual(o.objectName.__self__, o)


class TestConversions(unittest.TestCase):

    def test_datetime(self):
        import datetime
        d = QDate(datetime.date(2020, 1, 2))
        self.assertEqual(d.toPyDate(), datetime.date(2020, 1, 2))
        t = QTime(datetime.time(1, 2, 3))
        self.assertEqual(t.toPyTime(), datetime.time(1, 2, 3))
        dt = QDateTime(datetime.datetime(2020, 1, 2, 3, 4, 5))
        self.assertEqual(dt.toPyDateTime(),
                datetime.datetime(2020, 1, 2, 3, 4, 5))

    def test_datetime_details(self):
        import datetime

        class MyDate(datetime.date):
            pass

        self.assertEqual(QDate(MyDate(2021, 5, 6)), QDate(2021, 5, 6))
        dt = datetime.datetime(2020, 1, 2, 3, 4, 5, 678000)
        self.assertEqual(QDateTime(dt).toPyDateTime(), dt)
        self.assertEqual(QTime(datetime.time(1, 2, 3, 4000)).msec(), 4)
        # A datetime is also a date.
        self.assertEqual(QDate(dt), QDate(2020, 1, 2))
        self.assertIs(type(QDate(2020, 1, 2).toPyDate()), datetime.date)
        self.assertIs(type(QTime(1, 2).toPyTime()), datetime.time)
        with self.assertRaises(TypeError):
            QDate("2020-01-02")

    def test_strings_and_lists(self):
        o = QObject()
        o.setObjectName("é中\U0001f600")
        self.assertEqual(o.objectName(), "é中\U0001f600")
        m = QStringListModel(["x", "y"])
        self.assertEqual(m.rowCount(QModelIndex()), 2)
        self.assertEqual(QByteArray(b"a\x00b").data(), b"a\x00b")

    def test_variant(self):
        for v in (1, 1.5, "s", [1, "a"], {"k": 1}, None, True):
            self.assertEqual(QVariant(v).value(), v)

    def test_overflow_checking(self):
        old = sip.enableoverflowchecking(True)
        try:
            with self.assertRaises(OverflowError):
                QPoint(2 ** 40, 0)
        finally:
            sip.enableoverflowchecking(old)

    def test_bad_argument_message(self):
        with self.assertRaises(TypeError) as cm:
            QObject().setObjectName(1)
        self.assertIn("setObjectName", str(cm.exception))
        self.assertIn("'int'", str(cm.exception))


class TestApi(unittest.TestCase):

    def test_getapi(self):
        with self.assertRaises(ValueError):
            sip.getapi("NoSuchApi")


if __name__ == "__main__":
    unittest.main()
