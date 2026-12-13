"""Runs an edgetpuvision app with the PyCoral venv.

The venv has PyCoral, LiteRT and NumPy; GStreamer (gi), PyOpenGL and cairo only
exist as Debian packages for the system python3. Appending the system path
keeps the venv's packages first, so PyCoral still gets the NumPy it was built
against.

usage: run_app.py APP [edgetpuvision arguments...]
"""

import runpy
import sys

SYSTEM_PACKAGES = '/usr/lib/python3/dist-packages'
APPS = ('detect', 'classify', 'detect_server', 'classify_server')


def main():
    if len(sys.argv) < 2 or sys.argv[1] not in APPS:
        sys.exit('usage: run_app.py {%s} [arguments...]' % '|'.join(APPS))
    app = sys.argv.pop(1)
    if SYSTEM_PACKAGES not in sys.path:
        sys.path.append(SYSTEM_PACKAGES)
    sys.argv[0] = 'edgetpuvision.' + app
    runpy.run_module('edgetpuvision.' + app, run_name='__main__')


if __name__ == '__main__':
    main()
