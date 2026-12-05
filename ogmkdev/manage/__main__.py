"""``python -m ogmkdev.manage``: the map of the kits and the facades, and the overview of an empty application."""

from __future__ import annotations

import tempfile

from .. import kit
from . import Manage


def main() -> None:
    print(__doc__.splitlines()[0])
    print()
    print("Kits (ogmkdev/kit): " + ", ".join(kit.KITS))
    print("Facades (ogmkdev/manage): widgets, windows, dialogs, storage, settings, services")
    print()
    with tempfile.TemporaryDirectory() as folder:
        print(Manage(folder, config_folder=folder).overview())


if __name__ == "__main__":
    main()
