"""Run the sip runtime tests against a specific sip extension module binary.

The PyQt5 package must already be installed for the interpreter (it is a
namespace-extended package so an overlay directory placed first on sys.path
can provide a different PyQt5.sip while the Qt bindings are loaded from the
installed package).

Usage:
    python run_runtime_tests.py --python /path/to/python [--sip /path/to/sip.so]

If --sip is omitted the installed PyQt5.sip is tested (the baseline).
"""

import argparse
import os
import shutil
import subprocess
import sys
import tempfile


HERE = os.path.dirname(os.path.abspath(__file__))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--python', default=sys.executable)
    parser.add_argument('--sip', help="the sip extension module to test")
    parser.add_argument('--gc-stress', action='store_true',
            help="run the garbage collector as often as possible")
    parser.add_argument('unittest_args', nargs='*')
    args = parser.parse_args()

    env = dict(os.environ)

    if args.gc_stress:
        env['SIP_TEST_GC_STRESS'] = '1'
    env['QT_QPA_PLATFORM'] = 'offscreen'
    env.setdefault('XDG_RUNTIME_DIR', tempfile.gettempdir())

    overlay = None
    pythonpath = [HERE]

    if args.sip:
        sip_so = os.path.abspath(args.sip)
        overlay = tempfile.mkdtemp(prefix='sip-overlay-')
        pkg = os.path.join(overlay, 'PyQt5')
        os.mkdir(pkg)

        with open(os.path.join(pkg, '__init__.py'), 'w') as f:
            f.write("__path__ = __import__('pkgutil').extend_path(__path__, "
                    "__name__)\n")

        shutil.copy(sip_so, os.path.join(pkg, os.path.basename(sip_so)))
        pythonpath.insert(0, overlay)
        env['SIP_EXPECTED_FILE'] = os.path.join(pkg, os.path.basename(sip_so))

    if env.get('PYTHONPATH'):
        pythonpath.append(env['PYTHONPATH'])

    env['PYTHONPATH'] = os.pathsep.join(pythonpath)

    cmd = [args.python, '-X', 'faulthandler', '-m', 'unittest']
    cmd.extend(args.unittest_args or ['-v', 'test_sip_runtime'])

    try:
        rc = subprocess.call(cmd, env=env, cwd=HERE)
    finally:
        if overlay is not None:
            shutil.rmtree(overlay)

    sys.exit(rc)


if __name__ == '__main__':
    main()
