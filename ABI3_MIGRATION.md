# SIP 6.8.6 runtime → CPython Stable ABI (`cp312-abi3`) migration notes

This file is the persistent, chronological record of the conversion of the
PyQt5.sip runtime (SIP 6.8.6, sip ABI 12.15, as shipped in PyQt5_sip 12.15.0)
into a genuine Stable-ABI extension with a Python 3.12 floor
(`Py_LIMITED_API=0x030C0000`).  It is written so that a future session can
resume the work from this file alone.

## 0. Ground rules (from the task statement)

* Produce a real ABI3 runtime, not one that merely compiles.
* Replace `PyHeapTypeObject` embedding with Stable-ABI type data
  (`PyObject_GetTypeData()` etc.), static `PyTypeObject`s with
  `PyType_Spec` heap types, and post-creation `tp_*/nb_*/sq_*/mp_*/am_*`
  mutation with `PyType_Slot`s supplied at creation.
* Replace all other concrete CPython structure access with Stable-ABI APIs.
* Preserve SIP behaviour.  No compatibility shims, `getattr`-style
  fallbacks or fake legacy interfaces.
* Do not modify or retag the existing PyQt5-WinARM64 5.15.11 release.
* Small commits; compile and run the runtime tests after each step.

## 1. Branch and provenance

| Item | Value |
| --- | --- |
| Working branch | `claude/gifted-mayer-utcogb` (the branch this session is required to push to) |
| Based on | `origin/abi3-sip-12.15.0-audit` @ `08f51f9` ("Revise README for experimental branch details") |
| Upstream source | `PyQt5_sip-12.15.0.tar.gz`, sha256 `d23fdfcf363b5cedd9d39f8a9c5710e7d52804f5b08a58e91c638b36eafcb702` (PyPI) |
| SIP version | 6.8.6 (`SIP_VERSION 0x060806`), sip ABI 12.15 |
| Vendored location | `sip-abi3/` (commit `18247b9` is the pristine, unmodified copy; PKG-INFO/egg-info dropped) |

The release workflows, `README.md`, the existing audit workflows and the
v5.15.11 release are untouched.

## 2. Layout of the work

```
sip-abi3/                 vendored runtime being converted
sip-abi3/tools/build_dev.py   dev build: abi3 | full | census
sip-abi3/tests/test_sip_runtime.py      runtime behaviour tests (via PyQt5)
sip-abi3/tests/run_runtime_tests.py     overlays a chosen sip binary as PyQt5.sip
```

### How to build and test (Linux, used throughout this work)

```sh
# interpreters with PyQt5 5.15.11 (cp38-abi3, limited API) installed
python3.12 -m venv venv312
venv312/bin/pip install PyQt5==5.15.11 PyQt5-Qt5==5.15.2 PyQt5-sip==12.15.0 setuptools

# limited-API error census (progress metric)
python3 sip-abi3/tools/build_dev.py census --python venv312/bin/python

# build (abi3 once conversion compiles; 'full' only during the transition)
python3 sip-abi3/tools/build_dev.py abi3 --python venv312/bin/python

# run the runtime tests with that binary as PyQt5.sip
python3 sip-abi3/tests/run_runtime_tests.py --python venv312/bin/python \
    --sip sip-abi3/build/dev/sip.abi3.so

# baseline: run them against the official PyQt5-sip 12.15.0 binary
python3 sip-abi3/tests/run_runtime_tests.py --python venv312/bin/python
```

The PyQt5 5.15.11 Linux wheel is built with `uses_limited_api=True`
(`project.py`), i.e. its generated modules use only the limited-API view of
`sip.h`.  That makes it an exact proxy for the Windows ARM64 abi3 PyQt5
wheel produced by this repository and lets the converted runtime be tested
against real generated code on Linux.

## 3. Source audit (pristine 12.15.0, before any change)

### 3.1 Baseline limited-API compile census (`-DPy_LIMITED_API=0x030C0000`, Python 3.12 headers)

| File | Errors | Dominant causes |
| --- | --- | --- |
| apiversions.c | 0 | |
| descriptors.c | 12 | static `PyTypeObject` for `sip.methoddescriptor` / `sip.variabledescriptor`; `tp_descr_get` call through `Py_TYPE()` |
| int_convertors.c | 1 | `Py_TYPE(o)->tp_name` |
| objmap.c | 24 | `sipSimpleWrapper` fields and `SIP_*` flags hidden by `sip.h` under the limited API; `wt_td` via `sipWrapperType` |
| qtlib.c | 4 | `PyCFunctionObject` (m_self) access |
| sip_array.c | 16 | static `PyTypeObject` + `PySequenceMethods`/`PyMappingMethods`/`PyBufferProcs` |
| siplib.c | 282 | everything below |
| threads.c | 0 | |
| voidptr.c | 15 | static `PyTypeObject` + method tables, `tp_name` |
| **total** | **354** | |

siplib.c error classes: 58 `PyTypeObject` field access (`tp_name`,
`tp_dict`, `tp_base`, `tp_mro`, `tp_flags`, `tp_init`, `tp_alloc`,
`tp_setattro`...), 52 `sipSimpleWrapper` field access, 43 `sipWrapperType`
field access (`wt_td`, `wt_user_type`, `wt_iextend`, ...), 27 `sipWrapper`
field access, 26 static type initialisers, 12 `sipEnumTypeObject`,
12 datetime C API (`PyDateTimeAPI`), `PyHeapTypeObject` (`ht_qualname`,
`as_buffer`, slot tables), `PyCFunctionObject`/`PyFunctionObject`,
`PyThreadState->interp`, frames, and `Py_buffer` based buffer callbacks.

### 3.2 Public ABI between the sip module and generated code

* Generated modules obtain everything through the `sipAPIDef` function
  table (capsule `PyQt5.sip._C_API`).  Its layout must not change.
* `sip.h` already hides the concrete layouts of `sipWrapperType`,
  `sipSimpleWrapper`, `sipWrapper` and `sipEnumTypeObject` (and the
  `SIP_PY_OWNED`-style flag macros) when `Py_LIMITED_API` is defined.
  Limited-API generated code (which is what PyQt5 5.15.11 is) only ever
  holds these as opaque pointers and uses API functions
  (`sipIsOwnedByPython()`, `sipGetTypeUserData()`, `sipPyTypeDict()`...).
  **Consequence: the runtime's internal layouts are free to change for
  limited-API consumers.**
* Non-limited consumers (bindings compiled against the full API) do read
  those structures directly (e.g. `sw_flags` via `sipIsPyOwned()`,
  `wt_td` via `sipIsExactWrappedType()`).  A runtime whose metatype no
  longer embeds `PyHeapTypeObject` cannot honour that, so this runtime
  supports limited-API consumers only.  This matches the purpose: the
  PyQt5 wheels it serves are abi3.
* The `sipAPIDef` table holds `PyTypeObject *` for
  `sip.simplewrapper`, `sip.wrapper`, `sip.wrappertype` and
  `sip.voidptr`.  Upstream initialises it statically (`const`); with heap
  types it must be filled in at module initialisation.
* `sipClassTypeDef.ctd_getbuffer`/`ctd_releasebuffer` have two signatures
  selected per type by `SIP_TYPE_LIMITED_API`; `Py_buffer` is in the
  limited API since 3.11 so both remain supportable.

### 3.3 How PyQt5 5.15.11 uses the runtime (from its sdist)

* `sipPyTypeDictRef()` (qpycore_types.cpp `trawl_type`) and
  `sipPyTypeDict()` (qpycore_enums_flags.cpp `trawl_type_dict`) iterate the
  result with `PyDict_Next()` – they need the type's real `dict`, not a
  `mappingproxy`.
* `sipPyTypeName()` is used for Qt meta-object class names
  (`QMetaObjectBuilder::setClassName`) and error messages, so it must keep
  returning the short `tp_name` that `type_new()` gives Python classes.
* `sipSetNewUserTypeHandler()`, `sipSetTypeUserData()`,
  `sipGetTypeUserData()`, `sipIsUserType()` are used on `sipWrapperType *`.
* No `%Metatype` annotations are used by PyQt5 5.15.11.

### 3.4 Upstream type machinery that has no Stable-ABI equivalent

* `sip.wrappertype` / `sip.enumtype` embed `PyHeapTypeObject` and append
  fields.  Stable-ABI replacement: PEP 697 negative `basicsize` +
  `PyObject_GetTypeData()` (3.12+; `type` has `Py_TPFLAGS_ITEMS_AT_END`).
* Generated classes are created by *calling the metatype*; the metatype's
  `tp_alloc` (`sipWrapperType_alloc`) intercepts the allocation, writes
  `tp_doc`, `tp_init` and the number/sequence/mapping/async/buffer slots
  directly into the new `PyHeapTypeObject` before `type_new()` calls
  `PyType_Ready()`.  There is no Stable-ABI way to do this; the replacement
  is to build a `PyType_Spec` per generated class and create it with
  `PyType_FromMetaclass()`.
* `__qualname__` fixed by writing `ht_qualname`.
* Lazy attributes are written straight into `tp_dict`.

## 4. Architectural decisions

### D1 – Type data for metatypes (PEP 697)

`sip.wrappertype` and `sip.enumtype` are created from `PyType_Spec`s with a
negative `basicsize` extending `type`.  Their extra fields move to
`sipWrapperTypeData` / `sipEnumTypeData` structures accessed with
`PyObject_GetTypeData(type, sipWrapperType_Type)`.  `sipWrapperType *`
remains the (opaque) pointer type used in the API; it is now simply the
type object.

### D2 – Instances keep `PyObject_HEAD` structs

`sipSimpleWrapper`/`sipWrapper` remain ordinary C structs beginning with
`PyObject_HEAD` (`PyObject` is part of the limited API for the 3.12 abi3
target).  Rationale: this is the documented Stable-ABI pattern for
instance layouts; moving instance fields into per-class type data would
add a lookup to every attribute access and buys nothing for `abi3` (it
would only matter for the free-threaded `abi3t` ABI, which is not a goal).

### D3 – Generated classes are created from specs

`createClassType()`/`createMappedType()` build a `PyType_Spec` whose
`PyType_Slot`s carry the class's Python slots (`ctd_pyslots`), buffer
slots, docstring and mixin `tp_init`, and create the class with
`PyType_FromMetaclass(metatype, NULL, &spec, bases)`.  This replaces the
`currentType` back door and `sipWrapperType_alloc()`.
Consequences that have to be handled explicitly:

* `PyType_FromMetaclass()` derives `tp_name` from the spec name.  To keep
  upstream's short `tp_name` (error messages, `sipPyTypeName()`), the spec
  name is `"<module>.<name>"` (which also sets `__module__`) and
  `__name__` is then assigned through `type.__setattr__`, which is how
  `type_new()` ends up with a short `tp_name`.
* `type_new()` would have given every generated class a *managed* weakref
  pre-header (3.12+).  A spec-created class cannot request that from the
  limited API and adding an explicit `__weakref__` slot per class changes
  the instance shape, which makes CPython's `solid_base()` report a
  layout conflict for multiple inheritance of two wrapped classes
  (e.g. `QGraphicsObject(QObject, QGraphicsItem)`).  Decision: the weak
  reference list becomes a member of `sip.simplewrapper` itself (declared
  through `__weaklistoffset__`), so all wrapped classes share one solid
  base exactly as before.
* `PyType_FromMetaclass()` refuses metaclasses with a custom `tp_new`.
  `sip.wrappertype` keeps `type.__new__`, so this only affects a
  hypothetical `%Metatype` written in Python with its own `__new__`.
* The metatype's `tp_init` is not run for spec-created classes; the work it
  did for generated classes (`td_py_type` back-pointer) is done directly.
  `sipWrapperType_init` still runs for Python subclasses (`type_new()`).

### D4 – `sip.simplewrapper`, `sip.wrapper` and the helper types become heap types

Created with `PyType_FromMetaclass()`/`PyType_FromSpec()` at module init.
Heap-type obligations are implemented: instances visit their type in
`tp_traverse`, deallocators untrack, clear weak references, free via the
type's `tp_free` and release the type reference.  The `sipAPIDef` table
becomes non-`const` and its type pointers are filled in once the types
exist.

### D5 – The real type dictionary

`sipPyTypeDict()`/`sipPyTypeDictRef()` must return the type's real `dict`
(PyQt5 iterates it with `PyDict_Next`).  The limited API exposes only
`type.__dict__` (a `mappingproxy`).  Decision: obtain the underlying dict
by running the proxy type's `tp_traverse` (fetched with `PyType_GetSlot()`)
with a visitor that records the single referent – the same mechanism
`gc.get_referents()` uses – and verify it is an exact `dict`; anything
else is a hard `SystemError`, not a fallback.  Internally, writes of lazy
attributes go through `type.__setattr__` (fetched with `PyType_GetSlot()`),
which also keeps the type caches coherent.

## 5. Log

### Step 1 – vendor pristine source (`18247b9`)

Exact sdist contents in `sip-abi3/`.

### Step 2 – test bed, harness, dev build tool, this file

* `tests/test_sip_runtime.py`: 51 tests through real PyQt5 5.15.11
  (module types, generated class names/docs/weakrefs/`__dict__`/lazy
  attributes, multiple-inheritance layout, number/sequence/mapping/compare
  slots incl. reflected operands, pickling, unscoped enums and their
  pickling, user `QObject` subclasses with signals/slots/properties and
  `Q_ENUM` (exercises `sipPyTypeDict[Ref]`), virtual reimplementation and
  exception reporting, mixins, ownership/transfer/delete/cast/wrap,
  `sip.voidptr` incl. buffer protocol, variable/method descriptors,
  datetime/str/list/QVariant conversions, overflow checking).
* Upstream quirks recorded as expectations (not changed): `QPoint` is
  unhashable (`__eq__` without `__hash__`); unpickling `QEvent.Timer` yields
  `QCborStreamReader.Type` (enum unpickler matches the unqualified name);
  `voidptr` slicing returns a `voidptr`; `voidptr + int` is unsupported.
* Results:
  * official PyQt5-sip 12.15.0 binary, CPython 3.12.3 and 3.13.16: **OK (50/50 before the binary-identity test was added)**
  * pristine vendored source built with `build_dev.py full` on 3.12, via harness: **OK (51/51)**

### Step 3 – ABI3 build configuration

`sip-abi3/setup.py`: the extension is built with
`define_macros=[('Py_LIMITED_API', '0x030C0000')]` and
`py_limited_api=True`; `python_requires='>=3.12'`;
`bdist_wheel.py_limited_api = 'cp312'` so the wheel is tagged
`cp312-abi3-<platform>`.  The 3.12 floor is structural (D1, D3 need
`PyType_FromMetaclass()`, `PyObject_GetTypeData()` and negative
`basicsize`).  Until the census reaches zero this configuration does not
compile; intermediate steps are compiled and tested with
`build_dev.py full` (same sources, full API) while the census is tracked.
