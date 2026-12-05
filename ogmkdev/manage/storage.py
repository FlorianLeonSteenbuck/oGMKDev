"""The storage facade: everything the program keeps on disk, behind one object.

Three things are kept, and each has its place:

* **documents and namespaces** (``ogmkdev.kit.storage``): JSON files of the parts of the program, an extension's few values
  among them, in the ``global`` scope (one folder per user, ``$XDG_CONFIG_HOME/ogmkdev``) or the ``project`` scope (the folder
  ``.ogmkdev`` in the project);
* **the projects file** (``projects.json``, ``ogmkdev.projects``): the projects that were open, the folders attached to each,
  and the projects linked to it;
* **the settings** are not here: they are EditorConfig files, and the settings facade has them.

A part of the program asks the facade, never the file: ``storage.namespace("metrics").set("runs", 3)``.
"""

from __future__ import annotations

import os
from typing import List, Optional, Sequence, Union

from .. import projects
from ..kit import Failure
from ..kit.storage import Documents, Namespace, Scopes
from ..settings import default_global_path

PROJECT_FOLDER = ".ogmkdev"


class Storage:
    def __init__(self, project_folder: str, config_folder: Optional[str] = None) -> None:
        self.config_folder = config_folder or os.path.dirname(default_global_path())
        self.project_folder = os.path.abspath(project_folder)
        self.scopes = Scopes(self.config_folder, os.path.join(self.project_folder, PROJECT_FOLDER))

    # ---------------------------------------------------------------------------------- documents and namespaces

    def documents(self, scope: str = "global") -> Union[Documents, Failure]:
        return self.scopes.documents(scope)

    def namespace(self, name: str, scope: str = "project") -> Union[Namespace, Failure]:
        """The keys of one document in a scope: ``namespace("metrics", "global").get("runs")``."""
        return self.scopes.namespace(name, scope)

    def use_project(self, folder: str) -> None:
        """The project changed: its documents are in the new folder."""
        self.project_folder = os.path.abspath(folder)
        self.scopes.use_project(os.path.join(self.project_folder, PROJECT_FOLDER))

    # ----------------------------------------------------------------------------------------- the projects file

    def recent(self, limit: int = projects.RECENT_LIMIT, exclude: str = "") -> Union[List[projects.Project], Failure]:
        """The projects opened most recently, the open one left out when it is given as ``exclude``."""
        return projects.recent_projects(limit, exclude)

    def remember(self, attached: Sequence[str]) -> Union[str, Failure]:
        """Writes down that this project was opened, with the folders attached to it."""
        return projects.remember(self.project_folder, attached)

    def attached(self) -> Union[List[str], Failure]:
        """The folders attached to this project the last time it was open."""
        return projects.attached_folders(self.project_folder)

    def linked(self) -> Union[List[str], Failure]:
        """The folders of the projects linked to this project."""
        return projects.linked_folders(self.project_folder)

    def link(self, other: str) -> Union[str, Failure]:
        return projects.link_project(self.project_folder, other)

    def unlink(self, other: str) -> Union[str, Failure]:
        return projects.unlink_project(self.project_folder, other)

    def projects_file(self) -> str:
        return projects.projects_path()

    # -------------------------------------------------------------------------------------------- the overview

    def describe(self) -> List[str]:
        lines = [f"global  {self.config_folder}", f"project {os.path.join(self.project_folder, PROJECT_FOLDER)}"]
        for scope in ("global", "project"):
            documents = self.scopes.documents(scope)
            names = documents.names() if not isinstance(documents, Failure) else []
            lines.append(f"  {scope} documents: {', '.join(names) if names else 'none'}")
        recent = self.recent(50)
        lines.append(f"projects file {self.projects_file()}: "
                     f"{len(recent) if not isinstance(recent, Failure) else recent} project(s)")
        return lines
