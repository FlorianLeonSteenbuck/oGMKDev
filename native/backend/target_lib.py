"""The RPython library of the native backend: the functions the C controls call, exported under C names. The PyPy 2.7
translation toolchain builds it as a shared library (backend/translate_lib.sh, --shared). backend.py does the work; this
file only converts text between C and RPython. This file uses the Python 2 syntax of the translator.
"""

from rpython.rlib.entrypoint import entrypoint_highlevel
from rpython.rtyper.lltypesystem import rffi

import backend


@entrypoint_highlevel('main', [rffi.CCHARP], c_name='ogm_todo_scan')
def ogm_todo_scan(text):
    """The answer of backend.todo_scan for a C string. The answer is a new C string; the caller frees it."""
    return rffi.str2charp(backend.todo_scan(rffi.charp2str(text)))


@entrypoint_highlevel('main', [rffi.CCHARP, rffi.CCHARP], c_name='ogm_service')
def ogm_service(operation, text):
    """The answer of backend.service_op for a C string operation and text: the status line, then one line per event. The
    answer is a new C string; the caller frees it."""
    return rffi.str2charp(backend.service_op(rffi.charp2str(operation), rffi.charp2str(text)))


def entry_point(argv):
    return 0


def target(driver, args):
    return entry_point, None
