"""File dialogs shared by the start screen and the main window to create,
open and save projects. Each one shows its own errors and returns None when
the user cancels or the file can't be used."""

from PySide6.QtWidgets import QFileDialog, QMessageBox, QWidget

from models.project_info import DATASET_FILE_FILTER, PROJECT_FILE_FILTER
from CPDAG.CPDAG import CPDAG
from CPDAG.dataset import Dataset, DatasetColumn, ProjectFileError, read_preview
from project.recent_projects import add_recent_project, remove_recent_project
from screens.dataset_import_dialog import DatasetImportDialog


def choose_dataset(
    parent: QWidget, nodes=()
) -> tuple[Dataset, list[DatasetColumn]] | None:
    """Pick a dataset file and set it up, linking its columns to `nodes`
    (the variables already in the graph) where wanted."""
    title = "Link Dataset" if nodes else "Import Dataset"
    path, _ = QFileDialog.getOpenFileName(parent, title, "", DATASET_FILE_FILTER)
    if not path:
        return None
    try:
        preview = read_preview(path)
    except ProjectFileError as e:
        QMessageBox.warning(parent, title, str(e))
        return None
    dialog = DatasetImportDialog(preview, nodes, parent)
    if not dialog.exec():
        return None
    return dialog.dataset(), dialog.columns()


def new_project_from_dataset(parent: QWidget) -> CPDAG | None:
    choice = choose_dataset(parent)
    return None if choice is None else CPDAG.from_dataset(*choice)


def open_project(parent: QWidget, path: str | None = None) -> CPDAG | None:
    if path is None:
        path, _ = QFileDialog.getOpenFileName(
            parent, "Open Project", "", PROJECT_FILE_FILTER
        )
        if not path:
            return None
    try:
        cpdag = CPDAG.load(path)
    except ProjectFileError as e:
        QMessageBox.warning(parent, "Open Project", str(e))
        remove_recent_project(path)
        return None
    add_recent_project(cpdag.path)
    if cpdag.dataset_path is not None and not cpdag.dataset_exists():
        QMessageBox.warning(
            parent,
            "Open Project",
            f"The project's dataset was not found:\n{cpdag.dataset_path}",
        )
    return cpdag


def save_project(parent: QWidget, cpdag: CPDAG, saveAs: bool = False) -> bool:
    path = cpdag.path
    if saveAs or path is None:
        path, _ = QFileDialog.getSaveFileName(
            parent, "Save Project", path or cpdag.project_name, PROJECT_FILE_FILTER
        )
        if not path:
            return False
    try:
        cpdag.save(path)
    except OSError as e:
        QMessageBox.warning(parent, "Save Project", f"Can't save: {e.strerror}.")
        return False
    add_recent_project(cpdag.path)
    return True
