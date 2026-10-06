# SPDX-License-Identifier: BSD-2-Clause

# Copyright (c) 2024 Phil Thompson <phil@riverbankcomputing.com>


import glob

from setuptools import Extension, setup


# The Stable ABI floor.  The runtime relies on Python v3.12 Stable ABI
# additions (PyType_FromMetaclass(), PyObject_GetTypeData() and negative
# PyType_Spec.basicsize) so this cannot be lowered.
LIMITED_API = '0x030C0000'


# Build the extension module.
module_src = sorted(glob.glob('*.c'))

module = Extension('PyQt5.sip', module_src,
        define_macros=[('Py_LIMITED_API', LIMITED_API)],
        py_limited_api=True)

# Do the setup.
setup(
        name='PyQt5_sip',
        version='12.15.0',
        license='SIP',
        python_requires='>=3.12',
        ext_modules=[module],
        options={'bdist_wheel': {'py_limited_api': 'cp312'}}
     )
