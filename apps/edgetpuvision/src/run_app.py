"""Runs an edgetpuvision app with the PyCoral venv.

The venv has PyCoral, LiteRT and NumPy; GStreamer (gi), PyOpenGL and cairo only
exist as Debian packages for the system python3. Appending the system path
keeps the venv's packages first, so PyCoral still gets the NumPy it was built
against.

usage: run_app.py APP [edgetpuvision arguments...]
       run_app.py FILE.py FUNCTION [arguments...]

The second form runs an app kept outside edgetpuvision, such as YOLO26n
(apps/yolo26/src/edgetpuvision_detect.py): FUNCTION of FILE.py, usually main
(display) or main_server (browser), built on edgetpuvision.apps.run_app() /
run_server(). FILE.py's directory goes first on the module path, so it can
import the files deployed next to it.
"""

import importlib.util
import os
import runpy
import sys

SYSTEM_PACKAGES = '/usr/lib/python3/dist-packages'
APPS = ('detect', 'classify', 'detect_server', 'classify_server')
USAGE = 'usage: run_app.py {%s} [arguments...]\n       run_app.py FILE.py FUNCTION [arguments...]' % '|'.join(APPS)


def main():
    if len(sys.argv) < 2:
        sys.exit(USAGE)
    app = sys.argv.pop(1)
    if SYSTEM_PACKAGES not in sys.path:
        sys.path.append(SYSTEM_PACKAGES)
    if app.endswith('.py'):
        if len(sys.argv) < 2:
            sys.exit(USAGE)
        function = sys.argv.pop(1)
        sys.path.insert(0, os.path.dirname(os.path.abspath(app)))
        spec = importlib.util.spec_from_file_location(os.path.basename(app)[:-3], app)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        sys.argv[0] = app
        getattr(module, function)()
        return
    if app not in APPS:
        sys.exit(USAGE)
    sys.argv[0] = 'edgetpuvision.' + app
    runpy.run_module('edgetpuvision.' + app, run_name='__main__')


if __name__ == '__main__':
    main()
