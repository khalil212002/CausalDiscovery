import sys
from pathlib import Path

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PySide6.QtGui import QFontDatabase, QGuiApplication
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
)

from CPDAG.CPDAG import CPDAG
from CPDAG.dagitty import DagittyError
from models import ui_colors
from models.project_info import DAGITTY_FILE_FILTER


def code_editor(parent) -> QPlainTextEdit:
    editor = QPlainTextEdit(parent)
    editor.setFont(QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont))
    editor.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
    return editor


class DagittyImportDialog(QDialog):
    """Paste DAGitty model code (or open a file holding it) to start a
    project from it. The code is checked as it is typed."""

    SIZE = (620, 520)
    PLACEHOLDER = 'dag {\nSmoking [exposure]\nPreterm [outcome]\nSmoking -> Preterm\n}'

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Import from DAGitty")
        self.resize(*self.SIZE)
        self.cpdag = None  # the parsed graph, once the code is valid

        layout = QVBoxLayout(self)
        hint = QLabel(
            "Paste the code from DAGitty's \"Model code\" box, or open a file "
            "holding it. Roles (exposure, outcome, latent, adjusted), "
            "positions and directed / undirected edges are kept.",
            self,
        )
        hint.setWordWrap(True)
        layout.addWidget(hint)

        self.editor = code_editor(self)
        self.editor.setPlaceholderText(self.PLACEHOLDER)
        layout.addWidget(self.editor, 1)

        self.statusLabel = QLabel(self)
        self.statusLabel.setWordWrap(True)
        layout.addWidget(self.statusLabel)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        self.importButton = buttons.button(QDialogButtonBox.StandardButton.Ok)
        self.importButton.setText("Import")
        openButton = buttons.addButton(
            "Open File…", QDialogButtonBox.ButtonRole.ActionRole
        )
        openButton.clicked.connect(self.openFile)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

        self.editor.textChanged.connect(self.check)
        self.check()

    def openFile(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Open DAGitty Code", "", DAGITTY_FILE_FILTER
        )
        if not path:
            return
        try:
            self.editor.setPlainText(Path(path).read_text(encoding="utf-8-sig"))
        except (OSError, UnicodeDecodeError) as e:
            QMessageBox.warning(self, "Open DAGitty Code", f"Can't read the file: {e}")

    def check(self):
        code = self.editor.toPlainText()
        self.cpdag = None
        if not code.strip():
            self.showStatus("", error=False)
        else:
            try:
                self.cpdag = CPDAG.from_dagitty(code)
                arrows = self.cpdag.number_of_edges()
                undirected = len(self.cpdag.undirected_edges())
                edges = arrows - undirected  # an undirected edge is two arrows
                self.showStatus(
                    f"{len(self.cpdag)} variables and {edges} edges "
                    f"({undirected} undirected).",
                    error=False,
                )
            except DagittyError as e:
                self.showStatus(str(e), error=True)
        self.importButton.setEnabled(self.cpdag is not None)

    def showStatus(self, text, error):
        self.statusLabel.setText(text)
        color = ui_colors.ERROR_TEXT if error else "palette(text)"
        self.statusLabel.setStyleSheet(f"color: {color};")


class DagittyExportDialog(QDialog):
    """The project's graph as DAGitty model code, to copy into DAGitty's
    "Model code" box or save to a file."""

    SIZE = (620, 520)

    def __init__(self, cpdag: CPDAG, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Export to DAGitty")
        self.resize(*self.SIZE)
        self.cpdag = cpdag

        layout = QVBoxLayout(self)
        hint = QLabel(
            "Paste this code into DAGitty's \"Model code\" box, then click "
            "\"Update DAG\".",
            self,
        )
        hint.setWordWrap(True)
        layout.addWidget(hint)

        self.editor = code_editor(self)
        self.editor.setReadOnly(True)
        self.editor.setPlainText(cpdag.to_dagitty())
        layout.addWidget(self.editor, 1)

        row = QHBoxLayout()
        self.copyButton = QPushButton("Copy to Clipboard", self)
        self.copyButton.clicked.connect(self.copy)
        saveButton = QPushButton("Save As…", self)
        saveButton.clicked.connect(self.saveAs)
        closeButton = QPushButton("Close", self)
        closeButton.clicked.connect(self.accept)
        row.addWidget(self.copyButton)
        row.addWidget(saveButton)
        row.addStretch(1)
        row.addWidget(closeButton)
        layout.addLayout(row)

    def copy(self):
        QGuiApplication.clipboard().setText(self.editor.toPlainText())
        self.copyButton.setText("Copied")

    def saveAs(self):
        path, _ = QFileDialog.getSaveFileName(
            self, "Save DAGitty Code", f"{self.cpdag.project_name}.txt",
            DAGITTY_FILE_FILTER,
        )
        if not path:
            return
        try:
            Path(path).write_text(self.editor.toPlainText(), encoding="utf-8")
        except OSError as e:
            QMessageBox.warning(self, "Save DAGitty Code", f"Can't save: {e.strerror}.")


if __name__ == "__main__":
    from PySide6.QtWidgets import QApplication

    app = QApplication(sys.argv)
    dialog = DagittyImportDialog()
    if dialog.exec():
        DagittyExportDialog(dialog.cpdag).exec()
