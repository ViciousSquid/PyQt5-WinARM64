"""Developer build of the sip extension module (POSIX compilers only).

Modes:
  abi3    compile with Py_LIMITED_API=0x030C0000 and produce sip.abi3.so
  full    compile against the full (version specific) API and produce
          sip<EXT_SUFFIX>.  Used only while the conversion is incomplete.
  census  compile each source file with Py_LIMITED_API=0x030C0000 using
          -fsyntax-only and report the number of errors per file.

The release build is driven by setup.py; this script exists so that the
conversion can be compiled and tested quickly and reproducibly.
"""

import argparse
import glob
import os
import re
import subprocess
import sys


ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LIMITED_API = '0x030C0000'


def query(python, expr):
    return subprocess.check_output([python, '-c', 'import sysconfig; print(' + expr + ')'], text=True).strip()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('mode', choices=('abi3', 'full', 'census'))
    parser.add_argument('--python', default=sys.executable)
    parser.add_argument('--cc', default=os.environ.get('CC', 'gcc'))
    parser.add_argument('--out', default=os.path.join(ROOT, 'build', 'dev'))
    parser.add_argument('--debug', action='store_true')
    args = parser.parse_args()

    include = query(args.python, "sysconfig.get_paths()['include']")
    sources = sorted(glob.glob(os.path.join(ROOT, '*.c')))

    cflags = ['-fPIC', '-Wall', '-Wno-unused-parameter', '-I' + include,
            '-I' + ROOT]
    cflags.extend(['-O0', '-g'] if args.debug else ['-O2', '-g'])

    if args.mode != 'full':
        # A function or macro outside the limited API is merely undeclared, so
        # make sure that is an error rather than a warning.
        cflags.extend(['-DPy_LIMITED_API=' + LIMITED_API,
                '-Werror=implicit-function-declaration'])

    if args.mode == 'census':
        total = 0

        for src in sources:
            res = subprocess.run([args.cc, '-fsyntax-only'] + cflags + [src],
                    capture_output=True, text=True)
            nr = len(re.findall(r'\berror:', res.stderr))
            total += nr
            print('{:24} {}'.format(os.path.basename(src), nr))

        print('{:24} {}'.format('TOTAL', total))
        sys.exit(1 if total else 0)

    os.makedirs(args.out, exist_ok=True)

    objects = []

    for src in sources:
        obj = os.path.join(args.out,
                os.path.basename(src).replace('.c', '.o'))
        subprocess.check_call([args.cc, '-c'] + cflags + [src, '-o', obj])
        objects.append(obj)

    if args.mode == 'abi3':
        name = 'sip.abi3.so'
    else:
        name = 'sip' + query(args.python,
                "sysconfig.get_config_var('EXT_SUFFIX')")

    target = os.path.join(args.out, name)
    subprocess.check_call([args.cc, '-shared'] + objects + ['-o', target])
    print(target)


if __name__ == '__main__':
    main()
