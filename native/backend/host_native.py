"""The native host: libbackend_glue.so links the RPython library and registers its function with the call control. Nothing
of the backend runs in Python then; the events come from the glue on the event control."""

import ctypes
import os

_LOADED = []  # the loaded libraries, kept alive for the life of the process


def install(directory):
    """Loads libbackend_glue.so from directory and registers todo.scan. Returns 0, or 1 when the name is taken."""
    glue = ctypes.CDLL(os.path.join(directory, "libbackend_glue.so"))
    glue.backend_glue_register.restype = ctypes.c_int
    _LOADED.append(glue)
    return glue.backend_glue_register()
