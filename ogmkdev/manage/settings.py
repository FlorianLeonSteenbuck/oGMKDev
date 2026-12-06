"""The settings facade: the options of the program and of its extensions, read through one object.

The settings of the program are EditorConfig files (``ogmkdev.settings``): the global one of the user, the project's own, and
the ones next to the files. The facade puts the typed options of ``ogmkdev.kit.settings`` over them: every setting of the
schema is an ``Option`` with a kind (bool, int, text, choice, color, list), and an extension adds its own with ``option(...)``. They
all read and write the same files, so an extension's setting is edited in the settings dialog like the others.

``value("indent_size", path)`` is the typed value for a file (``4``, not ``"4"``); ``text`` is what the file holds;
``put("project", key, "2")`` writes it into the scope's file and checks it against the option first.
"""

from __future__ import annotations

import os
from typing import Any, Dict, List, Optional, Tuple, Union

from .. import editorconfig
from .. import settings as program_settings
from ..kit import Failure, failed
from ..kit.settings import Layers, Option, Options

KIND_OF = {"choice": "choice", "int": "int", "bool": "bool", "color": "color", "text": "text", "pairs": "text",
           "folders": "list", "list": "list", "rules": "list", "templates": "list", "connections": "list"}


def option_of(setting: program_settings.Setting) -> Option:
    """The option for a setting of the schema. A setting whose default does not fit its kind is a text option."""
    kind = KIND_OF.get(setting.kind, "text")
    separator = program_settings.ROW_SEPARATORS.get(setting.kind, ",")
    option = Option(setting.key, setting.label, kind, setting.default, tuple(setting.choices), setting.group,
                    separator=separator, ui=program_settings.ui_of(setting))
    return option if not isinstance(Options().add(option), Failure) else Option(
        setting.key, setting.label, "text", setting.default, (), setting.group)


class Settings:
    def __init__(self, project_folder: str, global_path: Optional[str] = None) -> None:
        self.store = program_settings.SettingsStore(project_folder, global_path)
        self.options = Options(option_of(setting) for setting in program_settings.SCHEMA)
        self._extra: List[program_settings.Setting] = []

    # ------------------------------------------------------------------------------------------- the options

    def option(self, key: str, label: str, kind: str = "text", default: str = "", choices: Tuple[str, ...] = (),
               group: str = "Extensions", description: str = "", minimum: Optional[int] = None,
               maximum: Optional[int] = None, ui: str = "") -> Union[Option, Failure]:
        """An extension adds its own option; it shows in the settings dialog under ``group`` and is stored in the
        EditorConfig files like the others. ``ui`` is the UI reference that says how the dialog shows it (empty: the one that fits
        the kind). A key that exists already is refused."""
        added = self.options.add(Option(key, label, kind, default, tuple(choices), group, description, minimum, maximum,
                                        ui=ui))
        if isinstance(added, Failure):
            return added
        self._extra.append(program_settings.Setting(key, label or key, group, "choice" if kind == "choice" else kind,
                                                    default, tuple(choices), ui=ui))
        return added

    def schema(self) -> Tuple[program_settings.Setting, ...]:
        """The settings the dialog shows: the schema of the program and the options extensions added."""
        return program_settings.SCHEMA + tuple(self._extra)

    # -------------------------------------------------------------------------------------------- the values

    def _layers(self, path: Optional[str]) -> Layers:
        layers = Layers(self.options, ("global", "project", "file"))
        layers.fill("global", self.store.layer("global"))
        try:
            layers.fill("project", self.store.layer("project"))
        except OSError:
            pass
        if path:
            layers.fill("file", self.store.file_layer(path))
            name = os.path.basename(path)
            for setting in program_settings.SCHEMA:  # a setting of a section is a setting of the files of that section only
                if setting.section != "*" and not editorconfig.compile_section_glob(setting.section).match(name):
                    layers.remove("global", setting.key)
                    layers.remove("project", setting.key)
        return layers

    def text(self, key: str, path: Optional[str] = None) -> Optional[str]:
        """What the files hold for the key, for a file when ``path`` is given; the option's default otherwise."""
        return self._layers(path).text(key)

    def value(self, key: str, path: Optional[str] = None) -> Any:
        """The typed value of the key (a number for an int option, True or False for a bool), for a file when ``path`` is
        given. None for a key that is no option."""
        value = self._layers(path).value(key)
        return None if isinstance(value, Failure) else value

    def source(self, key: str, path: Optional[str] = None) -> str:
        """Where the value comes from: ``default``, ``global``, ``project`` or ``file``."""
        return self._layers(path).source(key)

    def put(self, scope: str, key: str, text: str) -> Union[None, Failure]:
        """Writes a value into the file of a scope (``global`` or ``project``). The text must fit the option; a value equal
        to the default removes the key, so the value is inherited again."""
        if scope not in ("global", "project"):
            return failed(f"scope is global or project, not {scope!r}")
        if key not in self.options:
            return failed(f"there is no option {key!r}")
        parsed = self.options.parse(key, text)
        if isinstance(parsed, Failure):
            return parsed
        setting = program_settings.SETTINGS_BY_KEY.get(key) or next((s for s in self._extra if s.key == key), None)
        if setting is None:
            return failed(f"there is no setting {key!r}")
        try:
            self.store.write(scope, setting, text)
        except OSError as problem:
            return failed(f"{self.store.path_for(scope)}: {problem}")
        return None

    def use_project(self, folder: str) -> None:
        self.store = program_settings.SettingsStore(folder, self.store.global_path)

    def describe(self) -> List[str]:
        groups = self.options.groups()
        lines = [f"{len(self.options.all())} option(s) in {len(groups)} group(s); {len(self._extra)} from extensions",
                 f"global  {self.store.global_path}", f"project {self.store.path_for('project')}"]
        for setting in self._extra:
            lines.append(f"  extension option {setting.key} ({setting.kind}, default {setting.default!r}) in {setting.group}")
        return lines
