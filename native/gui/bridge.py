"""The bridge between the GTK GUI and the backend. The GUI uses the two controls only through this module.

Calls (libctl_call.so) carry the GUI's requests to the backend and the answers back. Events (libctl_event.so) carry the
backend's events to the GUI. The controls are plain C libraries in controls/. Here they are loaded with ctypes, and the
backend functions are registered through C callbacks that ctypes makes. The translated backend registers C functions
instead; the GUI does not change.
"""

import ctypes
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
CONTROLS = os.environ.get("OGM_CONTROLS") or os.path.join(HERE, "..", "controls")


def _repository():
    """The folder that holds the ogmkdev package: the repository (native/gui/..) or the installed share folder (native
    files under /usr/share/ogmkdev/native/gui)."""
    for candidate in (os.path.join(HERE, "..", ".."), os.path.join(HERE, "..")):
        if os.path.isfile(os.path.join(candidate, "ogmkdev", "outcome.py")):
            return candidate
    return os.path.join(HERE, "..", "..")


REPO = os.environ.get("OGMKDEV_REPO") or _repository()
sys.path.insert(0, REPO)
from ogmkdev.outcome import Failure, failed  # noqa: E402  the failure type of the repository's Python code

HANDLER = ctypes.CFUNCTYPE(ctypes.c_void_p, ctypes.c_char_p)
LISTENER = ctypes.CFUNCTYPE(None, ctypes.c_char_p, ctypes.c_char_p)


class Calls:
    """The call control: backend functions registered by name, called by name with text."""

    def __init__(self):
        self._lib = ctypes.CDLL(os.path.join(CONTROLS, "libctl_call.so"))
        self._lib.ctl_register.argtypes = [ctypes.c_char_p, HANDLER]
        self._lib.ctl_register.restype = ctypes.c_int
        self._lib.ctl_call.argtypes = [ctypes.c_char_p, ctypes.c_char_p]
        self._lib.ctl_call.restype = ctypes.c_void_p
        self._lib.ctl_free.argtypes = [ctypes.c_void_p]
        self._lib.ctl_free.restype = None
        self._answers = []  # the handler answers: alive until the call that asked for them has returned
        self._callbacks = []  # the C callbacks: alive for the life of the process

    def register(self, name, function):
        """Registers function(text) -> text under name. Returns 0, or 1 when the name is taken."""

        def handler(argument):
            # The answer lives in a ctypes buffer that is kept until ctl_call has copied it. The callback returns the
            # address as c_void_p: ctypes warns about callbacks that return c_char_p.
            buffer = ctypes.c_char_p(function(argument.decode("utf-8")).encode("utf-8"))
            self._answers.append(buffer)
            return ctypes.cast(buffer, ctypes.c_void_p).value

        callback = HANDLER(handler)
        self._callbacks.append(callback)
        return self._lib.ctl_register(name.encode("utf-8"), callback)

    def call(self, name, text):
        """The answer of the backend function name for text. A Failure when no function has the name or it failed."""
        pointer = self._lib.ctl_call(name.encode("utf-8"), text.encode("utf-8"))
        self._answers = []
        if not pointer:
            return failed(f"no answer for {name}")
        answer = ctypes.string_at(pointer).decode("utf-8")
        self._lib.ctl_free(pointer)
        return answer


class Events:
    """The event control: listeners for named events, and emit. Listeners run on the thread that emits."""

    def __init__(self):
        self._lib = ctypes.CDLL(os.path.join(CONTROLS, "libctl_event.so"))
        self._lib.ctl_listen.argtypes = [ctypes.c_char_p, LISTENER]
        self._lib.ctl_listen.restype = ctypes.c_int
        self._lib.ctl_emit.argtypes = [ctypes.c_char_p, ctypes.c_char_p]
        self._lib.ctl_emit.restype = None
        self._callbacks = []

    def listen(self, event, function):
        """function(payload) runs for each payload of event. Returns 0, or 1 when the listener could not be added."""

        def listener(_event, payload):
            function(payload.decode("utf-8"))

        callback = LISTENER(listener)
        self._callbacks.append(callback)
        return self._lib.ctl_listen(event.encode("utf-8"), callback)

    def emit(self, event, payload):
        self._lib.ctl_emit(event.encode("utf-8"), payload.encode("utf-8"))
