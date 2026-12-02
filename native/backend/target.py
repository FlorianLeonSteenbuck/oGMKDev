"""The RPython entry point of the native backend. The PyPy 2.7 translation toolchain takes this file and backend.py and
builds a binary; the binary runs the same todo_scan as CPython does (backend/translate.sh drives the build).

This file uses the Python 2 print statement, because the translator runs on Python 2.7. Only the translator imports it.

    target-c "x = 1\n# TODO: split this"      prints "2<TAB>TODO<TAB># TODO: split this"
"""

import backend


def entry_point(argv):
    if len(argv) < 2:
        print "usage: target-c TEXT"
        return 1
    print backend.todo_scan(argv[1])
    return 0


def target(driver, args):
    return entry_point, None
