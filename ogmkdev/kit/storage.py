"""Storage: named JSON documents in a folder, and namespaces of keys inside them.

``Documents`` keeps one JSON file per name in a folder. A document is read and written as a whole; a write replaces the
file in one step (a temporary file, then a rename), so an interrupted write never leaves half a file. A file that cannot
be read is never overwritten: ``write`` answers with the reason, so a file with a mistake can be repaired by hand
instead of being replaced.

``Namespace`` is the keys of one document, for a part that keeps a few values (an extension, a tool). ``Scopes`` holds
the two places the program keeps things: global (per user) and project (one folder of a project), and hands out
namespaces for them.

Nothing is created before it is written: a folder or a file that does not exist is an empty store.
"""

from __future__ import annotations

import json
import os
import re
import tempfile
from typing import Any, Dict, List, Optional, Union

from . import Failure, failed

NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]*$")
SCOPES = ("global", "project")


def valid_name(name: str) -> bool:
    return bool(NAME.match(name)) and ".." not in name


class Documents:
    """The JSON documents of a folder."""

    def __init__(self, folder: str) -> None:
        self.folder = folder

    def path(self, name: str) -> str:
        return os.path.join(self.folder, f"{name}.json")

    def read(self, name: str, default: Any = None) -> Union[Any, Failure]:
        """The document; ``default`` when there is none. A file that cannot be read gives the reason."""
        if not valid_name(name):
            return failed(f"{name!r} is not a document name")
        path = self.path(name)
        if not os.path.isfile(path):
            return default
        try:
            with open(path, encoding="utf-8") as handle:
                return json.load(handle)
        except (OSError, ValueError) as problem:
            return failed(f"{path}: {problem}")

    def write(self, name: str, value: Any) -> Union[str, Failure]:
        """Writes the document as a whole; the path of the file, or the reason it could not be written. A file that is
        there but cannot be read stays as it is."""
        if not valid_name(name):
            return failed(f"{name!r} is not a document name")
        current = self.read(name)
        if isinstance(current, Failure):
            return current
        path = self.path(name)
        try:
            os.makedirs(self.folder, exist_ok=True)
            handle, temporary = tempfile.mkstemp(dir=self.folder, prefix=f".{name}.", suffix=".tmp")
            try:
                with os.fdopen(handle, "w", encoding="utf-8") as out:
                    json.dump(value, out, indent=2, sort_keys=True, ensure_ascii=False)
                    out.write("\n")
                os.replace(temporary, path)
            except BaseException:
                if os.path.exists(temporary):
                    os.unlink(temporary)
                raise
        except (OSError, TypeError, ValueError) as problem:
            return failed(f"{path}: {problem}")
        return path

    def remove(self, name: str) -> bool:
        """Deletes the document; whether there was one."""
        if not valid_name(name):
            return False
        try:
            os.unlink(self.path(name))
        except OSError:
            return False
        return True

    def names(self) -> List[str]:
        """The documents there are, sorted."""
        try:
            files = os.listdir(self.folder)
        except OSError:
            return []
        return sorted(name[:-5] for name in files if name.endswith(".json") and valid_name(name[:-5]))

    def exists(self, name: str) -> bool:
        return valid_name(name) and os.path.isfile(self.path(name))


class Namespace:
    """The keys of one document: ``get``, ``set`` and ``delete`` change that document."""

    def __init__(self, documents: Documents, name: str) -> None:
        self.documents = documents
        self.name = name

    def _data(self) -> Union[Dict[str, Any], Failure]:
        data = self.documents.read(self.name, {})
        if isinstance(data, Failure):
            return data
        if not isinstance(data, dict):
            return failed(f"{self.documents.path(self.name)}: expected an object")
        return data

    def all(self) -> Union[Dict[str, Any], Failure]:
        return self._data()

    def get(self, key: str, default: Any = None) -> Any:
        """The value of the key; ``default`` when there is none or the document cannot be read."""
        data = self._data()
        if isinstance(data, Failure):
            return default
        return data.get(key, default)

    def set(self, key: str, value: Any) -> Union[str, Failure]:
        data = self._data()
        if isinstance(data, Failure):
            return data
        data[key] = value
        return self.documents.write(self.name, data)

    def delete(self, key: str) -> Union[bool, Failure]:
        """Removes the key; whether it was there."""
        data = self._data()
        if isinstance(data, Failure):
            return data
        if key not in data:
            return False
        del data[key]
        written = self.documents.write(self.name, data)
        return written if isinstance(written, Failure) else True

    def keys(self) -> List[str]:
        data = self._data()
        return sorted(data) if not isinstance(data, Failure) else []


class Scopes:
    """The two places things are kept: ``global`` (per user) and ``project`` (below one project folder)."""

    def __init__(self, global_folder: str, project_folder: Optional[str] = None) -> None:
        self.global_documents = Documents(global_folder)
        self.project_documents: Optional[Documents] = Documents(project_folder) if project_folder else None

    def documents(self, scope: str) -> Union[Documents, Failure]:
        if scope == "global":
            return self.global_documents
        if scope == "project":
            return self.project_documents if self.project_documents is not None else failed("there is no project")
        return failed(f"scope is one of {SCOPES}, not {scope!r}")

    def namespace(self, name: str, scope: str = "project") -> Union[Namespace, Failure]:
        documents = self.documents(scope)
        if isinstance(documents, Failure):
            return documents
        if not valid_name(name):
            return failed(f"{name!r} is not a namespace name")
        return Namespace(documents, name)

    def use_project(self, project_folder: Optional[str]) -> None:
        """The project changed: its documents are in another folder."""
        self.project_documents = Documents(project_folder) if project_folder else None
