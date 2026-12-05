"""Settings: typed options, and the layers their values come from.

An ``Option`` describes one setting: its key, its kind (bool, int, text, choice, color, list), its default and its group (the
category path of the settings dialog: "Diagnostics / PHP"). ``Options`` is the registry of them: a part of the program (an
extension) adds its own options, and what reads or edits settings finds them there.

A ``list`` option is a list of texts: its value is the list, its text is the items joined by the option's ``separator``
("tests,test,spec"). ``ui`` is the UI reference: the name of the way a dialog shows the option ("switch", "rows", "segmented" ...); empty,
the dialog picks the one that fits the kind. The kit does not know what the names mean, the dialog does.

The values live in layers: the **default** of the option, then named layers that the program fills, in an order, the last
one wins (for example ``global``, ``project`` and ``file``). ``Layers`` answers which text a key has, which layer it
comes from, and its typed value. Values are texts, as in an EditorConfig file; ``Options.parse`` turns a text into the
value of the option's kind, and gives the reason when the text does not fit.

The kit reads and writes no file: ``ogmkdev.manage.settings`` fills the layers from the EditorConfig files.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple, Union

from . import Failure, failed

KINDS = ("bool", "int", "text", "choice", "color", "list")
COLOUR = re.compile(r"^#[0-9A-Fa-f]{6}$")
TRUE = ("true", "on", "yes", "1")
FALSE = ("false", "off", "no", "0")
KEY = re.compile(r"^[a-z][a-z0-9_]*$")

Value = Union[bool, int, str, List[str]]


@dataclass(frozen=True)
class Option:
    key: str
    label: str = ""
    kind: str = "text"
    default: str = ""                 # the default as text, as a file would hold it
    choices: Tuple[str, ...] = ()     # the texts a choice can have
    group: str = ""                   # the category path, parts separated by "/"
    description: str = ""
    minimum: Optional[int] = None     # the least an int can be
    maximum: Optional[int] = None
    separator: str = ","              # what separates the items of a list in its text
    ui: str = ""                      # the UI reference: how a dialog shows it; empty: the one that fits the kind


class Options:
    """The registry of the options that exist."""

    def __init__(self, options: Iterable[Option] = ()) -> None:
        self._options: Dict[str, Option] = {}
        for option in options:
            self.add(option)

    def add(self, option: Option) -> Union[Option, Failure]:
        """Takes an option in. A key that is taken, a kind that does not exist, a choice without choices, or a default
        that does not fit its kind is refused."""
        if not KEY.match(option.key):
            return failed(f"{option.key!r} is not a key (lower case letters, digits and _)")
        if option.key in self._options:
            return failed(f"there is an option {option.key!r} already")
        if option.kind not in KINDS:
            return failed(f"kind is one of {KINDS}, not {option.kind!r}")
        if option.kind == "choice" and not option.choices:
            return failed(f"the choice {option.key!r} has no choices")
        self._options[option.key] = option
        parsed = self.parse(option.key, option.default)
        if isinstance(parsed, Failure):
            del self._options[option.key]
            return failed(f"the default of {option.key!r}: {parsed}")
        return option

    def get(self, key: str) -> Optional[Option]:
        return self._options.get(key)

    def __contains__(self, key: str) -> bool:
        return key in self._options

    def all(self) -> List[Option]:
        return list(self._options.values())

    def groups(self) -> Dict[str, List[Option]]:
        """The options by group, in the order they were added."""
        grouped: Dict[str, List[Option]] = {}
        for option in self._options.values():
            grouped.setdefault(option.group, []).append(option)
        return grouped

    def parse(self, key: str, text: str) -> Union[Value, Failure]:
        """The value a text has for the option's kind, or the reason it does not fit."""
        option = self._options.get(key)
        if option is None:
            return failed(f"there is no option {key!r}")
        text = text.strip()
        if option.kind == "bool":
            if text.lower() in TRUE:
                return True
            if text.lower() in FALSE:
                return False
            return failed(f"{option.key}: expected on or off")
        if option.kind == "int":
            try:
                number = int(text)
            except ValueError:
                return failed(f"{option.key}: expected a whole number")
            if option.minimum is not None and number < option.minimum:
                return failed(f"{option.key}: at least {option.minimum}")
            if option.maximum is not None and number > option.maximum:
                return failed(f"{option.key}: at most {option.maximum}")
            return number
        if option.kind == "choice":
            return text if text in option.choices else failed(f"{option.key}: one of {', '.join(option.choices)}")
        if option.kind == "color":
            return text if COLOUR.match(text) else failed(f"{option.key}: expected #RRGGBB")
        if option.kind == "list":
            return [item.strip() for item in text.split(option.separator) if item.strip()]
        return text

    def format(self, key: str, value: Any) -> str:
        """The text of a value, as a file holds it."""
        option = self._options.get(key)
        if option is not None and option.kind == "bool":
            return "true" if value else "false"
        if option is not None and option.kind == "list" and isinstance(value, (list, tuple)):
            return option.separator.join(str(item) for item in value)
        return str(value)


class Layers:
    """The values of the options by layer. The layers are named in order, the last one that has a key wins."""

    def __init__(self, options: Options, order: Sequence[str] = ("global", "project", "file")) -> None:
        self.options = options
        self.order = tuple(order)
        self._values: Dict[str, Dict[str, str]] = {name: {} for name in self.order}

    def fill(self, layer: str, values: Mapping[str, str]) -> None:
        """Replaces what a layer has. Keys that are no option are kept too: another part may own them."""
        self._check(layer)
        self._values[layer] = dict(values)

    def put(self, layer: str, key: str, text: str) -> Union[None, Failure]:
        """Sets a key in a layer. The text must fit the option (a key that is no option takes any text)."""
        self._check(layer)
        if key in self.options:
            parsed = self.options.parse(key, text)
            if isinstance(parsed, Failure):
                return parsed
        self._values[layer][key] = text
        return None

    def remove(self, layer: str, key: str) -> bool:
        self._check(layer)
        return self._values[layer].pop(key, None) is not None

    def layer(self, name: str) -> Dict[str, str]:
        self._check(name)
        return dict(self._values[name])

    def source(self, key: str) -> str:
        """The layer the key comes from: the last that has it, or ``default``."""
        for name in reversed(self.order):
            if key in self._values[name]:
                return name
        return "default"

    def text(self, key: str) -> Optional[str]:
        """The text of the key: from the nearest layer, else the default of its option; None for an unknown key."""
        for name in reversed(self.order):
            if key in self._values[name]:
                return self._values[name][key]
        option = self.options.get(key)
        return option.default if option is not None else None

    def value(self, key: str) -> Union[Value, None, Failure]:
        """The typed value of the key. A text that does not fit the option falls back to the option's default."""
        option = self.options.get(key)
        text = self.text(key)
        if option is None or text is None:
            return None
        parsed = self.options.parse(key, text)
        if isinstance(parsed, Failure):
            return self.options.parse(key, option.default)
        return parsed

    def effective(self) -> Dict[str, str]:
        """The text of every option, as the layers give it."""
        return {option.key: self.text(option.key) or "" for option in self.options.all()}

    def _check(self, layer: str) -> None:
        if layer not in self._values:
            raise KeyError(f"there is no layer {layer!r} (layers: {', '.join(self.order)})")
