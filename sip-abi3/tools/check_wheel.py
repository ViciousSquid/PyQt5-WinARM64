"""Check that a built PyQt5_sip wheel is a cp312-abi3 wheel containing only
the one extension module.

Usage: python check_wheel.py WHEEL PLATFORM_TAG
"""

import re
import sys
import zipfile


def main():
    wheel_path, platform_tag = sys.argv[1:3]

    expected_name = r'(?i)^pyqt5_sip-12\.15\.0-cp312-abi3-{}\.whl$'.format(
            re.escape(platform_tag))
    name = wheel_path.replace('\\', '/').rsplit('/', 1)[-1]

    if not re.match(expected_name, name):
        sys.exit("unexpected wheel name: " + name)

    with zipfile.ZipFile(wheel_path) as z:
        names = z.namelist()
        print('\n'.join(names))

        wheel_md = [n for n in names if n.endswith('.dist-info/WHEEL')]
        if len(wheel_md) != 1:
            sys.exit("expected one WHEEL file: {}".format(wheel_md))

        wheel = z.read(wheel_md[0]).decode()
        print(wheel)

        if 'Tag: cp312-abi3-{}'.format(platform_tag) not in wheel.splitlines():
            sys.exit("the wheel is not tagged cp312-abi3-" + platform_tag)

        extensions = [n for n in names
                if n.endswith('.pyd') or n.endswith('.so')]

        if platform_tag.startswith('win'):
            expected = ['PyQt5/sip.pyd']
        else:
            expected = ['PyQt5/sip.abi3.so']

        if extensions != expected:
            sys.exit("unexpected extension modules: {}".format(extensions))

    print("OK")


if __name__ == '__main__':
    main()
