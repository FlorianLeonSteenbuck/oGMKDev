# ogmkdev native (proof of concept)

This folder is part of the oGMKDev repository (`native/`). It builds the native libraries that `sh packaging/build-native.sh`
and `sh packaging/build-rpm.sh --native` need; the toolchain is not in git. The Python IDE is the repository itself; it starts with
`/usr/bin/python3.12 -m ogmkdev.frame --folder samples/shop`; on this machine `python3` is 3.13 and has no PyGObject.

## The layers

    GUI        CPython + PyGObject (GTK 4), not rebuilt      gui/app.py
       |  only through the bridge                           gui/bridge.py (ctypes)
    Controls   two C libraries                               controls/   libctl_call.so  GUI -> backend calls
                                                                         libctl_event.so backend -> GUI events
       |
    Glue       C, registers the backend with the controls    backend/glue/backend_glue.c -> libbackend_glue.so
       |
    Backend    RPython (PyPy 2.7 toolchain), two outputs     backend/backend.py (the code), backend/target*.py
               binary:  build/rpython/target-c               backend/translate.sh
               library: build/rpython-lib/libtarget_lib-c.so backend/translate_lib.sh

Howl (the editor) is built from the repository: `howl/compile-howl.sh` compiles the repository's MoonScript to LuaJIT
bytecode into `build/howl-compiled` (375 files), and libhowl.so (C, with LuaJIT and lpeg) is the one the repository's
`packaging/build-howl.sh` builds. A copy without any `.moon` file (`build/howl-bytecode-only`) starts the frame, comes up
with the editor and shows a sample file: the bytecode-only start works.

## Build and test

    PY=/usr/bin/python3.12 sh build.sh        controls + the tests (Python needs PyGObject with GTK 4)
    sh backend/translate.sh                   the RPython binary (needs the toolchain, below)
    sh backend/translate_lib.sh               the RPython shared library
    sh native.sh                              assembles build/native-lib (controls, library, glue)

Run the GTK window with the Python backend, or with the RPython library. Both need a display; without one, put
`xvfb-run -a` in front.

    /usr/bin/python3.12 gui/app.py
    OGM_BACKEND=native OGM_CONTROLS=$PWD/build/native-lib /usr/bin/python3.12 gui/app.py

## Toolchain (in toolchain/ or named by PYPY, RPYTHON and PYLIB; not in git)

`PYPY` is the pypy binary, `RPYTHON` the rpython folder and `PYLIB` the py library folder. Without them the scripts look in
`toolchain/` next to this README.

- PyPy 2.7: `pypy2.7-v7.3.23-linux64.tar.bz2` from downloads.python.org/pypy/. pypy.org, the official site, was not
  reachable from this environment. It reports PyPy 7.3.23 on Python 2.7.18.
- rpython 0.2.1 from PyPI (Python 2 code) and py 1.11.0 from PyPI (the translator imports it).
- The two scripts set PYTHONPATH and run `translate.py --batch backend/target.py` (the binary, about 25 seconds here)
  and `translate.py --batch --shared backend/target_lib.py` (the library).

## What runs here (verified)

| Part | Result |
|---|---|
| Controls in C | build, and the bridge tests with the Python backend |
| RPython binary `target-c` | same output as CPython on four inputs, usage line and exit 1 without text; links only libc |
| RPython shared library | exports `ogm_todo_scan` and `rpython_startup_code`; links only libc |
| Glue + controls, own process | `native ok`: one call answered, `scan.done` emitted with the hit count |
| GTK window with the native backend | `selftest ok` under Xvfb (`OGM_BACKEND=native`) |
| Services on the Python backend | `services ok`: register, queued request, slices, progress, hits, cancel, shutdown |
| Services in the RPython library | `services ok` with the same scenario (after the `REGISTRY` fix); binary and library rebuilt |
| Whole external suite | 11 tests OK (under Xvfb) |

## Services

A service is a job the GUI registers by name and runs in slices, so the native runtime needs no threads:

- `service.register` takes `name<TAB>kind` (the kind is `todo.scan`).
- `service.request` takes `name<NEWLINE>text`. A request made while the job runs waits, and only the latest one is kept.
- `service.step` runs one slice of 200 lines of every running job. The GUI calls it from its idle loop while it answers `busy`.
- `service.cancel` takes the name and ends its job; nothing is published for it.
- `service.shutdown` ends every job and refuses what comes after, as the window closes.

Each answer has the status on its first line (`ok`, `started`, `queued`, `busy<TAB>n`, `idle` or `error<TAB>reason`), then one
line per event: `service.hit`, `service.progress`, `service.done` and `service.cancelled`. The glue emits these events on the
event control during the call, and `gui/services.py` collects them. `gui/services_check.py` runs the whole scenario on either
backend: `OGM_HOST=python`, or `OGM_HOST=native` with `OGM_CONTROLS` pointing at `build/native-lib`.

## Limits

- The GUI (`gui/app.py`) is a test window: a text view and one button. It is not the IDE. The IDE (`ogmkdev/frame`) is
  not part of the native build.
- The RPython backend covers one function, `todo_scan`. The rest of the Python repository (index, parsers, backend) uses
  Python features outside the RPython subset (`re`, `ast`, `json`, `dataclasses`), so it is not translated.
- Services run in the caller's thread, stepped by the GUI: a long job is a sequence of short calls. A service in a thread
  of its own needs a lock in the glue and the runtime first.
- Run-time state of the backend lives in an instance (`REGISTRY` in backend.py). A module-level flag (`CLOSED = [False]`)
  was read as its start value in the translated library, so `shutdown` had no effect there; the Python backend hid it.
- Calls must come from one thread at a time. `ctl_call` runs the handler without its lock (so a handler may call back),
  and the glue's answer handling and the RPython runtime have no lock.
- A `scan.done` listener must not call `todo.scan` from inside the emit: the glue would free the answer that is still
  being returned. The GUI's listener only schedules work with `GLib.idle_add`, so this does not happen here. The fix is to
  free the answers only when the outermost call has returned.
- The glue keeps the answer of the last call until the next call frees it. `ctl_call` copies every answer and `ctl_free`
  frees the copy. No run with many calls, with memory watched, has been made.
- The external build imports one module from the repository: `ogmkdev/outcome.py` (the `Failure` type used by
  `gui/bridge.py`). The repository itself is not changed.
- The GUI runs on CPython with PyGObject, the current stack; no GTK part is rebuilt. The C main that embeds CPython is
  not written; the Python GUI starts directly.
- PyPy is used only as the translator. As an interpreter it was measured on one job: CPython 3.12 needed 3.2–4.3 s,
  PyPy 3.9 needed 4.5–6.5 s, and PyPy 3.9 could not parse 11 of the 574 stdlib files (Python 3.10+ syntax).
- A broken `.bc` falls back to the source silently in Howl's loader. The bytecode-only start was checked with the `.moon`
  files removed (see above); a broken `.bc` would show there as a missing editor, not as a message.

## Scope of the native build (decision, task #77)

- Native: the Howl editor as LuaJIT bytecode (`build/howl-compiled`; the bytecode-only start is checked), the
  `todo_scan` function as RPython binary and as shared library, and the GUI on CPython with PyGObject.
- Not native: the index, the parsers and the rest of the IDE. Measured on 182 files (ogmkdev, tests, samples): a cold
  index build takes 0.6 s; with the cache, 0.11 s when nothing changed and 0.16 s after one file changed. The index is
  not a bottleneck, so porting it to RPython (which would need a Python tokenizer of its own) is not justified now.
- Revisit this when the first index of a large project takes long enough to matter.
