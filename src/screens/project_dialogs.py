"""File dialogs shared by the start screen and the main window to create,
open and save projects. Each one shows its own errors and returns None when
the user cancels or the file can't be used."""

from PySide6.QtWidgets import QFileDialog, QMessageBox, QWidget

from models.project_info import DATASET_FILE_FILTER, PROJECT_FILE_FILTER
from CPDAG.CPDAG import CPDAG
from pathlib import Path

from CPDAG.dataset import (
    Dataset,
    DatasetColumn,
    ProjectFileError,
    dataset_problem,
    read_preview,
)
from project.recent_projects import add_recent_project, remove_recent_project
from screens.dagitty_dialogs import DagittyImportDialog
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


def new_project_from_dagitty(parent: QWidget) -> CPDAG | None:
    dialog = DagittyImportDialog(parent)
    return dialog.cpdag if dialog.exec() else None


def check_dataset(parent: QWidget, cpdag: CPDAG) -> bool:
    """Warn when the project's dataset is missing or no longer fits, and
    offer to locate a missing one. True if the project's dataset changed."""
    dataset = cpdag.dataset
    if dataset is None:
        return False
    if not dataset.exists():
        box = QMessageBox(
            QMessageBox.Icon.Warning,
            "Dataset Not Found",
            f"The project's dataset was not found:\n{dataset.path}\n\n"
            "Locate the file to keep the variables linked to its columns.",
            QMessageBox.StandardButton.Ignore,
            parent,
        )
        locate = box.addButton("Locate…", QMessageBox.ButtonRole.AcceptRole)
        box.setDefaultButton(locate)
        box.exec()
        if box.clickedButton() is not locate:
            return False
        path, _ = QFileDialog.getOpenFileName(
            parent, "Locate Dataset", str(Path(dataset.path).parent), DATASET_FILE_FILTER
        )
        if not path:
            return False
        problem = cpdag.relocate_dataset(path)
        if problem is not None:
            QMessageBox.warning(parent, "Locate Dataset", relink_hint(problem))
        return True
    problem = dataset_problem(dataset)
    if problem is not None:
        QMessageBox.warning(parent, "Dataset Changed", relink_hint(problem))
    return False


def relink_hint(problem: str) -> str:
    return (
        f"{problem}\n\nThe variables may be linked to the wrong columns. Use "
        "File > Link Dataset… to set them up again."
    )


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
    return cpdag  # the main window checks its dataset (check_dataset)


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
