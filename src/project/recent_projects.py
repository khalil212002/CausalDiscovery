"""The list of recently opened projects, newest first, kept in QSettings."""

from pathlib import Path

from PySide6.QtCore import QSettings

from models.app_info import APP_NAME
from models.project_info import (
    MAX_RECENT_PROJECTS,
    RECENT_PROJECTS_KEY,
    SETTINGS_ORGANIZATION,
)


def _settings() -> QSettings:
    return QSettings(SETTINGS_ORGANIZATION, APP_NAME)


def recent_projects() -> list[str]:
    """Recent project files that still exist."""
    paths = _settings().value(RECENT_PROJECTS_KEY, []) or []
    if isinstance(paths, str):  # QSettings returns a lone value unwrapped
        paths = [paths]
    return [path for path in paths if Path(path).is_file()]


def add_recent_project(path: str):
    path = str(Path(path).resolve())
    paths = [p for p in recent_projects() if Path(p) != Path(path)]
    paths.insert(0, path)
    _settings().setValue(RECENT_PROJECTS_KEY, paths[:MAX_RECENT_PROJECTS])


def clear_recent_projects():
    _settings().setValue(RECENT_PROJECTS_KEY, [])


def remove_recent_project(path: str):
    paths = [p for p in recent_projects() if Path(p) != Path(path)]
    _settings().setValue(RECENT_PROJECTS_KEY, paths)
