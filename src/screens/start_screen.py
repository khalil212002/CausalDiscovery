import sys
from pathlib import Path

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PySide6.QtCore import QEvent, QSize, Qt, Signal
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

import qtawesome as qta

from models.app_info import APP_NAME, APP_SUBTITLE
from CPDAG.CPDAG import CPDAG
from project.recent_projects import recent_projects
from screens.project_dialogs import new_project_from_dataset, open_project


class StartScreen(QWidget):
    """First window shown: start a new project (empty or from a dataset),
    open one, or pick a recent one."""

    projectChosen = Signal(object)  # the CPDAG to open in the main window

    SIZE = (760, 440)
    MARGIN = 32
    COLUMN_SPACING = 32
    TITLE_FONT_SIZE = 24
    HEADING_FONT_SIZE = 11
    ICON_SIZE = 24
    BUTTON_PADDING = 10
    BUTTON_SPACING = 4
    RECENT_ICON = "mdi6.file-document-outline"

    # (attribute, title, icon)
    ACTIONS = [
        ("newEmptyButton", "New Empty Project", "mdi6.file-plus-outline"),
        ("newFromDatasetButton", "New Project from Dataset…", "mdi6.table-large-plus"),
        ("openButton", "Open Project…", "mdi6.folder-open-outline"),
    ]

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle(APP_NAME)
        self.resize(*self.SIZE)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(*[self.MARGIN] * 4)

        title = QLabel(APP_NAME, self)
        titleFont = QFont(title.font())
        titleFont.setPointSize(self.TITLE_FONT_SIZE)
        titleFont.setBold(True)
        title.setFont(titleFont)
        subtitle = QLabel(APP_SUBTITLE, self)
        subtitle.setEnabled(False)  # muted text
        layout.addWidget(title)
        layout.addWidget(subtitle)
        layout.addSpacing(self.MARGIN // 2)

        columns = QHBoxLayout()
        columns.setSpacing(self.COLUMN_SPACING)
        layout.addLayout(columns, 1)

        start = QVBoxLayout()
        start.setSpacing(self.BUTTON_SPACING)  # else it inherits COLUMN_SPACING
        start.addWidget(self._heading("Start"))
        for attribute, text, _ in self.ACTIONS:
            button = QPushButton(text, self)
            button.setFlat(True)
            button.setIconSize(QSize(self.ICON_SIZE, self.ICON_SIZE))
            button.setStyleSheet(
                f"text-align: left; padding: {self.BUTTON_PADDING}px;"
            )
            setattr(self, attribute, button)
            start.addWidget(button)
        start.addStretch(1)
        columns.addLayout(start, 1)

        recent = QVBoxLayout()
        recent.addWidget(self._heading("Recent Projects"))
        self.recentList = QListWidget(self)
        self.recentList.itemActivated.connect(self.openRecent)
        recent.addWidget(self.recentList, 1)
        self.noRecentLabel = QLabel("No recent projects.", self)
        self.noRecentLabel.setEnabled(False)
        self.noRecentLabel.setAlignment(Qt.AlignmentFlag.AlignTop)
        recent.addWidget(self.noRecentLabel, 1)
        columns.addLayout(recent, 1)

        self.newEmptyButton.clicked.connect(lambda: self.choose(CPDAG()))
        self.newFromDatasetButton.clicked.connect(
            lambda: self.choose(new_project_from_dataset(self))
        )
        self.openButton.clicked.connect(lambda: self.choose(open_project(self)))

        self.setIcons()
        self.refreshRecent()

    def _heading(self, text):
        label = QLabel(text, self)
        font = QFont(label.font())
        font.setPointSize(self.HEADING_FONT_SIZE)
        font.setBold(True)
        label.setFont(font)
        return label

    def refreshRecent(self):
        self.recentList.clear()
        icon = qta.icon(self.RECENT_ICON)
        for path in recent_projects():
            item = QListWidgetItem(icon, f"{Path(path).stem}\n{path}")
            item.setData(Qt.ItemDataRole.UserRole, path)
            item.setToolTip(path)
            self.recentList.addItem(item)
        hasRecent = self.recentList.count() > 0
        self.recentList.setVisible(hasRecent)
        self.noRecentLabel.setVisible(not hasRecent)

    def openRecent(self, item):
        cpdag = open_project(self, item.data(Qt.ItemDataRole.UserRole))
        if cpdag is None:
            self.refreshRecent()  # the file was dropped from the list
        self.choose(cpdag)

    def choose(self, cpdag):
        if cpdag is not None:
            self.projectChosen.emit(cpdag)

    def showEvent(self, event):
        # Coming back from a closed project: its file may be new in the list
        self.refreshRecent()
        super().showEvent(event)

    def setIcons(self):
        for attribute, _, icon in self.ACTIONS:
            getattr(self, attribute).setIcon(qta.icon(icon))

    def changeEvent(self, event):
        if event.type() == QEvent.Type.PaletteChange:
            qta.reset_cache()
            self.setIcons()
            self.refreshRecent()
        super().changeEvent(event)


if __name__ == "__main__":
    from PySide6.QtWidgets import QApplication

    app = QApplication(sys.argv)
    screen = StartScreen()
    screen.projectChosen.connect(
        lambda cpdag: print(
            f"Chosen: {cpdag.project_name}, {len(cpdag)} variables, "
            f"dataset {cpdag.dataset_path}"
        )
    )
    screen.show()
    sys.exit(app.exec())
