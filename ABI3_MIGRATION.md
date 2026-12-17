# SIP 6.8.6 runtime → CPython Stable ABI (`cp312-abi3`) migration notes

This file is the persistent, chronological record of the conversion of the
PyQt5.sip runtime (SIP 6.8.6, sip ABI 12.15, as shipped in PyQt5_sip 12.15.0)
into a genuine Stable-ABI extension with a Python 3.12 floor
(`Py_LIMITED_API=0x030C0000`).  It is written so that a future session can
resume the work from this file alone.

### Scope (clarified by the repository owner during the work)

This is **SIP 6.8.6 → CPython 3.12+ Stable ABI**, with **Windows ARM64 as
the first build/validation target** – not an ARM64-specific fork.  Every
change is a generic Stable-ABI conversion of the runtime (e.g.
`sip_api_py_type_dict()` is fixed in the generic code, not with an
ARM64-only implementation), so once the runtime is genuinely `cp312-abi3`
the same source supports every architecture for which PyQt5/SIP is
compiled.  The development loop in this file runs on Linux x86_64, which
already exercises that architecture independence; Windows ARM64 is
validated by the repository's `windows-11-arm` workflows.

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

(Correction recorded during review: `PyType_GetDict()` is **not** Stable
ABI – it is absent from `Misc/stable_abi.toml` in 3.12, 3.13 and 3.14 and
is declared only in `Include/cpython/object.h` – so it cannot be the
primitive for a cp312-abi3 runtime.  The reference contracts are kept:
`sipPyTypeDictRef()` returns a new reference; the deprecated
`sipPyTypeDict()` returns a borrowed reference whose validity is guaranteed
by the invariant that the dict is owned by the type, i.e. it is valid for
as long as the caller keeps the type alive.)

`sipPyTypeDict()`/`sipPyTypeDictRef()` must return the type's real `dict`
(PyQt5 iterates it with `PyDict_Next`).  The limited API exposes only
`type.__dict__` (a `mappingproxy`).  Decision: obtain the underlying dict
by running the proxy type's `tp_traverse` (fetched with `PyType_GetSlot()`)
with a visitor that records the single referent – the same mechanism
`gc.get_referents()` uses – and verify it is an exact `dict`; anything
else is a hard `SystemError`, not a fallback.  `type.__dict__` is fetched
with `type.__getattribute__` (`PyType_GetSlot(&PyType_Type,
Py_tp_getattro)`) so the metatype's lazy-attribute hook is not re-entered.
Verified against CPython 3.12/3.13/3.14 sources: `type_dict()` returns
`PyDictProxy_New(lookup_tp_dict(type))` and `mappingproxy_traverse()`
visits only `pp->mapping`.
The lazy-attribute loader keeps writing into that real dict followed by
`PyType_Modified()`, exactly as upstream, because the public
`sipRegisterAttributeGetter()` callbacks (PyQt5 uses one to inject signals)
are handed the same dict and write into it with `PyDict_SetItem()`.

### D6 – `sipGetCFunction()` ABI3 representation (decided; details in step 7)

Stable-ABI `PyCFunction_*` accessors; SIP's observable `PyMethodDef`
(`ml_name`, `ml_meth`, `ml_flags`, `ml_doc`) is reconstructed into SIP-owned,
interpreter-lifetime storage; `PyCFunctionObject` is never inspected.

### D7 – Unicode ABI boundary (NOT settled; details in step 7)

SIP ABI3 must not expose or consume PEP 393 storage pointers.
Construction (`sipUnicodeNew`/`sipUnicodeWrite`): viable candidate,
requiring seeded UTF-32 representation tests.  `sipUnicodeData`:
unresolved ABI-contract change; requires a complete call-site/lifetime
audit before acceptance.

### D8 – SIP implementation types are immutable with canonical names (decided; step 7)

`Py_TPFLAGS_IMMUTABLETYPE` in each SIP implementation type's
`PyType_Spec.flags` (never on generated classes); each keeps the original
static type's `tp_name` as its `PyType_Spec.name`, held as SIP-owned
metadata.

### D9 – Release builds use the floor headers (decided; step 8)

The source has no header-version conditionals, but the abi3 binary is
built with the CPython 3.12 headers (which bind the `_SizeT` argument
parsing entry points).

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

### Step 4 – type-data / type-spec foundation

Files: `sip.h`, `sipint.h`, `siplib.c`, `objmap.c`, `qtlib.c`,
`sip_array.c`, tests.

* `sip.h` (the runtime's private copy; generated code uses the copy
  produced by sip-build): removed the `PyHeapTypeObject`-embedding
  definitions of `struct _sipWrapperType` and `struct _sipEnumTypeObject`,
  the `sipEnumTypeObject` typedef and the deprecated
  `sipIsExactWrappedType()` macro that dereferenced `wt_td`.  The
  `sipGetBufferFunc`/`sipReleaseBufferFunc` typedefs are now unconditional
  (`Py_buffer` is limited API since 3.11) so the runtime can still call
  full-API buffer callbacks of non-`SIP_TYPE_LIMITED_API` types.
* `sipint.h`: now owns `struct _sipSimpleWrapper` (unchanged fields plus a
  trailing `PyObject *weakreflist`), `struct _sipWrapper`, the private
  `sw_flags` bits/macros, `sipWrapperTypeData` and `sipEnumTypeData`, the
  heap type pointers `sipWrapperType_Type`, `sipSimpleWrapper_Type`,
  `sipWrapper_Type`, `sipEnumType_Type`, and the accessors
  `sipGetWrapperTypeData()`, `sipWrapperTypeTD()`, `sipGetEnumTypeData()`
  (all `PyObject_GetTypeData()`).
* `siplib.c`:
  * `sip.wrappertype` and `sip.enumtype`: `PyType_Spec` with
    `basicsize = -sizeof(type data)`, created with
    `PyType_FromSpecWithBases(spec, &PyType_Type)`.
  * `sip.simplewrapper` (metaclass `sip.wrappertype`, GC, members
    `__dictoffset__`/`__weaklistoffset__`, getset `__dict__`/`__weakref__`)
    and `sip.wrapper` created with `PyType_FromMetaclass()`.
  * `sip_api` is no longer `const`; `api_simplewrapper_type`,
    `api_wrapper_type`, `api_wrappertype_type` are filled in by
    `sip_init_library()`.
  * Deallocation: `begin_dealloc()` (untrack + `PyObject_ClearWeakRefs()`
    before the C++ instance is destroyed, matching the order
    `subtype_dealloc()` used) and `free_instance()` (`tp_free` from
    `PyType_GetSlot()`, then `Py_DECREF(type)`).  `sipSimpleWrapper_traverse`
    visits `Py_TYPE(self)`.  These are the heap-type obligations that
    `subtype_dealloc()`/`subtype_traverse()` stop performing once the base
    is itself a heap type (`type_needs_decref` is false).
  * `sipWrapperType_init` uses `type.__init__` and `tp_base` via
    `PyType_GetSlot()`.
  * New helpers: `sip_type_dict()` (D5), `type_setattro()`/`type_setattr()`
    (`type.__setattr__` via `PyType_GetSlot()`), `set_qualname()` which now
    replaces the direct `ht_qualname` writes for scoped classes and enums.
  * All `wt_*` / enum `type` field accesses go through the accessors.
* Transitional remnants (removed in step 5): `sipWrapperType_alloc()` and
  `sipEnumType_alloc()` still exist and still write `tp_doc`, `tp_init` and
  the slot tables into the new `PyHeapTypeObject` (full API only), and
  `fix_slots()` still runs.
* Census: **354 → 136** (objmap.c now 0).
* Tests (`build_dev.py full`, harness): CPython 3.12.3 52/52 OK, with
  `--gc-stress` OK; CPython 3.13.16 52/52 OK, with `--gc-stress` OK.
  Official PyQt5-sip 12.15.0 baseline still 52/52 OK (new test
  `test_weakref_attribute_and_callback`).

### Step 5 – generated classes and enums created from `PyType_Spec`s

Files: `siplib.c`, tests.

* Removed the `currentType` back door, `sipWrapperType_alloc()`,
  `sipEnumType_alloc()`, `addClassSlots()`, `addTypeSlots()` and
  `fix_slots()`.  No code writes into a `PyTypeObject`/`PyHeapTypeObject`
  any more.
* `set_py_slots()` maps each `sipPySlotDef` onto a `void *[SIP_NR_SLOT_IDS]`
  table indexed by `Py_*` slot id (same mapping and same "last one wins"
  order as `addTypeSlots()`, e.g. `len_slot` → `Py_mp_length` +
  `Py_sq_length`, `getitem_slot` → `Py_mp_subscript` + `slot_sq_item`,
  comparisons → `slot_richcompare`).  The table is de-duplicated by
  construction, so no slot id is ever passed twice.
* `create_type()` turns the table into `PyType_Slot[]`, builds a
  `PyType_Spec` named `"<module>.<name>"` (flags
  `Py_TPFLAGS_DEFAULT | Py_TPFLAGS_BASETYPE`, `basicsize`/`itemsize` 0 =
  inherit; GC, traverse and clear are inherited from `sip.wrapper` /
  `int`) and calls `PyType_FromMetaclass(metatype, NULL, &spec, bases)`,
  then sets `__name__` through `type.__setattr__` so `tp_name` is the short
  name, exactly as `type_new()` produced.
* `createClassType()` supplies `Py_tp_doc` (docstring without the
  auto-docstring marker), `Py_bf_getbuffer`/`Py_bf_releasebuffer`
  (`sipSimpleWrapper_getbuffer/releasebuffer`), the class's Python slots and
  `Py_tp_init` = `ctd_init_mixin`.  `createContainerType()` checks the
  metatype is a `sip.wrappertype` (its type data is required), links
  `wt_td`/`td_py_type` (previously done by the alloc hook and
  `sipWrapperType_init`), then installs the initial dict entries
  (`__module__`, non-lazy methods such as `__getattr__`) with
  `type.__setattr__` – which runs `update_slot()` for dunder names, the
  same slot dispatchers `type_new()`'s `fixup_slot_dispatchers()` set.
* Why `fix_slots()` is gone rather than ported: it undid
  `type_new()`'s `fixup_slot_dispatchers()` copying `nb_inplace_add` into
  `sq_inplace_concat` (and vice versa).  `PyType_FromMetaclass()` never runs
  `fixup_slot_dispatchers()`, so there is nothing to undo.  Python
  sub-classes are still created by `type_new()` and behave as before
  (upstream only fixed the generated type itself).
* `createUnscopedEnum()` uses the same path with metatype `sip.enumtype`,
  base `int` and the enum's Python slots; type data `type` and
  `td_py_type` are linked directly.
* Sub-classing an enum: upstream's alloc hook raised
  `TypeError("enums cannot be sub-classed")`.  `sip.enumtype` now has a
  `tp_init` raising the same exception (it is only reached when
  `sip.enumtype` is called from Python, i.e. by a `class` statement).
* `getScopeDict()` returns `sip_type_dict()` of the scope.

Behavioural deviations accepted in this step (documented, deliberate):

1. **Unscoped enum members no longer have an instance `__dict__`.**
   `type_new()` gave the `int` subclass a *managed* dict
   (`__dictoffset__ == -1`).  `Py_TPFLAGS_MANAGED_DICT` is not part of the
   3.12 limited API, and the pre-3.12 alternative (negative
   `__dictoffset__`) is unusable for `int` subclasses on 3.12+ because
   compact `int`s have no `ob_size` for `_PyObject_ComputedDictPointer()`
   to use.  Nothing in sip or PyQt5 stores attributes on enum members.
2. A Python-level `%Metatype` with a custom `__new__` cannot be used for
   generated classes (`PyType_FromMetaclass()` rejects it), and a custom
   metatype's `__init__` is not run for generated classes.  PyQt5 5.15.11
   uses no `%Metatype`.
3. `__weakref__` is provided by `sip.simplewrapper` (step 4) rather than by
   each generated class's dict.

Rejected approaches:

* Keep calling the metatype (`type_new()`) and expose C slots as dunder
  methods in the class dict: `type_new()` would install generic
  `slot_nb_*` dispatchers, which call `__radd__` etc. for reflected
  operands instead of calling the sip slot with the operands swapped
  (`3 * QPoint(1, 2)` relies on the latter), and adds a Python call per
  operator.
* An intermediate spec-created "slot carrier" base under each class/enum:
  changes `__mro__`/`__bases__` (a fake class visible to users).
* Setting `Py_TPFLAGS_MANAGED_DICT`/`MANAGED_WEAKREF` by value in a spec:
  not part of the 3.12 limited API, so not Stable ABI.

* Census: **136 → 116**.
* Tests: 58 tests (new `TestTypeCreation`: enum sub-classing message,
  non-lazy `__getattr__` and `__module__` in the class dict, nested type
  module/identity, in-place operators on Python sub-classes, generated types
  are heap types, wrapper MRO).  CPython 3.12.3: OK, `--gc-stress` OK;
  CPython 3.13.16: OK, `--gc-stress` OK; official 12.15.0 baseline: OK on
  both.

### Step 6 – helper types to specs; public type dict/name accessors

Files: `voidptr.c`, `sip_array.c`, `sip_array.h`, `descriptors.c`,
`sipint.h`, `siplib.c`, tests.

* `sip.voidptr`, `sip.array`, `sip.methoddescriptor`,
  `sip.variabledescriptor`: static `PyTypeObject`s and their
  `PyNumberMethods`/`PySequenceMethods`/`PyMappingMethods`/`PyBufferProcs`
  tables replaced by `PyType_Spec`s (`Py_nb_bool`, `Py_nb_int`,
  `Py_sq_length`, `Py_sq_item`, `Py_mp_*`, `Py_bf_getbuffer`, ...), created
  in `sip_init_library()`; `sip_api.api_voidptr_type` filled in there.
  Spec names keep `__module__ == "sip"` as before.
* Descriptor types get `Py_TPFLAGS_DISALLOW_INSTANTIATION`: a heap type
  without `tp_new` would inherit `object.__new__`, whereas the static
  originals could not be instantiated (and an uninitialised descriptor would
  crash).
* Heap-type obligations: descriptor `tp_traverse` visits the type; their
  deallocators and `sipArray_dealloc` free through `Py_tp_free` and
  `Py_DECREF` the type.  `sip.voidptr` has no deallocator so
  `subtype_dealloc()` does this for it.  Upstream `sipArray_dealloc` never
  freed the instance at all (a leak); it now does.
* `tp_alloc` calls go through `PyType_GetSlot(type, Py_tp_alloc)`;
  `PyObject_NEW(T, &Type)` → `PyObject_New(T, Type)`.
* New `sip_type_name()` (declared in `sipint.h`) replaces
  `Py_TYPE(o)->tp_name` in error messages and implements the public
  `sipPyTypeName()`.  Heap types: UTF-8 of `__name__` via `PyType_GetName()`
  – for `type_new()`-created classes (and ours, step 5) `tp_name` points at
  exactly this data, so the result is identical and owned by the type.
  Static types: `tp_name` reconstructed as `__module__ + "." + __name__`
  (`__name__` alone for builtins) and cached in a dict for the life of the
  interpreter (static types are immortal), giving a stable `const char *`.
  Any pending exception is preserved.  Known deviation: heap types created
  by *other* extensions from specs have a dotted `tp_name`; for those the
  short `__name__` is returned (limited API offers no way to read
  `tp_name`; `PyType_GetFullyQualifiedName()` is 3.13+).
* Public accessors, fixed generically (owner's instruction):
  `sip_api_py_type_dict()` → `sip_type_dict()` (D5) keeping upstream's
  DeprecationWarning; `sip_api_py_type_dict_ref()` →
  `Py_XNewRef(sip_type_dict())` (upstream used `PyType_GetDict()`, which is
  not limited API); `sip_api_py_type_name()` → `sip_type_name()`.
* Census: **116 → 72** (descriptors.c, sip_array.c, voidptr.c now 0).
* Tests: 62 (new `TestHelperTypes`: descriptor types non-instantiable and in
  module `sip`, `voidptr` sub-classing and index error message, `sip.array`
  constructor errors, `sip.array(QPoint, 3)` item get/set/repr/dealloc).
  CPython 3.12.3 and 3.13.16: OK, `--gc-stress` OK; official baseline OK
  on both.

### Step 7 – remaining concrete structure access; first true abi3 binary

Files: `siplib.c`, `qtlib.c`, `objmap.c`, `int_convertors.c`, `voidptr.c`,
`sip_array.c`, `descriptors.c`, `sipint.h`, `tools/build_dev.py`, tests.

**Census method correction.**  GCC reports a call to a function or macro
that the limited API does not declare as a *warning* (implicit
declaration), so the earlier census missed e.g. `PyTuple_GET_ITEM`,
`PyUnicode_AsUTF8` (limited API only from 3.13), `PyMem_RawMalloc`,
`PyObject_Print` and all `datetime.h` macros.  `build_dev.py` now adds
`-Werror=implicit-function-declaration` in `census` and `abi3` modes.  The
corrected count at the start of this step was 64; it is now **0**.

**D6 – `sipGetCFunction()` ABI3 representation (decided).**  Use the
Stable-ABI `PyCFunction_*` accessors and reconstruct SIP's observable
`PyMethodDef` in SIP-owned storage; never cast to or inspect
`PyCFunctionObject`.  `sipCFunction_Def()`:
`ml_meth = PyCFunction_GetFunction()`, `ml_flags = PyCFunction_GetFlags()`,
`ml_name` from `__name__`, `ml_doc` reconstructed exactly: CPython splits
the raw `ml_doc` into `__text_signature__` and `__doc__`, so it is
`"<name><sig>\n--\n\n<doc>"` when there is a signature (empty remainder
when `__doc__` is None) and `__doc__` (NULL when None) otherwise.  The cache
is an immutable description cache keyed by all four fields and never
freed, so a returned pointer is valid for the life of the interpreter;
`cf_self` comes separately from `PyCFunction_GetSelf()` and is not part of
the key.  Call-site audit (PyQt5 5.15.11): `qpycore_pyqtboundsignal.cpp`
uses `cf_function->ml_name` and `cf_self`; `qpycore_pyqtslot.cpp` compares
`cf_function->ml_meth` and `cf_self`; the only `ml_doc` read in PyQt5
(`qpycore_pyqtsignal.cpp:188`) is on PyQt5's own `non_signals` table, not
on a `sipGetCFunction()` result.  qtlib.c uses the same helper for
`ml_name`.

**Bound methods / functions.**  `PyMethod_*`/`PyFunction_*` are not limited
API.  `types.MethodType`/`types.FunctionType` are fetched at init;
`sipMethod_Check()`/`sipFunction_Check()` are exact type checks (as the
macros were), `__func__`/`__self__` are returned as borrowed references
(owned by the method object), `sipMethod_New()` calls `MethodType`.  The
"make sure it is bound" branch in `sip_api_is_py_method_12_8()` is
simplified because Python 3 methods always have a `__self__`.

**D7 – Unicode ABI boundary (status as agreed with the owner).**
SIP ABI3 must not expose or consume PEP 393 storage pointers.
`PyUnicode_New()` is *not* Stable ABI (verified in `stable_abi.toml`
3.12–3.14), nor are `PyUnicode_KIND/DATA/WRITE/READY`.
* *Construction – viable candidate, requiring seeded UTF-32 representation
  tests.*  `sipUnicodeNew(len, maxchar)` decodes a native-order UTF-32
  buffer in which every character is `maxchar` (`"surrogatepass"` so lone
  surrogates are valid; explicit byte order so U+FEFF is not a BOM), which
  makes CPython choose the representation `PyUnicode_New(len, maxchar)`
  would.  For `len == 1` a 2-character string is resized with
  `PyUnicode_Resize()` because CPython returns shared singletons for
  1-character Latin-1 strings and `PyUnicode_WriteChar()` requires an
  unshared, unhashed string.  `len == 0` returns the empty singleton (as
  `PyUnicode_New(0, …)` does).  `kind` is reported as 1/2/4 using
  `PyUnicode_New()`'s thresholds; `data` is an opaque handle (the string),
  only ever passed back to `sipUnicodeWrite()`, which calls
  `PyUnicode_WriteChar()`.  Evidence so far (`TestUnicode`, run against
  the official baseline and the abi3 binary): exact equality, hash, length,
  `isascii()` and PEP 393 size (header + (len+1)·kind, measured without a
  UTF-8 cache) for ASCII/Latin-1/UCS-2/UCS-4 samples of length 0, 1, 2 and
  n, embedded NULs, U+FFFF, U+10FFFF, lone surrogates and surrogate pairs.
  Behaviour difference: a character above `maxchar` raises in
  `PyUnicode_WriteChar()` where `PyUnicode_WRITE` silently truncated.
* *`sipUnicodeData` – unresolved ABI-contract change; requires a complete
  PyQt5 call-site/lifetime audit before acceptance.*  The candidate returns
  a SIP-owned copy with upstream's character size (1 Latin-1, 2 UCS-2,
  4 UCS-4, via `PyUnicode_AsUCS4Copy()` narrowed in place) held per thread
  (`PyThread_tss_*`) and valid until that thread's next call – not for the
  lifetime of the object as upstream.  Known caller: PyQt5
  `qpycore_PyObject_AsQString()` (copies synchronously).  Not yet audited:
  other sip-built bindings (e.g. QScintilla, PyQtChart) – each thread's
  last buffer is also retained until thread exit.

**Datetime.**  `PyDateTimeAPI` is a structure with private fields and
`PyDateTime_IMPORT` has subinterpreter caveats; neither is used.  The
`datetime.date/datetime/time` types are imported on first use;
`PyDate_Check`-style checks are `PyObject_IsInstance()` (`PyDate_Check`
is also true for `datetime`, preserved), fields are read from the public
`year`…`microsecond` attributes, and objects are created by calling the
types (`tzinfo` None, `fold` 0, as the C constructors used).  Errors in the
getters are reported as "not a date" (the C API could not fail).

**Other replacements.**  `PyThreadState_Get()->interp` →
`PyInterpreterState_Get()`; `PyFrame_GetBack()` → the `f_back` attribute
(implemented by `PyFrame_GetBack()`, same cached object, still returned as
a borrowed reference); `tp_mro` → `__mro__` via `type.__getattribute__`
(None when the type is being collected, as `tp_mro == NULL` was);
`tp_descr_get`, `type.__init__/__getattribute__/__setattr__`,
`object.__new__` via `PyType_GetSlot()`; `ht_qualname` →
`PyType_GetQualName()`; `PyTuple/List/Bytes/Float/Unicode` macros → the
checked functions (every `PyTuple_SetItem` target is a fresh tuple);
`PyUnicode_AsUTF8` → `PyUnicode_AsUTF8AndSize(…, NULL)`;
`PyMem_RawMalloc/RawFree` (sipMalloc/sipFree must work without the GIL) →
`malloc`/`free` with the raw allocator's `0 → 1` rule;
`PyObject_Print(o, stdout, 0)` replicated from CPython 3.12
(`clearerr`, repr, UTF-8, `fwrite`, `ferror` → `OSError`); typed casts for
`Py_TYPE`/`Py_INCREF`/`Py_REFCNT`, which are typed inline functions in the
limited API.

**Type-dict cache (an optimisation, not an ABI requirement).**
`sip_type_dict()` memoises the borrowed dict pointer: in
`sipWrapperTypeData.wt_dict` for types created by `sip.wrappertype`
(same lifetime as the type), and in a module dict only for static types
(interpreter lifetime).  Other heap types are never cached.  The cached
pointer is never decref'd.  `pymc` remains the first check in
`sip_api_is_py_method_12_8()`.  Regression test
`TestTypeDictLifetime`: 100 cycles of create class → instance → repeated
C++ virtual dispatch (MRO walk) → delete → collect, asserting the class is
freed.

**SIP implementation types are immutable** (owner's direction).
`Py_TPFLAGS_IMMUTABLETYPE` is set in the `PyType_Spec.flags` of
`sip.wrappertype`, `sip.simplewrapper`, `sip.wrapper`, `sip.enumtype`,
`sip.voidptr`, `sip.array`, `sip.methoddescriptor`,
`sip.variabledescriptor` (the static originals could not have attributes
assigned or deleted); never applied to generated classes.  No post-creation
freezing (`PyType_Freeze()` is Stable ABI only from 3.14).
Invariant: every converted SIP implementation type has the same canonical
`PyType_Spec.name`/`tp_name` as the original static type.
`sip_impl_type_name()` returns it from the spec (SIP-owned metadata)
instead of reconstructing it from `__module__`/`__name__`; `findPyType()`
compares against `sip_type_name()`, which uses it.  Generator facts
(SIP 6.8.6 `resolver.py`/`code.py`): `/Supertype=sip.wrapper/` resolves to
"no supertype"; `%DefaultSupertype sip.simplewrapper` makes the runtime
look up `"sip.simplewrapper"`; exceptions are created with
`PyErr_NewException("mod.Name", …)` (a `type_new()` class whose `tp_name`
is its `__name__` data), and `importExceptions()` compares the short name.
Known limitation: for heap types created by *other* extensions from dotted
spec names, the full `tp_name` is unreadable from the 3.12 limited API
(`PyType_GetFullyQualifiedName()` is 3.13+) and the short name is used.

**Metatype `tp_new`.**  `sip.wrappertype`/`sip.enumtype` have no
`Py_tp_new` slot (they inherit `type.__new__`), which is what
`PyType_FromMetaclass()` requires on 3.12+ (and what 3.14 requires of the
whole `PyType_FromSpec*` family).

**Upstream leak noted, not "cleaned up" silently:** `sipArray_dealloc`
now frees the instance and releases its type reference – a heap type's
deallocator must release the type; upstream never freed `sip.array`
instances.  Not observable from Python.  `td_py_type` is reset on a
`createContainerType()` error path (error path only).

**Results.**
* Census: **0** (`-Werror=implicit-function-declaration`).
* `build_dev.py abi3` builds `sip.abi3.so` with `Py_LIMITED_API=0x030C0000`
  (sha256 of this build on Linux x86_64 GCC:
  `729bc4df…edb4f`, informational only).
* ABI audit: all 179 `Py*`/`_Py*` symbols imported by `sip.abi3.so`
  (`nm -D --undefined-only`) are listed in CPython 3.12's
  `Misc/stable_abi.toml`, none with `added` later than 3.12.
* Runtime tests: 74 tests.  **The same `sip.abi3.so` binary** passes on
  CPython 3.12.3 and 3.13.16, also with `--gc-stress`.  The official
  PyQt5-sip 12.15.0 binary passes the same 74 tests on both (the baseline
  oracle).  New test classes: `TestImmutability`, `TestUnicode`,
  `TestBuiltinMethodSlots` (D6 via connect/emit/disconnect of a builtin
  method), `TestTypeDictLifetime`, `TestFrames` (`Q_CLASSINFO` uses
  `sipGetFrame()`), datetime details.
* Not yet run at this step: CPython 3.14 and the Windows ARM64 build (CI)
  – see step 8.

### Step 8 – header independence and the 3.12/3.13/3.14 runtime matrix

Files: `qtlib.c`, `sip_array.c`, `voidptr.c`.

* Finding: the vendored source selected APIs with `#if PY_VERSION_HEX >=
  0x030d0000`, i.e. by the version of the *headers*.  In an abi3 build only
  the `Py_LIMITED_API` floor matters, and building with 3.14 headers
  selected `PyWeakref_GetRef()` (limited API only from 3.13), which the
  census rightly rejected.  All `PY_VERSION_HEX` conditionals are gone:
  * `qtlib.c` (`sip_api_invoke_slot_ex`): the weak reference to a slot's
    receiver is dereferenced with `PyObject_CallNoArgs(weakref)` – the
    documented equivalent, Stable ABI since 3.9 – instead of choosing
    between `PyWeakref_GetRef()` (3.13+) and `PyWeakref_GetObject()`
    (deprecated in 3.13).  Same result: a new reference to the referent or
    to None.
  * `kwlist` arrays are plain `static char *kwlist[]`, which suits both the
    3.12 (`char **`) and 3.13+ (`char * const *`) prototypes.
* Finding: header version also changes *which* Stable-ABI symbols are
  imported.  With `PY_SSIZE_T_CLEAN`, the 3.12 headers bind
  `PyArg_ParseTuple`, `PyArg_ParseTupleAndKeywords`, `Py_BuildValue` and
  `PyObject_CallFunction` to their `_SizeT` entry points; 3.13+ headers bind
  the plain names, which on a 3.12 interpreter do not assume `Py_ssize_t`
  for `#` formats.  sip uses no `#` formats, so both builds behave
  identically (the 3.14-header build also passes all tests on 3.12), but
  **the release binary must be compiled with the 3.12 (floor) headers** –
  that is the build rule for CI.
* CPython 3.14.8 (python-build-standalone via `uv`) added to the local
  matrix.  PyQt5-sip 12.15.0 has no cp314 wheel, so the 3.14 baseline is
  the pristine vendored source (commit `18247b9`) built with
  `build_dev.py full` against 3.14.

Results (build: `build_dev.py abi3` with the 3.12 headers; sha256
`2d3fead1…b68dca5`, Linux x86_64 GCC, informational):

| Interpreter | official/pristine 12.15.0 | converted `sip.abi3.so` | `--gc-stress` |
| --- | --- | --- | --- |
| CPython 3.12.3 | 74/74 OK (PyPI wheel) | 74/74 OK | OK |
| CPython 3.13.16 | 74/74 OK (PyPI wheel) | 74/74 OK | OK |
| CPython 3.14.8 | 74/74 OK (pristine source, full API) | 74/74 OK | OK |

**One binary, three interpreter versions.**  ABI audit: the 3.12-header
and 3.14-header builds each import 179 `Py*` symbols, all in the 3.12
Stable ABI manifest, none added after 3.12; they differ only in the
`_SizeT` entry points listed above.

### Step 9 – Windows ARM64 (first build/validation target)

Workflow: `.github/workflows/sip-abi3-cp312.yml` (new; triggers on pushes to
this branch touching `sip-abi3/**` or itself, and `workflow_dispatch`).  No
release is created or modified.

* **build** (`windows-11-arm`, CPython 3.12 ARM64 = floor headers, MSVC):
  `pip wheel --no-build-isolation ./sip-abi3` →
  `pyqt5_sip-12.15.0-cp312-abi3-win_arm64.whl` (setuptools normalises the
  name to lower case); `tools/check_wheel.py` verifies the tag
  `cp312-abi3-win_arm64` and that the only extension is `PyQt5/sip.pyd`;
  `dumpbin /dependents` verifies `sip.pyd` links `python3.dll` and no
  `python3X.dll`.  **Passed** (runs 37444357588, 37444658445, 37445031130).
* **test** (matrix 3.12/3.13/3.14 ARM64, `windows-11-vs2026-arm`): the
  v5.15.11 PyQt5 release wheel (SHA-256 pinned) and the abi3 sip wheel are
  extracted into a test root on `PYTHONPATH`; the Qt 5.15.19 ARM64 runtime
  is restored from `qt-arm64.yml`'s Actions cache (same key/path/image,
  restore only); `PyQt5.sip.__file__` is asserted to be the tested
  `sip.pyd`; then the 74 runtime tests and the `--gc-stress` run.
* **same-binary**: asserts the three jobs loaded a `sip.pyd` with one
  SHA-256.

Results of run 37445031130 (commit `a395318`), all with the same
`sip.pyd` (SHA-256 `4b875660…60aa85` in run 37444658445; the build is
repeated per run):

| CPython (Windows ARM64) | runtime tests | `--gc-stress` |
| --- | --- | --- |
| 3.13.15 | 74/74 OK | 74/74 OK |
| 3.14.7 | 74/74 OK | 74/74 OK |
| 3.12.10 | 73/74 – `test_pickle_and_copy` fails, see finding 3 | 73/74 – same single failure |

**Exact test command and scope (run 37445432531).** These were full
runtime-suite runs, not import-only or selected-test smoke tests. The test
jobs ran on native Windows ARM64 with CPython 3.12.10, 3.13.15 and 3.14.7.
The workflow extracted the real PyQt5 5.15.11 ARM64 wheel and the newly built
SIP wheel into one test tree, made the Qt 5.15.19 ARM64 runtime and offscreen
platform plugin available, and asserted that `PyQt5.sip` resolved to the
tested `sip.pyd`. The runner's default invocation executes the complete
`test_sip_runtime.py` unittest module (74 tests); it sets
`QT_QPA_PLATFORM=offscreen`, enables `faulthandler`, and adds no test
selection or exclusions.

The exact outer commands, executed once each for every interpreter, were:

```powershell
python sip-abi3\tests\run_runtime_tests.py --python python
python sip-abi3\tests\run_runtime_tests.py --python python --gc-stress
```

The runner's effective unittest command is
`python -X faulthandler -m unittest -v test_sip_runtime`. The GC-stress
invocation sets `SIP_TEST_GC_STRESS=1` and runs the same complete 74-test
module. The one tested `sip.pyd` had SHA-256
`d2e3a944dafe8c7c77e6015f7a140652373a4dfa9410be5ef7d01d2552af062a`
on all three interpreters (the `same-binary` job passed).

**Baseline qualification.** The Windows ARM64 run above tests the converted
binary only; it did not run the official PyQt5-sip 12.15.0 binary on Windows.
The official/pristine 12.15.0 comparison is recorded in Step 8 on Linux
x86_64 using the same 74-test module: the official wheel is the baseline on
CPython 3.12.3 and 3.13.16, while the pristine 12.15.0 source build is the
baseline on 3.14.8 (no official cp314 wheel was available). Therefore the
three-interpreter official/pristine-versus-converted comparison is Linux
evidence; the Windows ARM64 result is a separate real-PyQt5 integration
matrix, not a three-way Windows comparison. The exact Step 8 interpreter
versions and result matrix remain the authoritative baseline record.

Run 37445432531 (commit `cf20185`) repeated this exactly. Its
`same-binary` job confirmed that all three interpreters loaded one
`sip.pyd`, SHA-256
`d2e3a944dafe8c7c77e6015f7a140652373a4dfa9410be5ef7d01d2552af062a`.
The 3.12 GC-stress run fails only on the same pickling test.

Findings about the existing v5.15.11 release artefacts (not modified, for
the owner):

1. The PyQt5 release wheel's metadata directory is
   `pyqt5_winarm64-info.dist-info`; current pip's importlib backend parses
   the version as `'info'` and aborts (`InvalidVersion`) after installing.
   The workflow therefore extracts wheels instead of installing them (as the
   earlier audit workflows did).
2. The PyQt5 release wheel (both the GitHub asset and the PyPI file, ~3.6 MB)
   contains **no Qt DLLs**; its `find_qt()` looks for `Qt5Core.dll` next to
   the interpreter, in `PyQt5\Qt5\bin` or on `PATH`.  The README says the
   Qt runtime is bundled; the bundled wheel only exists as an artefact of
   `pyqt5-arm64.yml` (`pyqt-bundle`).  The earlier audit runtime-proof runs
   on this branch's base all failed, consistent with this.
3. **The PyQt5 release wheel was compiled with CPython 3.13+ headers despite
   its `cp38-abi3` tag.**  `QtCore.pyd` imports the plain `Py_BuildValue`,
   `PyArg_ParseTuple[AndKeywords]` and `PyObject_CallFunction` (verified
   with `pefile`), whereas Riverbank's Linux `QtCore.abi3.so` imports
   `_Py_BuildValue_SizeT` etc.  On CPython 3.12 the plain entry points do
   not treat `#` lengths as `Py_ssize_t` and raise
   `SystemError: PY_SSIZE_T_CLEAN macro must be defined for '#' formats`.
   PyQt5's `QByteArray` `%PickleCode` uses `Py_BuildValue("(y#)", …)`, so
   pickling a `QByteArray` fails on 3.12 with this PyQt5 wheel *whatever
   sip runtime is used*.  This is the D9 hazard occurring in PyQt5 rather
   than in sip; the sip runtime passes the other 73 tests on 3.12.  The test
   is not skipped; the 3.12 job is expected to stay red until PyQt5 is
   rebuilt with the 3.12 headers.

## Step 10 – Port the runtime to SIP 6.10.0 / ABI 12.17

Source baseline: the `12/17` runtime in
[`Python-SIP/sip` tag `6.10.0`](https://github.com/Python-SIP/sip/tree/6.10.0/sipbuild/module/source/12/17),
tag commit `350f56b80fe8a4d027ad6b301be607cc8c921a19`. The source in
`sip-abi3/` is a three-way port: the Stable-ABI edits from the 12.15.0
conversion were reapplied to the actual 12.17.0 source, while non-overlapping
upstream changes were retained. This is a source port, not a wheel retag or
a version-string-only change.

Port details:

* `sip.h` is generated from the upstream 12.17 template with the PyQt5.sip
  module identity and the project's CPython 3.12 floor. It declares ABI
  12.17, `SIP_VERSION=0x060A00` and `SIP_VERSION_STR="6.10.0"`.
  `setup.py` packages it as `PyQt5_sip 12.17.0` and still builds
  `cp312-abi3` using `Py_LIMITED_API=0x030C0000`.
* ABI 12.17 adds the `SIP_ABI_VERSION` module attribute. The expected value
  for ABI 12.17.0 is `0x0c1100`; runtime initialisation now exports it.
* ABI 12.16 added the optional-message deprecation API. The appended
  `api_deprecated_12_16` member is present in `sipAPIDef`, the runtime API
  table supplies `sip_api_deprecated_12_16`, and the existing
  `sip_api_deprecated()` entry delegates to it with a null message. The
  field is appended, preserving the ABI 12.15 table prefix.
* The 12.17 upstream `apiversions.c` is retained, including its removal of
  the deprecation-warning calls for `sip.getapi()` and `sip.setapi()`.
* The version test accepts the original 12.15.0 baseline as well as the
  converted 12.17.0 runtime. For 12.17 it asserts both
  `SIP_VERSION_STR="6.10.0"` and `SIP_ABI_VERSION=0x0c1100`, so the
  official 12.15.0 baseline can still be run against the same test module.

**Windows ARM64 validation – run 49981341977 (17 December 2026).**
The first run, 49981137061, compiled the wheel but stopped at the checker
because it still expected the old 12.15.0 wheel filename. The checker was
updated to expect 12.17.0, and run 49981341977 completed the build and
runtime matrix.

Build job (native ARM64 CPython 3.12.10, Windows 11 ARM64):

* Wheel: `pyqt5_sip-12.17.0-cp312-abi3-win_arm64.whl`.
* Wheel SHA-256:
  `b811f807c21020df16d8d76df482b616d75138d987a6747e8ea8449869af0c01`.
* The wheel checker verified `Tag: cp312-abi3-win_arm64`, exactly one
  extension (`PyQt5/sip.pyd`), and passed.
* `dumpbin /dependents` confirmed `python3.dll` and did not find a
  version-specific `python3XY.dll`.
* The one loaded `sip.pyd` had SHA-256
  `44cb4d832bbed51c19ef7d465af861438f280e237d48c72bc4d4b8831082b19a`
  on all three interpreter jobs; the `same-binary` job passed.

The runtime matrix used the real PyQt5-WinARM64 5.15.11.post1 wheel
(`pyqt5_winarm64-5.15.11.post1-cp39-abi3-win_arm64.whl`, SHA-256
`e94484ef8b0973b069011af25c69bc27b2a392a949c3ad7e496402cce5e16aa4)).
That wheel contains Qt 5.15.19, its platform plugins and the ARM64 MSVC
runtime, so these tests no longer rely on the expiring Qt Actions cache.
The workflow extracted the PyQt5 and SIP wheels into an isolated tree,
asserted that the imported `PyQt5.sip` was the exact tested `sip.pyd`, and
checked the bundled `Qt5Core.dll` and `qoffscreen.dll`.

These were full runtime-suite runs, not import-only or selected-test smoke
tests. On every interpreter, the exact outer commands were:

```powershell
python sip-abi3\tests\run_runtime_tests.py --python python
python sip-abi3\tests\run_runtime_tests.py --python python --gc-stress
```

The runner invokes the complete `test_sip_runtime.py` unittest module with
`python -X faulthandler -m unittest -v test_sip_runtime` (74 tests), with
`QT_QPA_PLATFORM=offscreen`. The GC-stress invocation sets
`SIP_TEST_GC_STRESS=1` and runs the same complete 74-test module.

| CPython (Windows ARM64) | normal runtime suite | GC-stress runtime suite |
| --- | --- | --- |
| 3.12.10 | 73/74 – `test_pickle_and_copy` fails | 73/74 – same failure |
| 3.13.17 | 74/74 OK | 74/74 OK |
| 3.14.11 | 74/74 OK | 74/74 OK |

The sole 3.12.10 failure is in the PyQt5 binding's QByteArray pickle path:
`SystemError: PY_SSIZE_T_CLEAN macro must be defined for '#' formats`,
raised while calling `pickle.dumps(v)` in
`TestSlots.test_pickle_and_copy`. This is the already identified PyQt5
QtCore.pyd build-header issue, not a SIP runtime failure: the same test
passes on 3.13.17 and 3.14.11 with the identical SIP binary. It still needs
a PyQt5 rebuild using CPython 3.12 headers before the complete PyQt5 stack
can be called clean on 3.12.

**Baseline qualification.** This Windows matrix validates the converted
12.17.0 runtime against a real PyQt5 tree; it does not include an official
PyQt5-sip 12.17.0 binary or a 12.15.0 control binary. The official/pristine
12.15.0 baseline comparison remains the Linux evidence in Step 8. A direct
same-platform official-vs-converted 12.17.0 comparison and the SIP project's
own test suite remain open.

## Current state and next steps (keep this section last and current)

State after Windows ARM64 validation on branch
`abi3/sip-12.17.0-cp312` (run 49981341977):

* SIP 6.10.0 / ABI 12.17.0 has been ported to the Stable-ABI runtime and
  builds as `pyqt5_sip-12.17.0-cp312-abi3-win_arm64.whl`. The checked
  extension imports `python3.dll`, not a version-specific Python DLL.
* The same SIP binary passed the complete 74-test runtime suite and GC
  stress on Windows ARM64 CPython 3.13.17 and 3.14.11. On 3.12.10, 73/74
  pass; the only failure is the known PyQt5 QtCore.pyd `PY_SSIZE_T_CLEAN`
  / `#` formatting issue in `test_pickle_and_copy` (Step 10).
* Step 10 now records the exact Windows interpreter patch versions, full
  invocation, test harness scope, both wheel hashes, extension hash, and
  the successful same-binary check. The workflow uses PyQt5 5.15.11.post1
  with its bundled Qt runtime, so runtime jobs do not depend on the Qt cache.
* The test module's version assertion accepts both the official 12.15.0
  baseline and the 12.17.0 candidate, checking `SIP_ABI_VERSION=0x0c1100`
  on 12.17.0. The Windows run validates the candidate against real PyQt5;
  it does not constitute an official 12.17.0 or 12.15.0 Windows baseline.
* Settled decisions remain D1–D6, D8 and D9. **D7 is still unsettled**
  (`sipUnicodeData()` buffer lifetime and the wider consumer audit).

Open items, in suggested order:

1. Rebuild PyQt5 QtCore for CPython 3.12 headers, then rerun the Windows
   3.12.10 runtime matrix to remove the known `test_pickle_and_copy`
   failure. Keep the current 5.15.11.post1 wheel as historical test evidence;
   it was compiled with newer CPython headers.
2. Run an official PyQt5-sip 12.17.0 control wheel alongside the converted
   ABI3 wheel on Windows 3.13/3.14, and run the official 12.15.0 baseline
   alongside 12.17.0 on the same Linux interpreters. Preserve the Step 8
   official/pristine 12.15.0 results as the existing baseline oracle.
3. Decide D7 (`sipUnicodeData()` lifetime); audit QScintilla, PyQtChart,
   PyQtWebEngine and other SIP-built consumers for asynchronous use.
4. Run SIP's own test suite for coverage beyond PyQt5, then compare
   performance against the baseline.
5. Decide how the cp312-abi3 wheel is published and how it relates to the
   existing CPython-specific PyQt5-sip-WinARM64 wheels.

**Historical CI note:** run 49975979725 on 17 December 2026 was the last
12.15.0 validation attempt and stopped at a missing Qt Actions cache before
any runtime tests. The new 12.17.0 workflow no longer uses that cache: it
extracts the self-contained PyQt5 5.15.11.post1 test wheel and validates its
bundled Qt runtime directly.
